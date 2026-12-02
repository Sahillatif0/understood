from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.ingestion.models import SourceFile


class SymbolKind(StrEnum):
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"


class AnalysisStatus(StrEnum):
    PARSED = "parsed"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class SourceSpan:
    start_line: int
    end_line: int

    def __post_init__(self) -> None:
        if self.start_line < 1 or self.end_line < self.start_line:
            raise ValueError("Source spans use 1-based inclusive line numbers.")


@dataclass(frozen=True, slots=True)
class Symbol:
    id: str
    name: str
    qualified_name: str
    kind: SymbolKind
    span: SourceSpan
    signature: str
    parent_id: str | None


@dataclass(frozen=True, slots=True)
class ImportBinding:
    name: str
    alias: str | None


@dataclass(frozen=True, slots=True)
class ImportReference:
    module: str | None
    bindings: tuple[ImportBinding, ...]
    relative_level: int
    span: SourceSpan
    parent_id: str | None


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: str
    message: str
    span: SourceSpan | None = None


@dataclass(frozen=True, slots=True)
class FileAnalysis:
    status: AnalysisStatus
    path: str
    content_hash: str
    parser: str | None = None
    symbols: tuple[Symbol, ...] = ()
    imports: tuple[ImportReference, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()


class LanguageParser(Protocol):
    def parse(self, source: SourceFile) -> FileAnalysis: ...
