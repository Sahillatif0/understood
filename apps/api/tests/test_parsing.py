from hashlib import sha256
from pathlib import Path

from app.ingestion.models import Language, SourceFile
from app.parsing.contracts import AnalysisStatus, SourceSpan, SymbolKind
from app.parsing.service import analyze_file

FIXTURE = Path(__file__).parent / "fixtures" / "parser_sample.py.txt"


def source(text: str, language: Language = Language.PYTHON) -> SourceFile:
    return SourceFile("src/service.py", language, text, sha256(text.encode()).hexdigest())


def test_python_extracts_scoped_symbols_signatures_and_imports() -> None:
    file = source(FIXTURE.read_text(encoding="utf-8"))
    result = analyze_file(file)
    assert result.status == AnalysisStatus.PARSED
    assert result.content_hash == file.content_hash
    owner, method, nested = result.symbols
    assert (owner.kind, method.kind, nested.kind) == (
        SymbolKind.CLASS,
        SymbolKind.METHOD,
        SymbolKind.FUNCTION,
    )
    assert method.qualified_name == "Service.load"
    assert method.parent_id == owner.id
    assert nested.parent_id == method.id
    assert method.signature == "async def load(key: str, *, strict: bool=False) -> StoredItem"
    assert method.span == SourceSpan(6, 13)
    relative, logging, os, inner = result.imports
    assert (relative.module, relative.relative_level) == ("storage", 1)
    assert relative.bindings[0].alias == "StoredItem"
    assert (logging.module, os.module) == ("logging", "os")
    assert inner.module is None
    assert inner.parent_id == method.id


def test_repeated_names_have_distinct_ids_stable_across_line_edits() -> None:
    text = "def example(): pass\ndef example(): pass"
    first, second = analyze_file(source(text)).symbols
    moved = analyze_file(source(f"\n{text}")).symbols
    assert first.id != second.id
    assert (first.id, second.id) == tuple(symbol.id for symbol in moved)
    assert first.span.start_line == 1
    assert moved[0].span.start_line == 2


def test_invalid_and_unsupported_source_produce_diagnostics() -> None:
    malformed = analyze_file(source("def invalid("))
    unsupported = analyze_file(source("const x = 0;", Language.TYPESCRIPT))
    assert malformed.status == AnalysisStatus.FAILED
    assert malformed.diagnostics[0].span == SourceSpan(1, 1)
    assert unsupported.status == AnalysisStatus.UNSUPPORTED
    assert unsupported.diagnostics[0].code == "unsupported_language"
