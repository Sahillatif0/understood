from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.intelligence.contracts import EvidenceItem, EvidencePackage
from app.intelligence.generation import _validate_schema
from app.intelligence.project_knowledge import (
    _documented_purpose,
    discover_features,
    explain_architecture,
    schema,
    understand_project,
    validate_annotations,
)
from app.intelligence.providers import ProviderUnavailable
from app.intelligence.repository_facts import (
    CapabilityCandidate,
    ComponentCandidate,
    RepositoryFact,
    RepositoryUnderstandingInput,
)


def test_readme_purpose_quotes_the_exact_indexed_line():
    content = "# Ledger\n\nWorkshop Ledger adds supplied material quantities.\n"
    readme = SimpleNamespace(path="README.md", start_line=1, content=content)
    package = SimpleNamespace(evidence=[readme])
    assert _documented_purpose(package) == {
        "text": "Workshop Ledger adds supplied material quantities.",
        "evidence": {
            "path": "README.md",
            "start": 3,
            "end": 3,
            "excerpt": "Workshop Ledger adds supplied material quantities.",
        },
    }
    readme.content = "# Ledger\n```sh\nThis line belongs to an example, not a description.\n```"
    assert _documented_purpose(package) is None


class MemoryDB:
    def __init__(self):
        self.entries = {}

    def get(self, model, key):
        return self.entries.get(key)

    def get_bind(self):
        return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    def scalars(self, stmt):
        return []

    def add(self, item):
        self.entries[(item.version_id, item.key)] = item

    def flush(self):
        pass


class Generator:
    last_usage = {
        "prompt_tokens": 80,
        "completion_tokens": 90,
        "total_tokens": 170,
        "completion_tokens_details": {"reasoning_tokens": 10},
    }
    last_finish_reason = "stop"

    def __init__(self):
        self.calls = 0
        self.bad = False
        self.last_payload = None

    def generate_json_schema(self, system, payload, shape, **kwargs):
        self.calls += 1
        self.last_payload = payload
        if self.bad:
            raise ProviderUnavailable("Provider unavailable.")
        return {
            "annotations": [
                {
                    "candidate_id": c["id"],
                    "status": "annotated",
                    "name": "Record lookup",
                    "behavior": "Returns a record.",
                    "technical_explanation": "The handler returns a mapping.",
                    "limitations": [],
                    "evidence_ids": ["E001"],
                }
                for c in payload["candidates"]
            ]
        }


@pytest.fixture
def fixture():
    repo, version = uuid4(), uuid4()
    base = {"repository_id": repo, "version_id": version, "commit_sha": "a" * 40}
    e = EvidenceItem(
        id="E001",
        **base,
        path="api.py",
        start_line=1,
        end_line=1,
        content="def load(): return {}",
        content_hash="a" * 64,
        symbol_name="load",
        evidence_type="source",
        retrieval_reason="interface",
    )
    p = EvidencePackage(
        task_type="project_overview",
        repository_id=repo,
        version_id=version,
        target="project",
        repository_summary={},
        evidence=[e],
        relationships=[],
        missing_evidence=[],
        estimated_input_tokens=3000,
        evidence_hash="b" * 64,
    )
    c = ComponentCandidate(
        id="C1",
        **base,
        responsibility="HTTP",
        member_files=["api.py"],
        symbol_ids=["node"],
        evidence_ids=["E001"],
        relationship_ids=[],
        provenance="source_grouping",
    )
    cap = CapabilityCandidate(
        id="CAP1",
        **base,
        responsibility="Records",
        entry_point_symbol_ids=["node"],
        related_symbol_ids=["node"],
        component_ids=["C1"],
        evidence_ids=["E001"],
        relationship_ids=[],
        unresolved_boundaries=[],
        trace_target="load",
        trace_options={"seed_path": "api.py"},
        provenance="route_namespace",
    )
    return p, RepositoryUnderstandingInput(**base, components=[c], capabilities=[cap])


def test_validation_quarantines_unknown_duplicate_and_security_claim(fixture):
    p, facts = fixture
    _validate_schema(schema())
    g = Generator()
    raw = g.generate_json_schema("", {"candidates": [{"id": "CAP1"}]}, {})
    assert "CAP1" in validate_annotations(raw, p, facts, ["CAP1"])[0]
    unknown = {**raw["annotations"][0], "candidate_id": "CAP_fake"}
    accepted, issues = validate_annotations({"annotations": [unknown]}, p, facts, ["CAP1"])
    assert not accepted and any("unknown candidate" in x for x in issues)
    duplicate = raw["annotations"][0]
    accepted, issues = validate_annotations(
        {"annotations": [duplicate, duplicate]}, p, facts, ["CAP1"]
    )
    assert not accepted and any("Duplicate" in x for x in issues)
    raw["annotations"][0]["behavior"] = "Returns data for an authenticated user."
    accepted, issues = validate_annotations(raw, p, facts, ["CAP1"])
    assert not accepted and any("security annotation" in x for x in issues)
    p.evidence[0].content += "\n# password == expected\ndef verify_password(password): return True"
    accepted, _ = validate_annotations(raw, p, facts, ["CAP1"])
    assert not accepted


def test_provider_free_artifact_and_cached_annotations(monkeypatch, fixture):
    package, facts = fixture
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: package
    )
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.build_repository_facts", lambda *a, **k: facts
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)
    db, g = MemoryDB(), Generator()
    base = discover_features(db, package.repository_id, package.version_id, generator=g)
    assert base["status"] == "deterministic" and base["usage"]["requests"] == 0 and g.calls == 0
    assert base["data"][0]["id"] == "CAP1" and base["data"][0]["provenance"] == "source_derived"
    arch = explain_architecture(db, package.repository_id, package.version_id, generator=g)
    assert (
        arch["data"]["components"][0]["id"] == "C1"
        and arch["data"]["provenance"] == "source_derived"
    )
    enriched = discover_features(
        db, package.repository_id, package.version_id, generator=g, annotate=True
    )
    assert (
        enriched["status"] == "generated"
        and enriched["data"][0]["annotation_status"] == "annotated"
    )
    assert g.last_payload["candidates"][0]["id"] == "CAP1"
    cached = understand_project(db, package.repository_id, package.version_id, generator=g)
    assert cached["status"] == "cached" and cached["usage"]["requests"] == 0 and g.calls == 1
    assert (
        enriched["usage"]["reasoning_tokens"] == 10 and enriched["usage"]["finish_reason"] == "stop"
    )
    package.evidence_hash = "c" * 64
    assert (
        discover_features(db, package.repository_id, package.version_id, generator=g)["status"]
        == "deterministic"
    )
    discover_features(db, package.repository_id, package.version_id, generator=g, annotate=True)
    assert g.calls == 2


def test_name_only_annotation_is_quarantined(fixture):
    p, facts = fixture
    p.evidence[0].content = "def load():\n  decoded = decode_payload()\n  return decoded"
    facts.facts.append(
        RepositoryFact(
            id="F1",
            repository_id=p.repository_id,
            version_id=p.version_id,
            commit_sha="a" * 40,
            kind="symbol",
            path="api.py",
            symbol_id="node",
            label="load",
            evidence_ids=["E001"],
            provenance="source",
        )
    )
    raw = {
        "annotations": [
            {
                "candidate_id": "CAP1",
                "status": "annotated",
                "name": "Load",
                "behavior": "Load handles load.",
                "technical_explanation": "Calls load.",
                "limitations": [],
                "evidence_ids": ["E001"],
            }
        ]
    }
    accepted, issues = validate_annotations(raw, p, facts, ["CAP1"])
    assert not accepted and any("implementation details" in item for item in issues)


def test_invalid_annotation_and_failure_preserve_candidates(monkeypatch, fixture):
    p, facts = fixture
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: p
    )
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.build_repository_facts", lambda *a, **k: facts
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)

    class Bad(Generator):
        def generate_json_schema(self, *args, **kwargs):
            result = super().generate_json_schema(*args, **kwargs)
            result["annotations"][0]["candidate_id"] = "CAP_fake"
            return result

    db, g = MemoryDB(), Bad()
    out = discover_features(db, p.repository_id, p.version_id, generator=g, annotate=True)
    assert out["status"] == "partial" and out["data"][0]["id"] == "CAP1"
    assert out["data"][0]["annotation"] is None and any(
        "unknown candidate" in x for x in out["limitations"]
    )
    cached = discover_features(db, p.repository_id, p.version_id, generator=g)
    assert cached["status"] == "partial" and cached["usage"]["requests"] == 0
    failed = Generator()
    failed.bad = True
    refreshed = discover_features(
        db, p.repository_id, p.version_id, generator=failed, annotate=True, refresh=True
    )
    assert refreshed["generation_status"] == "failed" and refreshed["data"][0]["id"] == "CAP1"
    assert explain_architecture(db, p.repository_id, p.version_id, generator=failed)["data"][
        "components"
    ]


def test_bad_annotation_does_not_remove_other_valid_candidate(monkeypatch, fixture):
    p, facts = fixture
    facts.capabilities.append(facts.capabilities[0].model_copy(update={"id": "CAP2"}))
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: p
    )
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.build_repository_facts", lambda *a, **k: facts
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)

    class Mixed(Generator):
        def generate_json_schema(self, *args, **kwargs):
            raw = super().generate_json_schema(*args, **kwargs)
            raw["annotations"][0]["behavior"] = "The authenticated user is verified."
            return raw

    out = discover_features(
        MemoryDB(), p.repository_id, p.version_id, generator=Mixed(), annotate=True
    )
    assert out["status"] == "partial"
    assert [item["id"] for item in out["data"]] == ["CAP1", "CAP2"]
    assert [item["annotation_status"] for item in out["data"]] == ["unavailable", "annotated"]
