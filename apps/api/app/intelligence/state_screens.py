"""Find a literal screen registry reached by a locally rendered state lookup."""

import re
from collections.abc import Callable
from hashlib import sha256

from tree_sitter import Node

from app.intelligence.form_actions import _text, walk
from app.intelligence.navigation_observations import _literal
from app.intelligence.screen_walkthrough import component_binding, parse_screen

_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
_TAG = re.compile(r"[A-Z][A-Za-z0-9_$]{0,79}")
Lookup = Callable[[list[str]], tuple[str, str] | None]


def _default(node: Node) -> bool:
    return node.type == "export_statement" and any(c.type == "default" for c in node.children)


def _unwrap(node: Node) -> Node:
    while node.type == "parenthesized_expression" and node.named_child_count == 1:
        node = node.named_children[0]
    return node


def _const(stmt: Node) -> Node | None:
    if (
        stmt.type == "lexical_declaration"
        and stmt.children[0].type == "const"
        and stmt.named_child_count == 1
    ):
        return stmt.named_children[0]
    return None


def _registry(root: Node) -> list[tuple[str, str, int]]:
    defaults = [n for n in root.named_children if _default(n)]
    if len(defaults) != 1:
        return []
    value = defaults[0].child_by_field_name("value")
    if not value or value.type != "identifier":
        return []
    name = _text(value)
    objects = []
    for stmt in root.named_children:
        decl = _const(stmt)
        if decl and _text(decl.child_by_field_name("name")) == name:
            objects.append(decl.child_by_field_name("value"))
    if len(objects) != 1 or not objects[0] or objects[0].type != "object":
        return []
    found = []
    keys = set()
    for pair in objects[0].named_children:
        if pair.type == "comment":
            continue
        key = pair.child_by_field_name("key")
        tag = pair.child_by_field_name("value")
        label = _literal(key) if key and key.type == "string" else _text(key)
        if (
            pair.type != "pair"
            or not label
            or not _KEY.fullmatch(label)
            or label in keys
            or not tag
            or tag.type != "identifier"
            or not _TAG.fullmatch(_text(tag))
        ):
            return []  # Spreads, duplicate keys and computed entries are ambiguous.
        keys.add(label)
        found.append((label, _text(tag), pair.start_point.row + 1))
    return found[:24]


def _renderers(root: Node):
    for node in walk(root):
        if node.type != "statement_block":
            continue
        statements = [n for n in node.named_children if n.type != "comment"]
        # Adjacent declaration and return ensure the selected identifier reaches JSX locally.
        for before, after in zip(statements, statements[1:], strict=False):
            decl = _const(before)
            if not decl or after.type != "return_statement" or after.named_child_count != 1:
                continue
            expr = decl.child_by_field_name("value")
            name = _text(decl.child_by_field_name("name"))
            if not expr or expr.type != "subscript_expression" or not _TAG.fullmatch(name):
                continue
            obj = expr.child_by_field_name("object")
            index = expr.child_by_field_name("index")
            render = _unwrap(after.named_children[0])
            if render.type == "jsx_element":
                render = render.child_by_field_name("open_tag")
            if (
                not obj
                or obj.type != "identifier"
                or not index
                or index.type not in {"identifier", "member_expression"}
                or not render
                or render.type not in {"jsx_opening_element", "jsx_self_closing_element"}
                or _text(render.child_by_field_name("name")) != name
            ):
                continue
            # Abstain on local bindings that may shadow the imported registry.
            registry_name = _text(obj)
            scope = node.parent
            while scope and scope != root:
                for child in scope.named_children:
                    if child.type in {"formal_parameters", "identifier"} and re.search(
                        rf"(?<![\w$]){re.escape(registry_name)}(?![\w$])", _text(child)
                    ):
                        break
                    if child.type == "statement_block" and any(
                        n.type == "variable_declarator"
                        and re.search(
                            rf"(?<![\w$]){re.escape(registry_name)}(?![\w$])",
                            _text(n.child_by_field_name("name")),
                        )
                        for n in walk(child)
                    ):
                        break
                else:
                    scope = scope.parent
                    continue
                break
            if scope == root:
                yield registry_name, render.start_point.row + 1


def _component_line(root: Node, export: str) -> tuple[int, Node] | None:
    found = []
    for stmt in root.named_children:
        declaration = stmt.child_by_field_name("declaration")
        if not declaration or declaration.type not in {"class_declaration", "function_declaration"}:
            continue
        if (export == "default" and _default(stmt)) or (
            export != "default"
            and not _default(stmt)
            and _text(declaration.child_by_field_name("name")) == export
        ):
            found.append((declaration.start_point.row + 1, declaration))
    return found[0] if len(found) == 1 else None


def state_screens(path: str, source: str, lookup: Lookup) -> list[dict]:
    if "import" not in source or not re.search(r"\w+\[[\w.]+\]", source) or "<" not in source:
        return []
    root = parse_screen(path, source)
    if not root:
        return []
    entries = {}
    for registry_name, render_line in _renderers(root):
        filenames, export = component_binding(path, root, registry_name)
        loaded = lookup(filenames) if export == "default" and path not in filenames else None
        if not loaded:
            continue
        registry_path, registry_source = loaded
        registry_tree = parse_screen(registry_path, registry_source)
        if not registry_tree:
            continue
        for key, tag, line in _registry(registry_tree):
            if (registry_path, key) in entries:
                continue
            targets, component_export = component_binding(registry_path, registry_tree, tag)
            component = lookup(targets) if registry_path not in targets else None
            if not component:
                continue
            body = parse_screen(*component)
            definition = _component_line(body, component_export) if body else None
            if not definition:
                continue
            entry_id = sha256(f"{registry_path}:{line}:{key}".encode()).hexdigest()[:20]
            clues = _class_clues(definition[1])
            entries[registry_path, key] = {
                "id": entry_id,
                "kind": "screen",
                "label": clues.get("heading") or tag,
                "heading": clues.get("heading"),
                "fields": clues.get("fields", []),
                "context_actions": clues.get("context_actions", []),
                "component": tag,
                "path": registry_path,
                "line": line,
                "roles": [],
                "state_key": key,
                "renderer": {"path": path, "line": render_line},
                "implementation": {"path": component[0], "line": definition[0]},
            }
    return list(entries.values())


def _class_clues(declaration: Node) -> dict:
    """Observe literal headings, field declarations and locally bound context actions."""
    if declaration.type != "class_declaration":
        return {}
    body = declaration.child_by_field_name("body")
    if body is None:
        return {}
    methods = {}
    for method in body.named_children:
        if method.type == "method_definition":
            name = _text(method.child_by_field_name("name"))
            if name in methods:
                return {}
            methods[name] = method

    def calls(node: Node):
        return (child for child in walk(node) if child.type == "call_expression")

    def method_call(node: Node) -> str | None:
        match = re.fullmatch(r"this\.([A-Za-z_]\w*)", _text(node.child_by_field_name("function")))
        return match[1] if match else None

    pending = ["render"]
    rendered = {}
    while pending and len(rendered) < 12:
        name = pending.pop(0)
        if name in rendered or name not in methods:
            continue
        method = methods[name]
        rendered[name] = method
        for call in calls(method):
            if not (parent := call.parent) or parent.type != "jsx_expression":
                continue
            if parent.parent and parent.parent.type == "jsx_attribute":
                continue
            if child := method_call(call):
                pending.append(child)
    headings = set()
    fields = {}
    actions = {}
    for method in rendered.values():
        for node in walk(method):
            if node.type == "jsx_element":
                opener = node.child_by_field_name("open_tag")
                tag = _text(opener.child_by_field_name("name")) if opener else ""
                if tag in {"h1", "h2", "h3"}:
                    parts = [
                        n
                        for n in node.named_children
                        if n.type
                        not in {
                            "jsx_opening_element",
                            "jsx_closing_element",
                        }
                    ]
                    if len(parts) == 1 and parts[0].type == "jsx_text":
                        title = " ".join(_text(parts[0]).split())
                        if 1 <= len(title) <= 80:
                            headings.add(title)
            if node.type not in {"jsx_opening_element", "jsx_self_closing_element"}:
                continue
            if any(c.type == "jsx_expression" for c in node.named_children):
                continue
            attrs = {
                _text(c.named_children[0]): c.named_children[1]
                for c in node.named_children
                if c.type == "jsx_attribute" and c.named_child_count == 2
            }
            field_binding = attrs.get("fields")
            if (
                field_binding
                and field_binding.type == "jsx_expression"
                and field_binding.named_child_count == 1
            ):
                call = field_binding.named_children[0]
                if call.type == "call_expression" and (helper := methods.get(method_call(call))):
                    helper_body = helper.child_by_field_name("body")
                    if helper_body:
                        for label, required, line in _field_declarations(helper_body):
                            fields[label] = {"label": label, "required": required, "line": line}
            action_binding = attrs.get("onClick") or attrs.get("onSubmit")
            if (
                not action_binding
                or action_binding.type != "jsx_expression"
                or action_binding.named_child_count != 1
            ):
                continue
            arrow = action_binding.named_children[0]
            call = arrow.child_by_field_name("body") if arrow.type == "arrow_function" else None
            handler = (
                methods.get(method_call(call)) if call and call.type == "call_expression" else None
            )
            if not handler:
                continue
            for operation in calls(handler):
                if _text(operation.child_by_field_name("function")) != "this.context.onAction":
                    continue
                args = operation.child_by_field_name("arguments")
                event = _literal(args.named_children[0]) if args and args.named_children else None
                if event and _KEY.fullmatch(event):
                    actions[event] = {"event": event, "line": operation.start_point.row + 1}
    return {
        "heading": next(iter(headings)) if len(headings) == 1 else None,
        "fields": list(fields.values())[:8],
        "context_actions": list(actions.values())[:6],
    }


def _field_declarations(body: Node):
    statements = [n for n in body.named_children if n.type != "comment"]
    if len(statements) < 2:
        return
    declaration = _const(statements[-2])
    returned = statements[-1]
    if not declaration or returned.type != "return_statement" or returned.named_child_count != 1:
        return
    returned_name = returned.named_children[0]
    array = declaration.child_by_field_name("value")
    if (
        returned_name.type != "identifier"
        or _text(returned_name) != _text(declaration.child_by_field_name("name"))
        or not array
        or array.type != "array"
    ):
        return
    for item in array.named_children:
        if item.type != "object" or any(n.type != "pair" for n in item.named_children):
            continue
        pairs = {
            _text(p.child_by_field_name("key")): p.child_by_field_name("value")
            for p in item.named_children
        }
        if len(pairs) != item.named_child_count:
            continue
        label = _literal(pairs.get("label"))
        if label and len(label) <= 80:
            yield label, _text(pairs.get("required")) == "true", item.start_point.row + 1
