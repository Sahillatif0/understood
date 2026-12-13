"""Regression tests for Phase 0-3 zero-knowledge repo comprehension upgrades."""

from hashlib import sha256
from textwrap import dedent
from uuid import UUID

from app.architecture.indexing import prepare_snapshot
from app.experience.function_lesson import function_lesson, js_function_lesson
from app.ingestion.discovery import candidate
from app.ingestion.models import Language, Limits, Snapshot, SourceFile
from app.intelligence.js_entries import js_library_entries, package_entry_paths
from app.intelligence.source_intro import readme_opening_copy


def _sf(path: str, lang: Language, text: str) -> SourceFile:
    return SourceFile(path, lang, text, sha256(text.encode()).hexdigest())


def test_src_build_package_is_not_excluded_while_root_build_is():
    limits = Limits()
    assert candidate("src/build/__init__.py", 64, limits) is True
    assert candidate("src/build/env.py", 64, limits) is True
    assert candidate("build/output.js", 64, limits) is False
    assert candidate("apps/web/build/chunk.js", 64, limits) is False
    assert candidate("Dockerfile", 64, limits) is True
    assert candidate("Makefile", 64, limits) is True
    assert candidate(".env.example", 64, limits) is True
    assert candidate(".env", 64, limits) is False
    assert candidate(".env.local", 64, limits) is False


def test_tsconfig_path_aliases_and_barrel_reexports_resolve_edges():
    tsconfig = _sf(
        "frontend/tsconfig.json",
        Language.JSON,
        dedent("""
            {
              // TypeScript path alias config
              "compilerOptions": {
                "paths": {
                  "@/*": ["./src/*"], /* Keep the wildcard string intact. */
                },
              },
              "include": ["**/*.ts", "**/*.tsx"], // Real tsconfig glob pattern.
            }
        """),
    )
    helper = _sf(
        "frontend/src/lib/format.ts",
        Language.TYPESCRIPT,
        "export function formatAmount(value: number) { return String(value); }\n",
    )
    barrel = _sf(
        "frontend/src/lib/index.ts",
        Language.TYPESCRIPT,
        "export * from './format';\n",
    )
    page = _sf(
        "frontend/src/pages/Home.tsx",
        Language.TSX,
        dedent("""
            import { formatAmount } from '@/lib';
            export function Home() {
              return formatAmount(42);
            }
        """),
    )
    snap = Snapshot("local:/tmp/demo", "demo", "a" * 40, "main", (tsconfig, helper, barrel, page))
    projection = prepare_snapshot(snap)
    resolved_imports = [
        e for e in projection.edges if e.kind == "imports" and e.provenance == "static"
    ]
    resolved_calls = [
        e for e in projection.edges if e.kind == "calls" and e.provenance == "inferred"
    ]
    assert any(e.path == "frontend/src/pages/Home.tsx" for e in resolved_imports)
    assert any(e.path == "frontend/src/pages/Home.tsx" for e in resolved_calls)


def test_python_self_method_call_resolves_inside_class():
    code = _sf(
        "service.py",
        Language.PYTHON,
        dedent("""
            class OrderService:
                def validate(self, order):
                    return bool(order)

                def submit(self, order):
                    return self.validate(order)
        """),
    )
    snap = Snapshot("local:/tmp/py", "py", "b" * 40, "main", (code,))
    projection = prepare_snapshot(snap)
    resolved_calls = [
        e for e in projection.edges if e.kind == "calls" and e.provenance == "inferred"
    ]
    assert len(resolved_calls) == 1


def test_js_library_entries_and_package_bin_discovery():
    pkg = (
        "package.json",
        '{"name": "demo-lib", "main": "./dist/index.js", "bin": {"demo": "./cli.js"}}',
    )
    entry_paths, commands = package_entry_paths([pkg])
    assert "src/index.ts" in entry_paths
    assert commands[0]["label"] == "demo"

    src = dedent("""
        /**
         * Limit concurrent promises.
         */
        export function pLimit(concurrency: number) {
          return concurrency;
        }
    """)
    entries = js_library_entries(UUID(int=3), "src/index.ts", src, is_package_entry=True)
    assert len(entries) == 1
    assert entries[0]["label"] == "pLimit"
    assert entries[0]["exported"] is True
    assert "Limit concurrent promises" in entries[0]["description"]


def test_js_and_python_function_lessons_handle_control_flow():
    ts_src = dedent("""
        export async function createItem(name: string) {
          if (!name) {
            throw new Error("missing");
          }
          try {
            const clean = name.trim();
            return clean;
          } catch (err) {
            return "";
          }
        }
    """)
    ts_lesson = js_function_lesson(ts_src, 2, Language.TYPESCRIPT)
    assert ts_lesson is not None
    assert ts_lesson["name"] == "createItem"
    assert ts_lesson["parameters"] == ["name"]
    assert len(ts_lesson["steps"]) == 2

    py_src = dedent("""
        def process(items):
            results = []
            for item in items:
                results.append(item)
            try:
                return results
            except ValueError:
                return []
    """)
    py_lesson = function_lesson(py_src, 2)
    assert py_lesson is not None
    assert not py_lesson["partial"]
    assert any("Repeat for each" in step["label"] for step in py_lesson["steps"])


def test_readme_opening_strips_inline_markdown_references():
    lines = [
        "# Flask",
        "",
        "Flask is a lightweight [WSGI] web application framework with `Jinja` and **Click**.",
    ]
    intro = readme_opening_copy("README.md", lines)
    assert intro is not None
    assert (
        intro["text"]
        == "Flask is a lightweight WSGI web application framework with Jinja and Click."
    )
