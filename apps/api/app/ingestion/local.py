import json
import os
import re
import shutil
import stat
import subprocess
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from app.ingestion.discovery import candidate, discover, validate_path
from app.ingestion.models import (
    DEFAULT_LIMITS,
    Deadline,
    IngestionError,
    Limits,
    Snapshot,
    WorkingTreeSnapshot,
)

SHA_PATTERN = re.compile(rb"[0-9a-f]{40}")


def load_worktree_snapshot(
    repository: Path, *, limits: Limits = DEFAULT_LIMITS
) -> WorkingTreeSnapshot:
    """Capture eligible files from an explicitly selected Git worktree without executing it."""
    deadline = Deadline(limits.timeout_seconds)
    directory = repository.resolve(strict=True)
    if not directory.is_dir():
        raise IngestionError("The selected repository path is not a directory.")
    root = _git(directory, deadline, "rev-parse", "--show-toplevel")
    directory = Path(root.decode("utf-8").rstrip("\r\n")).resolve(strict=True)
    head = _git(directory, deadline, "rev-parse", "--verify", "HEAD^{commit}").strip()
    if not SHA_PATTERN.fullmatch(head):
        raise IngestionError("Local ingestion currently requires a SHA-1 Git repository.")
    ref = _git(directory, deadline, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    branch = None if ref == "HEAD" else ref
    listing = _git(
        directory, deadline, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
    )
    if listing.count(b"\0") > limits.max_entries:
        raise IngestionError("Repository exceeds the Git tree entry limit.")
    entries = []
    total = 0
    for raw in sorted(set(listing.split(b"\0")[:-1])):
        deadline.remaining()
        try:
            path = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        validate_path(path)
        if not candidate(path, 0, limits):
            continue
        current = directory
        try:
            linked = False
            for part in path.split("/"):
                current = current / part
                info = current.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                    linked = True
                    break
            if linked:
                continue
            if not stat.S_ISREG(info.st_mode) or not candidate(path, info.st_size, limits):
                continue
            if not current.resolve(strict=True).is_relative_to(directory):
                raise IngestionError("Repository source path escapes the selected worktree.")
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(current, flags)
            with os.fdopen(fd, "rb") as stream:
                data = stream.read(limits.max_file_bytes + 1)
            if len(data) <= limits.max_file_bytes:
                total += len(data)
                if total > limits.max_source_bytes:
                    raise IngestionError("Repository exceeds the source byte limit.")
                entries.append((path, data))
        except FileNotFoundError:
            # Deleted tracked files have no working-tree content.
            continue
        except OSError as exc:
            raise IngestionError("Could not safely read a local source file.") from exc
    files = discover(entries, limits, deadline)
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
            if candidate(path, 0, limits) or (old and candidate(old, 0, limits)):
                changes.append((status, path, old))
        except (UnicodeDecodeError, StopIteration):
            raise IngestionError("Git returned an invalid working-tree status.") from None
    changes.sort()
    source_key = sha256(os.path.normcase(str(directory)).encode("utf-8")).hexdigest()
    identity = {
        "head": head.decode("ascii"),
        "branch": branch,
        "files": [(f.path, f.content_hash) for f in files],
        "changes": changes,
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


def _git(directory: Path, deadline: Deadline, *args: str, input_data: bytes | None = None) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_NO_LAZY_FETCH="1",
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
        return subprocess.run(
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
            check=True,
            env=env,
            timeout=deadline.remaining(),
            cwd=Path(__file__).resolve().parent,
        ).stdout
    except subprocess.TimeoutExpired as exc:
        raise IngestionError("Local Git ingestion timed out.") from exc
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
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
