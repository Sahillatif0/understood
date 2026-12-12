from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite
from time import monotonic


class IngestionError(ValueError):
    """A safe message about an invalid or unavailable snapshot."""


class Language(StrEnum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JSX = "jsx"
    TSX = "tsx"
    JSON = "json"
    YAML = "yaml"
    SQL = "sql"
    MARKDOWN = "markdown"
    TOML = "toml"
    HTML = "html"
    GO = "go"
    RUST = "rust"
    JAVA = "java"
    SHELL = "shell"
    DOCKERFILE = "dockerfile"
    MAKEFILE = "makefile"
    PRISMA = "prisma"
    GRAPHQL = "graphql"
    TEXT = "text"


@dataclass(frozen=True, slots=True)
class Limits:
    max_entries: int = 10_000
    max_file_bytes: int = 512 * 1024
    max_source_bytes: int = 16 * 1024 * 1024
    max_download_bytes: int = 32 * 1024 * 1024
    max_archive_bytes: int = 128 * 1024 * 1024
    timeout_seconds: float = 60

    def __post_init__(self) -> None:
        if min(
            self.max_entries,
            self.max_file_bytes,
            self.max_source_bytes,
            self.max_download_bytes,
            self.max_archive_bytes,
            self.timeout_seconds,
        ) <= 0 or not isfinite(self.timeout_seconds):
            raise ValueError("Ingestion limits must be positive and finite.")


DEFAULT_LIMITS = Limits()


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: str
    language: Language
    text: str
    content_hash: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    source_key: str
    name: str
    branch: str | None
    commit_sha: str
    files: tuple[SourceFile, ...]


@dataclass(frozen=True, slots=True)
class WorkingTreeSnapshot:
    source_key: str
    name: str
    root: str
    branch: str | None
    head_sha: str
    snapshot_hash: str
    files: tuple[SourceFile, ...]
    changes: tuple[tuple[str, str, str | None], ...]
    index_hash: str = ""
    git_patches: dict = field(default_factory=dict)


class Deadline:
    def __init__(self, seconds: float) -> None:
        self._ends_at = monotonic() + seconds

    def remaining(self) -> float:
        remaining = self._ends_at - monotonic()
        if remaining <= 0:
            raise IngestionError("Repository ingestion timed out.")
        return remaining
