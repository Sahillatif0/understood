from collections import defaultdict


TRACKS = (
    ("fundamentals", "Project fundamentals"),
    ("frontend", "Frontend development"),
    ("backend", "Backend development"),
    ("database", "Database and storage"),
    ("ai", "AI and automation"),
    ("architecture", "Architecture and programming"),
)


def track_for(path: str, concept_id: str) -> str:
    parts = path.lower().replace("\\", "/").split("/")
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
    if any(part in {"backend", "api", "server", "routes"} for part in parts):
        return "backend"
    return "architecture"


def build_curriculum(concepts, states):
    grouped = defaultdict(list)
    for concept in concepts:
        if not concept.evidence:
            continue
        source = min(
            concept.evidence,
            key=lambda item: (
                any(
                    part in item.path.lower().split("/")
                    for part in ("migrations", "alembic", "tests")
                ),
                item.path,
                item.start_line,
            ),
        )
        grouped[track_for(source.path, concept.id)].append(
            {
                "id": concept.id,
                "name": concept.name,
                "description": concept.description,
                "prerequisites": list(concept.prerequisites),
                "state": states.get(concept.id, "not_started"),
                "source": {"path": source.path, "line": source.start_line},
            }
        )
    return {
        "tracks": [
            {"id": key, "name": title, "topics": grouped[key]}
            for key, title in TRACKS
            if grouped[key]
        ]
    }
