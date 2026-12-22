from collections import defaultdict
from pathlib import PurePosixPath

TRACKS = (
    ("fundamentals", "Project fundamentals"),
    ("frontend", "Frontend development"),
    ("backend", "Backend development"),
    ("database", "Database and storage"),
    ("ai", "AI and automation"),
    ("architecture", "Architecture and programming"),
)


def track_for(path: str, concept_id: str) -> str:
    parts = PurePosixPath(path.lower().replace("\\", "/")).parts[:-1]
    if concept_id == "dependency-management":
        return "fundamentals"
    if any(part in {"ai", "agent", "agents", "llm"} for part in parts):
        return "ai"
    if any(
        part in {"migration", "migrations", "alembic", "database", "db", "models"} for part in parts
    ):
        return "database"
    if any(part in {"frontend", "web", "client", "components"} for part in parts):
        return "frontend"
    if any(part in {"backend", "api", "server"} for part in parts):
        return "backend"
    return "architecture"


def project_sections(capability_map):
    labels = {
        "screen": "Screens and user journeys",
        "api": "API entry points",
        "worker": "Background work",
        "command": "Commands",
        "function": "Public functions",
    }
    sections = []
    for surface, label in labels.items():
        entries = [
            {
                "id": entry["id"],
                "name": entry["label"],
                "description": entry.get("description") or "",
                "surface": surface,
                "source": {"path": entry["path"], "line": entry["line"]},
            }
            for entry in capability_map.get("entries", {}).get(surface, [])
        ]
        if entries:
            sections.append({"id": surface, "name": label, "entries": entries})
    return sections


def _is_secondary_path(path: str) -> bool:
    return any(
        part in PurePosixPath(path.lower().replace("\\", "/")).parts
        for part in ("migrations", "alembic", "tests", "test", "generated")
    )


def build_curriculum(concepts, states):
    grouped = defaultdict(list)
    for concept in concepts:
        if not concept.evidence:
            continue
        ranked = sorted(
            concept.evidence,
            key=lambda item: (
                _is_secondary_path(item.path),
                getattr(item, "confidence", "direct") != "direct",
                getattr(item, "symbol_id", None) is None,
                item.path,
                item.start_line,
                getattr(item, "end_line", item.start_line),
            ),
        )
        source = ranked[0]
        examples = []
        seen_paths = set()
        for item in ranked:
            if item.path not in seen_paths:
                secondary = _is_secondary_path(item.path)
                examples.append(
                    {
                        "path": item.path,
                        "line": item.start_line,
                        "explanation": getattr(item, "explanation", ""),
                        "role": "secondary" if secondary else "project",
                        # Indexed evidence does not measure pedagogical difficulty;
                        # never fabricate simple/advanced labels from path or confidence.
                        "difficulty": "unknown",
                        "confidence": getattr(item, "confidence", None) or "unknown",
                        "symbol_linked": getattr(item, "symbol_id", None) is not None,
                    }
                )
                seen_paths.add(item.path)
            if len(examples) == 3:
                break
        project_example = next((item for item in examples if item["role"] == "project"), None)
        grouped[track_for(source.path, concept.id)].append(
            {
                "id": concept.id,
                "name": concept.name,
                "description": concept.description,
                "prerequisites": list(concept.prerequisites),
                "state": states.get(concept.id, "not_started"),
                "source": {"path": source.path, "line": source.start_line},
                "examples": examples,
                "example_tiers": {
                    "simple": None,
                    "project": project_example,
                    "advanced": None,
                },
            }
        )
    for key, topics in grouped.items():
        pending = {topic["id"]: topic for topic in topics}
        ordered = []
        while pending:
            available = [
                topic
                for topic in pending.values()
                if not any(parent in pending for parent in topic["prerequisites"])
            ]
            # A malformed prerequisite cycle must not hide a lesson.
            selected = min(available or list(pending.values()), key=lambda t: (t["name"], t["id"]))
            ordered.append(selected)
            del pending[selected["id"]]
        grouped[key] = ordered
    # Order tracks by cross-track prerequisites where possible. Cycles can
    # arise from grouping independent concepts, so retain every track if the
    # grouped graph cannot be ordered completely.
    owners = {topic["id"]: key for key, topics in grouped.items() for topic in topics}
    rank = {key: index for index, (key, _) in enumerate(TRACKS)}
    labels = dict(TRACKS)
    remaining = set(grouped)
    tracks = []
    while remaining:
        ready = [
            key
            for key in remaining
            if not any(
                owners.get(parent) in remaining - {key}
                for topic in grouped[key]
                for parent in topic["prerequisites"]
            )
        ]
        key = min(ready or list(remaining), key=rank.__getitem__)
        tracks.append({"id": key, "name": labels[key], "topics": grouped[key]})
        remaining.remove(key)
    return {"tracks": tracks}
