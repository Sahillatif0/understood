"""Deterministic extraction of data models, schemas, tables, and relationships."""

from __future__ import annotations

import ast
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.capability_map import is_product_source
from app.repositories.models import SourceFile

_MODEL_BASES = {
    "Base",
    "DeclarativeBase",
    "BaseModel",
    "SQLModel",
    "Model",
    "Document",
    "TypedDict",
    "Enum",
    "StrEnum",
    "IntEnum",
}
_SQL_TABLE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"\[]?(?P<name>[A-Za-z_][\w.]*)[`\"\]]?\s*\((?P<body>.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)
_SQL_FK = re.compile(
    r"REFERENCES\s+[`\"\[]?(?P<target>[A-Za-z_][\w.]*)[`\"\]]?",
    re.IGNORECASE,
)
_PRISMA_MODEL = re.compile(r"^\s*(?:model|enum)\s+(?P<name>[A-Za-z_]\w*)\s*\{", re.MULTILINE)
_TS_MODEL = re.compile(
    r"^\s*export\s+(?:interface\s+(?P<iface>[A-Z][A-Za-z0-9_]*)(?:\s+extends\s+[^{]+)?\s*\{|type\s+(?P<type>[A-Z][A-Za-z0-9_]*)\s*=\s*\{)",
    re.MULTILINE,
)
_TS_FIELD = re.compile(
    r"^\s*(?:readonly\s+)?(?P<name>[A-Za-z_$][\w$]*)\??\s*:\s*(?P<type>[^;,\n]+)"
)


def _python_models(path: str, source: str) -> list[dict]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    models: list[dict] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = []
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(base.attr)
        is_dc = any(
            (isinstance(d, ast.Name) and d.id == "dataclass")
            or (
                isinstance(d, ast.Call)
                and isinstance(d.func, ast.Name)
                and d.func.id == "dataclass"
            )
            or (isinstance(d, ast.Attribute) and d.attr == "dataclass")
            for d in node.decorator_list
        )
        matched_bases = [b for b in bases if b in _MODEL_BASES]
        if not matched_bases and not is_dc:
            continue
        table_name: str | None = None
        fields: list[dict] = []
        relations: list[str] = []
        for stmt in node.body:
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
            ):
                tname = stmt.targets[0].id
                if (
                    tname == "__tablename__"
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                ):
                    table_name = stmt.value.value
                elif not tname.startswith("_") and len(fields) < 16:
                    val_src = ast.unparse(stmt.value)[:80] if hasattr(ast, "unparse") else ""
                    if "ForeignKey(" in val_src:
                        for fk in re.findall(r"ForeignKey\(['\"]([^'\"]+)['\"]", val_src):
                            relations.append(fk.split(".")[0])
                    fields.append({"name": tname, "type": val_src or "field"})
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                fname = stmt.target.id
                if fname.startswith("_") or len(fields) >= 16:
                    continue
                ann = ast.unparse(stmt.annotation)[:80] if hasattr(ast, "unparse") else ""
                if stmt.value is not None and hasattr(ast, "unparse"):
                    val_src = ast.unparse(stmt.value)
                    for fk in re.findall(r"ForeignKey\(['\"]([^'\"]+)['\"]", val_src):
                        relations.append(fk.split(".")[0])
                fields.append({"name": fname, "type": ann})
        kind = (
            "table"
            if table_name
            or any(b in {"Base", "DeclarativeBase", "SQLModel", "Model"} for b in matched_bases)
            else "enum"
            if any("Enum" in b for b in matched_bases)
            else "schema"
        )
        models.append(
            {
                "name": node.name,
                "table": table_name,
                "kind": kind,
                "path": path,
                "line": node.lineno,
                "fields": fields,
                "relations": sorted(set(relations)),
                "description": (ast.get_docstring(node) or "").split("\n\n")[0][:200],
            }
        )
    return models


def _sql_models(path: str, source: str) -> list[dict]:
    models: list[dict] = []
    for match in _SQL_TABLE.finditer(source):
        name = match.group("name").split(".")[-1]
        line = source.count("\n", 0, match.start()) + 1
        body = match.group("body")
        fields: list[dict] = []
        relations: list[str] = []
        for raw_line in body.splitlines():
            trimmed = raw_line.strip().rstrip(",")
            if not trimmed or trimmed.startswith("--"):
                continue
            for fk in _SQL_FK.finditer(trimmed):
                relations.append(fk.group("target").split(".")[-1])
            upper = trimmed.upper()
            if upper.startswith(
                ("PRIMARY ", "FOREIGN ", "UNIQUE ", "CONSTRAINT ", "CHECK ", "INDEX ", "KEY ")
            ):
                continue
            parts = trimmed.split()
            if len(parts) >= 2 and len(fields) < 16:
                fields.append({"name": parts[0].strip('"`[]'), "type": " ".join(parts[1:3])[:60]})
        models.append(
            {
                "name": name,
                "table": name,
                "kind": "table",
                "path": path,
                "line": line,
                "fields": fields,
                "relations": sorted(set(relations)),
                "description": "",
            }
        )
    return models


def _prisma_models(path: str, source: str) -> list[dict]:
    models: list[dict] = []
    lines = source.splitlines()
    for match in _PRISMA_MODEL.finditer(source):
        name = match.group("name")
        line = source.count("\n", 0, match.start()) + 1
        fields: list[dict] = []
        for raw in lines[line : line + 24]:
            stripped = raw.strip()
            if stripped.startswith("}"):
                break
            if not stripped or stripped.startswith(("//", "@@")):
                continue
            parts = stripped.split()
            if len(parts) >= 2 and len(fields) < 16:
                fields.append({"name": parts[0], "type": parts[1][:60]})
        models.append(
            {
                "name": name,
                "table": name,
                "kind": "table",
                "path": path,
                "line": line,
                "fields": fields,
                "relations": [],
                "description": "",
            }
        )
    return models


def _ts_models(path: str, source: str) -> list[dict]:
    models: list[dict] = []
    lines = source.splitlines()
    for match in _TS_MODEL.finditer(source):
        name = match.group("iface") or match.group("type")
        if not name or name.endswith(("Props", "State", "Options", "Config")):
            continue
        line = source.count("\n", 0, match.start()) + 1
        fields: list[dict] = []
        open_line = lines[line - 1]
        if "{" in open_line and "}" in open_line.split("{", 1)[1]:
            inline_body = open_line.split("{", 1)[1].split("}", 1)[0]
            for seg in inline_body.split(";"):
                fm = _TS_FIELD.match(seg.strip())
                if fm and len(fields) < 12:
                    fields.append({"name": fm.group("name"), "type": fm.group("type").strip()[:60]})
        else:
            for raw in lines[line : line + 22]:
                stripped = raw.strip()
                if stripped.startswith("}"):
                    break
                fm = _TS_FIELD.match(raw)
                if fm and len(fields) < 12:
                    fields.append({"name": fm.group("name"), "type": fm.group("type").strip()[:60]})
        if fields:
            models.append(
                {
                    "name": name,
                    "table": None,
                    "kind": "type",
                    "path": path,
                    "line": line,
                    "fields": fields,
                    "relations": [],
                    "description": "",
                }
            )
    return models


_JS_SCHEMA_DEF = re.compile(
    r"(?:(?:const|let|var)\s+(?P<var>[A-Za-z_$][\w$]*)\s*=\s*)?"
    r"(?:"
    r"new\s+(?:[A-Za-z_$][\w$]*\.)?(?:Schema|EntitySchema)\s*\("
    r"|(?:[A-Za-z_$][\w$]*\.)?(?:model|define)\s*\(\s*['\"`](?P<named>[A-Za-z_][\w.-]*)['\"`]"
    r"|(?:pgTable|mysqlTable|sqliteTable)\s*\(\s*['\"`](?P<table>[A-Za-z_][\w.-]*)['\"`]"
    r")",
)
_JS_ENTITY_DECORATOR = re.compile(
    r"@Entity\s*\([^)]*\)\s*(?:export\s+)?class\s+(?P<name>[A-Za-z_]\w*)"
)
_JS_FIELD = re.compile(
    r"^\s*(?P<name>[A-Za-z_$][\w$]*)\s*:\s*(?:\{\s*type\s*:\s*(?P<objtype>[A-Za-z_][\w.]*)|(?P<val>[A-Za-z_][\w.(]*))"
)
_JS_REF = re.compile(r"\bref\s*:\s*['\"`](?P<target>[A-Za-z_][\w.-]*)['\"`]")


def _extract_brace_fields(
    lines: list[str], start_line: int, limit: int = 12
) -> tuple[list[dict], list[str]]:
    """Collect field names, types, and ref targets in an object literal near start_line."""
    fields: list[dict] = []
    relations: list[str] = []
    depth = 0
    started = False
    for raw in lines[max(0, start_line - 1) : start_line + 40]:
        if "{" in raw:
            depth += raw.count("{")
            started = True
        if started and depth == 1:
            fm = _JS_FIELD.match(raw)
            if fm and len(fields) < limit:
                name = fm.group("name")
                ftype = (fm.group("objtype") or fm.group("val") or "any").strip(" (,")[:60]
                if name not in {
                    "type",
                    "required",
                    "default",
                    "unique",
                    "index",
                    "timestamps",
                    "versionKey",
                }:
                    fields.append({"name": name, "type": ftype})
        if started:
            for rm in _JS_REF.finditer(raw):
                target = rm.group("target")
                if target not in relations:
                    relations.append(target)
        if "}" in raw:
            depth -= raw.count("}")
            if started and depth <= 0:
                break
    return fields, relations


def _js_models(path: str, source: str) -> list[dict]:
    """Extract schema/model definitions across JS/TS ORMs."""
    models: list[dict] = []
    seen: set[tuple[str, int]] = set()
    lines = source.splitlines()

    for match in _JS_ENTITY_DECORATOR.finditer(source):
        name = match.group("name")
        line = source.count("\n", 0, match.start()) + 1
        seen.add((name, line))
        models.append(
            {
                "name": name,
                "table": None,
                "kind": "model",
                "path": path,
                "line": line,
                "fields": [],
                "relations": [],
                "description": "",
            }
        )

    for match in _JS_SCHEMA_DEF.finditer(source):
        snippet = match.group(0)
        # Skip plain React/UI `.define(...)` calls unless ORM tokens or model context appear.
        is_explicit_orm = any(
            token in snippet
            for token in (
                "Schema(",
                "EntitySchema(",
                "pgTable(",
                "mysqlTable(",
                "sqliteTable(",
                ".model(",
            )
        )
        if not is_explicit_orm and not re.search(
            r"(?:sequelize|model|schema|entity|table)", source[:6000], re.IGNORECASE
        ):
            continue
        raw_name = match.group("named") or match.group("table") or match.group("var")
        if not raw_name:
            continue
        # Keep original variable name (e.g. `userSchema`) for citation clarity.
        line = source.count("\n", 0, match.start()) + 1
        if (raw_name, line) in seen:
            continue
        seen.add((raw_name, line))
        fields, relations = _extract_brace_fields(lines, line)
        kind = "table" if match.group("table") else "model"
        models.append(
            {
                "name": raw_name,
                "table": match.group("table") or None,
                "kind": kind,
                "path": path,
                "line": line,
                "fields": fields,
                "relations": relations,
                "description": "",
            }
        )
    return models


def extract_data_models(db: Session, version_id: UUID) -> dict:
    """Extract tables, ORM models, schemas, and domain types across the indexed snapshot."""
    rows = db.execute(
        select(SourceFile.path, SourceFile.language, SourceFile.text)
        .where(
            SourceFile.version_id == version_id,
            SourceFile.language.in_(
                ("python", "sql", "prisma", "typescript", "tsx", "javascript", "jsx")
            ),
        )
        .order_by(SourceFile.path)
        .limit(400)
    ).all()
    models: list[dict] = []
    for path, lang, text in rows:
        if not is_product_source(path) or len(text) > 160_000:
            continue
        if lang == "python":
            models.extend(_python_models(path, text))
        elif lang == "sql":
            models.extend(_sql_models(path, text))
        elif lang == "prisma":
            models.extend(_prisma_models(path, text))
        elif lang in {"typescript", "tsx"}:
            models.extend(_js_models(path, text))
            models.extend(_ts_models(path, text))
        elif lang in {"javascript", "jsx"}:
            models.extend(_js_models(path, text))

    # Deduplicate and prioritize database tables & schemas over generic TS types
    priority = {"table": 0, "schema": 1, "enum": 2, "type": 3}
    models.sort(key=lambda m: (priority.get(m["kind"], 9), -len(m["fields"]), m["name"]))
    return {
        "models": models[:40],
        "total_detected": len(models),
    }
