"""Small, local evidence budgets for explicitly separate questions."""

import re
from collections.abc import Sequence

from app.retrieval.index import query_terms
from app.retrieval.search import Excerpt

MAX_QUESTION_PARTS = 3
MAX_EVIDENCE = 8
CONTEXT_CHARACTERS = 10_000
BOUNDARY = re.compile(r"`+[^`\n]+`+|\?(?=\s|$)")


def multipart_questions(question: str) -> list[str]:
    """Keep separately punctuated questions, not trailing instructions or code operators."""
    parts = []
    start = 0
    for boundary in BOUNDARY.finditer(question):
        if boundary[0] != "?":
            continue
        part = question[start : boundary.end()].strip()
        start = boundary.end()
        if len(query_terms(part)) >= 3 and part not in parts:
            parts.append(part)
            if len(parts) == MAX_QUESTION_PARTS:
                break
    return parts if len(parts) >= 2 else []


def excerpt_context_size(item: Excerpt) -> int:
    return len(item.text) + len(item.path) + 100


def cover_question_parts(
    full: Sequence[Excerpt], parts: Sequence[Sequence[Excerpt]]
) -> list[Excerpt]:
    """Give each supported question room before filling from the combined search."""
    if sum(bool(group) for group in parts) < 2:
        return list(full)
    # Single-term symbol mentions can dominate normal search (e.g. "classes"
    # inside "Add Classes"). Clause-local lexical scores are more specific here.
    per_part = (MAX_EVIDENCE - 2) // len(parts)
    part_budget = (CONTEXT_CHARACTERS * 9 // 10) // len(parts)
    packed = []
    for group in parts:
        remaining = part_budget
        selected = {}
        for item in sorted(group, key=lambda item: -item.score):
            location = (item.path, item.start_line, item.end_line)
            cost = excerpt_context_size(item)
            if location in selected or cost > remaining:
                continue
            remaining -= cost
            selected[location] = item
            if len(selected) == per_part:
                break
        packed.append(list(selected.values()))
    evidence: dict[tuple[str, int, int], Excerpt] = {}
    for index in range(per_part):
        for group in packed:
            if index < len(group):
                item = group[index]
                evidence.setdefault((item.path, item.start_line, item.end_line), item)
    for item in full:
        if len(evidence) >= MAX_EVIDENCE:
            break
        evidence.setdefault((item.path, item.start_line, item.end_line), item)
    return list(evidence.values())
