"""Bounded teaching artifacts derived from retained revision evidence."""

import ast
import json
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FilterEdition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision_id: UUID
    evidence_id: str
    line: int = Field(ge=1)
    keep_true: bool


class FilterExperience(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["filter_reversal"] = "filter_reversal"
    behavior_basis: Literal["source_established"] = "source_established"
    collection: str
    field: str
    before: FilterEdition
    after: FilterEdition


class TeachingCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    side: Literal["before", "after"]
    version_id: UUID
    path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    content: str
    partial: Literal[False] = False


class FilterLesson(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    subject_kind: Literal["change"] = "change"
    subject_id: str
    project_id: UUID
    evidence_digest: str
    capability_id: str | None
    title: str
    evidence: tuple[TeachingCitation, TeachingCitation]
    experience: FilterExperience
    depths: dict[Literal["simple", "detailed", "technical"], tuple[str, str, str]]
    check: Literal["predict_boolean"] | None = "predict_boolean"
    limitations: tuple[str, ...] = (
        "This models Boolean values at the filter. "
        "Missing fields and surrounding behavior are outside the exercise.",
    )


def _predicate(source: str, line: int) -> tuple[str, str, bool] | None:
    try:
        module = ast.parse(source)
    except (SyntaxError, RecursionError):
        return None
    for statement in ast.walk(module):
        if not isinstance(statement, ast.Return) or statement.lineno != line:
            continue
        expression = statement.value
        if (
            not isinstance(expression, ast.ListComp)
            or statement.end_lineno != line
            or len(expression.generators) != 1
        ):
            return None
        generator = expression.generators[0]
        if (
            generator.is_async
            or len(generator.ifs) != 1
            or not isinstance(expression.elt, ast.Name)
            or not isinstance(generator.target, ast.Name)
            or expression.elt.id != generator.target.id
            or not isinstance(generator.iter, ast.Name)
        ):
            return None
        condition = generator.ifs[0]
        negated = isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not)
        lookup = condition.operand if negated else condition
        if (
            isinstance(lookup, ast.Subscript)
            and isinstance(lookup.value, ast.Name)
            and lookup.value.id == generator.target.id
            and isinstance(lookup.slice, ast.Constant)
            and isinstance(lookup.slice.value, str)
            and lookup.slice.value.isidentifier()
            and len(lookup.slice.value) <= 60
        ):
            return generator.iter.id, lookup.slice.value, not negated
    return None


def filter_lesson(project_id, baseline_id, target_id, group, old, new) -> dict | None:
    """Teach a single predicate reversal, with the exact changed line on both sides."""
    for path, patch in group["diffs"].items():
        if not path.endswith(".py") or patch["truncated"] or path not in old or path not in new:
            continue
        before = old[path].text.splitlines()
        after = new[path].text.splitlines()
        if len(before) != len(after):
            continue
        changed = [i for i, (a, b) in enumerate(zip(before, after, strict=True), 1) if a != b]
        if len(changed) != 1:
            continue
        line = changed[0]
        earlier = _predicate(old[path].text, line)
        current = _predicate(new[path].text, line)
        if earlier is None or current is None or earlier[:2] != current[:2] or earlier == current:
            continue
        evidence = []
        for side, revision, source in (
            ("before", baseline_id, before),
            ("after", target_id, after),
        ):
            match = next(
                (
                    item
                    for item in group["evidence"]
                    if item["side"] == side
                    and item["path"] == path
                    and item["version_id"] == str(revision)
                    and not item["partial"]
                    and item["start_line"] <= line <= item["end_line"]
                    and item["content"]
                    == "\n".join(source[item["start_line"] - 1 : item["end_line"]])
                ),
                None,
            )
            if match is None:
                break
            evidence.append(match)
        if len(evidence) != 2:
            continue
        digest = sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
        capabilities = {
            item["id"] for item in group.get("capabilities", []) if item["side"] == "after"
        }
        return FilterLesson(
            project_id=project_id,
            subject_id=group["id"],
            evidence_digest=digest,
            capability_id=next(iter(capabilities)) if len(capabilities) == 1 else None,
            title=f"How the {current[1].replace('_', ' ')} filter changes what you keep",
            evidence=evidence,
            depths={
                "simple": (
                    "Start with a list of entries. Each carries a value to check.",
                    "Think of sorting entries into two piles. The rule chooses which pile to keep.",
                    "The list that comes back contains only entries that met the rule.",
                ),
                "detailed": (
                    f"The function reads each item in {current[0]}.",
                    f"A predicate is a test. This one reads {current[1]} for each entry.",
                    "A list comprehension creates a list of matching entries in order.",
                ),
                "technical": (
                    f"The list comprehension iterates over {current[0]}.",
                    f"The predicate tests the truth value of the {current[1]} subscript.",
                    "The expression returns the original qualifying items in a new list.",
                ),
            },
            experience=FilterExperience(
                collection=current[0],
                field=current[1],
                before=FilterEdition(
                    revision_id=baseline_id,
                    evidence_id=evidence[0]["id"],
                    line=line,
                    keep_true=earlier[2],
                ),
                after=FilterEdition(
                    revision_id=target_id,
                    evidence_id=evidence[1]["id"],
                    line=line,
                    keep_true=current[2],
                ),
            ),
        ).model_dump(mode="json")
    return None
