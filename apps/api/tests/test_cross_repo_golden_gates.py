"""Phase 6 cross-repo golden verification suite across diverse repository archetypes."""

from hashlib import sha256
from textwrap import dedent
from uuid import UUID

from app.architecture.indexing import prepare_snapshot
from app.assessments.generation import graph_comprehension_drafts
from app.experience.function_lesson import function_lesson, js_function_lesson
from app.ingestion.discovery import candidate
from app.ingestion.models import Language, Limits, Snapshot, SourceFile
from app.intelligence.capability_map import bounded_entries, python_entries
from app.intelligence.data_models import _prisma_models, _python_models, _sql_models, _ts_models
from app.intelligence.express_entries import express_entries
from app.intelligence.js_entries import js_library_entries, package_entry_paths, pyproject_commands
from app.intelligence.source_intro import readme_opening_copy

VID = UUID(int=42)


def _sf(path: str, lang: Language, text: str) -> SourceFile:
    return SourceFile(path, lang, text, sha256(text.encode()).hexdigest())


def test_archetype_fullstack_monorepo_ts_fastapi():
    files = (
        _sf(
            "frontend/tsconfig.json",
            Language.JSON,
            '{"compilerOptions":{"baseUrl":".","paths":{"@/*":["src/*"]}}}',
        ),
        _sf(
            "frontend/src/api/client.ts",
            Language.TYPESCRIPT,
            "export async function listOrders() { return fetch('/api/orders'); }\n",
        ),
        _sf(
            "frontend/src/pages/Orders.tsx",
            Language.TSX,
            dedent("""
                import { listOrders } from '@/api/client';
                export function OrdersPage() {
                  return listOrders();
                }
            """),
        ),
        _sf(
            "backend/app/models.py",
            Language.PYTHON,
            dedent("""
                from sqlalchemy.orm import DeclarativeBase, Mapped
                class Base(DeclarativeBase): pass
                class Order(Base):
                    __tablename__ = "orders"
                    id: Mapped[int]
                    status: Mapped[str]
            """),
        ),
        _sf(
            "backend/app/routes.py",
            Language.PYTHON,
            dedent("""
                from fastapi import APIRouter
                router = APIRouter(prefix="/api")

                @router.get("/orders")
                def get_orders():
                    '''List orders.'''
                    return []
            """),
        ),
    )
    proj = prepare_snapshot(Snapshot("github:org/shop", "shop", "a" * 40, "main", files))
    resolved_imports = [e for e in proj.edges if e.kind == "imports" and e.provenance == "static"]
    assert any(e.path == "frontend/src/pages/Orders.tsx" for e in resolved_imports)

    api_entries = python_entries(VID, "backend/app/routes.py", files[4].text)
    assert [e["label"] for e in api_entries] == ["GET /api/orders"]

    models = _python_models("backend/app/models.py", files[3].text)
    assert any(
        m["name"] == "Order" and m["table"] == "orders" and m["kind"] == "table" for m in models
    )


def test_archetype_js_ts_library_and_comprehension_quiz():
    pkg_text = '{"name":"tiny-queue","main":"./dist/index.js","bin":{"tqueue":"./bin.js"}}'
    entry_paths, commands = package_entry_paths([("package.json", pkg_text)])
    assert "src/index.ts" in entry_paths
    assert commands[0]["label"] == "tqueue"

    lib_src = dedent("""
        /**
         * Run tasks with bounded concurrency.
         */
        export function createQueue(limit: number) {
          if (limit <= 0) {
            throw new Error("limit must be positive");
          }
          return { limit };
        }
    """)
    entries = js_library_entries(VID, "src/index.ts", lib_src, is_package_entry=True)
    assert len(entries) == 1 and entries[0]["label"] == "createQueue"

    lesson = js_function_lesson(lib_src, 5, Language.TYPESCRIPT)
    assert lesson is not None and lesson["name"] == "createQueue" and len(lesson["steps"]) == 2

    drafts = graph_comprehension_drafts(
        [("src/index.ts", "src/runner.ts", "imports", 1)],
        ["src/index.ts", "src/runner.ts", "src/types.ts", "src/errors.ts", "src/utils.ts"],
    )
    assert len(drafts) == 1
    assert drafts[0][1].expected == "src/runner.ts"
    assert drafts[0][1].concept_id == "modules"


def test_archetype_python_src_build_package_and_cli():
    limits = Limits()
    assert candidate("src/build/__init__.py", 120, limits) is True
    assert candidate("dist/bundle.js", 120, limits) is False

    pyproj = dedent("""
        [project]
        name = "build"
        [project.scripts]
        pyproject-build = "build.__main__:entrypoint"
    """)
    cmds = pyproject_commands(VID, [("pyproject.toml", pyproj)])
    assert len(cmds) == 1 and cmds[0]["label"] == "pyproject-build"

    py_src = dedent("""
        def run_tasks(tasks):
            out = []
            for task in tasks:
                out.append(task)
            return out
    """)
    lesson = function_lesson(py_src, 2)
    assert lesson is not None and not lesson["partial"]


def test_archetype_express_prisma_and_sql_models():
    express_src = dedent("""
        import express from "express";
        const app = express();
        app.post("/webhooks/stripe", (req, res) => res.json({ ok: true }));
    """)
    routes = express_entries(VID, "src/server.ts", express_src, Language.TYPESCRIPT)
    assert any("/webhooks/stripe" in r["label"] for r in routes)

    prisma_src = dedent("""
        model User {
          id    Int    @id @default(autoincrement())
          email String @unique
        }
    """)
    p_models = _prisma_models("prisma/schema.prisma", prisma_src)
    assert len(p_models) == 1 and p_models[0]["name"] == "User"

    sql_src = "CREATE TABLE invoices (id SERIAL PRIMARY KEY, user_id INT REFERENCES users(id));"
    s_models = _sql_models("migrations/001.sql", sql_src)
    assert len(s_models) == 1 and s_models[0]["relations"] == ["users"]

    ts_src = "export interface InvoiceItem { sku: string; cents: number; }\n"
    t_models = _ts_models("src/types.ts", ts_src)
    assert len(t_models) == 1 and t_models[0]["name"] == "InvoiceItem"


def test_archetype_readme_free_and_abstention_fixture():
    assert readme_opening_copy("README.md", ["# Empty", "", "## Installation"]) is None
    empty_map = bounded_entries([])
    assert empty_map["coverage_partial"] is False
    assert all(len(v) == 0 for v in empty_map["entries"].values())
