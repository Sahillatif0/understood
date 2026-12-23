"""Find literal route declarations on Express instances created in the same module."""

import re
from uuid import UUID

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.intelligence.capability_map import ENTRY_LIMIT, source_entry
from app.parsing.javascript import GRAMMARS

_METHODS = {b"get", b"post", b"put", b"patch", b"delete", b"options", b"head", b"all"}
_PATH = re.compile(r"/[\w./~:{}-]{0,180}", re.ASCII)
_SERVER_PACKAGES = {"express", "fastify", "hono", "koa", "@koa/router", "koa-router"}
_ROUTER_CLASS_NAMES = {b"Router", b"Hono", b"Koa"}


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


def _is_require_of(node: Node | None, packages: set[str]) -> str | None:
    if node is None or node.type != "call_expression":
        return None
    callee = node.child_by_field_name("function")
    args = node.child_by_field_name("arguments")
    if _text(callee) == b"require" and args is not None and args.named_child_count == 1:
        pkg = _string(args.named_children[0])
        if pkg in packages:
            return pkg
    return None


def express_entries(version: UUID, path: str, source: str, language: Language) -> list[dict]:
    root = Parser(GRAMMARS[language]).parse(source.encode()).root_node
    lines = source.splitlines()
    factories: set[bytes] = set()
    router_factories: set[bytes] = set()
    routers: set[bytes] = set()
    entries = []

    for statement in root.named_children:
        if statement.type == "import_statement":
            pkg = _string(statement.child_by_field_name("source"))
            if pkg not in _SERVER_PACKAGES:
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
                        if _text(name) in _ROUTER_CLASS_NAMES:
                            router_factories.add(
                                _text(specifier.child_by_field_name("alias") or name)
                            )
            continue

        if statement.type == "export_statement":
            statement = statement.child_by_field_name("declaration") or statement
        if statement.type in {"lexical_declaration", "variable_declaration"}:
            for binding in statement.named_children:
                if binding.type != "variable_declarator":
                    continue
                name = binding.child_by_field_name("name")
                value = binding.child_by_field_name("value")
                if name is None or name.type != "identifier" or value is None:
                    continue
                if value.type == "new_expression":
                    ctor = value.child_by_field_name("constructor")
                    if _text(ctor) in factories or _text(ctor) in router_factories:
                        routers.add(_text(name))
                    continue
                if value.type != "call_expression":
                    continue
                callee = value.child_by_field_name("function")
                receiver, member = _member(callee)
                if _is_require_of(value, _SERVER_PACKAGES):
                    factories.add(_text(name))
                elif _is_require_of(callee, _SERVER_PACKAGES):
                    routers.add(_text(name))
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
                description="An HTTP route handler declared in this module.",
            )
        )
        if len(entries) > ENTRY_LIMIT:
            break
    return entries
