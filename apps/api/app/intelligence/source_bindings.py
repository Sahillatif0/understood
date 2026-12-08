"""Bounded module declaration evidence for a selected JavaScript symbol."""

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS, KINDS


def _walk(node: Node):
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        pending.extend(reversed(current.named_children))


def module_bindings(
    text: str, language: str, start: int, end: int, label: str
) -> list[tuple[int, int, str]]:
    if language not in GRAMMARS or len(text) > 80_000:
        return []
    root = Parser(GRAMMARS[Language(language)]).parse(text.encode()).root_node
    if root.has_error:
        return []
    selected = next(
        (
            node
            for node in _walk(root)
            if node.type in KINDS
            and start == node.start_point.row + 1
            and node.end_point.row + bool(node.end_point.column) == end
            and (name := node.child_by_field_name("name")) is not None
            and name.text.decode() == label.rsplit(".", 1)[-1]
        ),
        None,
    )
    if selected is None:
        return []
    ancestor = selected.parent
    while ancestor is not None:
        if ancestor.type in KINDS or ancestor.type in {"statement_block", "catch_clause"}:
            return []
        ancestor = ancestor.parent

    reads: set[bytes] = set()
    bindings: set[bytes] = set()
    for node in _walk(selected):
        if node.type in {"identifier", "shorthand_property_identifier"}:
            reads.add(node.text)
        if node.type in KINDS:
            for field in ("name", "parameters", "parameter"):
                if (part := node.child_by_field_name(field)) is not None:
                    bindings.update(item.text for item in _walk(part))
        elif node.type in {"variable_declarator", "catch_clause"}:
            field = "name" if node.type == "variable_declarator" else "parameter"
            if (part := node.child_by_field_name(field)) is not None:
                bindings.update(item.text for item in _walk(part))
    reads.difference_update(bindings)
    matches = []
    for statement in root.named_children:
        declaration = statement
        if statement.type == "export_statement":
            declaration = statement.child_by_field_name("declaration")
        if declaration is None or declaration.type != "lexical_declaration":
            continue
        if declaration.children[0].type != "const" or len(declaration.named_children) != 1:
            continue
        item = declaration.named_children[0]
        name = item.child_by_field_name("name")
        value = item.child_by_field_name("value")
        if name is None or name.type != "identifier" or name.text not in reads or value is None:
            continue
        if value.type in KINDS or len(statement.text) > 1600:
            continue
        first = statement.start_point.row + 1
        last = statement.end_point.row + bool(statement.end_point.column)
        if last < start or first > end:
            matches.append((first, last, name.text.decode()))
    matches.sort(key=lambda item: (min(abs(start - item[1]), abs(end - item[0])), item[0]))
    return matches[:2]
