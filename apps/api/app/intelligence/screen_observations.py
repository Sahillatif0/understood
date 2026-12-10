"""Conservative observations of statically declared React Router screens."""

from hashlib import sha256

from tree_sitter import Parser

from app.ingestion.models import Language
from app.intelligence.form_actions import _name_only, _text, walk
from app.intelligence.navigation_observations import MAX_OBJECTS, MAX_SOURCE_BYTES, SKIP, _literal
from app.parsing.javascript import GRAMMARS


def route_screens(path: str, source: str) -> list[dict]:
    """Record a route and directly named element, never claiming it rendered."""
    if not path.lower().endswith((".js", ".jsx", ".tsx")) or SKIP.search(path):
        return []
    data = source.encode("utf-8")
    if len(data) > MAX_SOURCE_BYTES or b"react-router-dom" not in data:
        return []
    root = (
        Parser(GRAMMARS[Language.TSX if path.lower().endswith(".tsx") else Language.JSX])
        .parse(data)
        .root_node
    )
    if root.has_error:
        return []
    bindings = set()
    for statement in root.named_children:
        if (
            statement.type != "import_statement"
            or _literal(statement.child_by_field_name("source")) != "react-router-dom"
        ):
            continue
        if any(child.type == "type" for child in statement.children):
            continue
        for node in walk(statement):
            if (
                node.type == "import_specifier"
                and not any(child.type == "type" for child in node.children)
                and _text(node.child_by_field_name("name")) == "Route"
            ):
                bindings.add(_text(node.child_by_field_name("alias")) or "Route")
    bindings = {name for name in bindings if _name_only(root, name)}
    if not bindings:
        return []
    out = []
    stack = [(root, "")]
    while stack and len(out) < MAX_OBJECTS:
        node, parent_path = stack.pop()
        opening = (
            next((c for c in node.named_children if c.type == "jsx_opening_element"), None)
            if node.type == "jsx_element"
            else node
            if node.type == "jsx_self_closing_element"
            else None
        )
        tag = _text(opening.child_by_field_name("name")) if opening else ""
        if tag not in bindings:
            stack.extend((child, parent_path) for child in reversed(node.named_children))
            continue
        attributes = {}
        invalid = False
        for attr in opening.named_children:
            if attr.type != "jsx_attribute":
                if attr.type == "jsx_expression":
                    invalid = True  # A spread can override path or element.
                continue
            parts = attr.named_children
            if not parts:
                invalid = True
                break
            name = _text(parts[0])
            if name in attributes:
                invalid = True
                break
            attributes[name] = parts[1] if len(parts) > 1 else None
        if invalid:
            continue
        route = _literal(attributes.get("path"))
        index = "index" in attributes and attributes["index"] is None
        if (route is None and not index) or (route is not None and index):
            continue
        if route is not None and (
            not route or len(route) > 512 or any(x in route for x in ("?", "#", "\\"))
        ):
            continue
        location = (
            parent_path
            if index
            else route
            if route.startswith("/")
            else f"{parent_path.rstrip('/')}/{route}"
        )
        location = location or "/"
        if "element" in attributes and "component" in attributes:
            continue
        legacy = "component" in attributes
        element = attributes.get("component" if legacy else "element")
        if (
            element is not None
            and element.type == "jsx_expression"
            and len(element.named_children) == 1
        ):
            component = element.named_children[0]
            name = (
                component.child_by_field_name("name")
                if component.type == "jsx_self_closing_element" and not legacy
                else component
                if legacy and component.type == "identifier"
                else None
            )
            component_name = _text(name)
            if (
                name is not None
                and name.type == "identifier"
                and component_name[:1].isupper()
                and len(component_name) <= 100
                and len(location) <= 512
            ):
                line = opening.start_point.row + 1
                identifier = sha256(
                    f"{path}:{opening.start_byte}:{component_name}".encode()
                ).hexdigest()[:20]
                out.append(
                    {
                        "id": identifier,
                        "label": component_name,
                        "kind": "screen",
                        "component": component_name,
                        "route": location,
                        "path": path,
                        "line": line,
                        "roles": [],
                    }
                )
        if node.type == "jsx_element":
            children = [
                child
                for child in node.named_children
                if child.type not in {"jsx_opening_element", "jsx_closing_element"}
            ]
            stack.extend((child, location) for child in reversed(children))
    return out
