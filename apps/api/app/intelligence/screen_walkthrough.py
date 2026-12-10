"""Bounded, source-only walkthroughs for explicitly connected React screen actions."""

import re
from pathlib import PurePosixPath
from posixpath import normpath

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.intelligence.form_actions import _text, walk
from app.parsing.javascript import GRAMMARS

SUFFIXES = (".tsx", ".jsx", ".ts", ".js")
STATE_EVENT = re.compile(r"\bset([A-Z][A-Za-z0-9]{0,63})\b")
HANDLER = re.compile(r"(?:(?:\(\)\s*=>\s*(?:void\s+)?)([A-Za-z_$][\w$]*)\(\)|([A-Za-z_$][\w$]*))")
MAX_BYTES = 120_000


def parse_screen(path: str, source: str) -> Node | None:
    language = dict(
        zip(
            SUFFIXES,
            (Language.TSX, Language.JSX, Language.TYPESCRIPT, Language.JAVASCRIPT),
            strict=True,
        )
    ).get(PurePosixPath(path).suffix)
    if not language:
        return None
    data = source.encode()
    if len(data) > MAX_BYTES:
        return None
    root = Parser(GRAMMARS[language]).parse(data).root_node
    return None if root.has_error else root


def component_binding(path: str, root: Node, name: str) -> tuple[list[str], str]:
    """Resolve only direct named imports or the narrow named React.lazy form."""
    bindings = []
    for statement in root.named_children:
        if statement.type == "import_statement" and not any(
            child.type == "type" for child in statement.children
        ):
            specifier = _text(statement.child_by_field_name("source"))[1:-1]
            clause = next((c for c in statement.named_children if c.type == "import_clause"), None)
            if clause and any(
                c.type == "identifier" and _text(c) == name for c in clause.named_children
            ):
                bindings.append((specifier, "default"))
            for node in walk(statement):
                if node.type != "import_specifier" or any(c.type == "type" for c in node.children):
                    continue
                exported = _text(node.child_by_field_name("name"))
                alias = _text(node.child_by_field_name("alias")) or exported
                if alias == name:
                    bindings.append((specifier, exported))
        elif statement.type == "lexical_declaration":
            fragment = _text(statement)
            lazy = re.fullmatch(
                r"""const\s+"""
                + re.escape(name)
                + r"""\s*=\s*lazy\(\(\)\s*=>\s*import\(['"]([^'"\n]+)['"]\)\.then\("""
                r"""\(([A-Za-z_$][\w$]*)\)\s*=>\s*\(\{\s*default:\s*\2\."""
                r"""([A-Za-z_$][\w$]*)\s*\}\)\)\);?""",
                fragment.strip(),
            )
            if lazy:
                bindings.append((lazy.group(1), lazy.group(3)))
    if not bindings:
        return [path], name
    if len(bindings) != 1:
        return [], name
    specifier, exported = bindings[0]
    paths = relative_paths(path, specifier)
    return paths, exported if paths else name


def relative_paths(path: str, specifier: str) -> list[str]:
    if not specifier.startswith(("./", "../")) or "\\" in specifier:
        return []
    target = normpath(str(PurePosixPath(path).parent / specifier))
    if target.startswith("../") or target in {"..", "."}:
        return []
    if PurePosixPath(target).suffix in SUFFIXES:
        return [target]
    return [target + ext for ext in SUFFIXES] + [target + "/index" + ext for ext in SUFFIXES]


def _name(value: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value).replace("_", " ").capitalize()


def _attributes(node: Node) -> dict:
    attributes = {}
    for child in node.named_children:
        if child.type == "jsx_expression":
            return {}  # Spreads can override the visible attributes.
        if child.type == "jsx_attribute":
            parts = child.named_children
            if parts and len(parts) == 2:
                key = _text(parts[0])
                if key in attributes:
                    return {}
                value = _text(parts[1])
                attributes[key] = value[1:-1].strip()
    return attributes


def screen_walkthrough(root: Node, path: str, name: str) -> dict | None:
    candidates = [
        node
        for stmt in root.named_children
        if (
            node := stmt.child_by_field_name("declaration")
            if stmt.type == "export_statement"
            else stmt
        )
        and node.type == "function_declaration"
        and _text(node.child_by_field_name("name")) == name
    ]
    if len(candidates) != 1:
        return None
    body = candidates[0].child_by_field_name("body")
    if body is None or body.end_point.row - body.start_point.row > 1500:
        return None
    handlers: dict[str, list[Node]] = {}
    for node in body.named_children:
        if node.type == "function_declaration":
            handlers.setdefault(_text(node.child_by_field_name("name")), []).append(node)
    fields = {}
    actions = {}
    for node in walk(body):
        if node.type not in {"jsx_opening_element", "jsx_self_closing_element"}:
            continue
        attrs = _attributes(node)
        setter = STATE_EVENT.search(attrs.get("onChange", ""))
        if setter and ("value" in attrs or "checked" in attrs) and len(fields) < 10:
            keyed = re.search(
                r"""\bset[A-Z]\w*\(\s*['"]([A-Za-z][\w]{0,60})['"]\s*,""",
                attrs["onChange"],
            )
            field = _name(keyed[1] if keyed else setter[1])
            fields.setdefault(field, {"label": field, "line": node.start_point.row + 1})
        match = HANDLER.fullmatch(attrs.get("onClick", attrs.get("onSubmit", "")))
        if not match or len(actions) >= 6:
            continue
        handler = match[1] or match[2]
        found = handlers.get(handler, [])
        if len(found) != 1 or handler in actions:
            continue
        requests = []
        for operation in walk(found[0]):
            if operation.type != "call_expression":
                continue
            function = operation.child_by_field_name("function")
            if function and function.type == "await_expression" and function.named_child_count == 1:
                function = function.named_children[0]
            call = _text(function)
            method = re.fullmatch(r"api\.(get|post|put|patch|delete)", call)
            arguments = operation.child_by_field_name("arguments")
            first = arguments.named_children[0] if arguments and arguments.named_children else None
            if method and first is not None and first.type in {"string", "template_string"}:
                url = _text(first)[1:-1]
                if url.startswith("/") and len(url) <= 200 and len(requests) < 3:
                    requests.append(
                        {
                            "method": method[1].upper(),
                            "target": url,
                            "line": operation.start_point.row + 1,
                        }
                    )
        actions[handler] = {
            "label": _name(handler),
            "line": node.start_point.row + 1,
            "handler_line": found[0].start_point.row + 1,
            "disabled_when": attrs.get("disabled", "")[:180],
            "requests": requests,
        }
    if not fields and not actions:
        return None
    return {
        "path": path,
        "line": candidates[0].start_point.row + 1,
        "end": candidates[0].end_point.row + 1,
        "fields": list(fields.values()),
        "actions": sorted(actions.values(), key=lambda item: item["handler_line"]),
    }
