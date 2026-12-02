from hashlib import sha256
from pathlib import Path

import pytest

from app.ingestion.models import Language, SourceFile
from app.parsing.contracts import AnalysisStatus, ImportBinding, ImportKind, SourceSpan, SymbolKind
from app.parsing.service import analyze_file

FIXTURE = Path(__file__).parent / "fixtures" / "parser_sample.tsx"


def source(text: str, language: Language) -> SourceFile:
    return SourceFile("src/fixture", language, text, sha256(text.encode()).hexdigest())


def test_tsx_extracts_declarations_dependencies_exports_and_calls() -> None:
    result = analyze_file(source(FIXTURE.read_text(encoding="utf-8"), Language.TSX))
    assert result.status is AnalysisStatus.PARSED
    owner, method, component = result.symbols
    assert (owner.kind, method.kind, component.kind) == (
        SymbolKind.CLASS,
        SymbolKind.METHOD,
        SymbolKind.FUNCTION,
    )
    assert method.parent_id == owner.id
    assert method.span == SourceSpan(8, 10)
    assert method.signature == "run(input: ReactNode): Result"
    assert component.signature == "Button = (value: string) =>"
    react, types, storage, css, reexport = result.imports
    assert react.bindings == (
        ImportBinding("default", "React"),
        ImportBinding("ReactNode", None, type_only=True),
        ImportBinding("useState", "state"),
    )
    assert types.type_only and types.module == "./types"
    assert storage.bindings == (ImportBinding("*", "storage"),)
    assert css.module == "./style.css" and not css.bindings
    assert reexport.kind is ImportKind.REEXPORT
    assert [(item.name, item.local_name, item.module) for item in result.exports] == [
        ("load", "get", "./storage"),
        ("Service", "Service", None),
        ("Button", "Button", None),
        ("default", "Button", None),
    ]
    assert [(call.callee, call.parent_id) for call in result.calls] == [
        (("storage", "save"), method.id),
        (("state",), component.id),
    ]


@pytest.mark.parametrize(
    ("language", "text"),
    [
        (Language.JAVASCRIPT, "const run = () => execute();"),
        (Language.JSX, "const run = () => <div/>;"),
        (Language.TYPESCRIPT, "const run = (n: number) => n;"),
        (Language.TSX, "const run = (n: number) => <div>{n}</div>;"),
    ],
)
def test_supported_dialects_preserve_symbol_identity_across_line_edits(
    language: Language, text: str
) -> None:
    result = analyze_file(source(text, language))
    shifted = analyze_file(source("\n" + text, language))
    assert result.status is AnalysisStatus.PARSED
    (run,) = result.symbols
    assert run.name == "run"
    assert run.id == shifted.symbols[0].id
    assert shifted.symbols[0].span == SourceSpan(2, 2)


def test_dynamic_dependencies_and_calls_remain_explicit() -> None:
    result = analyze_file(
        source(
            "import('./entry'); import(path); require('./common'); "
            "target[key](); new Controller();",
            Language.JAVASCRIPT,
        )
    )
    assert [(item.kind, item.module) for item in result.imports] == [
        (ImportKind.DYNAMIC, "./entry"),
        (ImportKind.DYNAMIC, None),
        (ImportKind.REQUIRE, "./common"),
    ]
    assert [call.callee for call in result.calls] == [(), ("Controller",)]


def test_static_commonjs_exports_and_require_bindings() -> None:
    result = analyze_file(
        source(
            "import helper = require('./helper'); const lib = require('./lib'); "
            "function build() {} module.exports = build; exports.helper = helper;",
            Language.TYPESCRIPT,
        )
    )
    assert [(item.kind, item.module, item.bindings) for item in result.imports] == [
        (ImportKind.REQUIRE, "./helper", (ImportBinding("*", "helper"),)),
        (ImportKind.REQUIRE, "./lib", (ImportBinding("*", "lib"),)),
    ]
    assert [(item.name, item.local_name) for item in result.exports] == [
        ("default", "build"),
        ("helper", "helper"),
    ]


def test_invalid_typescript_has_a_source_diagnostic() -> None:
    result = analyze_file(source("const x = 1;\nconst value = ;", Language.TYPESCRIPT))
    assert result.status is AnalysisStatus.FAILED
    assert result.diagnostics[0].code == "invalid_syntax"
    assert result.diagnostics[0].span == SourceSpan(2, 2)
