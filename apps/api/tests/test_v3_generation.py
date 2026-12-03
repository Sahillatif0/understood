from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.intelligence.contracts import EvidenceItem, EvidencePackage
from app.intelligence.generation import (
    UsageLimits,
    _validate_schema,
    _validate_walkthrough,
    trace_feature,
    walkthrough_schema,
)
from app.intelligence.providers import ProviderUnavailable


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
    last_usage = {"prompt_tokens": 20, "completion_tokens": 30, "total_tokens": 50}

    def __init__(self):
        self.calls = 0
        self.bad = False

    def generate_json_schema(self, system, payload, schema, **kwargs):
        self.calls += 1
        if self.bad:
            raise ProviderUnavailable("Model provider returned HTTP 503.")
        claim = {"text": "Checks a value.", "evidence_ids": ["E001"], "support": "direct"}
        return {
            "title": "Check",
            "summary": claim,
            "steps": [
                {
                    "id": "s1",
                    "title": "Check",
                    "simple_explanation": "Checks a value.",
                    "technical_explanation": "Calls verify.",
                    "why_it_matters": "Detects failure.",
                    "evidence_ids": ["E001"],
                    "concepts": [],
                    "support": "direct",
                }
            ],
            "success_paths": [],
            "failure_paths": [],
            "engineering_decisions": [],
            "concepts": [],
            "limitations": [],
        }


@pytest.fixture
def package():
    repo, version = uuid4(), uuid4()
    evidence = EvidenceItem(
        id="E001",
        repository_id=repo,
        version_id=version,
        commit_sha="a" * 40,
        path="a.py",
        start_line=1,
        end_line=1,
        content="verify()",
        content_hash="a" * 64,
        symbol_name="verify",
        evidence_type="source",
        retrieval_reason="exact",
    )
    return EvidencePackage(
        task_type="feature_walkthrough",
        repository_id=repo,
        version_id=version,
        target="verify",
        repository_summary={},
        evidence=[evidence],
        relationships=[],
        missing_evidence=[],
        estimated_input_tokens=3000,
        evidence_hash="b" * 64,
    )


def test_strict_schema_and_citation_validation(package):
    _validate_schema(walkthrough_schema())
    raw = Generator().generate_json_schema("", {}, {})
    assert _validate_walkthrough(raw, package).title == "Check"
    raw["steps"][0]["evidence_ids"] = ["invented"]
    with pytest.raises(ValueError, match="evidence IDs"):
        _validate_walkthrough(raw, package)


def test_unresolved_candidate_claims_are_inferred(package):
    package.evidence[0].retrieval_reason = "unresolved call candidate signer.unsign"
    raw = Generator().generate_json_schema("", {}, {})
    result = _validate_walkthrough(raw, package)
    assert result.summary.support == "inferred"
    assert result.steps[0].support == "inferred"
    assert "Some cited call relationships are unresolved candidates." in result.limitations


def test_cache_reuse_and_failed_retry(monkeypatch, package):
    monkeypatch.setattr("app.intelligence.generation.compile_context", lambda *a, **k: package)
    monkeypatch.setattr("app.intelligence.generation._source_integrity", lambda *a: True)
    db, generator = MemoryDB(), Generator()
    generator.bad = True
    fail = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert fail["status"] == "failed" and fail["usage"]["requests"] == 1
    generator.bad = False
    first = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert first["status"] == "generated" and first["usage"]["requests"] == 1
    second = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert second["status"] == "cached" and second["usage"]["requests"] == 0
    assert generator.calls == 2


def test_usage_limit_stops_generation(monkeypatch, package):
    monkeypatch.setattr("app.intelligence.generation.compile_context", lambda *a, **k: package)
    monkeypatch.setattr("app.intelligence.generation._source_integrity", lambda *a: True)
    generator = Generator()
    result = trace_feature(
        MemoryDB(),
        package.repository_id,
        package.version_id,
        "verify",
        generator,
        UsageLimits(_env_file=None, daily_requests=0),
    )
    assert result["usage"]["requests"] == 0 and generator.calls == 0
    assert "Daily generation budget reached." in result["limitations"]
