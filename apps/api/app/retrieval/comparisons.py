"""Evaluate an allowlisted subset of cited JS string predicates, without running repo code."""

import re
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS
from app.retrieval.search import Excerpt

Step = Literal["lowercase", "strip"]
Example = Annotated[
    str, StringConstraints(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9 _.-]+$")
]
MAX_PREDICATES = 12

GUIDANCE = (
    " The payload may include statically recognized string predicates. When a question part "
    "asks if two concrete example strings match one of these predicates, use exactly one claim "
    'for that part with a comparison object: {"candidate":"P1","part":1,'
    '"left":"original left input string","right":"original right input string"}. '
    "Parts are one-based; use the exact raw values as they occur in that part, in the order "
    "required by the predicate. Cite its evidence label. The server computes and displays the "
    "answer to that comparison. Do not also write a separate claim guessing its outcome. "
    "Use ordinary claims for other questions. Do not claim this proves runtime rendering."
)


class ExampleComparison(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    candidate: Annotated[str, StringConstraints(pattern=r"^P[1-9][0-9]?$")]
    part: int = Field(ge=1, le=3)
    left: Example
    right: Example


@dataclass(frozen=True)
class Predicate:
    evidence: str
    line: int
    operator: Literal["equals", "contains"]
    left: tuple[Step, ...]
    right: tuple[Step, ...]

    def put(self, identifier: str) -> dict:
        return {
            "id": identifier,
            "evidence": self.evidence,
            "line": self.line,
            "operator": self.operator,
            "left_steps": self.left,
            "right_steps": self.right,
        }

    def explain(self, example: ExampleComparison, question: str) -> str | None:
        # Require each exact input in the same question part, not substrings of longer identifiers.
        for operand in (example.left, example.right):
            if not re.search(rf"(?<![\w.-]){re.escape(operand)}(?![\w.-])", question):
                return None
        left = _apply(example.left, self.left)
        right = _apply(example.right, self.right)
        matches = left == right if self.operator == "equals" else right in left
        verdict = "Yes, they match" if matches else "No, they do not match"
        comparison = (
            "checks exact equality" if self.operator == "equals" else "checks substring containment"
        )
        return (
            f"{verdict}: `{example.left}` → `{left}` and `{example.right}` → `{right}`; "
            f"the cited predicate {comparison}."
        )


def _apply(value: str, steps: tuple[Step, ...]) -> str:
    for step in steps:
        value = value.lower() if step == "lowercase" else re.sub(r"[^a-z0-9]", "", value)
    return value


def _text(node: Node | None) -> bytes:
    return (node.text or b"") if node is not None else b""


def _call(node: Node) -> tuple[Node, bytes, list[Node]] | None:
    if node.type != "call_expression" or node.has_error:
        return None
    function = node.child_by_field_name("function")
    args = node.child_by_field_name("arguments")
    if function is None or args is None or function.type != "member_expression":
        return None
    if any(child.type == "optional_chain" for child in (*node.children, *function.children)):
        return None
    obj = function.child_by_field_name("object")
    if obj is None:
        return None
    return (
        obj,
        _text(function.child_by_field_name("property")),
        [arg for arg in args.named_children if arg.type != "comment"],
    )


def _binding(node: Node) -> Node | None:
    name = _text(node)
    block = node.parent
    while block is not None:
        if block.type in {"statement_block", "program"}:
            if any(
                child.type in {"function_declaration", "class_declaration"}
                and _text(child.child_by_field_name("name")) == name
                for child in block.named_children
            ):
                return None
            bindings = [
                declaration
                for statement in block.named_children
                if statement.type in {"lexical_declaration", "variable_declaration"}
                for declaration in statement.named_children
                if _text(declaration.child_by_field_name("name")) == name
            ]
            if bindings:
                if (
                    len(bindings) != 1
                    or bindings[0].end_byte >= node.start_byte
                    or not bindings[0].parent
                    or bindings[0].parent.children[0].type != "const"
                ):
                    return None
                return bindings[0].child_by_field_name("value")
        if block.type in {"arrow_function", "function_declaration", "function_expression"}:
            parameter = block.child_by_field_name("parameters") or block.child_by_field_name(
                "parameter"
            )
            if parameter and re.search(
                rb"(?<![\w$])" + re.escape(name) + rb"(?![\w$])", _text(parameter)
            ):
                return None
        block = block.parent
    return None


def _steps(node: Node | None, depth: int = 0) -> tuple[Step, ...] | None:
    if node is None or node.has_error or depth > 5:
        return None
    if node.type == "identifier":
        return _steps(_binding(node), depth + 1)
    if node.type == "member_expression":
        # Treat leaf properties as the input strings. No calls/indexing/optional access.
        if re.fullmatch(rb"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+", _text(node)):
            return ()
        return None
    if node.type == "call_expression":
        function = node.child_by_field_name("function")
        args = node.child_by_field_name("arguments")
        if _text(function) == b"String" and args and len(args.named_children) == 1:
            return _steps(args.named_children[0], depth + 1)
    if call := _call(node):
        receiver, method, args = call
        prefix = _steps(receiver, depth + 1)
        if prefix is not None and method == b"toLowerCase" and not args:
            return (*prefix, "lowercase")
        if (
            prefix is not None
            and method == b"replace"
            and len(args) == 2
            and _text(args[0]) == b"/[^a-z0-9]/g"
            and _text(args[1]) in {b"''", b'""'}
        ):
            return (*prefix, "strip")
    return None


def predicates(evidence: list[dict], chosen: dict) -> dict[str, Predicate]:
    """Only recognize actual comparison syntax from the evidence shown to the model."""
    matches = {}
    for item in evidence:
        excerpt: Excerpt = chosen[item["id"]]
        try:
            grammar = GRAMMARS.get(Language(excerpt.language))
        except ValueError:
            continue
        if grammar is None:
            continue
        root = Parser(grammar).parse(excerpt.text.encode()).root_node
        stack = [root]
        while stack:
            node = stack.pop()
            stack.extend(reversed(node.named_children))
            if node.has_error:
                continue
            op: Literal["equals", "contains"]
            if (
                node.type == "binary_expression"
                and _text(node.child_by_field_name("operator")) == b"==="
            ):
                op = "equals"
                left_node, right_node = (
                    node.child_by_field_name("left"),
                    node.child_by_field_name("right"),
                )
            elif (call := _call(node)) and call[1] == b"includes" and len(call[2]) == 1:
                op = "contains"
                left_node, right_node = call[0], call[2][0]
            else:
                continue
            left, right = _steps(left_node), _steps(right_node)
            if left is None or right is None or (op == "contains" and not left):
                continue
            identifier = f"P{len(matches) + 1}"
            matches[identifier] = Predicate(
                item["id"], excerpt.start_line + node.start_point.row, op, left, right
            )
            if len(matches) == MAX_PREDICATES:
                return matches
    return matches
