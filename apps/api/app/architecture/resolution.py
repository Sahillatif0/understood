import posixpath
from collections.abc import Iterable
from pathlib import PurePosixPath

from app.ingestion.models import Language, SourceFile
from app.parsing.contracts import CallReference, FileAnalysis, ImportReference

JS_LANGUAGES = {Language.JAVASCRIPT, Language.TYPESCRIPT, Language.JSX, Language.TSX}
JS_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".json")
RUNTIME_EXTENSIONS = {
    ".js": (".ts", ".tsx"),
    ".jsx": (".tsx",),
    ".mjs": (".mts",),
    ".cjs": (".cts",),
}


class DependencyResolver:
    def __init__(self, files: Iterable[SourceFile], analyses: dict[str, FileAnalysis]) -> None:
        self.languages = {file.path: file.language for file in files}
        self.analyses = analyses
        self.top_symbols: dict[str, dict[str, list[str]]] = {}
        self.exports: dict[str, dict[str, list[str]]] = {}
        self.import_bindings: dict[str, dict[str, list[ImportReference]]] = {}
        for path, analysis in analyses.items():
            symbols: dict[str, list[str]] = {}
            for symbol in analysis.symbols:
                if symbol.parent_id is None:
                    symbols.setdefault(symbol.name, []).append(symbol.id)
            self.top_symbols[path] = symbols
            exported: dict[str, list[str]] = {}
            for export in analysis.exports:
                if export.local_name is not None and export.module is None:
                    exported.setdefault(export.name, []).extend(symbols.get(export.local_name, ()))
            self.exports[path] = exported
            bindings: dict[str, list[ImportReference]] = {}
            for link in analysis.imports:
                if link.type_only:
                    continue
                for binding in link.bindings:
                    if not binding.type_only:
                        local = binding.alias or binding.name.partition(".")[0]
                        bindings.setdefault(local, []).append(link)
            self.import_bindings[path] = bindings

    def import_targets(self, path: str, link: ImportReference) -> tuple[str, ...]:
        if self.languages[path] in JS_LANGUAGES:
            target = self._js_module(path, link.module)
            return (target,) if target else ()
        if self.languages[path] != Language.PYTHON:
            return ()
        return self._python_targets(path, link)

    def _js_module(self, path: str, reference: str | None) -> str | None:
        if not reference or not reference.startswith(("./", "../")):
            return None
        base = posixpath.normpath(posixpath.join(posixpath.dirname(path), reference))
        if base == ".." or base.startswith("../"):
            return None
        suffix = PurePosixPath(base).suffix
        if base in self.languages and suffix in JS_EXTENSIONS:
            return base
        if suffix in RUNTIME_EXTENSIONS:
            stem = base[: -len(suffix)]
            return _unique(
                stem + ext for ext in RUNTIME_EXTENSIONS[suffix] if stem + ext in self.languages
            )
        if suffix:
            return None
        files = [base + ext for ext in JS_EXTENSIONS if base + ext in self.languages]
        if files:
            return _unique(files)
        return _unique(
            f"{base}/index{ext}" for ext in JS_EXTENSIONS if f"{base}/index{ext}" in self.languages
        )

    def _python_targets(self, path: str, link: ImportReference) -> tuple[str, ...]:
        package_parts = path.split("/")[:-1]
        up = link.relative_level - 1
        module = (link.module or "").replace(".", "/")
        if link.relative_level:
            if up >= len(package_parts):
                return ()
            roots = ("/".join(package_parts[: len(package_parts) - up]),)
        else:
            # Consider repository ancestors of the importing module as possible
            # source roots. Resolve only when the resulting module is unique.
            roots = tuple(
                dict.fromkeys(
                    ["", "src"]
                    + [
                        "/".join(package_parts[:index])
                        for index in range(1, len(package_parts) + 1)
                    ]
                )
            )
        bases = tuple(posixpath.join(root, module) for root in roots)
        results = (
            [
                child
                for binding in link.bindings
                if (
                    child := self._python_module(
                        posixpath.join(base, binding.name) for base in bases
                    )
                )
                is not None
            ]
            if link.relative_level
            or not any(binding.name == link.module for binding in link.bindings)
            else []
        )
        parent = self._python_module(bases) if module else None
        if parent is not None:
            results.append(parent)
        return tuple(dict.fromkeys(results))

    def _python_module(self, stems: Iterable[str]) -> str | None:
        return _unique(
            candidate
            for stem in stems
            for candidate in (f"{stem}.py", f"{stem}/__init__.py")
            if candidate in self.languages
        )

    def call_target(self, path: str, call: CallReference) -> str | None:
        callee = call.callee
        if not callee or len(callee) > 2:
            return None
        language = self.languages[path]
        targets: list[str] = []
        if len(callee) == 1:
            targets.extend(self.top_symbols[path].get(callee[0], ()))
        for link in self.import_bindings[path].get(callee[0], ()):
            if link.parent_id not in {None, call.parent_id}:
                continue
            modules = self.import_targets(path, link)
            if len(modules) != 1:
                continue
            target_path = modules[0]
            for binding in link.bindings:
                local = binding.alias or binding.name.partition(".")[0]
                if binding.type_only or local != callee[0]:
                    continue
                if language in JS_LANGUAGES:
                    if binding.name == "*" and len(callee) == 2:
                        member = callee[1]
                    elif binding.name != "*" and len(callee) == 1:
                        member = binding.name
                    else:
                        continue
                    targets.extend(self.exports.get(target_path, {}).get(member, ()))
                else:
                    if len(callee) == 2:
                        member = callee[1]
                    elif binding.name != link.module:
                        member = binding.name
                    else:
                        continue
                    targets.extend(self.top_symbols.get(target_path, {}).get(member, ()))
        return _unique(targets)


def _unique(values: Iterable[str]) -> str | None:
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else None
