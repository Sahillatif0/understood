"""Reject directly checkable contradictions. Silence here does not imply entailment."""

import re
from decimal import Decimal

from app.retrieval.index import terms

_EFFECT = re.compile(
    r"^(?:(?:it|this|the function)\s+)?(?:starts|stops|launches|restarts|creates|deletes)"
    r"\s+(?:a|an|the)\s+(scheduler|worker|server|thread|process|timer|database|file)\b",
    re.I,
)
_TARGETS = {
    "scheduler": {"schedule", "scheduling", "cron"},
    "thread": {"threading"},
    "process": {"subprocess", "popen", "fork"},
    "database": {"db", "sql"},
    "file": {"open", "path", "fs", "unlink"},
    "timer": {"timeout", "interval"},
    "server": {"listen", "serve"},
}

_NUMBER = r"-?[0-9]{1,30}(?:\.[0-9]{1,15})?"
_NAME = r"[A-Za-z_]\w{0,79}"
_ASSIGN = re.compile(rf"^\s*(?:export\s+)?(?:const\s+)?({_NAME})\s*=\s*({_NUMBER})\s*;?\s*$", re.M)
_VALUE = re.compile(rf"\b({_NAME})`?\s+(?:is|equals|=)\s+`?({_NUMBER})`?(?=[.!?]?(?:\s*$|\n))")
_GUARD = re.compile(
    rf"^\s*(?:return\s+|if\s*\(?)({_NAME})\s*(<=|>=|<|>)\s*({_NUMBER})\s*\)?\s*[:;]?\s*$",
    re.M,
)
_TEST = re.compile(
    rf"\b(?:checks?|tests?|requires?)\s+(?:that\s+)?`?({_NAME})\s*(<=|>=|<|>)\s*({_NUMBER})(?!\w|\.\d|\s*[+*/-])"
)


def conflicts(claim, chosen) -> bool:
    if not claim.citation_ids or claim.support in {"inferred", "unresolved"}:
        return False
    sources = [chosen[key] for key in claim.citation_ids]
    code = "\n".join(source.text for source in sources)
    assignments = _ASSIGN.findall(code)
    guards = _GUARD.findall(code)
    for text in (claim.text, claim.simple or ""):
        # A direct resource action needs evidence of its target in the cited span.
        if effect := _EFFECT.match(text.strip()):
            target = effect[1].lower()
            names = set(terms(code))
            if names.isdisjoint({target, target + "s", *_TARGETS.get(target, ())}):
                return True
        for name, value in _VALUE.findall(text):
            values = {Decimal(v) for key, v in assignments if key == name}
            if len(values) == 1 and Decimal(value) not in values:
                return True
        for name, op, value in _TEST.findall(text):
            tests = {(cmp, Decimal(v)) for key, cmp, v in guards if key == name}
            if len(tests) == 1 and (op, Decimal(value)) not in tests:
                return True
        for path in re.findall(r"`([\w./-]+\.(?:py|tsx?|jsx?|go|rs))`", text):
            if path not in code and all(
                source.path != path and not source.path.endswith("/" + path) for source in sources
            ):
                return True
        for method in re.findall(r"\bcalls? `([A-Za-z_]\w*)\(\)`", text):
            if not re.search(rf"\b{re.escape(method)}\s*\(", code):
                return True
    return False
