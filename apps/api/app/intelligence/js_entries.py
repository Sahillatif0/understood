"""Discover exported JS/TS library functions/classes and manifest CLI commands."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import PurePosixPath
from uuid import UUID

from app.intelligence.capability_map import ENTRY_LIMIT, is_product_source, source_entry

_EXPORT_DECL = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?"
    r"(?:function\s+(?P<fn>[A-Za-z_$][\w$]*)"
    r"|class\s+(?P<cls>[A-Za-z_$][\w$]*)"
    r"|(?:const|let|var)\s+(?P<var>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\(|[A-Za-z_$][\w$]*\s*=>|function\b))",
)
_DEFAULT_ANON_FN = re.compile(r"^\s*export\s+default\s+(?:async\s+)?function\s*\(")
_JSDOC_END = re.compile(r"\*/\s*$")


def _leading_jsdoc(lines: list[str], line_index: int) -> str:
    """Extract the first summary sentence from a JSDoc comment immediately above line_index."""
    idx = line_index - 1
    while idx >= 0 and not lines[idx].strip():
        idx -= 1
    if idx < 0 or not _JSDOC_END.search(lines[idx]):
        return ""
    comment_lines: list[str] = []
    while idx >= 0:
        raw = lines[idx].strip()
        comment_lines.append(raw)
        if raw.startswith("/**"):
            break
        if raw.startswith("/*"):
            return ""
        idx -= 1
    else:
        return ""
    comment_lines.reverse()
    cleaned: list[str] = []
    for raw in comment_lines:
        stripped = re.sub(r"^/\*\*?|\*/$", "", raw).strip()
        stripped = re.sub(r"^\*\s?", "", stripped).strip()
        if not stripped:
            if cleaned:
                break
            continue
        if stripped.startswith("@"):
            break
        cleaned.append(stripped)
    return " ".join(cleaned)[:240]


def js_library_entries(
    version: UUID,
    path: str,
    source: str,
    *,
    is_package_entry: bool = False,
) -> list[dict]:
    """Discover exported JS/TS functions and classes without guessing runtime behavior."""
    if not is_product_source(path):
        return []
    lines = source.splitlines()
    stem = PurePosixPath(path).stem
    is_root_index = path.lower() in {
        "index.js",
        "index.ts",
        "index.mjs",
        "index.cjs",
        "src/index.js",
        "src/index.ts",
        "src/index.mjs",
        "lib/index.js",
        "lib/index.ts",
    }
    promoted = is_package_entry or is_root_index
    results: list[dict] = []
    seen_names: set[str] = set()
    for idx, line in enumerate(lines):
        if len(results) >= ENTRY_LIMIT:
            break
        match = _EXPORT_DECL.match(line)
        name: str | None = None
        if match:
            name = match.group("fn") or match.group("cls") or match.group("var")
        elif _DEFAULT_ANON_FN.match(line):
            name = stem if stem != "index" else "default"
        if not name or name.startswith("_") or name in seen_names:
            continue
        doc = _leading_jsdoc(lines, idx)
        if not (promoted or doc):
            continue
        seen_names.add(name)
        results.append(
            source_entry(
                version,
                "function",
                path,
                line,
                idx + 1,
                label=name[:100],
                handler_line=idx + 1,
                description=doc,
                exported=promoted,
            )
        )
    return results


def package_entry_paths(package_files: list[tuple[str, str]]) -> tuple[set[str], list[dict]]:
    """Extract declared JS/TS entry file paths and CLI `bin` commands from package.json files."""
    entry_paths: set[str] = set()
    commands: list[dict] = []
    for path, text in package_files:
        try:
            data = json.loads(text)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        base_dir = PurePosixPath(path).parent.as_posix()
        prefix = "" if base_dir == "." else f"{base_dir}/"

        def _register_entry(raw: object, *, prefix: str = prefix) -> None:
            if not isinstance(raw, str) or not raw.strip():
                return
            rel = raw.strip().lstrip("./")
            entry_paths.add(f"{prefix}{rel}")
            if rel.startswith("dist/") or rel.startswith("build/"):
                tail = rel.split("/", 1)[1]
                stem = PurePosixPath(tail).stem
                for ext in (".ts", ".tsx", ".js", ".mjs"):
                    entry_paths.add(f"{prefix}src/{stem}{ext}")
                    entry_paths.add(f"{prefix}{stem}{ext}")

        for field in ("main", "module", "source", "browser"):
            _register_entry(data.get(field))
        exports = data.get("exports")
        if isinstance(exports, str):
            _register_entry(exports)
        elif isinstance(exports, dict):
            for val in exports.values():
                if isinstance(val, str):
                    _register_entry(val)
                elif isinstance(val, dict):
                    for nested in val.values():
                        _register_entry(nested)

        bin_field = data.get("bin")
        lines = text.splitlines()
        if isinstance(bin_field, str) and isinstance(data.get("name"), str):
            bin_items = [(data["name"].split("/")[-1], bin_field)]
        elif isinstance(bin_field, dict):
            bin_items = [
                (k, v) for k, v in bin_field.items() if isinstance(k, str) and isinstance(v, str)
            ]
        else:
            bin_items = []
        for cmd_name, target in bin_items:
            line_no = next(
                (i + 1 for i, raw in enumerate(lines) if f'"{cmd_name}"' in raw or target in raw),
                1,
            )
            commands.append(
                {
                    "path": path,
                    "line": line_no,
                    "anchor": lines[line_no - 1] if line_no <= len(lines) else path,
                    "label": cmd_name[:100],
                    "description": f"CLI command declared in {path} -> {target}"[:240],
                }
            )
    return entry_paths, commands


def pyproject_commands(version: UUID, pyproject_files: list[tuple[str, str]]) -> list[dict]:
    """Extract CLI commands declared in pyproject.toml [project.scripts]."""
    entries: list[dict] = []
    for path, text in pyproject_files:
        try:
            data = tomllib.loads(text)
        except (tomllib.TOMLDecodeError, ValueError):
            continue
        scripts = data.get("project", {}).get("scripts")
        if not isinstance(scripts, dict):
            continue
        lines = text.splitlines()
        for cmd_name, target in scripts.items():
            if not isinstance(cmd_name, str) or not isinstance(target, str):
                continue
            line_no = next((i + 1 for i, raw in enumerate(lines) if cmd_name in raw), 1)
            entries.append(
                source_entry(
                    version,
                    "command",
                    path,
                    lines[line_no - 1] if line_no <= len(lines) else path,
                    line_no,
                    label=cmd_name[:100],
                    description=f"Python CLI script declared in {path} -> {target}"[:240],
                )
            )
    return entries
