"""Small, conservative simulations of early exits in indexed Python source."""

import ast
import re
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.experience.visual_entrypoints import (
    displayed_response_ids,
    matched_path,
    preparation_steps,
    python_routes,
    role_dependencies,
    screen_calls,
    screen_routes,
    string_previews,
    terminal_preview,
    tracking_assertions,
)
from app.repositories.models import SourceFile

MAX_FILES = 160
MAX_FILE_CHARS = 98_304
MAX_EXAMPLES = 24


def _label(name: str) -> str:
    return name.replace("_", " ").strip().capitalize()


def _message(node: ast.Raise) -> str | None:
    call = node.exc
    if not isinstance(call, ast.Call):
        return None
    if isinstance(call.func, ast.Name) and call.func.id in {"fail", "HTTPException"}:
        values = call.args[2:3] if call.func.id == "fail" else []
        keys = {"detail"}
    else:
        values = call.args[:1]
        keys = {"message", "message_en"}
    for value in [*(kw.value for kw in call.keywords if kw.arg in keys), *values]:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            text = " ".join(value.value.split())
            if 0 < len(text) <= 180:
                return text
    return None


def _choices(test: ast.expr) -> tuple[str, str] | None:
    if isinstance(test, ast.Name) and not test.id.startswith("_"):
        return "The condition is met", "The condition is not met"
    if (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and len(test.ops) == 1
        and isinstance(test.ops[0], (ast.Is, ast.IsNot))
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value is None
    ):
        label = _label(test.left.id)
        a, b = f"No {label.lower()} is available", f"{label} is available"
        return (a, b) if isinstance(test.ops[0], ast.Is) else (b, a)
    return None


def _status_label(predicate: ast.expr) -> str | None:
    # Only translate a plain equality against a status constant. Do not guess what
    # the status means or how the application reached it.
    if (
        isinstance(predicate, ast.Compare)
        and isinstance(predicate.left, ast.Attribute)
        and re.search(r"(?:^|_)status$", predicate.left.attr)
        and len(predicate.ops) == 1
        and isinstance(predicate.ops[0], ast.Eq)
        and isinstance(predicate.comparators[0], ast.Constant)
        and isinstance(value := predicate.comparators[0].value, str)
        and re.fullmatch(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+){0,5}", value)
        and len(value) <= 45
    ):
        return _label(value)
    return None


def _local_setup(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    )


def _checkpoint(body: list[ast.stmt], index: int, path: str) -> dict | None:
    # Observe only the first non-setup statement; do not skip another gate or call.
    for node in body[index : index + 3]:
        if _local_setup(node):
            continue
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Name):
            title = "Gives the result back"
            text = f"The program gives back the {_label(node.value.id).lower()}."
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Attribute)
            and node.targets[0].attr == "status"
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "value"
            and isinstance(node.value.value, ast.Attribute)
            and isinstance(node.value.value.value, ast.Name)
            and re.fullmatch(r"[A-Z][A-Z0-9_]{0,44}", node.value.value.attr)
        ):
            title = f"Next status: {_label(node.value.value.attr)}"
            text = "The code sets this status here. Later processing is not shown in this example."
        else:
            return None
        return {
            "title": title,
            "text": text,
            "source": {"path": path, "line": node.lineno},
        }
    return None


def _link_checks(fn: ast.FunctionDef | ast.AsyncFunctionDef, path: str, checks: list[dict]):
    groups: list[list[dict]] = []
    for check in checks:
        if not groups or not all(
            _local_setup(node) for node in fn.body[groups[-1][-1]["_index"] + 1 : check["_index"]]
        ):
            groups.append([])
        groups[-1].append(check)
    for group in groups:
        end = _checkpoint(fn.body, group[-1]["_index"] + 1, path)
        if (len(group) < 2 and not end) or len(group) > 6:
            continue
        route = group[0]["_is_route"]
        ordered = [check["id"] for check in group]
        for check in group:
            check["journey"] = {
                "id": ordered[0],
                "title": _label(fn.name),
                "steps": ordered,
                "end": end,
                "handler": route,
            }


def examples_in_python(path: str, text: str) -> list[dict]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, RecursionError, ValueError):
        return []
    examples = []
    # Only direct siblings in a function qualify. Do not infer anything across a loop,
    # try block, nested condition, or an else branch from a partial match.
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or fn.name.startswith("_"):
            continue
        checks: list[dict] = []
        is_route = any(
            isinstance(dec, ast.Call)
            and isinstance(dec.func, ast.Attribute)
            and dec.func.attr in {"get", "post", "put", "patch", "delete"}
            for dec in fn.decorator_list
        )
        for index, (current, following) in enumerate(zip(fn.body, fn.body[1:], strict=False)):
            if (
                not isinstance(current, ast.If)
                or current.orelse
                or len(current.body) != 1
                or not isinstance(raised := current.body[0], ast.Raise)
            ):
                continue
            choices, message = _choices(current.test), _message(raised)
            if not choices or not message:
                continue
            presentation = None
            code = ast.get_source_segment(text, current.test)
            title = "What happens when this check is met?"
            picker_title = _label(fn.name)
            description = "Try both possibilities and see which path the program takes."
            if isinstance(current.test, ast.Compare) and isinstance(current.test.left, ast.Name):
                item = _label(current.test.left.id).lower()
                title = f"What if no {item} is available?"
                description = "Try with and without a result. Does the program continue?"
            if isinstance(current.test, ast.Name) and index:
                previous = fn.body[index - 1]
                if (
                    isinstance(previous, ast.Assign)
                    and len(previous.targets) == 1
                    and isinstance(previous.targets[0], ast.Name)
                    and previous.targets[0].id == current.test.id
                    and isinstance(previous.value, ast.ListComp)
                    and len(previous.value.generators) == 1
                    and len(previous.value.generators[0].ifs) == 1
                ):
                    expression = previous.value.generators[0].ifs[0]
                    predicate = ast.get_source_segment(text, expression)
                    if predicate and len(predicate) <= 90:
                        choices = ("At least one item matches", "No items match")
                        description = "Try a list with a matching item and one with none."
                        code = predicate
                        if status := _status_label(expression):
                            title = f"What if an item is marked “{status}”?"
                            picker_title = f"{picker_title}: {status}"
                            description = (
                                "Try a list with one item in that state and one with none."
                            )
                            choices = (
                                f"At least one is marked “{status}”",
                                f"None are marked “{status}”",
                            )
                            if (
                                isinstance(expression, ast.Compare)
                                and isinstance(expression.left, ast.Attribute)
                                and expression.left.attr == "verify_status"
                                and status.lower() == "needs retake"
                                and "photograph" in message.lower()
                            ):
                                presentation = "document-retake"
                                title = "Check the document photo"
                                choices = (
                                    "Photo flagged for retake",
                                    "No photo flagged for retake",
                                )
            if not code or len(code) > 90:
                continue
            if isinstance(following, ast.Return) and isinstance(following.value, ast.Name):
                outcome = "Gives the result back"
                continuation = f"The program gives back the {_label(following.value.id).lower()}."
            else:
                outcome = "Moves to the next step"
                continuation = (
                    "This check doesn’t stop the program. "
                    "It can still encounter other checks later."
                )
            checks.append(
                {
                    "id": f"{path}:{current.lineno}",
                    "title": title,
                    **({"presentation": presentation} if presentation else {}),
                    "pickerTitle": picker_title,
                    "condition": code,
                    "introduction": description,
                    "_is_route": is_route,
                    "_index": index,
                    "screen": "Try it yourself",
                    "object": "What are we starting with?",
                    "action": "See what happens",
                    "note": "This shows what happens at one check, not how the whole feature ends.",
                    "cases": [
                        {
                            "id": "error",
                            "choice": choices[0],
                            "visual": "stop",
                            "outcome": "This step reports a problem",
                            "explanation": message,
                            "source": {
                                "path": path,
                                "line": current.lineno,
                                "label": "Open the error check",
                            },
                        },
                        {
                            "id": "continue",
                            "choice": choices[1],
                            "visual": "continue",
                            "outcome": outcome,
                            "explanation": continuation,
                            "source": {
                                "path": path,
                                "line": following.lineno,
                                "label": "Open the next line",
                            },
                        },
                    ],
                }
            )
        _link_checks(fn, path, checks)
        for check in checks:
            check["_function_line"] = fn.lineno
        examples.extend(checks)
    return examples


def _join_screen_evidence(
    db: Session, version_id: UUID, examples: list[dict], routes: dict, overview: dict | None
):
    paths = db.execute(
        select(SourceFile.path, SourceFile.text)
        .where(
            SourceFile.version_id == version_id,
            SourceFile.language.in_(("typescript", "tsx", "javascript", "jsx")),
            func.length(SourceFile.text) <= MAX_FILE_CHARS,
        )
        .order_by(SourceFile.path)
        .limit(MAX_FILES)
    ).all()
    if overview is not None:
        overview["screens"] = [
            {**screen, "path": path}
            for path, source in paths
            if path.endswith((".tsx", ".jsx"))
            and "<Routes" in source
            and not any(part in {"tests", "test", "fixtures"} for part in path.split("/"))
            for screen in screen_routes(source)
        ][:100]
    source_by_path = dict(paths)
    screens = [
        (path, call)
        for path, source in paths
        if path.endswith(".tsx") and "onClick" in source and "data-testid" in source
        for call in screen_calls(source)
    ]
    for example in examples:
        journey = example.get("journey")
        if not journey or not journey["handler"]:
            continue
        target = routes.get((example["cases"][0]["source"]["path"], example["_function_line"]))
        if not target:
            continue
        method, route = target
        if sum(candidate == target for candidate in routes.values()) != 1:
            continue
        matches = [
            (path, click_line, request_line, selector)
            for path, (verb, shape, click_line, request_line, selector) in screens
            if method == verb and matched_path(route, shape)
        ]
        if len(matches) != 1:
            continue
        path, click_line, request_line, selector = matches[0]
        verb = (
            "Open"
            if method == "get"
            else {
                "post": "Submit",
                "patch": "Update",
                "put": "Save",
                "delete": "Delete",
            }[method]
        )
        entry = {
            "title": f"{verb} from the screen",
            "path": path,
            "line": click_line,
            "requestLine": request_line,
        }
        journey["entry"] = entry
        response_ids = displayed_response_ids(source_by_path[path], request_line)
        if not response_ids:
            continue
        tracks = [
            (file, trace)
            for file, source in paths
            if file.endswith((".spec.ts", ".spec.tsx"))
            for trace in tracking_assertions(source, selector, response_ids)
        ]
        if len(tracks) == 1:
            file, (menu, reference, lookup) = tracks[0]
            if prep := preparation_steps(source_by_path[file], selector):
                journey["preparation"] = [{**step, "path": file} for step in prep]
            journey["tracking"] = {
                "title": menu,
                "path": file,
                "line": lookup,
                "referenceLine": reference,
            }


def indexed_decisions(db: Session, version_id: UUID, overview: dict | None = None) -> list[dict]:
    candidates = db.execute(
        select(SourceFile.path, SourceFile.text)
        .where(
            SourceFile.version_id == version_id,
            SourceFile.language == "python",
            func.length(SourceFile.text) <= MAX_FILE_CHARS,
        )
        .order_by(SourceFile.path)
        .limit(MAX_FILES)
    )
    examples = []
    routes = {}
    declared = []
    terminals = []
    helpers = []
    for path, source in candidates:
        if any(
            part in {"tests", "test", "fixtures", "migrations", "alembic"}
            for part in path.split("/")
        ):
            continue
        if path.rsplit("/", 1)[-1].startswith("test_"):
            continue
        file_routes = python_routes(source)
        file_roles = role_dependencies(source) if file_routes else {}
        if overview is not None:
            if len(helpers) < 4 and ".strip().lower()" in source:
                helpers.extend({**item, "path": path} for item in string_previews(source))
            if (
                len(terminals) < 4
                and "ArgumentParser" in source
                and (cli := terminal_preview(source))
            ):
                terminals.append({**cli, "path": path})
            for line, (method, shape) in file_routes.items():
                if role := file_roles.get(line):
                    declared.append(
                        {
                            "roles": role[0],
                            "roleLine": role[1],
                            "path": path,
                            "line": line,
                            "method": method.upper(),
                            "route": "/" + "/".join("{value}" if x == ":" else x for x in shape),
                        }
                    )
        for example in examples_in_python(path, source):
            if (journey := example.get("journey")) and journey["handler"]:
                if role := file_roles.get(example["_function_line"]):
                    journey["roles"] = {"labels": role[0], "path": path, "line": role[1]}
            examples.append(example)
        routes.update({(path, line): route for line, route in file_routes.items()})
    examples.sort(key=lambda item: not item["_is_route"])
    selected = examples[:MAX_EXAMPLES]
    if overview is not None:
        overview.update(roles=declared[:120], terminals=terminals, helpers=helpers[:4])
    _join_screen_evidence(db, version_id, selected, routes, overview)
    return [
        {key: value for key, value in example.items() if not key.startswith("_")}
        for example in selected
    ]
