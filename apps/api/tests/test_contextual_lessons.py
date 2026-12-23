"""Focused unit tests for contextual lesson validation, offline outlines, and evidence selection."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

from app.learning import contextual
from app.learning.contextual import (
    CONCEPT_GUIDANCE,
    _evidence,
    _outline_extras,
    validate_lesson,
)
from app.learning.models import ConceptEvidence
from app.repositories.models import SourceFile


def _valid_lesson() -> dict:
    return {
        "meaning": "A comprehension builds a collection from an iterable.",
        "why": "It expresses simple filtering and mapping concisely.",
        "tradeoffs": ["Nested comprehensions can be harder to read than loops."],
        "misconceptions": ["A list comprehension is not lazy like a generator expression."],
        "example": "Imagine selecting even numbers from [1, 2, 3, 4].",
        "observations": [
            {"text": "The snippet filters items using a condition.", "evidence_ids": ["E1"]}
        ],
        "walkthrough": [
            {"text": "Each item is tested against the condition.", "evidence_ids": ["E1"]}
        ],
        "alternatives": ["An explicit for loop makes multi-step logic clearer."],
        "what_if": "What might change if the condition were inverted?",
        "exercise": "Which items remain if the condition changes?",
        "hint": "Check how the condition evaluates for a boundary value.",
        "criteria": ["Identify the filter condition.", "Explain the boundary case."],
        "limitations": [],
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("meaning", "   "),
        ("why", "  "),
        ("example", "\n\t"),
        ("exercise", " "),
        ("hint", ""),
        ("hint", "   "),
        ("what_if", ""),
        ("what_if", "   "),
        ("tradeoffs", []),
        ("tradeoffs", ["   "]),
        ("misconceptions", []),
        ("misconceptions", ["valid", "  "]),
        ("alternatives", []),
        ("alternatives", [" "]),
        ("walkthrough", []),
        ("walkthrough", [{"text": "   ", "evidence_ids": ["E1"]}]),
        ("observations", [{"text": "   ", "evidence_ids": ["E1"]}]),
        ("limitations", ["  "]),
        ("criteria", ["Same", "same "]),
        ("criteria", ["Valid", "   "]),
    ],
)
def test_validate_lesson_rejects_empty_key_sections(field, value):
    lesson = _valid_lesson()
    lesson[field] = value
    with pytest.raises(ValueError):
        validate_lesson(lesson, [{"id": "E1"}])


def test_validate_lesson_accepts_complete_grounded_lesson_and_flags_limitations():
    lesson = _valid_lesson()
    data, partial = validate_lesson(lesson, [{"id": "E1"}])
    assert data["what_if"] == lesson["what_if"]
    assert partial is False

    lesson["limitations"] = ["Runtime caller behavior is not visible in this excerpt."]
    _, partial_with_limit = validate_lesson(lesson, [{"id": "E1"}])
    assert partial_with_limit is True


def test_outline_extras_cover_all_guided_concepts_and_fallback():
    for concept_id in CONCEPT_GUIDANCE:
        why, alternatives, what_if = _outline_extras(concept_id, "src/app.py", 12)
        assert why.strip()
        assert len(alternatives) >= 2 and all(item.strip() for item in alternatives)
        assert "src/app.py:12" in what_if
        assert "Hypothetically" in what_if

    why, alternatives, what_if = _outline_extras("unknown-concept", "src/other.py", 7)
    assert why.strip()
    assert len(alternatives) >= 2
    assert "src/other.py:7" in what_if


def _make_sqlite_evidence_db():
    """Minimal SQLite database with the real ConceptEvidence and SourceFile schemas."""
    engine = create_engine("sqlite:///:memory:")
    ConceptEvidence.__table__.create(engine)
    SourceFile.__table__.create(engine)
    return engine, ConceptEvidence.__table__, SourceFile.__table__


def _seed_file(db: Session, source_files, version_id, path: str, lines: int = 12):
    text = "\n".join(f"line_{i} = {i}" for i in range(1, lines + 1))
    db.execute(
        insert(source_files).values(
            version_id=version_id,
            path=path,
            language="python",
            content_hash="a" * 64,
            text=text,
        ),
    )


def _seed_evidence(
    db: Session,
    table,
    version_id,
    concept_id: str,
    path: str,
    start_line: int,
    end_line: int,
    explanation: str | None = None,
    *,
    symbol_id: str | None = None,
    confidence: str = "direct",
):
    db.execute(
        insert(table).values(
            id=uuid4(),
            version_id=version_id,
            concept_id=concept_id,
            path=path,
            start_line=start_line,
            end_line=end_line,
            explanation=explanation or f"Found in {path}:{start_line}",
            symbol_id=symbol_id,
            detection_method="syntax",
            confidence=confidence,
        )
    )


def test_evidence_filters_root_level_boilerplate_and_diversifies_extra_files():
    engine, ev_table, sf_table = _make_sqlite_evidence_db()
    version_id = uuid4()
    version = SimpleNamespace(id=version_id, repository_id=uuid4(), published_at=datetime.now(UTC))
    paths = [
        "alembic/versions/0001_init.py",
        "generated/client.py",
        "migrations/0002_next.py",
        "test/helper.py",
        "tests/test_app.py",
        r"app\tests\test_win.py",
        "src/alpha.py",
        "src/beta.py",
        "src/gamma.py",
    ]
    with Session(engine) as db:
        for path in paths:
            _seed_file(db, sf_table, version_id, path, lines=30)
        for path in paths:
            _seed_evidence(db, ev_table, version_id, "functions", path, 5, 6)
        # Add extra occurrences inside src/alpha.py to verify extras diversify across files.
        _seed_evidence(db, ev_table, version_id, "functions", "src/alpha.py", 15, 16)
        _seed_evidence(db, ev_table, version_id, "functions", "src/alpha.py", 25, 26)
        db.commit()

        evidence, rows = _evidence(db, version, "functions", None, None)
        assert [row.path for row in rows] == ["src/alpha.py", "src/beta.py", "src/gamma.py"]
        assert [item["path"] for item in evidence] == [
            "src/alpha.py",
            "src/beta.py",
            "src/gamma.py",
        ]

        # Explicit source link still takes precedence over boilerplate ordering.
        explicit_evidence, explicit_rows = _evidence(
            db, version, "functions", "tests/test_app.py", 5
        )
        assert explicit_rows[0].path == "tests/test_app.py"
        assert explicit_evidence[0]["path"] == "tests/test_app.py"
        # Additional examples still prefer distinct non-boilerplate files.
        assert [row.path for row in explicit_rows[1:]] == ["src/alpha.py", "src/beta.py"]


def test_evidence_falls_back_to_same_file_when_no_other_files_exist():
    engine, ev_table, sf_table = _make_sqlite_evidence_db()
    version_id = uuid4()
    version = SimpleNamespace(id=version_id, repository_id=uuid4(), published_at=datetime.now(UTC))
    with Session(engine) as db:
        _seed_file(db, sf_table, version_id, "src/only.py", lines=60)
        _seed_evidence(db, ev_table, version_id, "functions", "src/only.py", 4, 5)
        _seed_evidence(db, ev_table, version_id, "functions", "src/only.py", 35, 36)
        db.commit()

        evidence, rows = _evidence(db, version, "functions", None, None)
        assert len(rows) == 2
        assert all(row.path == "src/only.py" for row in rows)
        assert len(evidence) == 2


def test_evidence_ranks_direct_symbol_linked_above_weaker_or_unlinked_in_same_tier():
    from app.architecture.models import GraphNode

    engine, ev_table, sf_table = _make_sqlite_evidence_db()
    GraphNode.__table__.create(engine)
    version_id = uuid4()
    version = SimpleNamespace(id=version_id, repository_id=uuid4(), published_at=datetime.now(UTC))
    with Session(engine) as db:
        for path in (
            "src/a_inferred.py",
            "src/b_direct_unlinked.py",
            "src/c_direct_symbol.py",
            "src/d_inferred_symbol.py",
            "tests/test_symbol.py",
        ):
            _seed_file(db, sf_table, version_id, path, lines=30)

        _seed_evidence(
            db,
            ev_table,
            version_id,
            "functions",
            "src/a_inferred.py",
            5,
            6,
            confidence="inferred",
            symbol_id=None,
        )
        _seed_evidence(
            db,
            ev_table,
            version_id,
            "functions",
            "src/b_direct_unlinked.py",
            5,
            6,
            confidence="direct",
            symbol_id=None,
        )
        _seed_evidence(
            db,
            ev_table,
            version_id,
            "functions",
            "src/c_direct_symbol.py",
            5,
            6,
            confidence="direct",
            symbol_id="sym:c",
        )
        _seed_evidence(
            db,
            ev_table,
            version_id,
            "functions",
            "src/d_inferred_symbol.py",
            5,
            6,
            confidence="inferred",
            symbol_id="sym:d",
        )
        # Boilerplate direct+symbol still ranks behind app code.
        _seed_evidence(
            db,
            ev_table,
            version_id,
            "functions",
            "tests/test_symbol.py",
            5,
            6,
            confidence="direct",
            symbol_id="sym:test",
        )
        db.commit()

        _, rows = _evidence(db, version, "functions", None, None)
        assert [row.path for row in rows] == [
            "src/c_direct_symbol.py",
            "src/b_direct_unlinked.py",
            "src/d_inferred_symbol.py",
        ]

        # Explicit focus still overrides boilerplate, confidence, and symbol priority.
        _, focused = _evidence(db, version, "functions", "tests/test_symbol.py", 5)
        assert focused[0].path == "tests/test_symbol.py"
        assert [row.path for row in focused[1:]] == [
            "src/c_direct_symbol.py",
            "src/b_direct_unlinked.py",
        ]

        # Same-distance focus tie (line 6 is inside both 5..6 and 6..7) breaks by confidence.
        _seed_evidence(
            db,
            ev_table,
            version_id,
            "functions",
            "src/a_inferred.py",
            6,
            7,
            confidence="direct",
            symbol_id="sym:a_best",
        )
        db.commit()
        _, tied = _evidence(db, version, "functions", "src/a_inferred.py", 6)
        assert tied[0].symbol_id == "sym:a_best"


def test_lesson_prompt_includes_required_sections():
    for section in ("walkthrough", "alternatives", "what_if", "misconceptions", "tradeoffs"):
        assert section in contextual.LESSON_PROMPT


def test_rank_lesson_relations_orders_prerequisites_next_topics_and_preserves_fields():
    items = [SimpleNamespace(id=f"rel-{i}", name=f"Alpha Related {i}") for i in range(9)] + [
        SimpleNamespace(id="z-prereq-due", name="Zebra Prereq"),
        SimpleNamespace(id="m-prereq-missing", name="Middle Unindexed Prereq"),
        SimpleNamespace(id="a-prereq-done", name="Aardvark Done Prereq"),
        SimpleNamespace(id="next-indexed", name="Closures"),
        SimpleNamespace(id="next-unindexed", name="Unindexed Next"),
    ]
    ranked = contextual._rank_lesson_relations(
        items,
        parents={"z-prereq-due", "m-prereq-missing", "a-prereq-done"},
        children={"next-indexed", "next-unindexed"},
        indexed_ids={
            "z-prereq-due",
            "a-prereq-done",
            "next-indexed",
            *(f"rel-{i}" for i in range(9)),
        },
        states={
            "z-prereq-due": "practiced",
            "a-prereq-done": "demonstrated",
            "next-indexed": "explored",
        },
    )
    assert len(ranked) == 8
    # Unmet indexed prerequisite comes first, then unindexed prerequisite, then demonstrated.
    assert [
        (r["id"], r["relationship"], r["prerequisite"], r["indexed"], r["state"])
        for r in ranked[:4]
    ] == [
        ("z-prereq-due", "prerequisite", True, True, "practiced"),
        ("m-prereq-missing", "prerequisite", True, False, "not_started"),
        ("a-prereq-done", "prerequisite", True, True, "demonstrated"),
        ("next-indexed", "next_topic", False, True, "explored"),
    ]
    # Unindexed next topics are excluded rather than recommended without evidence.
    assert "next-unindexed" not in {r["id"] for r in ranked}
    # Remaining slots are filled with indexed related concepts sorted by name.
    assert all(r["relationship"] == "related" and r["state"] == "not_started" for r in ranked[4:])


def test_knowledge_activity_excludes_events_after_newer_snapshot_and_handles_unpublished(
    monkeypatch,
):
    from datetime import timedelta

    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.compiler import compiles

    from app.learning.models import Concept, LearningEvent
    from app.repositories.models import RepositoryVersion

    class _NaiveNow:
        @staticmethod
        def now(_tz=None):
            return datetime(2026, 2, 1)

    monkeypatch.setattr(contextual, "datetime", _NaiveNow)

    @compiles(JSONB, "sqlite")
    def _compile_jsonb_sqlite(_type, _compiler, **_kw):
        return "JSON"

    engine = create_engine("sqlite:///:memory:")
    RepositoryVersion.__table__.create(engine)
    Concept.__table__.create(engine)
    ConceptEvidence.__table__.create(engine)
    LearningEvent.__table__.create(engine)

    repo_id = uuid4()
    t0 = datetime(2025, 12, 30, tzinfo=UTC)
    t1 = datetime(2026, 1, 1, tzinfo=UTC)
    t2 = t1 + timedelta(days=5)
    v0_id, v1_id, v2_id, v_draft_id = uuid4(), uuid4(), uuid4(), uuid4()

    with Session(engine) as db:
        db.execute(
            insert(Concept).values(
                id="functions",
                name="Functions",
                description="Group a callable unit of behavior.",
                category="Programming",
                aliases=[],
            )
        )
        db.execute(
            insert(RepositoryVersion).values(
                [
                    {
                        "id": v0_id,
                        "repository_id": repo_id,
                        "commit_sha": "0" * 40,
                        "published_at": t0,
                    },
                    {
                        "id": v1_id,
                        "repository_id": repo_id,
                        "commit_sha": "1" * 40,
                        "published_at": t1,
                    },
                    {
                        "id": v2_id,
                        "repository_id": repo_id,
                        "commit_sha": "2" * 40,
                        "published_at": t2,
                    },
                    {
                        "id": v_draft_id,
                        "repository_id": repo_id,
                        "commit_sha": "3" * 40,
                        "published_at": None,
                    },
                ]
            )
        )
        db.execute(
            insert(ConceptEvidence).values(
                [
                    {
                        "id": uuid4(),
                        "version_id": v1_id,
                        "concept_id": "functions",
                        "path": "src/app.py",
                        "start_line": 1,
                        "end_line": 2,
                        "explanation": "Defines a function.",
                        "symbol_id": None,
                        "detection_method": "syntax",
                        "confidence": "direct",
                    },
                    {
                        "id": uuid4(),
                        "version_id": v2_id,
                        "concept_id": "functions",
                        "path": "src/app.py",
                        "start_line": 1,
                        "end_line": 2,
                        "explanation": "Defines a function.",
                        "symbol_id": None,
                        "detection_method": "syntax",
                        "confidence": "direct",
                    },
                    {
                        "id": uuid4(),
                        "version_id": v_draft_id,
                        "concept_id": "functions",
                        "path": "src/app.py",
                        "start_line": 1,
                        "end_line": 2,
                        "explanation": "Defines a function.",
                        "symbol_id": None,
                        "detection_method": "syntax",
                        "confidence": "direct",
                    },
                ]
            )
        )
        # Event recorded against v0 BEFORE v2 was published (visible in v1 and v2).
        db.execute(
            insert(LearningEvent).values(
                id=uuid4(),
                version_id=v0_id,
                concept_id="functions",
                kind="practiced",
                created_at=t1 + timedelta(days=1),
                details={
                    "exercise": {"id": "e1", "prompt": "p"},
                    "criteria": {},
                    "evidence": [],
                    "answer": "a1",
                    "evaluation": {"status": "generated", "data": {"outcome": "incorrect"}},
                },
            )
        )
        # Event recorded against v1 AFTER v2 was published (must NOT leak into v1!).
        db.execute(
            insert(LearningEvent).values(
                id=uuid4(),
                version_id=v1_id,
                concept_id="functions",
                kind="practiced",
                created_at=t2 + timedelta(hours=1),
                details={
                    "exercise": {"id": "e1", "prompt": "p"},
                    "criteria": {},
                    "evidence": [],
                    "answer": "a2",
                    "evaluation": {"status": "generated", "data": {"outcome": "correct"}},
                },
            )
        )
        # Event recorded only on unpublished draft version.
        db.execute(
            insert(LearningEvent).values(
                id=uuid4(),
                version_id=v_draft_id,
                concept_id="functions",
                kind="explored",
                created_at=t2 + timedelta(days=1),
                details={},
            )
        )
        db.commit()

        v1 = db.get(RepositoryVersion, v1_id)
        v2 = db.get(RepositoryVersion, v2_id)
        v_draft = db.get(RepositoryVersion, v_draft_id)

        old_activity = contextual.knowledge_activity(db, v1)
        assert old_activity["states"]["functions"] == "practiced"
        assert len(old_activity["attempts"]) == 1

        new_activity = contextual.knowledge_activity(db, v2)
        assert new_activity["states"]["functions"] == "demonstrated"
        assert len(new_activity["attempts"]) == 2

        draft_activity = contextual.knowledge_activity(db, v_draft)
        assert draft_activity["states"]["functions"] == "explored"
        assert draft_activity["attempts"] == []


def test_knowledge_activity_snapshot_isolation_postgres():
    import os
    from datetime import timedelta

    if not os.getenv("UNDERSTOOD_TEST_DATABASE"):
        pytest.skip("requires PostgreSQL integration database")

    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.schema import CreateSchema, DropSchema

    from app.core.database import Base, get_engine
    from app.learning.models import Concept, ConceptEvidence, LearningEvent
    from app.repositories.models import Repository, RepositoryVersion, Workspace

    engine = get_engine()
    schema = f"test_snapshot_{uuid4().hex}"
    isolated = engine.execution_options(schema_translate_map={None: schema})
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated)
        factory = sessionmaker(isolated, expire_on_commit=False)
        t1 = datetime(2026, 1, 1, tzinfo=UTC)
        t2 = t1 + timedelta(days=5)
        with factory.begin() as db:
            workspace = Workspace(slug=f"snap-{uuid4().hex}")
            db.add(workspace)
            db.flush()
            repo = Repository(
                workspace_id=workspace.id,
                source_kind="local",
                source_key=f"test:{uuid4()}",
                name="Snapshot isolation fixture",
            )
            db.add(repo)
            db.flush()
            concept = Concept(
                id="functions",
                name="Functions",
                description="Group a callable unit of behavior.",
                category="Programming",
                aliases=[],
            )
            db.add(concept)
            v1 = RepositoryVersion(repository_id=repo.id, commit_sha="1" * 40, published_at=t1)
            v1_same = RepositoryVersion(repository_id=repo.id, commit_sha="a" * 40, published_at=t1)
            v2 = RepositoryVersion(repository_id=repo.id, commit_sha="2" * 40, published_at=t2)
            v_draft = RepositoryVersion(
                repository_id=repo.id, commit_sha="3" * 40, published_at=None
            )
            db.add_all([v1, v1_same, v2, v_draft])
            db.flush()
            for ver in (v1, v2, v_draft):
                db.add(
                    ConceptEvidence(
                        id=uuid4(),
                        version_id=ver.id,
                        concept_id="functions",
                        path="src/app.py",
                        start_line=1,
                        end_line=2,
                        explanation="Defines a function.",
                        detection_method="syntax",
                        confidence="direct",
                    )
                )
            # Before v2 boundary: visible in v1 and v2.
            db.add(
                LearningEvent(
                    id=uuid4(),
                    version_id=v1.id,
                    concept_id="functions",
                    kind="practiced",
                    created_at=t1 + timedelta(days=1),
                    details={
                        "exercise": {"id": "e1", "prompt": "p"},
                        "criteria": {},
                        "evidence": [],
                        "answer": "before",
                        "evaluation": {"status": "generated", "data": {"outcome": "incorrect"}},
                    },
                )
            )
            # Exact v2 published_at boundary: excluded from v1 (< next_published_at), visible in v2.
            db.add(
                LearningEvent(
                    id=uuid4(),
                    version_id=v1.id,
                    concept_id="functions",
                    kind="practiced",
                    created_at=t2,
                    details={
                        "exercise": {"id": "e1", "prompt": "p"},
                        "criteria": {},
                        "evidence": [],
                        "answer": "at-boundary",
                        "evaluation": {"status": "generated", "data": {"outcome": "correct"}},
                    },
                )
            )
            # After v2 boundary: excluded from v1, visible in v2.
            db.add(
                LearningEvent(
                    id=uuid4(),
                    version_id=v1.id,
                    concept_id="functions",
                    kind="practiced",
                    created_at=t2 + timedelta(hours=1),
                    details={
                        "exercise": {"id": "e1", "prompt": "p"},
                        "criteria": {},
                        "evidence": [],
                        "answer": "after",
                        "evaluation": {"status": "generated", "data": {"outcome": "correct"}},
                    },
                )
            )
            # Draft-only event.
            db.add(
                LearningEvent(
                    id=uuid4(),
                    version_id=v_draft.id,
                    concept_id="functions",
                    kind="explored",
                    created_at=t2 + timedelta(days=1),
                    details={},
                )
            )
            db.flush()

            old_act = contextual.knowledge_activity(db, v1)
            assert old_act["states"]["functions"] == "practiced"
            assert [a["details"]["answer"] for a in old_act["attempts"]] == ["before"]

            cur_act = contextual.knowledge_activity(db, v2)
            assert cur_act["states"]["functions"] == "demonstrated"
            assert {a["details"]["answer"] for a in cur_act["attempts"]} == {
                "before",
                "at-boundary",
                "after",
            }

            draft_act = contextual.knowledge_activity(db, v_draft)
            assert draft_act["states"]["functions"] == "explored"
            assert draft_act["attempts"] == []
            assert [item["id"] for item in draft_act["recent"]] == ["functions"]
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True, if_exists=True))


@pytest.mark.parametrize(
    "outcomes,expected_state",
    [
        (["correct", "incorrect"], "practiced"),
        (["correct", "partially_correct"], "practiced"),
        (["correct", None], "demonstrated"),
        (["incorrect", "correct"], "demonstrated"),
        ([None], "practiced"),
    ],
)
def test_reflection_state_uses_latest_evaluated_outcome(outcomes, expected_state):
    base = datetime(2026, 1, 1, tzinfo=UTC)
    attempts = [
        SimpleNamespace(
            created_at=base,
            details=(
                {"evaluation": {"data": {"outcome": outcome}}}
                if outcome is not None
                else {"evaluation": {"status": "saved", "data": None}}
            ),
        )
        for outcome in reversed(outcomes)
    ]
    latest_evaluated = next(
        (event for event in attempts if contextual._reflection_outcome(event) is not None),
        None,
    )
    state = (
        "demonstrated"
        if latest_evaluated is not None
        and contextual._reflection_outcome(latest_evaluated) == "correct"
        else "practiced"
        if attempts
        else "explored"
    )
    assert state == expected_state


def test_reflection_schedule_does_not_fabricate_unassisted_streak_without_hints_used():
    unknown_hints = SimpleNamespace(
        details={"evaluation": {"data": {"outcome": "correct"}}},
    )
    streak, interval = contextual._reflection_schedule(unknown_hints, 0)
    assert streak == 0
    assert interval.days == 1
    streak, interval = contextual._reflection_schedule(unknown_hints, streak)
    assert streak == 0
    assert interval.days == 1

    explicit_unassisted = SimpleNamespace(
        details={"hints_used": 0, "evaluation": {"data": {"outcome": "correct"}}},
    )
    streak, interval = contextual._reflection_schedule(explicit_unassisted, 0)
    assert streak == 1
    assert interval.days == 1
    streak, interval = contextual._reflection_schedule(explicit_unassisted, streak)
    assert streak == 2
    assert interval.days == 3

    explicit_hinted = SimpleNamespace(
        details={"hints_used": 1, "evaluation": {"data": {"outcome": "correct"}}},
    )
    streak, interval = contextual._reflection_schedule(explicit_hinted, streak)
    assert streak == 2
    assert interval.days == 1

    failed = SimpleNamespace(
        details={"hints_used": 0, "evaluation": {"data": {"outcome": "incorrect"}}},
    )
    streak, interval = contextual._reflection_schedule(failed, streak)
    assert streak == 0
    assert interval.days == 1


def test_reflection_attempt_hints_used_validation_and_idempotency():
    from pydantic import ValidationError

    from app.learning.routes import ReflectionAttempt

    base = {
        "attempt_id": uuid4(),
        "exercise_id": "a" * 64,
        "answer": "Keeps matching items.",
    }
    assert ReflectionAttempt(**base).hints_used is None
    assert ReflectionAttempt(**base, hints_used=0).hints_used == 0
    assert ReflectionAttempt(**base, hints_used=1).hints_used == 1
    for bad in (-1, True, False, "1", 1.5, 101):
        with pytest.raises(ValidationError):
            ReflectionAttempt(**base, hints_used=bad)

    version_id = uuid4()
    body_unassisted = ReflectionAttempt(**base, hints_used=0)
    body_hinted = ReflectionAttempt(**base, hints_used=1)
    body_unknown = ReflectionAttempt(**base)
    event_unassisted = SimpleNamespace(
        id=base["attempt_id"],
        version_id=version_id,
        concept_id="comprehensions",
        kind="practiced",
        created_at=datetime.now(UTC),
        details={
            "exercise": {"id": base["exercise_id"]},
            "answer": base["answer"],
            "focus": {"depth": "simple"},
            "hints_used": 0,
            "hints_source": "client_reported",
            "evaluation": {
                "status": "saved",
                "data": None,
                "cached": False,
                "usage": {"requests": 0},
            },
        },
    )
    version = SimpleNamespace(id=version_id)
    assert (
        contextual._existing_attempt(event_unassisted, version, "comprehensions", body_unassisted)[
            "details"
        ]["hints_used"]
        == 0
    )
    with pytest.raises(Exception) as exc_hinted:
        contextual._existing_attempt(event_unassisted, version, "comprehensions", body_hinted)
    assert exc_hinted.value.status_code == 409
    with pytest.raises(Exception) as exc_unknown:
        contextual._existing_attempt(event_unassisted, version, "comprehensions", body_unknown)
    assert exc_unknown.value.status_code == 409

    event_legacy = SimpleNamespace(
        id=base["attempt_id"],
        version_id=version_id,
        concept_id="comprehensions",
        kind="practiced",
        created_at=datetime.now(UTC),
        details={
            "exercise": {"id": base["exercise_id"]},
            "answer": base["answer"],
            "focus": {"depth": "simple"},
            "evaluation": {
                "status": "saved",
                "data": None,
                "cached": False,
                "usage": {"requests": 0},
            },
        },
    )
    assert (
        "hints_used"
        not in contextual._existing_attempt(event_legacy, version, "comprehensions", body_unknown)[
            "details"
        ]
    )
    with pytest.raises(Exception) as exc_mismatch:
        contextual._existing_attempt(event_legacy, version, "comprehensions", body_unassisted)
    assert exc_mismatch.value.status_code == 409


def test_knowledge_activity_truthful_state_and_review_interval_with_db():
    import os

    if not os.getenv("UNDERSTOOD_TEST_DATABASE"):
        pytest.skip("requires migrated PostgreSQL")

    from datetime import timedelta

    from app.core.database import get_session_factory
    from app.learning.indexing import persist_concepts
    from app.learning.models import ConceptEvidence, LearningEvent
    from app.repositories.models import Repository, RepositoryVersion, Workspace

    now = datetime.now(UTC)
    with get_session_factory()() as db:
        workspace = Workspace(slug=f"activity-truth-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Truth fixture",
        )
        db.add(repo)
        db.flush()
        version = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=now,
        )
        db.add(version)
        db.flush()
        persist_concepts(db, version.id, ())
        db.add(
            ConceptEvidence(
                id=uuid4(),
                version_id=version.id,
                concept_id="functions",
                path="src/app.py",
                start_line=1,
                end_line=2,
                explanation="Defines a function.",
                detection_method="syntax",
                confidence="direct",
            )
        )
        # Two older correct reflections without recorded hints_used, followed by a newer failure.
        db.add_all(
            [
                LearningEvent(
                    id=uuid4(),
                    version_id=version.id,
                    concept_id="functions",
                    kind="practiced",
                    created_at=now - timedelta(days=5),
                    details={
                        "exercise": {"id": "ex1", "prompt": "p"},
                        "criteria": {},
                        "evidence": [],
                        "answer": "a1",
                        "evaluation": {"status": "generated", "data": {"outcome": "correct"}},
                    },
                ),
                LearningEvent(
                    id=uuid4(),
                    version_id=version.id,
                    concept_id="functions",
                    kind="practiced",
                    created_at=now - timedelta(days=3),
                    details={
                        "exercise": {"id": "ex1", "prompt": "p"},
                        "criteria": {},
                        "evidence": [],
                        "answer": "a2",
                        "evaluation": {"status": "generated", "data": {"outcome": "correct"}},
                    },
                ),
            ]
        )
        db.flush()
        activity = contextual.knowledge_activity(db, version)
        assert activity["states"]["functions"] == "demonstrated"
        # Unknown hints_used keeps the conservative 1-day review interval (due now, not 3 days out).
        assert any(item["concept_id"] == "functions" for item in activity["reviews"])

        # A newer evaluated failure downgrades state from demonstrated back to practiced.
        db.add(
            LearningEvent(
                id=uuid4(),
                version_id=version.id,
                concept_id="functions",
                kind="practiced",
                created_at=now - timedelta(days=2),
                details={
                    "exercise": {"id": "ex1", "prompt": "p"},
                    "criteria": {},
                    "evidence": [],
                    "answer": "a3",
                    "evaluation": {"status": "generated", "data": {"outcome": "incorrect"}},
                },
            )
        )
        db.flush()
        after_failure = contextual.knowledge_activity(db, version)
        assert after_failure["states"]["functions"] == "practiced"


def test_unverified_review_interval_scales_conservatively_and_caps_at_seven_days():
    from datetime import timedelta

    assert contextual._unverified_review_interval(1, timedelta(days=1)) == timedelta(days=1)
    assert contextual._unverified_review_interval(2, timedelta(days=1)) == timedelta(days=3)
    assert contextual._unverified_review_interval(3, timedelta(days=1)) == timedelta(days=7)
    assert contextual._unverified_review_interval(10, timedelta(days=1)) == timedelta(days=7)
    # Respects an existing verified schedule up to the conservative 7-day cap.
    assert contextual._unverified_review_interval(1, timedelta(days=3)) == timedelta(days=3)
    assert contextual._unverified_review_interval(1, timedelta(days=30)) == timedelta(days=7)


def test_knowledge_activity_reviewed_action_uses_adaptive_unverified_backoff_with_db():
    import os

    if not os.getenv("UNDERSTOOD_TEST_DATABASE"):
        pytest.skip("requires migrated PostgreSQL")

    from datetime import timedelta

    from app.core.database import get_session_factory
    from app.learning.indexing import persist_concepts
    from app.learning.models import ConceptEvidence, LearningEvent
    from app.repositories.models import Repository, RepositoryVersion, Workspace

    now = datetime.now(UTC)
    with get_session_factory()() as db:
        workspace = Workspace(slug=f"review-backoff-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Review backoff fixture",
        )
        db.add(repo)
        db.flush()
        version = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=now - timedelta(days=20),
        )
        db.add(version)
        db.flush()
        persist_concepts(db, version.id, ())
        db.add(
            ConceptEvidence(
                id=uuid4(),
                version_id=version.id,
                concept_id="functions",
                path="src/app.py",
                start_line=1,
                end_line=2,
                explanation="Defines a function.",
                detection_method="syntax",
                confidence="direct",
            )
        )
        # Single failed reflection: base interval is 1 day, state is 'practiced'.
        practice_event = LearningEvent(
            id=uuid4(),
            version_id=version.id,
            concept_id="functions",
            kind="practiced",
            created_at=now - timedelta(days=15),
            details={
                "exercise": {"id": "ex1", "prompt": "p"},
                "criteria": {},
                "evidence": [],
                "answer": "a1",
                "evaluation": {"status": "generated", "data": {"outcome": "incorrect"}},
            },
        )
        db.add(practice_event)
        db.flush()

        initial = contextual.knowledge_activity(db, version)
        review_key = initial["reviews"][0]["review_key"]
        assert initial["reviews"][0]["verification_status"] == "practice_due"
        assert initial["reviews"][0]["self_reviewed_count"] == 0
        assert initial["states"]["functions"] == "practiced"

        # 1st 'reviewed' acknowledgment (12 days ago -> 1-day interval -> due 11 days ago).
        db.add(
            LearningEvent(
                id=uuid4(),
                version_id=version.id,
                concept_id="functions",
                kind="reviewed",
                created_at=now - timedelta(days=12),
                details={"review_key": review_key},
            )
        )
        db.flush()
        after_first = contextual.knowledge_activity(db, version)
        assert after_first["states"]["functions"] == "practiced"
        item = after_first["reviews"][0]
        assert item["verification_status"] == "unverified_self_review"
        assert item["last_action"] == "reviewed"
        assert item["self_reviewed_count"] == 1
        assert item["interval_days"] == 1

        # 2nd 'reviewed' acknowledgment (10 days ago -> 3-day interval -> due 7 days ago).
        db.add(
            LearningEvent(
                id=uuid4(),
                version_id=version.id,
                concept_id="functions",
                kind="reviewed",
                created_at=now - timedelta(days=10),
                details={"review_key": review_key},
            )
        )
        db.flush()
        after_second = contextual.knowledge_activity(db, version)
        assert after_second["states"]["functions"] == "practiced"
        assert after_second["reviews"][0]["self_reviewed_count"] == 2
        assert after_second["reviews"][0]["interval_days"] == 3

        # 3rd 'reviewed' acknowledgment (8 days ago -> capped 7-day interval -> due 1 day ago).
        db.add(
            LearningEvent(
                id=uuid4(),
                version_id=version.id,
                concept_id="functions",
                kind="reviewed",
                created_at=now - timedelta(days=8),
                details={"review_key": review_key},
            )
        )
        db.flush()
        after_third = contextual.knowledge_activity(db, version)
        assert after_third["states"]["functions"] == "practiced"
        assert after_third["reviews"][0]["self_reviewed_count"] == 3
        assert after_third["reviews"][0]["interval_days"] == 7
        assert after_third["reviews"][0]["verification_status"] == "unverified_self_review"
