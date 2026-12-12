"""Recover literal learner-facing copy from the declared entry screen."""

import re
from html import unescape
from html.parser import HTMLParser

from tree_sitter import Node

from app.intelligence.form_actions import _name_only, _text, walk
from app.intelligence.navigation_observations import _literal
from app.intelligence.screen_walkthrough import component_binding, parse_screen
from app.intelligence.state_screens import _default, _unwrap


def _exported(root: Node, name: str, *, named_import: bool) -> Node | None:
    def declared(stmt: Node) -> Node:
        return stmt.child_by_field_name("declaration") or stmt

    statements = root.named_children
    if name == "default":
        exports = [stmt for stmt in statements if _default(stmt)]
        if len(exports) != 1:
            return None
        stmt = exports[0]
        if declaration := stmt.child_by_field_name("declaration"):
            return declaration
        value = stmt.child_by_field_name("value")
        if not value:
            return None
        if value.type == "call_expression":
            factory = value.child_by_field_name("function")
            args = value.child_by_field_name("arguments")
            if not factory or factory.type != "call_expression" or not args:
                return None
            connector = _text(factory.child_by_field_name("function"))
            bound_connect = any(
                item.type == "import_statement"
                and _literal(item.child_by_field_name("source")) == "react-redux"
                and any(
                    child.type == "import_specifier"
                    and _text(child.child_by_field_name("name")) == "connect"
                    and _text(
                        child.child_by_field_name("alias") or child.child_by_field_name("name")
                    )
                    == connector
                    for child in walk(item)
                )
                for item in statements
            )
            if not bound_connect or not _name_only(root, connector) or args.named_child_count != 1:
                return None
            value = args.named_children[0]
        if value.type != "identifier":
            return None
        name = _text(value)
    found = []
    for stmt in statements:
        if named_import and stmt.type != "export_statement":
            continue
        node = declared(stmt)
        if node.type in {"class_declaration", "function_declaration"}:
            if _text(node.child_by_field_name("name")) == name:
                found.append(node)
        if node.type == "lexical_declaration":
            for binding in node.named_children:
                if _text(binding.child_by_field_name("name")) != name:
                    continue
                value = binding.child_by_field_name("value")
                if value and value.type in {"arrow_function", "function_expression"}:
                    found.append(value)
    return found[0] if len(found) == 1 else None


def _jsx_returns(component: Node) -> list[Node]:
    if component.type == "class_declaration":
        body = component.child_by_field_name("body")
        declarations = (
            [
                c
                for c in body.named_children
                if c.type == "method_definition"
                and _text(c.child_by_field_name("name")) == "render"
            ]
            if body
            else []
        )
        if len(declarations) != 1:
            return []
        component = declarations[0]
    body = component.child_by_field_name("body")
    if body is None:
        return []
    if body.type != "statement_block":
        return [_unwrap(body)]
    out = []
    # Do not attribute returns inside closures, local functions or nested classes.
    stack = list(reversed(body.named_children))
    while stack:
        node = stack.pop()
        if node.type in {
            "arrow_function",
            "function_expression",
            "function_declaration",
            "method_definition",
            "class_declaration",
        }:
            continue
        if node.type == "return_statement" and node.named_child_count == 1:
            out.append(_unwrap(node.named_children[0]))
            continue
        stack.extend(reversed(node.named_children))
    return out


def _tag(node: Node) -> str:
    opening = node.child_by_field_name("open_tag") if node.type == "jsx_element" else node
    return _text(opening.child_by_field_name("name")) if opening else ""


def _paragraph(node: Node) -> str:
    inner = [
        c
        for c in node.named_children
        if c.type not in {"jsx_opening_element", "jsx_closing_element"}
    ]
    if not inner or any(c.type not in {"jsx_text", "html_character_reference"} for c in inner):
        return ""
    text = " ".join(unescape("".join(_text(c) for c in inner)).split())
    return text if 24 <= len(text) <= 220 and text[-1:] in {".", "!", "?"} else ""


def opening_copy(entries: list[dict], files: dict[str, str]) -> dict | None:
    """Only linked root screen or one of its directly rendered component imports."""
    roots = {
        (item["path"], item["component"])
        for item in entries
        if item.get("kind") == "screen"
        and item.get("route") == "/"
        and item.get("component")
        and item["path"] in files
    }
    if not roots or len(roots) > 6:
        return None

    candidates = {}
    visited = set()

    def inspect(path: str, tree: Node, name: str, depth: int) -> None:
        found, export = component_binding(path, tree, name)
        available = [filename for filename in found if filename in files]
        if len(available) != 1:
            return
        module = available[0]
        if module != path and not _name_only(tree, name):
            return
        if (module, export) in visited or len(visited) >= 12:
            return
        visited.add((module, export))
        target_tree = tree if module == path else parse_screen(module, files[module])
        if not target_tree or not (
            component := _exported(
                target_tree, export, named_import=module != path and export != "default"
            )
        ):
            return
        for returned in _jsx_returns(component):
            if returned.type not in {"jsx_element", "jsx_self_closing_element"}:
                continue
            for node in walk(returned):
                if node.type == "jsx_element":
                    children = [c for c in node.named_children if c.type == "jsx_element"]
                    if not any(_tag(c) == "h1" for c in children):
                        continue
                    paragraphs = [c for c in children if _tag(c) == "p"]
                    if len(paragraphs) == 1 and (text := _paragraph(paragraphs[0])):
                        line = paragraphs[0].start_point.row + 1
                        candidates[module, line] = {"text": text, "path": module, "line": line}
                if depth and node.type in {"jsx_opening_element", "jsx_self_closing_element"}:
                    label = _tag(node)
                    if label[:1].isupper() and label.isidentifier():
                        inspect(module, target_tree, label, depth - 1)

    # Nested routers can each declare "/". Report copy only when all candidates
    # collapse to one exact source paragraph.
    for route_module, tag in sorted(roots):
        route_tree = parse_screen(route_module, files[route_module])
        if route_tree:
            inspect(route_module, route_tree, tag, 1)
    return next(iter(candidates.values())) if len(candidates) == 1 else None


class _PageDescription(HTMLParser):
    """Read inert head metadata; never fetch URLs or interpret script."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.head = False
        self.head_count = 0
        self.head_children: list[str] = []
        self.descriptions: list[tuple[str, int]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self.head_count += 1
            self.head = True
            return
        if tag == "body":
            self.head = False
        if not self.head:
            return
        if tag not in {
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        }:
            self.head_children.append(tag)
        if tag != "meta" or self.head_children:
            return
        if not any(
            key == "name" and (value or "").strip().lower() == "description" for key, value in attrs
        ):
            return
        names = [value for key, value in attrs if key == "name"]
        values = [value for key, value in attrs if key == "content"]
        value = values[0] if len(names) == len(values) == 1 else None
        self.descriptions.append((" ".join((value or "").split()), self.getpos()[0]))

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self.head = False
        elif self.head_children and self.head_children[-1] == tag:
            self.head_children.pop()


def html_opening_copy(files: list[tuple[str, str]]) -> dict | None:
    """Use the one indexed entry document only, not a README or invented summary."""
    if len(files) != 1:
        return None
    path, source = files[0]
    if len(source.encode("utf-8")) > 128_000:
        return None
    parser = _PageDescription()
    parser.feed(source)
    parser.close()
    if parser.head_count != 1 or len(parser.descriptions) != 1:
        return None
    description, line = parser.descriptions[0]
    if (
        not 24 <= len(description) <= 240
        or description.casefold().rstrip(".") == "web site created using create-react-app"
    ):
        return None
    return {"text": description, "path": path, "line": line, "origin": "html_metadata"}


def _clean_markdown_inline(text: str) -> str:
    # Strip markdown links/reference links [label](url), [label][ref], [label] -> label
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    cleaned = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", cleaned)
    cleaned = re.sub(r"\[([A-Za-z0-9_.\- /]+)\]", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def readme_opening_copy(path: str, lines: list[str]) -> dict | None:
    """Read a short opening paragraph without turning setup examples into a description."""
    fence = ""
    for index, raw in enumerate(lines[:80]):
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            marker = line[:3]
            if not fence or fence == marker:
                fence = "" if fence else marker
            continue
        if fence or raw.startswith(("    ", "\t")):
            continue
        if line.startswith("#") and line.lstrip("# ").casefold() in {
            "installation",
            "setup",
            "getting started",
            "quick start",
            "usage",
        }:
            break
        if (
            len(line) < 24
            or not line[0].isalpha()
            or line.endswith(":")
            or line.casefold().startswith(("copyright ", "license ", "all rights reserved"))
        ):
            continue
        paragraph = [line]
        for continuation in lines[index + 1 : index + 5]:
            text = continuation.strip()
            if not text or not text[0].isalpha():
                break
            paragraph.append(text)
        return {
            "text": _clean_markdown_inline(" ".join(paragraph))[:360],
            "path": path,
            "line": index + 1,
            "origin": "readme",
        }
    return None
