"""Read-only comparison of evidence; never infer behavior from matching text."""

from pydantic import BaseModel


class EvidenceRange(BaseModel):
    start_line: int
    end_line: int
    text: str


def evidence_range(lines: list[str], start: int, end: int) -> EvidenceRange | None:
    if not 1 <= start <= end <= len(lines):
        return None
    return EvidenceRange(start_line=start, end_line=end, text="\n".join(lines[start - 1 : end]))


def compare_evidence(
    baseline: EvidenceRange, target: list[str] | None
) -> tuple[str, EvidenceRange | None]:
    if target is None:
        return "missing_file", None

    # Delimit with newlines to match entire lines, not partial snippets. Require
    # uniqueness even when the first occurrence is still at the old line.
    haystack = "\n" + "\n".join(target) + "\n"
    needle = "\n" + baseline.text + "\n"
    match = haystack.find(needle)
    if match < 0:
        return "excerpt_changed", None
    if haystack.find(needle, match + 1) >= 0:
        return "ambiguous_excerpt", None
    start = haystack.count("\n", 0, match) + 1
    return "excerpt_unchanged", evidence_range(
        target, start, start + baseline.end_line - baseline.start_line
    )
