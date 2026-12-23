"""Resolve explicitly configured local repository roots."""

from pathlib import Path

from app.core.config import get_settings
from app.ingestion.local import worktree_access_supported
from app.ingestion.models import IngestionError


def authorized_local_root(requested: str) -> Path:
    if not worktree_access_supported():
        raise IngestionError("Safe local worktree access is unavailable on this platform.")
    try:
        path = Path(requested)
        if not path.is_absolute():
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
        if selected not in approved or not selected.is_dir():
            raise ValueError("Path is not an approved repository root.")
        return selected
    except (OSError, ValueError, RuntimeError) as exc:
        raise IngestionError("The local path is not an authorized repository root.") from exc
