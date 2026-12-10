"""Source-only trace for class screen controls and directly imported API wrappers."""

import re
from collections.abc import Callable

from tree_sitter import Node

from app.intelligence.form_actions import _text, walk
from app.intelligence.navigation_observations import _literal
from app.intelligence.screen_walkthrough import _attributes, _name, parse_screen, relative_paths

IDENTIFIER = r"[A-Za-z_$][\w$]*"
DEFAULT = re.compile(rf"export default (?:connect\([^;]*?\)\()?({IDENTIFIER})\)?\s*;?")
API = re.compile(rf"({IDENTIFIER})\.({IDENTIFIER})\.({IDENTIFIER})")


def _default_imports(root: Node) -> dict[str, str]:
    entries = {}
    for item in root.named_children:
        if item.type != "import_statement":
            continue
        clause = next((c for c in item.named_children if c.type == "import_clause"), None)
        src = _literal(item.child_by_field_name("source"))
        if clause and src:
            for child in clause.named_children:
                if child.type == "identifier":
                    entries[_text(child)] = src
    return entries


def _component(root: Node, name: str) -> Node | None:
    if name == "default":
        for stmt in root.named_children:
            if stmt.type == "export_statement" and (match := DEFAULT.fullmatch(_text(stmt))):
                name = match[1]
                break
    found = [
        node
        for node in root.named_children
        if node.type == "class_declaration" and _text(node.child_by_field_name("name")) == name
    ]
    return found[0] if len(found) == 1 else None


def _variable(root: Node, name: str) -> Node | None:
    nodes = [
        node.child_by_field_name("value")
        for statement in root.named_children
        if statement.type == "lexical_declaration"
        for node in statement.named_children
        if node.type == "variable_declarator" and _text(node.child_by_field_name("name")) == name
    ]
    return nodes[0] if len(nodes) == 1 else None


def _property(obj: Node | None, name: str) -> Node | None:
    if (
        obj is None
        or obj.type != "object"
        or any(c.type == "spread_element" for c in obj.named_children)
    ):
        return None
    choices = [
        n.child_by_field_name("value")
        for n in obj.named_children
        if n.type == "pair" and _text(n.child_by_field_name("key")) == name
    ]
    return choices[0] if len(choices) == 1 else None


def module_request(root: Node, group: str, member: str) -> dict | None:
    exports = [
        n
        for stmt in root.named_children
        if stmt.type == "export_statement" and any(c.type == "default" for c in stmt.children)
        for n in stmt.named_children
        if n.type == "object"
    ]
    if len(exports) != 1 or any(c.type == "spread_element" for c in exports[0].named_children):
        return None
    group_value = _property(exports[0], group)
    shorthand = any(
        c.type == "shorthand_property_identifier" and _text(c) == group
        for c in exports[0].named_children
    )
    target = _text(group_value) if group_value else group if shorthand else ""
    fn = _property(_variable(root, target), member)
    if fn is None or fn.type not in {"arrow_function", "function_expression"}:
        return None
    call = fn.child_by_field_name("body")
    if call is None or call.type != "call_expression":
        return None
    match = re.fullmatch(
        rf"({IDENTIFIER})\.(get|post|put|patch|delete|del)",
        _text(call.child_by_field_name("function")),
    )
    args = call.child_by_field_name("arguments")
    if not match or args is None or not args.named_children:
        return None
    wrapper = _property(_variable(root, match[1]), match[2])
    if wrapper is None or not any(
        n.type == "call_expression"
        and _text(n.child_by_field_name("function")).endswith("." + match[2])
        for n in walk(wrapper)
    ):
        return None
    first = args.named_children[0]
    url = _text(first)[1:-1] if first.type in {"string", "template_string"} else ""
    if not url.startswith("/") or len(url) > 200:
        return None
    return {
        "method": "DELETE" if match[2] == "del" else match[2].upper(),
        "target": url,
        "line": call.start_point.row + 1,
    }


def _route_case(node: Node, handler: Node) -> dict | None:
    current = node
    while current.parent and current != handler:
        parent = current.parent
        if parent.type == "ternary_expression":
            condition = _text(parent.child_by_field_name("condition"))
            match = re.fullmatch(rf"this\.props\.({IDENTIFIER})", condition)
            if match:
                return {
                    "label": _name(match[1]),
                    "when_present": current == parent.child_by_field_name("consequence"),
                    "line": parent.start_point.row + 1,
                }
        current = parent
    return None


def legacy_screen(
    root: Node,
    path: str,
    name: str,
    lookup: Callable[[list[str]], tuple[str, str] | None],
    state_lookup: Callable[[str], list[tuple[str, str]]] | None = None,
) -> dict | None:
    cls = _component(root, name)
    if cls is None:
        return None
    imports = _default_imports(root)
    handlers: dict[str, list[Node]] = {}
    for node in walk(cls):
        if node.type == "assignment_expression":
            left = _text(node.child_by_field_name("left"))
            right = node.child_by_field_name("right")
            if (
                re.fullmatch(rf"this\.{IDENTIFIER}", left)
                and right
                and right.type
                in {
                    "arrow_function",
                    "function_expression",
                }
            ):
                handlers.setdefault(left, []).append(right)
    fields = {}
    actions = {}
    loaded: dict[str, tuple[str, Node] | None] = {}
    error_display = None
    for node in walk(cls):
        if node.type not in {"jsx_opening_element", "jsx_self_closing_element"}:
            continue
        attrs = _attributes(node)
        tag = _text(node.child_by_field_name("name"))
        if tag in {"input", "textarea", "select"} and attrs.get("onChange") and len(fields) < 10:
            label = attrs.get("placeholder") or attrs.get("name") or attrs.get("id")
            if label and not re.search(r"[{}<>]", label) and len(label) < 100:
                fields.setdefault(label, {"label": label, "line": node.start_point.row + 1})
        if attrs.get("role") == "alert" or attrs.get("errors") == "this.props.errors":
            error_display = node.start_point.row + 1
        event = attrs.get("onClick") or attrs.get("onSubmit")
        options = handlers.get(event or "", [])
        if len(options) != 1 or event in actions or len(actions) >= 4:
            continue
        label = ""
        if node.parent and node.parent.type == "jsx_element":
            label = " ".join(
                " ".join(
                    _text(c) for c in node.parent.named_children if c.type == "jsx_text"
                ).split()
            )
        if not label:
            label = _name((event or "").removeprefix("this."))
        requests = []
        for call in walk(options[0]):
            if call.type != "call_expression" or len(requests) >= 4:
                continue
            match = API.fullmatch(_text(call.child_by_field_name("function")))
            if not match or match[1] not in imports:
                continue
            alias, group, member = match.groups()
            if alias not in loaded:
                result = lookup(relative_paths(path, imports[alias]))
                if result and (tree := parse_screen(*result)):
                    loaded[alias] = result[0], tree
                else:
                    loaded[alias] = None
            if loaded[alias] is None:
                continue
            module_path, tree = loaded[alias]
            if request := module_request(tree, group, member):
                requests.append(
                    {
                        **request,
                        "path": module_path,
                        "condition": _route_case(call, options[0]),
                    }
                )
        token = _dispatch_type(root, options[0])
        outcomes = (
            _state_outcomes(path, root, token, state_lookup(token))
            if token and state_lookup
            else []
        )
        actions[event] = {
            "label": label[:100],
            "line": node.start_point.row + 1,
            "handler_line": options[0].start_point.row + 1,
            "disabled_when": attrs.get("disabled", "")[:180],
            "requests": requests,
            "outcomes": outcomes,
        }
    if not fields and not actions:
        return None
    return {
        "path": path,
        "line": cls.start_point.row + 1,
        "end": cls.end_point.row + 1,
        "fields": list(fields.values()),
        "actions": list(actions.values()),
        "error_display": error_display,
    }


def _dispatch_type(root: Node, handler: Node) -> str | None:
    mapping = _variable(root, "mapDispatchToProps")
    if mapping is None or mapping.type != "arrow_function":
        return None
    dispatcher = _text(mapping.child_by_field_name("parameter"))
    body = mapping.child_by_field_name("body")
    if body is None or body.type != "parenthesized_expression" or not dispatcher:
        return None
    obj = next((n for n in body.named_children if n.type == "object"), None)
    types = set()
    for call in walk(handler):
        if call.type != "call_expression":
            continue
        name = re.fullmatch(
            rf"this\.props\.({IDENTIFIER})", _text(call.child_by_field_name("function"))
        )
        mapped = _property(obj, name[1]) if name else None
        action = mapped.child_by_field_name("body") if mapped else None
        if (
            action is None
            or action.type != "call_expression"
            or _text(action.child_by_field_name("function")) != dispatcher
        ):
            continue
        args = action.child_by_field_name("arguments")
        if args is None or len(args.named_children) != 1:
            continue
        token = _text(_property(args.named_children[0], "type"))
        if re.fullmatch(r"[A-Z][A-Z0-9_]{1,100}", token):
            types.add(token)
    return next(iter(types)) if len(types) == 1 else None


def _named_import(path: str, root: Node, token: str) -> set[str]:
    out = []
    for stmt in root.named_children:
        if stmt.type != "import_statement" or any(c.type == "type" for c in stmt.children):
            continue
        spec = _literal(stmt.child_by_field_name("source"))
        if spec and any(
            n.type == "import_specifier"
            and _text(n.child_by_field_name("name")) == token
            and n.child_by_field_name("alias") is None
            for n in walk(stmt)
        ):
            out.extend(relative_paths(path, spec))
    return set(out)


def _state_property(obj: Node, name: str) -> Node | None:
    if obj.type != "object":
        return None
    for child in reversed(obj.named_children):
        if child.type == "spread_element":
            return None
        key = child.child_by_field_name("key")
        if key and key.type == "computed_property_name":
            return None
        if child.type == "pair" and _text(key) == name:
            return child.child_by_field_name("value")
        if child.type == "shorthand_property_identifier" and _text(child) == name:
            return None
    return None


def _state_outcomes(path: str, root: Node, token: str, files: list[tuple[str, str]]) -> list[dict]:
    origin = _named_import(path, root, token)
    if not origin:
        return []
    out = []
    for source_path, source in files[:12]:
        tree = parse_screen(source_path, source)
        if tree is None or not (origin & _named_import(source_path, tree, token)):
            continue
        for case in walk(tree):
            if case.type != "switch_case" or _text(case.child_by_field_name("value")) != token:
                continue
            local = {
                _text(n.child_by_field_name("name")): n.child_by_field_name("value")
                for n in case.named_children
                if n.type == "lexical_declaration"
                for n in n.named_children
                if n.type == "variable_declarator"
            }
            for statement in case.named_children:
                if statement.type != "return_statement" or len(statement.named_children) != 1:
                    continue
                obj = statement.named_children[0]
                maybe = _state_property(obj, "redirectTo")
                if maybe and maybe.type == "identifier":
                    maybe = local.get(_text(maybe))
                if maybe and maybe.type in {"string", "template_string"}:
                    target = _text(maybe)[1:-1]
                    if target.startswith("/") and len(target) <= 160:
                        out.append(
                            {
                                "label": "The client sets a redirect target using the response"
                                if maybe.type == "template_string"
                                else "The client sets a redirect target",
                                "detail": target,
                                "path": source_path,
                                "line": maybe.start_point.row + 1,
                            }
                        )
                errors = _state_property(obj, "errors")
                if (
                    errors
                    and errors.type == "ternary_expression"
                    and _text(errors.child_by_field_name("condition")).endswith(".error")
                ):
                    out.append(
                        {
                            "label": "On an error action, the reducer reads returned errors",
                            "detail": "",
                            "path": source_path,
                            "line": errors.start_point.row + 1,
                        }
                    )
    return out[:4]
