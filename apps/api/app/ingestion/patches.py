"""Git-index patches composed from bounded blobs and already captured worktree source."""

import difflib
from pathlib import Path

from app.ingestion.discovery import SECRET_PATTERN, candidate
from app.ingestion.local import _git, _read_tree
from app.ingestion.models import Deadline, Limits, SourceFile

MAX_PATHS = 50
MAX_PATCH_CHARS = 5000
UNAVAILABLE = object()


def capture_git_patches(
    root: Path,
    deadline: Deadline,
    limits: Limits,
    head: bytes,
    index: bytes,
    files: tuple[SourceFile, ...],
    changes: list[tuple[str, str, str | None]],
) -> dict:
    paths = sorted({p for _, new, old in changes for p in (new, old) if p})
    result = {"staged": [], "unstaged": [], "omitted_paths": max(0, len(paths) - MAX_PATHS)}
    paths = paths[:MAX_PATHS]
    if not paths:
        return result
    ignored = _git(
        root,
        deadline,
        "check-ignore",
        "--no-index",
        "-z",
        "--stdin",
        input_data=b"".join(p.encode() + b"\0" for p in paths),
        permitted_exit_codes=(0, 1),
    )
    selected = {p.encode() for p in paths if candidate(p, 0, limits)} - set(ignored.split(b"\0"))
    result["omitted_paths"] += len(paths) - len(selected)
    if not selected:
        return result

    tree = _git(
        root,
        deadline,
        "--literal-pathspecs",
        "ls-tree",
        "-rlz",
        head.decode(),
        "--",
        *(p.decode() for p in sorted(selected)),
    )
    committed = _blob_texts(root, deadline, limits, tree, selected)
    entries = {}
    for entry in index.split(b"\0")[:-1]:
        metadata, path = entry.split(b"\t", 1)
        if path in selected:
            mode, oid, stage = metadata.split()
            # A conflicted index has no single agreed version of the file.
            entries[path] = (mode, oid) if stage == b"0" else None
    objects = sorted({entry[1] for entry in entries.values() if entry})
    sizes = {}
    if objects:
        response = _git(
            root,
            deadline,
            "cat-file",
            "--batch-check=%(objectname) %(objecttype) %(objectsize)",
            input_data=b"\n".join(objects) + b"\n",
        )
        for line in response.splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[1] == b"blob":
                sizes[parts[0]] = parts[2]
    index_tree = b"".join(
        mode + b" blob " + oid + b" " + sizes[oid] + b"\t" + path + b"\0"
        for path, (mode, oid) in (
            (path, entry) for path, entry in sorted(entries.items()) if entry is not None
        )
        if oid in sizes
    )
    staged = {p.decode(): UNAVAILABLE for p in entries}
    staged.update(_blob_texts(root, deadline, limits, index_tree, selected))
    working = {file.path: file.text for file in files}

    for status, path, old in changes:
        for side, collection, before, after in (
            (0, "staged", committed, staged),
            (1, "unstaged", staged, working),
        ):
            operation = status[side]
            if operation == " " or (side == 0 and operation == "?"):
                continue
            previous = old if operation == "R" else path
            if previous is None or {path.encode(), previous.encode()} - selected:
                continue
            left = before.get(previous)
            default = None if operation == "D" else UNAVAILABLE
            right = None if operation == "D" else after.get(path, default)
            if left is UNAVAILABLE or right is UNAVAILABLE:
                result["omitted_paths"] += 1
                continue
            result[collection].append(_patch(previous, path, left, right))
    return result


def _blob_texts(root, deadline, limits, tree, selected):
    values = {}
    accepted = []
    total = 0
    for entry in tree.split(b"\0")[:-1]:
        metadata, path = entry.split(b"\t", 1)
        if path not in selected:
            continue
        mode, kind, _, raw_size = metadata.split()
        values[path.decode()] = UNAVAILABLE
        if kind != b"blob" or mode not in {b"100644", b"100755"}:
            continue
        size = int(raw_size)
        if candidate(path.decode(), size, limits) and total + size <= limits.max_source_bytes:
            accepted.append(entry + b"\0")
            total += size
    for path, data in _read_tree(root, b"".join(accepted), limits, deadline):
        if b"\0" not in data and not SECRET_PATTERN.search(data):
            try:
                values[path] = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                pass
    return values


def _patch(previous, path, left, right):
    before = "/dev/null" if left is None else "a/" + previous
    after = "/dev/null" if right is None else "b/" + path
    lines = [f"diff --git a/{previous} b/{path}\n"]
    if previous != path:
        lines.extend((f"rename from {previous}\n", f"rename to {path}\n"))
    changes = difflib.unified_diff(
        (left or "").splitlines(keepends=True),
        (right or "").splitlines(keepends=True),
        fromfile=before,
        tofile=after,
    )
    for line in changes:
        lines.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
        if sum(map(len, lines)) > MAX_PATCH_CHARS:
            break
    if len(lines) == 1 and (left is None or right is None):
        lines.extend((f"--- {before}\n", f"+++ {after}\n"))
    text = "".join(lines)
    return {
        "path": path,
        "previous_path": previous if previous != path else None,
        "text": text[:MAX_PATCH_CHARS],
        "truncated": len(text) > MAX_PATCH_CHARS,
    }
