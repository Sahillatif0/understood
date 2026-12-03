from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.intelligence.contracts import EvidenceItem, EvidencePackage
from app.intelligence.generation import _validate_schema
from app.intelligence.project_knowledge import (
    discover_features,
    explain_architecture,
    schema,
    understand_project,
    validate_knowledge,
)
from app.intelligence.providers import ProviderUnavailable
from app.intelligence.repository_facts import (
    CapabilityCandidate,
    ComponentCandidate,
    RepositoryUnderstandingInput,
)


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

    def generate_json_schema(self, system, payload, shape, **kwargs):
        self.calls += 1
        if self.bad:
            raise ProviderUnavailable("Provider unavailable.")
        cap = payload["capabilities"][0]["id"]
        comp = payload["components"][0]["id"]
        return {
            "purpose": {"text": "Serves records.", "evidence_ids": ["E001"], "support": "direct"},
            "features": [
                {
                    "candidate_ids": [cap],
                    "name": "Record lookup",
                    "description": "Returns records.",
                    "evidence_ids": ["E001"],
                }
            ],
            "components": [
                {
                    "component_id": comp,
                    "name": "API",
                    "responsibility": "Serves records.",
                    "evidence_ids": ["E001"],
                }
            ],
            "relationship_explanations": [],
            "limitations": [],
            "recommended_learning": [],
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
        content="def load(): pass",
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
    facts = RepositoryUnderstandingInput(**base, components=[c], capabilities=[cap])
    return p, facts


def test_candidate_and_relationship_validation(fixture):
    p, facts = fixture
    _validate_schema(schema())
    raw = Generator().generate_json_schema(
        "", {"capabilities": [{"id": "CAP1"}], "components": [{"id": "C1"}]}, {}
    )
    checked, issues = validate_knowledge(raw, p, facts)
    assert len(checked.features) == 1 and not issues
    raw["relationship_explanations"] = [{"relationship_id": "R_fake", "explanation": "Invented."}]
    checked, issues = validate_knowledge(raw, p, facts)
    assert not checked.relationship_explanations and any(
        "Unknown relationship" in x for x in issues
    )
    raw["features"][0]["candidate_ids"] = ["CAP_fake"]
    checked, issues = validate_knowledge(raw, p, facts)
    assert not checked.features and any("quarantined" in x for x in issues)


def test_authentication_claim_requires_credential_evidence(fixture):
    p, facts = fixture
    raw = Generator().generate_json_schema(
        "", {"capabilities": [{"id": "CAP1"}], "components": [{"id": "C1"}]}, {}
    )
    raw["features"][0]["description"] = "Returns data for an authenticated user."
    checked, issues = validate_knowledge(raw, p, facts)
    assert not checked.features
    assert any("credential-verification evidence" in item for item in issues)
    p.evidence[0].content += "\nverify_password(password)"
    checked, _ = validate_knowledge(raw, p, facts)
    assert checked.features


def test_login_purpose_is_uncertain_without_authentication_evidence(fixture):
    p, facts = fixture
    raw = Generator().generate_json_schema(
        "", {"capabilities": [{"id": "CAP1"}], "components": [{"id": "C1"}]}, {}
    )
    raw["purpose"]["text"] = "Provides secure login."
    checked, issues = validate_knowledge(raw, p, facts)
    assert checked.purpose.support == "uncertain"
    assert any("credential-verification evidence" in item for item in issues)


def test_supporting_infrastructure_is_not_a_route_capability(fixture):
    p, facts = fixture
    raw = Generator().generate_json_schema(
        "", {"capabilities": [{"id": "CAP1"}], "components": [{"id": "C1"}]}, {}
    )
    raw["features"][0]["name"] = "SQLite persistence layer"
    checked, issues = validate_knowledge(raw, p, facts)
    assert not checked.features
    assert any("infrastructure" in item for item in issues)


def test_combined_cache_partial_refresh_and_invalidation(monkeypatch, fixture):
    package, facts = fixture
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: package
    )
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.build_repository_facts", lambda *a, **k: facts
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)
    db, g = MemoryDB(), Generator()
    project = understand_project(db, package.repository_id, package.version_id, generator=g)
    features = discover_features(db, package.repository_id, package.version_id, generator=g)
    architecture = explain_architecture(db, package.repository_id, package.version_id, generator=g)
    assert project["status"] == "generated" and features["status"] == "cached"
    assert architecture["usage"]["requests"] == 0 and g.calls == 1
    assert (
        project["usage"]["reasoning_tokens"] == 10 and project["usage"]["finish_reason"] == "stop"
    )
    assert features["data"][0]["trace_target"] == "load" and features["data"][0][
        "trace_options"
    ] == {"seed_path": "api.py"}
    package.evidence_hash = "d" * 64
    discover_features(db, package.repository_id, package.version_id, generator=g)
    assert g.calls == 2
    package.missing_evidence = ["Unresolved boundary"]
    package.evidence_hash = "e" * 64
    p = discover_features(db, package.repository_id, package.version_id, generator=g)
    assert p["status"] == "partial"
    p = discover_features(db, package.repository_id, package.version_id, generator=g)
    assert p["status"] == "partial" and p["usage"]["requests"] == 0
    discover_features(db, package.repository_id, package.version_id, generator=g, refresh=True)
    assert g.calls == 4


def test_failed_generation_retryable(monkeypatch, fixture):
    p, facts = fixture
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: p
    )
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.build_repository_facts", lambda *a, **k: facts
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)
    db, g = MemoryDB(), Generator()
    g.bad = True
    assert understand_project(db, p.repository_id, p.version_id, generator=g)["status"] == "failed"
    g.bad = False
    assert understand_project(db, p.repository_id, p.version_id, generator=g)["data"] is not None
    assert g.calls == 2
