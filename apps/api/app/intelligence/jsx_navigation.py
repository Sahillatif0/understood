"""Literal, source-backed navigation labels from React Router Link elements."""

from hashlib import sha256
from html import unescape

from app.intelligence.form_actions import _name_only, _text, walk
from app.intelligence.navigation_observations import MAX_OBJECTS, SKIP, _literal
from app.intelligence.screen_walkthrough import parse_screen


def jsx_links(path: str, source: str, *, include_next: bool = False) -> list[dict]:
    if SKIP.search(path) or (
        "react-router-dom" not in source and not (include_next and "next/link" in source)
    ):
        return []
    root = parse_screen(path, source)
    if root is None:
        return []
    tags = {}
    for entry in root.named_children:
        if entry.type != "import_statement" or any(c.type == "type" for c in entry.children):
            continue
        module = _literal(entry.child_by_field_name("source"))
        if include_next and module == "next/link":
            for clause in entry.named_children:
                if clause.type == "import_clause" and clause.named_children:
                    binding = clause.named_children[0]
                    if binding.type == "identifier":
                        tags[_text(binding)] = "href"
        if module != "react-router-dom":
            continue
        for node in walk(entry):
            if (
                node.type == "import_specifier"
                and not any(c.type == "type" for c in node.children)
                and _text(node.child_by_field_name("name")) in {"Link", "NavLink"}
            ):
                tags[
                    _text(node.child_by_field_name("alias") or node.child_by_field_name("name"))
                ] = "to"
    tags = {tag: prop for tag, prop in tags.items() if _name_only(root, tag)}
    out = []
    for node in walk(root):
        if node.type != "jsx_element":
            continue
        opening = node.child_by_field_name("open_tag")
        if opening is None or _text(opening.child_by_field_name("name")) not in tags:
            continue
        if any(c.type == "jsx_expression" for c in opening.named_children):
            continue
        prop = tags[_text(opening.child_by_field_name("name"))]
        destinations = [
            _literal(attr.named_children[1])
            for attr in opening.named_children
            if attr.type == "jsx_attribute"
            and len(attr.named_children) == 2
            and _text(attr.named_children[0]) == prop
        ]
        if len(destinations) != 1 or not (dest := destinations[0]) or not dest.startswith("/"):
            continue
        if dest.startswith("//") or not all(
            c.type != "jsx_expression" for c in node.named_children
        ):
            continue
        label = " ".join(
            unescape(
                "".join(
                    _text(child)
                    for child in node.named_children
                    if child.type in {"jsx_text", "html_character_reference"}
                )
            ).split()
        )
        if not label or len(label) > 80 or len(dest) > 256:
            continue
        out.append(
            {
                "id": sha256(f"{path}:link:{node.start_byte}".encode()).hexdigest()[:20],
                "kind": "navigation",
                "label": label,
                "route": dest,
                "path": path,
                "line": node.start_point.row + 1,
                "roles": [],
                "visibility": _visibility(node),
            }
        )
        if len(out) == MAX_OBJECTS:
            break
    return out


def _visibility(node) -> str | None:
    current = node
    while current.parent:
        parent = current.parent
        if parent.type in {"arrow_function", "function_declaration", "function_expression"}:
            break
        if parent.type == "if_statement":
            condition = _text(parent.child_by_field_name("condition")).replace(" ", "")
            if current == parent.child_by_field_name("consequence"):
                if condition == "(props.currentUser)":
                    return "current-user"
                if condition == "(!props.currentUser)":
                    return "no-current-user"
            break
        current = parent
    return None
