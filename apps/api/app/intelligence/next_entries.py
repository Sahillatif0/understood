"""Describe indexed Next.js App Router files with statically identifiable exports."""

import json
import re
from uuid import UUID

from tree_sitter import Node

from app.intelligence.capability_map import source_entry
from app.intelligence.form_actions import _text, walk
from app.intelligence.screen_walkthrough import parse_screen

_FILE = re.compile(r"(page|route)\.(?:[jt]sx?)$")
_SEGMENT = re.compile(r"[a-zA-Z\d_.-]+|\[\w+\]|\[\.\.\.\w+\]|\[\[\.\.\.\w+\]\]")
_GROUP = re.compile(r"\([a-zA-Z\d_.-]+\)")
_HTTP = frozenset(("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"))
_FUNCTIONS = {"function_declaration", "function_expression", "arrow_function"}


def next_app_roots(path: str, text: str) -> tuple[str, ...]:
    try:
        manifest = json.loads(text)
    except (ValueError, RecursionError):
        return ()
    if not isinstance(manifest, dict):
        return ()
    for section in ("dependencies", "devDependencies"):
        dependencies = manifest.get(section)
        if isinstance(dependencies, dict) and isinstance(dependencies.get("next"), str):
            prefix = path.removesuffix("package.json")
            return prefix + "app/", prefix + "src/app/"
    return ()


def next_route(path: str, roots: tuple[str, ...]) -> tuple[str, str] | None:
    for root in roots:
        if not path.startswith(root):
            continue
        *segments, filename = path.removeprefix(root).split("/")
        match = _FILE.fullmatch(filename)
        if not match:
            return None
        public = [segment for segment in segments if not _GROUP.fullmatch(segment)]
        if all(_SEGMENT.fullmatch(segment) and not segment.startswith("_") for segment in public):
            return match[1], "/" + "/".join(public)
    return None


def next_entries(version: UUID, path: str, source: str, roots: tuple[str, ...]) -> list[dict]:
    if (route := next_route(path, roots)) is None or (root := parse_screen(path, source)) is None:
        return []
    kind, location = route
    lines = source.splitlines()
    result = []
    for statement in root.named_children:
        if statement.type != "export_statement":
            continue
        default = any(child.type == "default" for child in statement.children)
        declaration = statement.child_by_field_name("declaration")
        if kind == "page" and default and declaration and declaration.type in _FUNCTIONS:
            line = statement.start_point.row + 1
            name = _text(declaration.child_by_field_name("name"))
            label = _heading(declaration) or ("Home page" if location == "/" else location)
            entry = source_entry(version, "screen", path, lines[line - 1], line, label=label)
            entry["navigation"] = {
                "id": entry["id"],
                "label": label,
                "heading": label,
                "kind": "screen",
                "origin": "next_app",
                "component": name,
                "route": location,
                "path": path,
                "line": line,
                "roles": [],
            }
            result.append(entry)
        elif kind == "route" and not default and declaration:
            for name, line in _handlers(declaration):
                result.append(
                    source_entry(
                        version,
                        "api",
                        path,
                        lines[line - 1],
                        line,
                        label=f"{name} {location}",
                        description="This Next.js handler defines how this request is processed.",
                    )
                )
    return result


def _heading(declaration: Node) -> str:
    matches = []
    for element in walk(declaration):
        if element.type != "jsx_element":
            continue
        opening, *children = element.named_children
        if _text(opening.child_by_field_name("name")) != "h1":
            continue
        if len(children) == 2 and children[0].type == "jsx_text":
            if label := " ".join(_text(children[0]).split())[:100]:
                matches.append(label)
    return matches[0] if len(matches) == 1 else ""


def _handlers(declaration: Node):
    if declaration.type == "function_declaration":
        name = _text(declaration.child_by_field_name("name"))
        if name in _HTTP:
            yield name, declaration.start_point.row + 1
    elif declaration.type == "lexical_declaration":
        for binding in declaration.named_children:
            name = _text(binding.child_by_field_name("name"))
            value = binding.child_by_field_name("value")
            if name in _HTTP and value is not None and value.type in _FUNCTIONS:
                yield name, binding.start_point.row + 1
