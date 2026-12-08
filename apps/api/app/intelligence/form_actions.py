"""Narrow source proof for an explicit Next client form and local server-action export."""

from collections.abc import Iterator
from pathlib import PurePosixPath
from posixpath import normpath

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS


def walk(node: Node) -> Iterator[Node]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.named_children))


def _parse(file, directive: str):
    if len(file.text) > 80_000 or not file.text.lstrip().startswith(
        (f'"use {directive}"', f"'use {directive}'")
    ):
        return None
    grammar = GRAMMARS.get(Language(file.language))
    if grammar is None:
        return None
    root = Parser(grammar).parse(file.text.encode()).root_node
    statements = [node for node in root.named_children if node.type != "comment"]
    if root.has_error or not statements or statements[0].type != "expression_statement":
        return None
    expr = statements[0].named_children[0]
    return root if expr.type == "string" and _text(expr)[1:-1] == f"use {directive}" else None


def _text(node: Node | None) -> str:
    return node.text.decode() if node is not None and node.text is not None else ""


def _name_only(client: Node, local: str) -> bool:
    # Only accept direct imported bindings. Conservatively decline possible shadowing.
    def has_name(node):
        return any(
            n.type in {"identifier", "shorthand_property_identifier_pattern"} and _text(n) == local
            for n in walk(node)
        )

    for node in walk(client):
        if node.type in {"formal_parameters", "catch_clause"}:
            target = (
                node if node.type == "formal_parameters" else node.child_by_field_name("parameter")
            )
        elif node.type in {
            "variable_declarator",
            "function_declaration",
            "class_declaration",
            "function_expression",
        }:
            target = node.child_by_field_name("name")
        elif node.type == "arrow_function":
            target = node.child_by_field_name("parameter")
        else:
            target = None
        if target is not None and has_name(target):
            return False
    return True


def form_actions(files: dict):
    """Yield verified syntax anchors, never runtime delivery or middleware behavior."""
    for file in [item for item in files.values() if item.path.endswith((".tsx", ".jsx"))][:250]:
        root = _parse(file, "client")
        if root is None:
            continue
        imports = {}
        for statement in root.named_children:
            if statement.type != "import_statement" or any(
                c.type == "type" for c in statement.children
            ):
                continue
            specifier = _text(statement.child_by_field_name("source"))[1:-1]
            if not specifier.startswith(("./", "../")):
                continue
            base = normpath(str(PurePosixPath(file.path).parent / specifier))
            candidates = [path for path in (base, base + ".ts", base + ".js") if path in files]
            if len(candidates) != 1:
                continue
            for node in walk(statement):
                if node.type != "import_specifier" or any(c.type == "type" for c in node.children):
                    continue
                name = _text(node.child_by_field_name("name"))
                local = _text(node.child_by_field_name("alias")) or name
                if local in imports:
                    imports[local] = None
                else:
                    imports[local] = (candidates[0], name, statement.start_point.row + 1)
        for node in walk(root):
            if (
                node.type not in {"jsx_opening_element", "jsx_self_closing_element"}
                or _text(node.child_by_field_name("name")) != "form"
            ):
                continue
            for attribute in node.named_children:
                parts = attribute.named_children
                if (
                    attribute.type != "jsx_attribute"
                    or len(parts) != 2
                    or _text(parts[0]) != "onSubmit"
                ):
                    continue
                expr = parts[1].named_children
                if len(expr) != 1 or expr[0].type != "arrow_function":
                    continue
                for call in walk(expr[0]):
                    callee = call.child_by_field_name("function")
                    binding = imports.get(_text(callee))
                    if (
                        call.type != "call_expression"
                        or callee is None
                        or callee.type != "identifier"
                        or binding is None
                    ):
                        continue
                    if not _name_only(root, _text(callee)):
                        continue
                    path, name, import_line = binding
                    server = _parse(files[path], "server")
                    if server is None:
                        continue
                    declarations = [
                        c
                        for parent in server.named_children
                        if parent.type == "export_statement"
                        for c in parent.named_children
                        if c.type == "function_declaration"
                        and _text(c.child_by_field_name("name")) == name
                        and any(x.type == "async" for x in c.children)
                    ]
                    if len(declarations) != 1:
                        continue
                    yield (
                        file.path,
                        import_line,
                        attribute.start_point.row + 1,
                        call.start_point.row + 1,
                        path,
                        name,
                        declarations[0].start_point.row + 1,
                    )
