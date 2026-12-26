import errno
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from app.ingestion.discovery import _is_excluded_dir, candidate, discover, validate_path
from app.ingestion.models import (
    DEFAULT_LIMITS,
    Deadline,
    IngestionError,
    Limits,
    Snapshot,
    WorkingTreeSnapshot,
)

SHA_PATTERN = re.compile(rb"[0-9a-f]{40}")


def worktree_access_supported() -> bool:
    return sys.platform == "win32" or (
        sys.platform in {"linux", "darwin"}
        and os.name == "posix"
        and hasattr(os, "O_NOFOLLOW")
        and hasattr(os, "O_DIRECTORY")
        and os.open in os.supports_dir_fd
    )


def _read_windows(root: Path, path: str, limit: int) -> bytes | None:
    """Verify the opened handle before reading, even if a junction was swapped in."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    target = root
    for part in path.split("/"):
        if os.path.isreserved(part) if sys.version_info >= (3, 13) else Path(part).is_reserved():
            return None
        target /= part
        info = target.lstat()
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        return None
    with target.open("rb") as stream:
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(stream.fileno()))
        buf = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
        if not 0 < length < len(buf) or buf.value != "\\\\?\\" + str(target):
            return None
        data = stream.read(limit + 1)
        return data if len(data) <= limit else None


def _read_anchored(root_fd: int | Path, path: str, limit: int) -> bytes | None:
    """Open each component relative to the authorized root without following links."""
    if isinstance(root_fd, Path):
        try:
            return _read_windows(root_fd, path, limit)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as exc:
            raise IngestionError("Could not safely read a local source file.") from exc
    parts = path.split("/")
    directory_fd = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            next_fd = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory_fd
            )
            os.close(directory_fd)
            directory_fd = next_fd
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(parts[-1], flags, dir_fd=directory_fd)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                return None
            with os.fdopen(fd, "rb") as stream:
                fd = -1
                data = stream.read(limit + 1)
            return data if len(data) <= limit else None
        finally:
            if fd != -1:
                os.close(fd)
    except OSError as exc:
        if exc.errno in {errno.ENOENT, errno.ELOOP, errno.ENOTDIR}:
            return None
        raise IngestionError("Could not safely read a local source file.") from exc
    finally:
        os.close(directory_fd)


def _open_root(directory: Path) -> int | Path:
    """Anchor the canonical root without following substituted path components."""
    if sys.platform == "win32":
        if len(directory.drive) != 2:
            raise IngestionError("Choose a project on a local drive.")
        return directory
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in directory.parts[1:]:
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except OSError as exc:
        os.close(fd)
        raise IngestionError("Could not safely open the selected repository.") from exc


def _capture_files(directory, listing, limits, deadline, excluded):
    entries = []
    paths = set()
    total = 0
    root_fd = _open_root(directory)
    try:
        for raw in sorted(set(listing.split(b"\0")[:-1])):
            deadline.remaining()
            try:
                path = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            validate_path(path)
            paths.add(path)
            if not candidate(path, 0, limits):
                continue
            data = _read_anchored(root_fd, path, limits.max_file_bytes)
            if data is None:
                continue
            total += len(data)
            if total > limits.max_source_bytes:
                raise IngestionError("Repository exceeds the source byte limit.")
            entries.append((path, data))
    finally:
        if isinstance(root_fd, int):
            os.close(root_fd)
    files = discover(entries, limits, deadline)
    if excluded is not None:
        excluded.extend(sorted(paths - {file.path for file in files}))
    return files


def _folder_listing(directory, limits, deadline, excluded):
    pending = [directory]
    paths = bytearray()
    count = 0
    while pending:
        parent = pending.pop()
        with os.scandir(parent) as entries:
            for item in entries:
                deadline.remaining()
                count += 1
                if count > limits.max_entries:
                    raise IngestionError("Folder exceeds the entry limit.")
                path = Path(item.path)
                relative = path.relative_to(directory).as_posix()
                validate_path(relative)
                if not item.is_symlink() and not path.is_junction():
                    if item.is_file(follow_symlinks=False):
                        paths.extend(relative.encode() + b"\0")
                        continue
                    if (
                        item.is_dir(follow_symlinks=False)
                        and not _is_excluded_dir(relative.lower().split("/"))
                        and not (path / ".git").exists()
                    ):
                        pending.append(path)
                        continue
                if excluded is not None:
                    excluded.append(relative)
    return bytes(paths)


def _folder_snapshot(directory, listing, limits, deadline, excluded):
    files = _capture_files(directory, listing, limits, deadline, excluded)
    key = sha256(os.path.normcase(str(directory)).encode()).hexdigest()
    identity = [(file.path, file.content_hash) for file in files]
    digest = sha256(json.dumps(["folder", identity]).encode()).hexdigest()
    # The null Git object ID distinguishes folder snapshots from real commits.
    return WorkingTreeSnapshot(
        f"local:{key}", directory.name, str(directory), None, "0" * 40, digest, files, ()
    )


def load_worktree_snapshot(
    repository: Path,
    *,
    limits: Limits = DEFAULT_LIMITS,
    expected_root: Path | None = None,
    excluded: list[str] | None = None,
) -> WorkingTreeSnapshot:
    """Capture eligible files from an explicitly selected project without executing it."""
    if not worktree_access_supported():
        raise IngestionError("Safe local worktree access is unavailable on this platform.")
    deadline = Deadline(limits.timeout_seconds)
    directory = repository.resolve(strict=True)
    if expected_root is not None and directory != expected_root:
        raise IngestionError("The local repository no longer matches its authorized path.")
    if not directory.is_dir():
        raise IngestionError("The selected repository path is not a directory.")
    if not (directory / ".git").exists():
        if any((parent / ".git").exists() for parent in directory.parents):
            raise IngestionError("Choose the top-level Git folder for this project.")
        listing = _folder_listing(directory, limits, deadline, excluded)
        return _folder_snapshot(directory, listing, limits, deadline, excluded)
    root = _git(directory, deadline, "rev-parse", "--show-toplevel")
    directory = Path(root.decode("utf-8").rstrip("\r\n")).resolve(strict=True)
    if expected_root is not None and directory != expected_root:
        raise IngestionError("The selected directory is not the authorized Git root.")
    listing = _git(
        directory, deadline, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
    )
    if listing.count(b"\0") > limits.max_entries:
        raise IngestionError("Repository exceeds the Git tree entry limit.")
    head = _git(
        directory,
        deadline,
        "rev-parse",
        "--verify",
        "--quiet",
        "HEAD^{commit}",
        permitted_exit_codes=(0, 1),
    ).strip()
    if not head:
        return _folder_snapshot(directory, listing, limits, deadline, excluded)
    if not SHA_PATTERN.fullmatch(head):
        raise IngestionError("Local ingestion currently requires a SHA-1 Git repository.")
    ref = _git(directory, deadline, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    branch = None if ref == "HEAD" else ref
    files = _capture_files(directory, listing, limits, deadline, excluded)
    captured_paths = {file.path for file in files}
    raw_status = _git(
        directory, deadline, "status", "--porcelain=v1", "-z", "--untracked-files=all"
    )
    changes = []
    parts = iter(raw_status.split(b"\0")[:-1])
    for entry in parts:
        try:
            status = entry[:2].decode("ascii")
            path = entry[3:].decode("utf-8")
            old = next(parts).decode("utf-8") if "R" in status or "C" in status else None
            validate_path(path)
            if old:
                validate_path(old)
            if (path in captured_paths or "D" in status) and (
                candidate(path, 0, limits) or (old and candidate(old, 0, limits))
            ):
                changes.append((status, path, old))
        except (UnicodeDecodeError, StopIteration):
            raise IngestionError("Git returned an invalid working-tree status.") from None
    changes.sort()
    staged = _git(directory, deadline, "ls-files", "--stage", "-z")
    if staged.count(b"\0") > limits.max_entries:
        raise IngestionError("Repository exceeds the Git index entry limit.")
    index_entries = []
    for entry in staged.split(b"\0")[:-1]:
        try:
            metadata, encoded_path = entry.split(b"\t", 1)
            path = encoded_path.decode("utf-8")
            mode = metadata.split(b" ", 1)[0]
            validate_path(path)
        except (ValueError, UnicodeDecodeError):
            raise IngestionError("Git returned an invalid index entry.") from None
        if path in captured_paths and mode in {b"100644", b"100755"} and candidate(path, 0, limits):
            index_entries.append(entry)
    index_hash = sha256(b"\0".join(sorted(index_entries))).hexdigest()
    from app.ingestion.patches import capture_git_patches

    git_patches = capture_git_patches(directory, deadline, limits, head, staged, files, changes)
    source_key = sha256(os.path.normcase(str(directory)).encode("utf-8")).hexdigest()
    identity = {
        "head": head.decode("ascii"),
        "branch": branch,
        "files": [(f.path, f.content_hash) for f in files],
        "changes": changes,
        "index_hash": index_hash,
        "inventory_version": 2,
        "git_patches": git_patches,
    }
    digest = sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return WorkingTreeSnapshot(
        f"local:{source_key}",
        directory.name,
        str(directory),
        branch,
        head.decode("ascii"),
        digest,
        files,
        tuple(changes),
        index_hash,
        git_patches,
    )


def load_local_snapshot(
    repository: Path, *, ref: str = "HEAD", limits: Limits = DEFAULT_LIMITS
) -> Snapshot:
    """Read a repository selected by the local CLI operator."""
    deadline = Deadline(limits.timeout_seconds)
    directory = repository.resolve()
    # Use the same root for repository identity when the operator selects a subdirectory.
    if _git(directory, deadline, "rev-parse", "--is-bare-repository").strip() == b"true":
        root = _git(directory, deadline, "rev-parse", "--absolute-git-dir")
    else:
        root = _git(directory, deadline, "rev-parse", "--show-toplevel")
    directory = Path(root.decode("utf-8").rstrip("\r\n")).resolve()

    symbolic_ref = (
        _git(
            directory,
            deadline,
            "rev-parse",
            "--verify",
            "--symbolic-full-name",
            "--end-of-options",
            ref,
        )
        .decode("utf-8")
        .rstrip("\r\n")
    )
    resolved_ref = symbolic_ref or ref
    sha = _git(
        directory,
        deadline,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{resolved_ref}^{{commit}}",
    ).strip()
    if not SHA_PATTERN.fullmatch(sha):
        raise IngestionError("Local ingestion currently requires a SHA-1 Git repository.")
    branch = (
        symbolic_ref.removeprefix("refs/heads/") if symbolic_ref.startswith("refs/heads/") else None
    )
    entries = _git(directory, deadline, "ls-tree", "-rlz", sha.decode("ascii"))
    files = discover(_read_tree(directory, entries, limits, deadline), limits, deadline)
    source_key = sha256(os.path.normcase(str(directory)).encode("utf-8")).hexdigest()
    return Snapshot(f"local:{source_key}", directory.name, branch, sha.decode("ascii"), files)


def _git(
    directory: Path,
    deadline: Deadline,
    *args: str,
    input_data: bytes | None = None,
    permitted_exit_codes: tuple[int, ...] = (0,),
) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_NO_LAZY_FETCH="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )
    executable = next(
        (
            git
            for path in os.get_exec_path()
            if Path(path).is_absolute() and (git := shutil.which(str(Path(path) / "git")))
        ),
        None,
    )
    if executable is None:
        raise IngestionError("Install Git and add it to PATH to read a local repository.")
    try:
        result = subprocess.run(
            [
                executable,
                "--no-replace-objects",
                "-c",
                "core.fsmonitor=false",
                "-c",
                f"core.hooksPath={os.devnull}",
                "-C",
                str(directory),
                *args,
            ],
            capture_output=True,
            input=input_data,
            env=env,
            timeout=deadline.remaining(),
            cwd=Path(__file__).resolve().parent,
        )
        if result.returncode not in permitted_exit_codes:
            raise IngestionError("Could not read the selected local Git repository or ref.")
        return result.stdout
    except subprocess.TimeoutExpired as exc:
        raise IngestionError("Local Git ingestion timed out.") from exc
    except (OSError, ValueError) as exc:
        raise IngestionError("Could not read the selected local Git repository or ref.") from exc


def _read_tree(
    directory: Path, tree: bytes, limits: Limits, deadline: Deadline
) -> Iterator[tuple[str, bytes]]:
    if tree.count(b"\0") > limits.max_entries:
        raise IngestionError("Repository exceeds the Git tree entry limit.")
    wants: list[tuple[str, bytes, int]] = []
    total = 0
    for entry in tree.split(b"\0")[:-1]:
        deadline.remaining()
        metadata, encoded_path = entry.split(b"\t", 1)
        mode, kind, oid, size = metadata.split()
        if mode not in {b"100644", b"100755"} or kind != b"blob":
            continue
        try:
            path = encoded_path.decode("utf-8")
        except UnicodeDecodeError:
            continue
        validate_path(path)
        byte_count = int(size)
        if candidate(path, byte_count, limits):
            total += byte_count
            if total > limits.max_source_bytes:
                raise IngestionError("Repository exceeds the source byte limit.")
            wants.append((path, oid, byte_count))

    if wants:
        payload = b"".join(oid + b"\n" for _, oid, _ in wants)
        blobs = BytesIO(_git(directory, deadline, "cat-file", "--batch", input_data=payload))
        for path, oid, byte_count in wants:
            expected = oid + b" blob " + str(byte_count).encode("ascii") + b"\n"
            if blobs.readline() != expected:
                raise IngestionError("Git tree contains an unavailable source file.")
            data = blobs.read(byte_count)
            if len(data) != byte_count or blobs.read(1) != b"\n":
                raise IngestionError("Git returned an incomplete source file.")
            yield path, data
