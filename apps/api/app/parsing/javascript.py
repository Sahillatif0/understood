import json
from collections import Counter
from hashlib import sha256

import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language as Grammar
from tree_sitter import Node, Parser

from app.ingestion.models import Language, SourceFile
from app.parsing.contracts import (
    AnalysisStatus,
    CallReference,
    Diagnostic,
    ExportReference,
    FileAnalysis,
    ImportBinding,
    ImportKind,
    ImportReference,
    SourceSpan,
    Symbol,
    SymbolKind,
)

GRAMMARS = {
    Language.JAVASCRIPT: Grammar(tree_sitter_javascript.language()),
    Language.JSX: Grammar(tree_sitter_javascript.language()),
    Language.TYPESCRIPT: Grammar(tree_sitter_typescript.language_typescript()),
    Language.TSX: Grammar(tree_sitter_typescript.language_tsx()),
}
KINDS = {
    "class": SymbolKind.CLASS,
    "class_declaration": SymbolKind.CLASS,
    "abstract_class_declaration": SymbolKind.CLASS,
    "function_declaration": SymbolKind.FUNCTION,
    "generator_function_declaration": SymbolKind.FUNCTION,
    "function_expression": SymbolKind.FUNCTION,
    "generator_function": SymbolKind.FUNCTION,
    "arrow_function": SymbolKind.FUNCTION,
    "method_definition": SymbolKind.METHOD,
}
SIMPLE_NAMES = {"identifier", "property_identifier", "private_property_identifier"}


class JavaScriptParser:
    def __init__(self) -> None:
        self._parsers: dict[Language, Parser] = {}

    def _parser(self, language: Language) -> Parser:
        parser = self._parsers.get(language)
        if parser is None:
            parser = Parser(GRAMMARS[language])
            self._parsers[language] = parser
        return parser

    def parse(self, source: SourceFile) -> FileAnalysis:
        data = source.text.encode("utf-8")
        parser_id = f"tree-sitter-{source.language.value}-v1"
        root = self._parser(source.language).parse(data).root_node
        if root.has_error:
            problem = root
            while not (problem.is_error or problem.is_missing):
                child = next((item for item in problem.children if item.has_error), None)
                if child is None:
                    break
                problem = child
            return FileAnalysis(
                AnalysisStatus.FAILED,
                source.path,
                source.content_hash,
                parser_id,
                diagnostics=(Diagnostic("invalid_syntax", "Invalid syntax.", _span(problem)),),
            )

        facts = _Facts(source.path, data)
        facts.visit(root)
        return FileAnalysis(
            AnalysisStatus.PARSED,
            source.path,
            source.content_hash,
            parser_id,
            symbols=tuple(facts.symbols),
            imports=tuple(facts.imports),
            exports=tuple(facts.exports),
            calls=tuple(facts.calls),
        )


def _span(node: Node) -> SourceSpan:
    start = node.start_point.row + 1
    end = node.end_point.row + bool(node.end_point.column)
    return SourceSpan(start, max(start, end))


class _Facts:
    def __init__(self, path: str, data: bytes) -> None:
        self.path = path
        self.data = data
        self.symbols: list[Symbol] = []
        self.imports: list[ImportReference] = []
        self.exports: list[ExportReference] = []
        self.calls: list[CallReference] = []
        self.occurrences: Counter[tuple[str | None, SymbolKind, str]] = Counter()

    def _text(self, node: Node | None) -> str | None:
        if node is None:
            return None
        return self.data[node.start_byte : node.end_byte].decode("utf-8")

    def _literal(self, node: Node | None) -> str | None:
        if node is None or node.type != "string":
            return None
        value = self._text(node)
        # Escaped specifiers require ECMAScript string decoding before resolution.
        return value[1:-1] if value and "\\" not in value else None

    def visit(self, root: Node) -> None:
        stack: list[tuple[Node, Symbol | None]] = [(root, None)]
        while stack:
            node, parent = stack.pop()
            kind = KINDS.get(node.type)
            if kind is not None:
                parent = self._symbol(node, kind, parent) or parent
            parent_id = parent.id if parent else None
            match node.type:
                case "import_statement":
                    self._import(node, parent_id)
                case "export_statement":
                    self._export(node, parent_id)
                case "assignment_expression":
                    self._commonjs_export(node)
                case "call_expression" | "new_expression":
                    self._call(node, parent_id)
            stack.extend((child, parent) for child in reversed(node.named_children))

    def _symbol(self, node: Node, kind: SymbolKind, parent: Symbol | None) -> Symbol | None:
        name_node = node.child_by_field_name("name")
        first = node
        container = node.parent
        if container is not None and container.type == "variable_declarator":
            # The declared binding is visible outside named function/class expressions.
            binding = container.child_by_field_name("name")
            if binding is not None and binding.type == "identifier":
                name_node = binding
                first = container
        name = self._text(name_node)
        if not name and container is not None and container.type == "export_statement":
            if any(child.type == "default" for child in container.children):
                name = "default"
        if not name:
            return None

        parent_id = parent.id if parent else None
        qualified_name = f"{parent.qualified_name}.{name}" if parent else name
        key = (parent_id, kind, name)
        occurrence = self.occurrences[key]
        self.occurrences[key] += 1
        identifier = sha256(json.dumps([self.path, *key, occurrence]).encode("utf-8")).hexdigest()
        body = node.child_by_field_name("body")
        end = body.start_byte if body is not None else node.end_byte
        signature = self.data[first.start_byte : end].decode("utf-8").strip()
        symbol = Symbol(identifier, name, qualified_name, kind, _span(first), signature, parent_id)
        self.symbols.append(symbol)
        return symbol

    def _import(self, node: Node, parent_id: str | None) -> None:
        module = self._literal(node.child_by_field_name("source"))
        require = next(
            (item for item in node.named_children if item.type == "import_require_clause"), None
        )
        if require is not None:
            binding = next(
                (item for item in require.named_children if item.type == "identifier"), None
            )
            self.imports.append(
                ImportReference(
                    self._literal(require.child_by_field_name("source")),
                    (ImportBinding("*", self._text(binding)),),
                    0,
                    _span(node),
                    parent_id,
                    ImportKind.REQUIRE,
                )
            )
            return
        bindings = []
        clause = next((item for item in node.named_children if item.type == "import_clause"), None)
        if clause is not None:
            for item in clause.named_children:
                if item.type == "identifier":
                    bindings.append(ImportBinding("default", self._text(item)))
                elif item.type == "namespace_import":
                    binding = next(
                        (part for part in item.named_children if part.type == "identifier"), None
                    )
                    bindings.append(ImportBinding("*", self._text(binding)))
                elif item.type == "named_imports":
                    for specifier in item.named_children:
                        name = self._text(specifier.child_by_field_name("name"))
                        if name is not None:
                            bindings.append(
                                ImportBinding(
                                    name,
                                    self._text(specifier.child_by_field_name("alias")),
                                    any(child.type == "type" for child in specifier.children),
                                )
                            )
        type_only = any(child.type == "type" for child in node.children)
        self.imports.append(
            ImportReference(module, tuple(bindings), 0, _span(node), parent_id, type_only=type_only)
        )

    def _export(self, node: Node, parent_id: str | None) -> None:
        source = node.child_by_field_name("source")
        module = self._literal(source)
        if source is not None:
            self.imports.append(
                ImportReference(module, (), 0, _span(node), parent_id, ImportKind.REEXPORT)
            )
            if module is None:
                return
        declaration = node.child_by_field_name("declaration")
        value = node.child_by_field_name("value")
        if any(child.type == "default" for child in node.children):
            target = declaration or value
            local = None
            if target is not None:
                if target.type in KINDS:
                    local = self._text(target.child_by_field_name("name")) or "default"
                elif target.type == "identifier":
                    local = self._text(target)
            self.exports.append(ExportReference("default", local, None, _span(node)))
            return
        if declaration is not None:
            if declaration.type in {"lexical_declaration", "variable_declaration"}:
                declarations = declaration.named_children
            else:
                declarations = [declaration]
            for item in declarations:
                name = item.child_by_field_name("name")
                if name is not None and name.type in {"identifier", "type_identifier"}:
                    local = self._text(name)
                    if local:
                        self.exports.append(ExportReference(local, local, None, _span(item)))
            return
        for child in node.named_children:
            if child.type == "export_clause":
                for specifier in child.named_children:
                    name = self._text(specifier.child_by_field_name("name"))
                    alias = self._text(specifier.child_by_field_name("alias"))
                    if name is not None:
                        self.exports.append(
                            ExportReference(alias or name, name, module, _span(specifier))
                        )
            elif child.type == "namespace_export":
                name = next(
                    (
                        self._text(part)
                        for part in child.named_children
                        if part.type == "identifier"
                    ),
                    None,
                )
                if name is not None:
                    self.exports.append(ExportReference(name, "*", module, _span(child)))
        if any(child.type == "*" for child in node.children):
            self.exports.append(ExportReference("*", "*", module, _span(node)))

    def _commonjs_export(self, node: Node) -> None:
        statement = node.parent
        if statement is None or statement.type != "expression_statement":
            return
        if statement.parent is None or statement.parent.type != "program":
            return
        target = node.child_by_field_name("left")
        value = node.child_by_field_name("right")
        if target is None or value is None:
            return
        parts = self._path(target)
        if parts == ("module", "exports"):
            name = "default"
        elif len(parts) == 2 and parts[0] == "exports":
            name = parts[1]
        elif len(parts) == 3 and parts[:2] == ("module", "exports"):
            name = parts[2]
        else:
            return
        local = self._text(value) if value.type == "identifier" else None
        self.exports.append(ExportReference(name, local, None, _span(node)))

    def _call(self, node: Node, parent_id: str | None) -> None:
        callee = node.child_by_field_name("function") or node.child_by_field_name("constructor")
        if callee is None:
            return
        if callee.type == "import" or (
            node.type == "call_expression"
            and callee.type == "identifier"
            and self._text(callee) == "require"
        ):
            arguments = node.child_by_field_name("arguments")
            literal = (
                arguments.named_children[0] if arguments and arguments.named_children else None
            )
            kind = ImportKind.DYNAMIC if callee.type == "import" else ImportKind.REQUIRE
            bindings = ()
            container = node.parent
            if (
                kind == ImportKind.REQUIRE
                and container is not None
                and container.type == "variable_declarator"
            ):
                binding = container.child_by_field_name("name")
                if binding is not None and binding.type == "identifier":
                    bindings = (ImportBinding("*", self._text(binding)),)
            self.imports.append(
                ImportReference(self._literal(literal), bindings, 0, _span(node), parent_id, kind)
            )
            return

        self.calls.append(CallReference(self._path(callee), _span(node), parent_id))

    def _path(self, target: Node) -> tuple[str, ...]:
        parts: list[str] = []
        while target.type == "member_expression":
            property_node = target.child_by_field_name("property")
            owner = target.child_by_field_name("object")
            if property_node is None or owner is None or property_node.type not in SIMPLE_NAMES:
                break
            parts.append(self._text(property_node) or "")
            target = owner
        if target.type in {"identifier", "this", "super"}:
            parts.append(self._text(target) or "")
            parts.reverse()
        else:
            parts.clear()
        return tuple(parts)
