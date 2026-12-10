"""Bounded source joins for the first and last screens of a supported decision journey."""

import ast
import re
from collections import defaultdict
from collections.abc import Iterator

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS

VERBS = "get|post|put|patch|delete"
PARAM = re.compile(r"\{[A-Za-z_]\w*\}")
SLOT = re.compile(r"\$\{[A-Za-z_]\w*\}")
LITERAL = re.compile(r"[A-Za-z0-9_.~-]+")
IDENT = r"[A-Za-z_$][\w$]*"
BUTTON = re.compile(r"onClick\s*=\s*\{\s*\(\s*\)\s*=>\s*(?:void\s+)?(" + IDENT + r")\(\s*\)\s*\}")
TEST_ID = re.compile(r"""\bdata-testid\s*=\s*["']([\w-]{1,75})["']""")
HTTP = re.compile(
    rf"""(?:await\s+)?\w+\.({VERBS})(?:<[\w., <>]+>)?\(\s*[`"'](/[^`"'\r\n]+)[`"']\s*(?=[,)])"""
)
ROUTE_LABEL = {
    "get": "View",
    "post": "Submit",
    "put": "Save",
    "patch": "Update",
    "delete": "Delete",
}


def path_shape(value: str, *, server: bool) -> tuple[str, ...] | None:
    if not value.startswith("/") or "//" in value or len(value) > 180:
        return None
    slot = PARAM if server else SLOT
    parts = value.strip("/").split("/")
    if not all(slot.fullmatch(part) or LITERAL.fullmatch(part) for part in parts):
        return None
    return tuple(":" if slot.fullmatch(part) else part for part in parts)


def matched_path(server: tuple[str, ...], client: tuple[str, ...]) -> bool:
    return len(server) == len(client) and all(
        expected == ":" or expected == actual
        for expected, actual in zip(server, client, strict=True)
    )


def python_routes(source: str) -> dict[int, tuple[str, tuple[str, ...]]]:
    try:
        body = ast.parse(source).body
    except (SyntaxError, RecursionError, ValueError):
        return {}
    prefixes: dict[str, str] = {}
    for node in body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "APIRouter"
        ):
            for kw in node.value.keywords:
                if kw.arg == "prefix" and isinstance(kw.value, ast.Constant):
                    if isinstance(kw.value.value, str) and path_shape(kw.value.value, server=True):
                        prefixes[node.targets[0].id] = kw.value.value.rstrip("/")
    out = {}
    for node in body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        registered = []
        for dec in node.decorator_list:
            if (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in ROUTE_LABEL
                and isinstance(dec.func.value, ast.Name)
                and dec.func.value.id in prefixes
                and dec.args
                and isinstance(dec.args[0], ast.Constant)
                and isinstance(dec.args[0].value, str)
                and (dec.args[0].value == "" or dec.args[0].value.startswith("/"))
            ):
                if shape := path_shape(
                    prefixes[dec.func.value.id] + dec.args[0].value, server=True
                ):
                    registered.append((dec.func.attr, shape))
        if len(registered) == 1:
            out[node.lineno] = registered[0]
    return out


def _walk(root: Node) -> Iterator[Node]:
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def screen_calls(source: str) -> Iterator[tuple[str, tuple[str, ...], int, int, str]]:
    root = Parser(GRAMMARS[Language.TSX]).parse(source.encode()).root_node
    if root.has_error:
        return
    by_name = defaultdict(list)
    buttons = []
    for node in _walk(root):
        if node.type == "function_declaration":
            name = node.child_by_field_name("name")
            if name and name.text:
                by_name[name.text.decode()].append(node)
        elif node.type in {"jsx_opening_element", "jsx_self_closing_element"}:
            buttons.append(node)
    for tag in buttons:
        text = tag.text.decode() if tag.text else ""
        if not (button := BUTTON.search(text)) or not (identifier := TEST_ID.search(text)):
            continue
        definitions = by_name[button[1]]
        if len(definitions) != 1:
            continue
        calls = [
            (match[1], shape, node.start_point.row + 1)
            for node in _walk(definitions[0])
            if node.type == "call_expression"
            and node.text
            and (match := HTTP.match(node.text.decode()))
            and (shape := path_shape(match[2], server=False))
        ]
        for method, shape, line in calls:
            yield method, shape, tag.start_point.row + 1, line, identifier[1]


def tracking_assertions(
    source: str, button_id: str, response_ids: set[str]
) -> list[tuple[str, int, int]]:
    # Same bounded test block, same value read from a locator and later asserted.
    trigger = re.compile(
        r"""await\s+page\.locator\(\s*['"]\[data-testid=["']"""
        + re.escape(button_id)
        + r"""["']\]['"]\s*\)\.click\(\)"""
    )
    results = []
    for start in trigger.finditer(source):
        window = source[start.end() : start.end() + 1800]
        window = re.split(r"(?m)^\s*(?:test\(|\}\);)", window, maxsplit=1)[0]
        read = re.search(rf"const\s+({IDENT})\s*=\s*\(await\s+({IDENT})\.textContent\(\)\)", window)
        if not read:
            continue
        from_locator = re.search(
            rf"""const\s+{re.escape(read[2])}\s*=\s*page\.locator\(['"]"""
            r"""\[data-testid=["']([\w-]+)["']\]['"]\)""",
            window[: read.start()],
        )
        if not from_locator or from_locator[1] not in response_ids:
            continue
        rest = window[read.end() :]
        navigation = re.search(
            r"""await page\.getByRole\('button',\s*\{\s*name:\s*/([a-zA-Z ]{2,48})/i"""
            r"""\s*\}\)\.click\(\)""",
            rest,
        )
        if navigation and re.search(
            rf"await expect\(page\.getByText\({re.escape(read[1])}\)\.first\(\)\)"
            r"\.toBeVisible\(",
            rest[navigation.end() :],
        ):
            reference_line = source.count("\n", 0, start.end() + read.start()) + 1
            track_at = start.end() + read.end() + navigation.start()
            results.append(
                (navigation[1].strip().title(), reference_line, source.count("\n", 0, track_at) + 1)
            )
    return results


def displayed_response_ids(source: str, request_line: int) -> set[str]:
    """Only bind test tracking to a request that supplies the displayed response."""
    lines = source.splitlines()
    if not 1 <= request_line <= len(lines):
        return set()
    bound = re.match(rf"\s*const\s+({IDENT})\s*=\s*await\b", lines[request_line - 1])
    if not bound:
        return set()
    # Stop at the first unrelated statement: the exact next setter must read this result.
    if request_line == len(lines):
        return set()
    written = re.fullmatch(
        rf"\s*({IDENT})\({re.escape(bound[1])}\.{IDENT}\);?\s*",
        lines[request_line],
    )
    if not written:
        return set()
    states = re.findall(
        rf"\bconst\s*\[\s*({IDENT})\s*,\s*{re.escape(written[1])}\s*\]\s*=\s*useState\b",
        source,
    )
    if len(states) != 1:
        return set()
    state = re.escape(states[0])
    return set(
        re.findall(
            rf"""<[A-Za-z][\w.:-]*\b[^<>]{{0,300}}data-testid=["']([\w-]{{1,75}})["']"""
            rf"""[^<>]{{0,200}}>\s*\{{\s*{state}\s*\}}\s*</""",
            source,
        )
    )


def role_dependencies(source: str) -> dict[int, tuple[list[str], int]]:
    """Collect literal roles from explicit local dependency declarations, not paths."""
    try:
        module = ast.parse(source)
    except (SyntaxError, RecursionError, ValueError):
        return {}

    def declaration(node: ast.expr | None):
        if not isinstance(node, ast.Subscript):
            return None
        if not isinstance(node.value, ast.Name) or node.value.id != "Annotated":
            return None
        if not isinstance(node.slice, ast.Tuple):
            return None
        for child in node.slice.elts[1:]:
            if not (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "Depends"
                and len(child.args) == 1
                and not child.keywords
                and isinstance(call := child.args[0], ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "require_roles"
                and 1 <= len(call.args) <= 6
                and not call.keywords
            ):
                continue
            labels = []
            for value in call.args:
                raw = (
                    value.attr
                    if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name)
                    else value.value
                    if isinstance(value, ast.Constant)
                    else None
                )
                if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,40}", raw):
                    return None
                labels.append(raw.replace("_", " ").capitalize())
            return list(dict.fromkeys(labels)), child.lineno
        return None

    aliases = {
        node.targets[0].id: role
        for node in module.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and (role := declaration(node.value))
    }
    out = {}
    for node in module.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        matched = [
            role
            for argument in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
            if (
                role := aliases.get(argument.annotation.id)
                if isinstance(argument.annotation, ast.Name)
                else declaration(argument.annotation)
            )
        ]
        if len(matched) == 1:
            out[node.lineno] = matched[0]
    return out


def preparation_steps(source: str, button_id: str) -> list[dict]:
    """Recover visible stages from the same Playwright test, not from comments."""
    marker = re.compile(
        r"""await\s+page\.locator\(\s*['"]\[data-testid=["']"""
        + re.escape(button_id)
        + r"""["']\]['"]\s*\)\.click\(\)"""
    )
    matches = list(marker.finditer(source))
    if len(matches) != 1:
        return []
    click = matches[0]
    test_headers = list(re.finditer(r"(?m)^\s*test\(", source[: click.start()]))
    if not test_headers:
        return []
    start = test_headers[-1].start()
    window = source[start : click.start()]
    if len(window) > 4500:
        return []
    pages = list(re.finditer(r"""await page\.goto\(['"](/[A-Za-z0-9/_-]+)['"]\)""", window))
    if len(pages) != 1:
        return []
    page = pages[0]
    steps = [
        {
            "title": "Open the starting screen",
            "line": source.count("\n", 0, start + page.start()) + 1,
        }
    ]
    after_nav = window[page.end() :]
    stages = list(
        re.finditer(
            r"""await expect\(page\.locator\(['"]\[data-testid=["'][\w-]+["']\]['"]\)\)"""
            r"""\.toHaveAttribute\(['"]data-step['"],\s*['"]([\w-]+)['"]\)""",
            after_nav,
        )
    )
    helpers = list(
        re.finditer(
            r"(?m)^\s*await\s+((?:fill|pass)[A-Z]\w{1,50})\(page\);",
            after_nav,
        )
    )
    order = sorted([*stages, *helpers], key=lambda match: match.start())
    for match in order[:9]:
        label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", match[1]).replace("_", " ")
        steps.append(
            {
                "title": label.capitalize(),
                "line": source.count("\n", 0, start + page.end() + match.start()) + 1,
            }
        )
    return steps if len(steps) > 1 else []


def terminal_preview(source: str) -> dict | None:
    """Describe literal argparse declarations; never execute repository commands."""
    try:
        body = ast.parse(source).body
    except (SyntaxError, RecursionError, ValueError):
        return None

    def receiver(call: ast.Call, method: str, named: str | None = None) -> bool:
        return (
            isinstance(call.func, ast.Attribute)
            and call.func.attr == method
            and isinstance(call.func.value, ast.Name)
            and (named is None or call.func.value.id == named)
        )

    def target_call(node: ast.stmt) -> tuple[str, ast.Call] | None:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Call)
        ):
            return node.targets[0].id, node.value
        return None

    def literal(node: ast.expr) -> str:
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""

    partial_names = {
        alias.asname or alias.name
        for node in body
        if isinstance(node, ast.ImportFrom) and node.module == "functools" and node.level == 0
        for alias in node.names
        if alias.name == "partial"
    }
    for fn in body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        parsers = {}
        groups = set()
        option_groups = {}
        factories: dict[str, tuple[str, int]] = {}
        cli = None
        for child in fn.body:
            assignment = target_call(child)
            if assignment:
                variable, call = assignment
                is_constructor = receiver(call, "ArgumentParser", "argparse")
                source_line = call.lineno
                description = next(
                    (literal(kw.value) for kw in call.keywords if kw.arg == "description"), ""
                )[:160]
                if (
                    isinstance(call.func, ast.Name)
                    and call.func.id in partial_names
                    and call.args
                    and isinstance(arg := call.args[0], ast.Attribute)
                    and arg.attr == "ArgumentParser"
                    and isinstance(arg.value, ast.Name)
                    and arg.value.id == "argparse"
                ):
                    factories[variable] = (description, source_line)
                elif isinstance(call.func, ast.Name) and call.func.id in factories:
                    description, source_line = factories[call.func.id]
                    is_constructor = True
                else:
                    factories.pop(variable, None)
                if is_constructor:
                    if cli:
                        return None  # Multiple parsers: no single command model is established.
                    cli = (variable, description, source_line)
                    parsers[variable] = {"name": "", "line": source_line, "args": []}
                elif receiver(call, "add_argument_group") and call.func.value.id in parsers:
                    option_groups[variable] = call.func.value.id
                elif cli and receiver(call, "add_subparsers", cli[0]):
                    groups.add(variable)
                elif (
                    receiver(call, "add_parser")
                    and call.func.value.id in groups
                    and call.args
                    and re.fullmatch(r"[\w-]{1,32}", command := literal(call.args[0]))
                ):
                    parsers[variable] = {"name": command, "line": call.lineno, "args": []}
            if (
                isinstance(child, ast.Expr)
                and isinstance(call := child.value, ast.Call)
                and receiver(call, "add_argument")
                and (
                    parser := parsers.get(option_groups.get(call.func.value.id, call.func.value.id))
                )
                is not None
                and 0 < len(call.args) <= 3
            ):
                names = [literal(value) for value in call.args]
                if all(re.fullmatch(r"-{0,2}[A-Za-z0-9][\w-]{0,35}", name) for name in names):
                    parser["args"].append(" / ".join(names))
        if cli:
            choices = [value for key, value in parsers.items() if key != cli[0]]
            if choices or parsers[cli[0]]["args"]:
                return {
                    "description": cli[1],
                    "line": cli[2],
                    "commands": (choices or [parsers[cli[0]]])[:8],
                }
    return None


def string_previews(source: str) -> list[dict]:
    """Only show a sample for an explicit .strip().lower() return."""
    try:
        body = ast.parse(source).body
    except (SyntaxError, RecursionError, ValueError):
        return []
    results = []
    for fn in body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        returns = [node for node in fn.body if isinstance(node, ast.Return)]
        if len(returns) != 1:
            continue
        node = returns[0]
        concrete = ast.get_source_segment(source, node.value) if node.value else None
        if concrete and re.fullmatch(r"[A-Za-z_]\w*\.strip\(\)\.lower\(\)", concrete):
            results.append({"name": fn.name.replace("_", " "), "line": node.lineno})
    return results


def screen_routes(source: str) -> list[dict]:
    """Describe static React Router declarations, not runtime access permissions."""
    if not re.search(r"""from\s*['"]react-router-dom['"]""", source):
        return []
    root = Parser(GRAMMARS[Language.TSX]).parse(source.encode()).root_node
    if root.has_error:
        return []

    def opening(node: Node) -> Node:
        return node.child_by_field_name("open_tag") or node

    def value(node: Node | None) -> str:
        return node.text.decode() if node is not None and node.text else ""

    def name(node: Node) -> str:
        return value(opening(node).child_by_field_name("name"))

    def attributes(node: Node) -> dict[str, Node | None]:
        return {
            value(attr.named_children[0]): (
                attr.named_children[1] if len(attr.named_children) == 2 else None
            )
            for attr in opening(node).named_children
            if attr.type == "jsx_attribute" and attr.named_children
        }

    def expression(attr: Node | None) -> Node | None:
        if attr is None or attr.type != "jsx_expression" or len(attr.named_children) != 1:
            return None
        return attr.named_children[0]

    def jsx_children(node: Node) -> list[Node]:
        return [
            child
            for child in node.named_children
            if child.type in {"jsx_self_closing_element", "jsx_element"}
        ]

    def literal(node: Node | None) -> str | None:
        if node is None or node.type != "string":
            return None
        text = value(node)
        return text[1:-1] if len(text) >= 2 and "\\" not in text else None

    def discover(node: Node, parent: str, accepted: set[str] | None) -> None:
        if name(node) != "Route" or len(result) >= 80:
            return
        attrs = attributes(node)
        component = expression(attrs.get("element"))
        segment = literal(attrs.get("path"))
        if segment is None and "index" not in attrs:
            return
        if component is None or component.type not in {"jsx_element", "jsx_self_closing_element"}:
            return
        segment = segment or ""
        if not re.fullmatch(r"[/A-Za-z0-9_*.:-]{0,120}", segment):
            return
        path = segment if segment.startswith("/") else f"{parent.rstrip('/')}/{segment}"
        path = path.rstrip("/") or "/"
        guard = accepted
        line = node.start_point.row + 1
        if name(component) == "RequireRole":
            items = expression(attributes(component).get("roles"))
            if items is None or items.type != "array":
                return
            raw = [literal(item) for item in items.named_children]
            if not raw or not all(
                x and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,40}", x) for x in raw
            ):
                return
            roles = {x.replace("_", " ").capitalize() for x in raw if x is not None}
            guard = roles if guard is None else roles & guard
            if not guard:
                return
            children = jsx_children(component)
            if len(children) != 1:
                return
            component = children[0]
        screen = name(component)
        if not re.fullmatch(IDENT, screen) or not screen[0].isupper():
            return
        children = [child for child in jsx_children(node) if name(child) == "Route"]
        if not children and segment != "*":
            title = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", screen)
            title = re.sub(r" (?:Page|Route|Routes)$", "", title)
            result.append(
                {"roles": sorted(guard or ()), "line": line, "title": title, "route": path}
            )
        for child in children:
            discover(child, path, guard)

    result: list[dict] = []
    for node in _walk(root):
        if node.type == "jsx_element" and name(node) == "Routes":
            for child in jsx_children(node):
                discover(child, "", None)
    return result
