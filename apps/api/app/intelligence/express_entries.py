"""Find literal route declarations on Express instances created in the same module."""

import re
from uuid import UUID

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.intelligence.capability_map import ENTRY_LIMIT, source_entry
from app.parsing.javascript import GRAMMARS

_METHODS = {b"get", b"post", b"put", b"patch", b"delete", b"options", b"head", b"all"}
_PATH = re.compile(r"/[\w./~:{}-]{0,180}", re.ASCII)


def _text(node: Node | None) -> bytes:
    return node.text if node is not None else b""


def _string(node: Node | None) -> str:
    if node is None or node.type != "string":
        return ""
    return _text(node)[1:-1].decode()


def _member(node: Node | None) -> tuple[bytes, bytes]:
    if node is None or node.type != "member_expression":
        return b"", b""
    receiver = node.child_by_field_name("object")
    if receiver is None or receiver.type != "identifier":
        return b"", b""
    return _text(receiver), _text(node.child_by_field_name("property"))


def express_entries(version: UUID, path: str, source: str, language: Language) -> list[dict]:
    root = Parser(GRAMMARS[language]).parse(source.encode()).root_node
    if root.has_error:
        return []
    lines = source.splitlines()
    factories: set[bytes] = set()
    router_factories: set[bytes] = set()
    routers: set[bytes] = set()
    entries = []

    for statement in root.named_children:
        if statement.type == "import_statement":
            if _string(statement.child_by_field_name("source")) != "express":
                continue
            clause = next(
                (node for node in statement.children if node.type == "import_clause"), None
            )
            if clause is None or any(child.type == "type" for child in statement.children):
                continue
            for binding in clause.named_children:
                if binding.type == "identifier":
                    factories.add(_text(binding))
                elif binding.type == "named_imports":
                    for specifier in binding.named_children:
                        name = specifier.child_by_field_name("name")
                        if _text(name) == b"Router":
                            router_factories.add(
                                _text(specifier.child_by_field_name("alias") or name)
                            )
            continue

        if statement.type == "export_statement":
            statement = statement.child_by_field_name("declaration") or statement
        if statement.type == "lexical_declaration" and statement.children[0].type == "const":
            for binding in statement.named_children:
                name = binding.child_by_field_name("name")
                value = binding.child_by_field_name("value")
                if name is None or name.type != "identifier" or value is None:
                    continue
                if value.type != "call_expression":
                    continue
                callee = value.child_by_field_name("function")
                args = value.child_by_field_name("arguments")
                receiver, member = _member(callee)
                if (
                    _text(callee) == b"require"
                    and args is not None
                    and args.named_child_count == 1
                    and _string(args.named_children[0]) == "express"
                ):
                    factories.add(_text(name))
                elif (
                    _text(callee) in factories
                    or _text(callee) in router_factories
                    or (receiver in factories and member == b"Router")
                ):
                    routers.add(_text(name))
            continue

        if statement.type != "expression_statement" or not statement.named_children:
            continue
        call = statement.named_children[0]
        if call.type != "call_expression":
            continue
        receiver, method = _member(call.child_by_field_name("function"))
        args = call.child_by_field_name("arguments")
        if receiver not in routers or method not in _METHODS or args is None:
            continue
        arguments = [node for node in args.named_children if not node.is_extra]
        if len(arguments) < 2 or not _PATH.fullmatch(route := _string(arguments[0])):
            continue
        line = call.start_point.row + 1
        entries.append(
            source_entry(
                version,
                "api",
                path,
                lines[line - 1],
                line,
                label=f"{method.decode().upper()} {route}",
                description="A route declared in Express. Mounting it can add a prefix.",
            )
        )
        if len(entries) > ENTRY_LIMIT:
            break
    return entries
