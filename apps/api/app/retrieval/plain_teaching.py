"""Opt-in comparison for locally validated compact lessons."""

import json

from pydantic import TypeAdapter, ValidationError

from app.retrieval.compact_teaching import (
    MAX_COMPLETION_TOKENS,
    PROMPT,
    REASONING_EFFORT,
    CompactLesson,
    CompactTeaching,
    compact_identity,
    normalize_compact,
)

MAX_TEXT_BYTES = 32_768
OPTIONAL_PRESENTATION = {
    field: TypeAdapter(CompactLesson.model_fields[field].annotation)
    for field in ("technique", "analogy", "experiment")
}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Lesson JSON contains duplicate keys.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("Lesson JSON contains a non-JSON number.")


def extract_lesson_object(text: str) -> dict:
    if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError("Lesson text exceeded the local parsing limit.")
    start = text.find("{")
    if start < 0 or any(char in text[:start] for char in "}[]"):
        raise ValueError("Expected a single lesson JSON object.")
    decoder = json.JSONDecoder(object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    try:
        raw, end = decoder.raw_decode(text, start)
    except RecursionError as exc:
        raise ValueError("Lesson JSON exceeded the local nesting limit.") from exc
    if any(char in text[end:] for char in "{}[]"):
        raise ValueError("More than one structured value was present.")
    return raw


class PlainCompactTeaching(CompactTeaching):
    def generate_structured(self, _system: str, payload: dict) -> object:
        self.last_diagnostics = {}
        try:
            text = self.provider.generate_plain_completion(
                PROMPT,
                payload,
                max_completion_tokens=MAX_COMPLETION_TOKENS,
                reasoning_effort=REASONING_EFFORT,
            )
        finally:
            self.last_usage = self.provider.last_usage
            self.last_finish_reason = self.provider.last_finish_reason
        raw = extract_lesson_object(text)
        if raw.get("facts"):
            for field, validator in OPTIONAL_PRESENTATION.items():
                try:
                    validator.validate_python(raw.get(field), strict=True)
                except ValidationError:
                    self.last_diagnostics.setdefault("discarded_presentation", []).append(field)
                    raw[field] = None
            # A neutral source reading uses the validated facts without introducing behavior.
            raw["technique"] = raw.get("technique") or "annotated_source"
            raw.setdefault("analogy", None)
            raw.setdefault("experiment", None)
        return normalize_compact(raw, payload["evidence"]).model_dump(mode="json")


def plain_compact_identity() -> list:
    return ["plain-completion-local-validation-v1", compact_identity()]
