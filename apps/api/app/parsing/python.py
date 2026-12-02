import ast
import json
from collections import Counter
from hashlib import sha256

from app.ingestion.models import SourceFile
from app.parsing.contracts import (
    AnalysisStatus,
    CallReference,
    Diagnostic,
    FileAnalysis,
    ImportBinding,
    ImportReference,
    SourceSpan,
    Symbol,
    SymbolKind,
)

type Definition = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef

PARSER_ID = "python-ast-v1"


class PythonParser:
    def parse(self, source: SourceFile) -> FileAnalysis:
        visitor = _Facts(source.path)
        try:
            tree = ast.parse(source.text, filename=source.path)
            visitor.visit(tree)
        except SyntaxError as exc:
            start = max(1, exc.lineno or 1)
            span = SourceSpan(start, max(start, exc.end_lineno or start))
            return _failure(source, Diagnostic("invalid_syntax", exc.msg, span))
        except RecursionError:
            return _failure(
                source, Diagnostic("syntax_too_deep", "Python syntax is too deeply nested.")
            )

        return FileAnalysis(
            AnalysisStatus.PARSED,
            source.path,
            source.content_hash,
            PARSER_ID,
            tuple(visitor.symbols),
            tuple(visitor.imports),
            calls=tuple(visitor.calls),
        )


def _failure(source: SourceFile, diagnostic: Diagnostic) -> FileAnalysis:
    return FileAnalysis(
        AnalysisStatus.FAILED,
        source.path,
        source.content_hash,
        PARSER_ID,
        diagnostics=(diagnostic,),
    )


class _Facts(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path = path
        self.symbols: list[Symbol] = []
        self.imports: list[ImportReference] = []
        self.calls: list[CallReference] = []
        self.parents: list[Symbol] = []
        self.occurrences: Counter[tuple[str | None, SymbolKind, str]] = Counter()

    @property
    def parent(self) -> Symbol | None:
        return self.parents[-1] if self.parents else None

    def _definition(self, node: Definition, kind: SymbolKind, signature: str) -> None:
        parent = self.parent
        parent_id = parent.id if parent else None
        qualified_name = f"{parent.qualified_name}.{node.name}" if parent else node.name
        key = (parent_id, kind, node.name)
        occurrence = self.occurrences[key]
        self.occurrences[key] += 1
        identifier = sha256(json.dumps([self.path, *key, occurrence]).encode("utf-8")).hexdigest()
        start = min((decorator.lineno for decorator in node.decorator_list), default=node.lineno)
        span = SourceSpan(start, node.end_lineno or node.lineno)
        symbol = Symbol(identifier, node.name, qualified_name, kind, span, signature, parent_id)
        self.symbols.append(symbol)
        self.parents.append(symbol)
        for child in node.body:
            self.visit(child)
        self.parents.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = [ast.unparse(base) for base in (*node.bases, *node.keywords)]
        arguments = f"({', '.join(bases)})" if bases else ""
        self._definition(
            node, SymbolKind.CLASS, f"class {node.name}{_type_params(node)}{arguments}"
        )

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, prefix: str) -> None:
        kind = (
            SymbolKind.METHOD
            if self.parent and self.parent.kind == SymbolKind.CLASS
            else SymbolKind.FUNCTION
        )
        returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        signature = f"{prefix} {node.name}{_type_params(node)}({ast.unparse(node.args)}){returns}"
        self._definition(node, kind, signature)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node, "def")

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node, "async def")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._import(node, alias.name, (ImportBinding(alias.name, alias.asname),), 0)

    def visit_Call(self, node: ast.Call) -> None:
        parts: list[str] = []
        target = node.func
        while isinstance(target, ast.Attribute):
            parts.append(target.attr)
            target = target.value
        if isinstance(target, ast.Name):
            parts.append(target.id)
            parts.reverse()
        else:
            parts.clear()
        self.calls.append(
            CallReference(
                tuple(parts),
                SourceSpan(node.lineno, node.end_lineno or node.lineno),
                self.parent.id if self.parent else None,
            )
        )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self._import(
            node,
            node.module,
            tuple(ImportBinding(alias.name, alias.asname) for alias in node.names),
            node.level,
        )

    def _import(
        self,
        node: ast.Import | ast.ImportFrom,
        module: str | None,
        bindings: tuple[ImportBinding, ...],
        level: int,
    ) -> None:
        self.imports.append(
            ImportReference(
                module,
                bindings,
                level,
                SourceSpan(node.lineno, node.end_lineno or node.lineno),
                self.parent.id if self.parent else None,
            )
        )


def _type_params(node: Definition) -> str:
    if node.type_params:
        return f"[{', '.join(ast.unparse(parameter) for parameter in node.type_params)}]"
    return ""
