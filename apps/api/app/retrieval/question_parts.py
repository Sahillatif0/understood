"""Small, local evidence budgets for explicitly separate questions."""

import re
from collections.abc import Sequence

from app.retrieval.index import query_terms
from app.retrieval.search import Excerpt

MAX_QUESTION_PARTS = 3
MAX_EVIDENCE = 8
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


def cover_question_parts(
    full: Sequence[Excerpt], parts: Sequence[Sequence[Excerpt]]
) -> list[Excerpt]:
    """Give each supported question room before filling from the combined search."""
    if sum(bool(group) for group in parts) < 2:
        return list(full)
    # Single-term symbol mentions can dominate normal search (e.g. "classes"
    # inside "Add Classes"). Clause-local lexical scores are more specific here.
    per_part = (MAX_EVIDENCE - 2) // len(parts)
    ranked = [sorted(group, key=lambda item: -item.score)[:per_part] for group in parts]
    evidence: dict[tuple[str, int, int], Excerpt] = {}
    for index in range(per_part):
        for group in ranked:
            if index < len(group):
                item = group[index]
                evidence.setdefault((item.path, item.start_line, item.end_line), item)
    for item in full:
        if len(evidence) >= MAX_EVIDENCE:
            break
        evidence.setdefault((item.path, item.start_line, item.end_line), item)
    return list(evidence.values())
