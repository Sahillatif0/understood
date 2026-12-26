"""Identify literal navigation declarations without executing indexed source."""

import re
from hashlib import sha256

from tree_sitter import Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS

MAX_SOURCE_BYTES = 250_000
MAX_OBJECTS = 200
SKIP = re.compile(
    r"(^|/)(?:tests?|__tests__|fixtures|examples|node_modules)(?:/|$)|\.(?:test|spec|stories)\.",
    re.I,
)
LITERAL_DESTINATION = re.compile(r"(?:\b(?:to|href)|['\"](?:to|href)['\"])\s*:")


def _literal(node):
    if node is None or node.type != "string" or node.text is None:
        return None
    text = node.text.decode("utf-8")
    if len(text) < 2 or "\\" in text or "\n" in text or "\r" in text:
        return None
    return text[1:-1].strip()


def navigation_observations(path: str, source: str, *, include_route: bool = False) -> list[dict]:
    """Return literal labels next to literal destinations; do not infer runtime behavior."""
    extension = path.rsplit(".", 1)[-1].lower()
    languages = {
        "js": Language.JAVASCRIPT,
        "jsx": Language.JSX,
        "ts": Language.TYPESCRIPT,
        "tsx": Language.TSX,
    }
    if extension not in languages or SKIP.search(path):
        return []
    # This is only a fast rejection. The syntax tree remains the authority.
    if "label" not in source or not LITERAL_DESTINATION.search(source):
        return []
    data = source.encode("utf-8")
    if len(data) > MAX_SOURCE_BYTES:
        return []
    root = Parser(GRAMMARS[languages[extension]]).parse(data).root_node
    if root.has_error:
        return []
    out = []
    stack = [root]
    while stack and len(out) < MAX_OBJECTS:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        if node.type != "object" or node.parent is None or node.parent.type != "array":
            continue
        pairs = {}
        invalid = False
        for child in node.named_children:
            if child.type == "comment":
                continue
            if child.type != "pair":
                invalid = True
                break
            key = child.child_by_field_name("key")
            value = child.child_by_field_name("value")
            if key is None or key.type not in {"property_identifier", "string"}:
                invalid = True
                break
            name = _literal(key) if key.type == "string" else key.text.decode("utf-8")
            if name in pairs:
                invalid = True
                break
            pairs[name] = value
        if invalid:
            continue
        label = _literal(pairs.get("label"))
        target = _literal(pairs.get("to")) or _literal(pairs.get("href"))
        if not label or len(label) > 100 or not target or len(target) > 512:
            continue
        if not re.search(r"[^\W\d_]", label, re.UNICODE):
            continue
        roles = []
        values = pairs.get("roles")
        if values is not None and values.type == "array":
            entries = [
                _literal(child) for child in values.named_children if child.type != "comment"
            ]
            if len(entries) <= 10 and all(value and len(value) <= 50 for value in entries):
                roles = entries
        line = node.start_point.row + 1
        identifier = sha256(f"{path}:{node.start_byte}:{label}".encode()).hexdigest()[:20]
        out.append(
            {
                "id": identifier,
                "label": label,
                "kind": "navigation",
                **({"route": target} if include_route else {}),
                "path": path,
                "line": line,
                "roles": roles,
            }
        )
    return out
