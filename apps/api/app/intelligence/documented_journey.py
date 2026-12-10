"""Recover an explicitly ordered walkthrough without interpreting code or calling a model."""

import re

_SEQUENCE = re.compile(r"\s*(?:→|->|⟶)\s*")
_BULLET = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)")
_CONTEXT = re.compile(r"\b(journeys?|workflows?|end.to.end|walkthrough|how it works)\b", re.I)
_NON_USER_FLOW = re.compile(
    r"\b(install|setup|quickstart|build|ci|deploy|tests?|architecture|pipeline)\b",
    re.I,
)
_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\([^)]+\)")


def documented_journey(path: str, content: str) -> dict | None:
    """Return up to eight steps from an explicit Markdown prose sequence.

    This is a documentation claim, not independent verification of execution.
    Use line-based excerpts so each rendered step can open the pinned source.
    """
    inside_comment = False
    fence = None
    heading = ""
    lead = ""
    candidates = []
    for number, line in enumerate(content.splitlines()[:200], start=1):
        stripped = line.strip()
        if inside_comment or "<!--" in stripped:
            inside_comment = "-->" not in stripped
            continue
        if stripped.startswith(("```", "~~~")):
            marker = stripped[0]
            fence = None if fence == marker else marker if fence is None else fence
            continue
        if fence or not stripped or stripped.startswith((">", "|")):
            continue
        if stripped.startswith("#"):
            heading = stripped.lstrip("# ").strip()
            lead = ""
            continue
        if not _BULLET.match(line) or not 30 <= len(stripped) <= 1000:
            continue
        prose = _BULLET.sub("", stripped, count=1)
        segments = _SEQUENCE.split(prose)
        if len(segments) == 1:
            if not line.startswith((" ", "\t")):
                lead = prose
            continue
        context = f"{heading} {lead}"
        # A setup/CI diagram or a disconnected arrow in a list is not a lesson.
        if not _CONTEXT.search(context) or _NON_USER_FLOW.search(heading):
            continue
        parts = [_LINK.sub(r"\1", s).replace("`", "").strip(" .*") for s in segments]
        if not 3 <= len(parts) <= 8 or any(
            not 4 <= len(part) <= 180 or not any(c.isalpha() for c in part) for part in parts
        ):
            continue
        candidates.append((len(parts), -number, parts, line))
    if not candidates:
        return None
    _, negative_line, parts, excerpt = max(candidates)
    number = -negative_line
    return {
        "steps": parts,
        "evidence": {"path": path, "start": number, "end": number, "excerpt": excerpt},
    }
