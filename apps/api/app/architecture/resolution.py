import json
import posixpath
import re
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
# Keep strings opaque so ordinary glob paths such as "@/*" and "**/*.ts"
# are never mistaken for comments, and commas inside strings are preserved.
_JSON_STRING = r'"(?:\\.|[^"\\])*"'
_JSONC_COMMENT = re.compile(rf"{_JSON_STRING}|//[^\r\n]*|/\*[\s\S]*?\*/")
_JSONC_TRAILING_COMMA = re.compile(rf"{_JSON_STRING}|,(?=\s*[}}\]])")


def _parse_jsonc(text: str) -> dict:
    try:
        parsed = json.loads(text)
    except ValueError:
        cleaned = _JSONC_COMMENT.sub(
            lambda match: match[0] if match[0].startswith('"') else " ", text
        )
        cleaned = _JSONC_TRAILING_COMMA.sub(
            lambda match: match[0] if match[0].startswith('"') else "", cleaned
        )
        try:
            parsed = json.loads(cleaned)
        except ValueError:
            return {}
    return parsed if isinstance(parsed, dict) else {}


class DependencyResolver:
    def __init__(self, files: Iterable[SourceFile], analyses: dict[str, FileAnalysis]) -> None:
        file_list = list(files)
        self.languages = {file.path: file.language for file in file_list}
        self.analyses = analyses
        self.top_symbols: dict[str, dict[str, list[str]]] = {}
        self.class_methods: dict[str, dict[str, dict[str, list[str]]]] = {}
        self.symbol_parents: dict[str, dict[str, str | None]] = {}
        self.exports: dict[str, dict[str, list[str]]] = {}
        self.reexports: dict[str, list[tuple[str | None, str, str | None]]] = {}
        self.import_bindings: dict[str, dict[str, list[ImportReference]]] = {}
        # Per-directory tsconfig/jsconfig path aliases and workspace packages
        self.ts_configs: list[tuple[str, str, list[tuple[str, str, list[str]]]]] = []
        self.workspace_packages: dict[str, tuple[str, str | None]] = {}
        self._load_js_configs(file_list)

        for path, analysis in analyses.items():
            symbols: dict[str, list[str]] = {}
            methods: dict[str, dict[str, list[str]]] = {}
            parents: dict[str, str | None] = {}
            for symbol in analysis.symbols:
                parents[symbol.id] = symbol.parent_id
                if symbol.parent_id is None:
                    symbols.setdefault(symbol.name, []).append(symbol.id)
                else:
                    methods.setdefault(symbol.parent_id, {}).setdefault(symbol.name, []).append(
                        symbol.id
                    )
            self.top_symbols[path] = symbols
            self.class_methods[path] = methods
            self.symbol_parents[path] = parents

            exported: dict[str, list[str]] = {}
            reexports: list[tuple[str | None, str, str | None]] = []
            for export in analysis.exports:
                if export.local_name is not None and export.module is None:
                    exported.setdefault(export.name, []).extend(symbols.get(export.local_name, ()))
                elif export.module is not None:
                    reexports.append((export.module, export.name, export.local_name))
            self.exports[path] = exported
            if reexports:
                self.reexports[path] = reexports

            bindings: dict[str, list[ImportReference]] = {}
            for link in analysis.imports:
                if link.type_only:
                    continue
                for binding in link.bindings:
                    if not binding.type_only:
                        local = binding.alias or binding.name.partition(".")[0]
                        bindings.setdefault(local, []).append(link)
            self.import_bindings[path] = bindings

    def _load_js_configs(self, files: list[SourceFile]) -> None:
        configs: list[tuple[str, str, list[tuple[str, str, list[str]]]]] = []
        for file in files:
            name = PurePosixPath(file.path).name.lower()
            directory = posixpath.dirname(file.path)
            if name in {"tsconfig.json", "jsconfig.json"}:
                data = _parse_jsonc(file.text)
                options = data.get("compilerOptions")
                if not isinstance(options, dict):
                    continue
                base_url = options.get("baseUrl")
                base_dir = (
                    posixpath.normpath(posixpath.join(directory, base_url))
                    if isinstance(base_url, str) and base_url.strip()
                    else directory
                )
                if base_dir == ".":
                    base_dir = ""
                rules: list[tuple[str, str, list[str]]] = []
                paths = options.get("paths")
                if isinstance(paths, dict):
                    for pattern, targets in paths.items():
                        if not isinstance(pattern, str) or not isinstance(targets, list):
                            continue
                        clean_targets = [t for t in targets if isinstance(t, str)]
                        if not clean_targets:
                            continue
                        if "*" in pattern:
                            prefix, _, suffix = pattern.partition("*")
                            rules.append((prefix, suffix, clean_targets))
                        else:
                            rules.append((pattern, "", clean_targets))
                if rules or (isinstance(base_url, str) and base_url.strip()):
                    configs.append((directory, base_dir, rules))
            elif name == "package.json":
                data = _parse_jsonc(file.text)
                pkg_name = data.get("name")
                if not isinstance(pkg_name, str) or not pkg_name.strip():
                    continue
                entry: str | None = None
                for field in ("module", "main", "types"):
                    val = data.get(field)
                    if isinstance(val, str) and val.strip():
                        entry = val.strip()
                        break
                self.workspace_packages[pkg_name.strip()] = (directory, entry)
        # Prefer deepest matching directory first
        configs.sort(key=lambda item: len(item[0]), reverse=True)
        self.ts_configs = configs

    def import_targets(self, path: str, link: ImportReference) -> tuple[str, ...]:
        if self.languages[path] in JS_LANGUAGES:
            target = self._js_module(path, link.module)
            return (target,) if target else ()
        if self.languages[path] != Language.PYTHON:
            return ()
        return self._python_targets(path, link)

    def _resolve_js_base(self, base: str) -> str | None:
        base = posixpath.normpath(base)
        if base == ".." or base.startswith("../"):
            return None
        if base.startswith("./"):
            base = base[2:]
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

    def _js_module(self, path: str, reference: str | None) -> str | None:
        if not reference:
            return None
        if reference.startswith(("./", "../")):
            base = posixpath.join(posixpath.dirname(path), reference)
            return self._resolve_js_base(base)
        # Try closest tsconfig/jsconfig path aliases and baseUrl
        for cfg_dir, base_dir, rules in self.ts_configs:
            if cfg_dir and not (path == cfg_dir or path.startswith(cfg_dir + "/")):
                continue
            for prefix, suffix, targets in rules:
                if suffix:
                    matched = reference.startswith(prefix) and reference.endswith(suffix)
                    wildcard = (
                        reference[len(prefix) : len(reference) - len(suffix)] if matched else ""
                    )
                elif prefix == reference:
                    matched = True
                    wildcard = ""
                elif reference.startswith(prefix) and prefix.endswith(("/", "@", "~")):
                    matched = True
                    wildcard = reference[len(prefix) :]
                else:
                    matched = False
                    wildcard = ""
                if not matched:
                    continue
                for target_pattern in targets:
                    mapped = target_pattern.replace("*", wildcard)
                    candidate = posixpath.join(base_dir, mapped) if base_dir else mapped
                    if resolved := self._resolve_js_base(candidate):
                        return resolved
            if base_dir:
                candidate = posixpath.join(base_dir, reference)
                if resolved := self._resolve_js_base(candidate):
                    return resolved
        # Try monorepo workspace package imports
        for pkg_name, (pkg_dir, pkg_entry) in self.workspace_packages.items():
            if reference == pkg_name:
                candidates = []
                if pkg_entry:
                    candidates.append(posixpath.join(pkg_dir, pkg_entry) if pkg_dir else pkg_entry)
                candidates.append(posixpath.join(pkg_dir, "src/index") if pkg_dir else "src/index")
                candidates.append(posixpath.join(pkg_dir, "index") if pkg_dir else "index")
                for cand in candidates:
                    if resolved := self._resolve_js_base(cand):
                        return resolved
            elif reference.startswith(pkg_name + "/"):
                subpath = reference[len(pkg_name) + 1 :]
                for root in (pkg_dir, posixpath.join(pkg_dir, "src") if pkg_dir else "src"):
                    cand = posixpath.join(root, subpath) if root else subpath
                    if resolved := self._resolve_js_base(cand):
                        return resolved
        return None

    def _exported_symbols(self, path: str, member: str, depth: int = 0) -> list[str]:
        if depth > 4:
            return []
        direct = self.exports.get(path, {}).get(member)
        if direct:
            return list(direct)
        found: list[str] = []
        for module_spec, exp_name, local_name in self.reexports.get(path, ()):
            if exp_name not in {member, "*"}:
                continue
            target_path = self._js_module(path, module_spec)
            if not target_path or target_path == path:
                continue
            lookup = member if exp_name == "*" else (local_name or member)
            found.extend(self._exported_symbols(target_path, lookup, depth + 1))
        return found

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
        elif len(callee) == 2 and callee[0] in {"self", "this"} and call.parent_id:
            enclosing_class = self.symbol_parents.get(path, {}).get(call.parent_id)
            if enclosing_class:
                targets.extend(
                    self.class_methods.get(path, {}).get(enclosing_class, {}).get(callee[1], ())
                )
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
                    targets.extend(self._exported_symbols(target_path, member))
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
