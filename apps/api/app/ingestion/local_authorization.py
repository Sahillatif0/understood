"""Resolve configured or desktop-approved local repository roots."""

import hmac
import os
import secrets
import time
from hashlib import sha256
from pathlib import Path

from app.core.config import get_settings
from app.ingestion.local import worktree_access_supported
from app.ingestion.models import IngestionError

_PICKER_KEY = secrets.token_bytes(32)
_GRANTS = Path.home() / ".understood" / "folder-access"


def _grant_file(root: Path) -> Path:
    return _GRANTS / sha256(os.path.normcase(str(root)).encode()).hexdigest()


def _identity(root: Path) -> str:
    info = root.stat()
    return f"{info.st_dev}:{info.st_ino}"


def _signature(root: Path, expires: int, identity: str) -> str:
    message = f"{expires}:{root}:{identity}".encode()
    return hmac.digest(_PICKER_KEY, message, "sha256").hex()


def selection_token(root: Path) -> str:
    expires = int(time.time()) + 600
    identity = _identity(root)
    return f"{expires}.{identity}.{_signature(root, expires, identity)}"


def approve_selection(path: str, token: str) -> None:
    try:
        root = Path(path)
        expires, identity, signature = token.split(".", 2)
        if (
            not root.is_absolute()
            or int(expires) < time.time()
            or not hmac.compare_digest(
                signature.encode(), _signature(root, int(expires), identity).encode()
            )
            or identity != _identity(root)
            or root.resolve(strict=True) != root
        ):
            raise ValueError
        _GRANTS.mkdir(mode=0o700, parents=True, exist_ok=True)
        _grant_file(root).write_text(identity, encoding="ascii")
    except (OSError, ValueError, RuntimeError) as exc:
        raise IngestionError("Could not approve this selection. Browse again.") from exc


def revoke_selection(path: str) -> None:
    _grant_file(Path(path)).unlink(missing_ok=True)


def authorized_local_root(requested: str) -> Path:
    if not worktree_access_supported():
        raise IngestionError("Safe local worktree access is unavailable on this platform.")
    try:
        path = Path(requested)
        if not path.is_absolute() or (os.name == "nt" and len(path.drive) != 2):
            raise ValueError("A configured absolute path is required.")
        selected = path.resolve(strict=True)
        approved: set[Path] = set()
        for root in get_settings().local_repository_roots:
            try:
                resolved = Path(root).resolve(strict=True)
            except (OSError, ValueError, RuntimeError):
                continue
            if resolved.is_dir():
                approved.add(resolved)
        if selected not in approved and _grant_file(selected).is_file():
            if _grant_file(selected).read_text(encoding="ascii") == _identity(selected):
                approved.add(selected)
        if selected not in approved or not selected.is_dir():
            raise ValueError("Path is not an approved repository root.")
        return selected
    except (OSError, ValueError, RuntimeError) as exc:
        raise IngestionError("The local path is not an authorized repository root.") from exc
