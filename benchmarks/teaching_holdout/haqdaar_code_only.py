"""Offline smoke test for the original Haqdaar teaching failure.

Run with the repository's API environment and a local database containing one
published Haqdaar snapshot: python benchmarks/teaching_holdout/haqdaar_code_only.py
This uses scripted retrieval for regression coverage, not an autonomous model.
"""

import json

from sqlalchemy import select, text

from app.core.database import get_session_factory
from app.intelligence.project_context import compile_project_context
from app.investigation.tools import Query, Read, RepositoryTools
from app.repositories.models import RepositoryVersion

REVISION = "f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f"
CHECKS = (
    (
        "start from the citizen screen",
        "frontend/src/citizen/Home.tsx",
        81,
        95,
        "BENEFIT_APPLICATION",
    ),
    (
        "form fields and documents",
        "frontend/src/citizen/ApplyWizard.tsx",
        47,
        62,
        "death_cert_doc",
    ),
    ("save and submit", "frontend/src/citizen/ApplyWizard.tsx", 492, 507, "/submit"),
    ("server validates", "backend/app/api/v1/cases.py", 704, 738, "missing_documents"),
    (
        "server queues processing",
        "backend/app/api/v1/cases.py",
        739,
        766,
        "PROCESS_CASE",
    ),
    (
        "review instead of guessing",
        "backend/app/engine/router.py",
        347,
        363,
        "return _human",
    ),
    (
        "test checks reference code",
        "frontend/src/e2e/golden_path.spec.ts",
        49,
        63,
        "wizard-reference",
    ),
)


def main():
    with get_session_factory()() as db:
        if db.get_bind().dialect.name != "postgresql":
            raise RuntimeError(
                "Use the local PostgreSQL snapshot with a read-only transaction."
            )
        db.execute(text("SET TRANSACTION READ ONLY"))
        matches = list(
            db.scalars(
                select(RepositoryVersion).where(
                    RepositoryVersion.commit_sha == REVISION,
                    RepositoryVersion.published_at.is_not(None),
                )
            )
        )
        if len(matches) != 1:
            raise RuntimeError(
                "Expected exactly one published copy of the pinned Haqdaar snapshot."
            )
        version = matches[0]
        package = compile_project_context(db, version.repository_id, version.id)
        reads = RepositoryTools(db, version.id, embedder=None, limit=2000)
        baseline = sum(
            any(
                row.path == path
                and row.start_line <= end
                and row.end_line >= start
                and marker in row.content
                for row in package.evidence
            )
            for _, path, start, end, marker in CHECKS
        )
        for query, path in (
            ("wizard-submit", "frontend/src/citizen/ApplyWizard.tsx"),
            ("submit_case", "backend/app/api/v1/cases.py"),
            ("HUMAN_REVIEW", "backend/app/engine/router.py"),
        ):
            hits = json.loads(reads.execute("search_code", Query(query=query)))
            assert any(hit["path"] == path for hit in hits), (query, path)
        for label, path, start, end, marker in CHECKS:
            assert path.endswith((".py", ".ts", ".tsx"))
            hits = json.loads(
                reads.execute(
                    "read_file", Read(path=path, start_line=start, end_line=end)
                )
            )
            assert len(hits) == 1 and marker in hits[0]["text"], (label, hits)
            print(f"{label}: {path}:{hits[0]['start_line']}-{hits[0]['end_line']}")
        print(f"Default overview: {baseline}/{len(CHECKS)} anchors.")
        print(
            f"Scripted code-only reads: {len(CHECKS)}/{len(CHECKS)} anchors, 0 model calls."
        )


if __name__ == "__main__":
    main()
