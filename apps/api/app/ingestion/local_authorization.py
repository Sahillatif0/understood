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
        approved = {
            Path(root).resolve(strict=True) for root in get_settings().local_repository_roots
        }
        if selected not in approved or not selected.is_dir():
            raise ValueError("Path is not an approved repository root.")
        return selected
    except (OSError, ValueError, RuntimeError) as exc:
        raise IngestionError("The local path is not an authorized repository root.") from exc
