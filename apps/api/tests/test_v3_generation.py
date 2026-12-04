from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.intelligence.context_compiler import behavioral_aspects
from app.intelligence.contracts import EvidenceAspect, EvidenceItem, EvidencePackage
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
                    "aspect_ids": ["A001"],
                    "concepts": [],
                    "support": "direct",
                }
            ],
            "success_paths": [],
            "failure_paths": [],
            "engineering_decisions": [],
            "concepts": [],
            "coverage": [
                {
                    "aspect_id": "A001",
                    "status": "covered",
                    "evidence_ids": ["E001"],
                    "explanation": "The step explains it.",
                }
            ],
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
        aspects=[
            EvidenceAspect(
                id="A001", description="Behavior", kind="implementation", evidence_ids=["E001"]
            )
        ],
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


def test_top_level_symbols_produce_behavior_aspects(package):
    assert any(
        a.description == "Behavior implemented by verify"
        for a in behavioral_aspects(package.evidence)
    )


def test_unresolved_candidate_claims_are_inferred(package):
    package.evidence[0].retrieval_reason = "unresolved call candidate signer.unsign"
    raw = Generator().generate_json_schema("", {}, {})
    result = _validate_walkthrough(raw, package)
    assert result.summary.support == "inferred"
    assert result.steps[0].support == "inferred"
    assert "Some cited call relationships are unresolved candidates." in result.limitations


def test_missing_or_unsubstantiated_coverage_becomes_uncovered(package):
    raw = Generator().generate_json_schema("", {}, {})
    raw["steps"][0]["aspect_ids"] = []
    result = _validate_walkthrough(raw, package)
    assert result.coverage[0].status == "uncovered"
    raw["coverage"] = []
    assert _validate_walkthrough(raw, package).coverage[0].status == "uncovered"


def test_unrelated_coverage_evidence_rejected(package):
    raw = Generator().generate_json_schema("", {}, {})
    raw["coverage"][0]["evidence_ids"] = ["invented"]
    with pytest.raises(ValueError, match="unrelated evidence"):
        _validate_walkthrough(raw, package)


def test_implementation_coverage_needs_more_than_symbol_name(package):
    package.evidence[0].content = (
        "def verify_signature(value, sig):\n"
        " sig = base64_decode(sig)\n key = derive_key()\n return algorithm.verify(key, value, sig)"
    )
    package.evidence[0].symbol_name = "Signer.verify_signature"
    raw = Generator().generate_json_schema("", {}, {})
    raw["steps"][0]["simple_explanation"] = "It verifies the signature."
    raw["steps"][0]["technical_explanation"] = "Calls verify_signature."
    assert _validate_walkthrough(raw, package).coverage[0].status == "uncertain"
    raw["steps"][0]["technical_explanation"] = "Decodes the signature and derives a key."
    assert _validate_walkthrough(raw, package).coverage[0].status == "covered"


def test_cache_reuse_and_failed_retry(monkeypatch, package):
    monkeypatch.setattr("app.intelligence.generation.compile_context", lambda *a, **k: package)
    monkeypatch.setattr("app.intelligence.generation._source_integrity", lambda *a: True)
    db, generator = MemoryDB(), Generator()
    evidence_only = trace_feature(
        db, package.repository_id, package.version_id, "verify", generator, generate=False
    )
    assert evidence_only["status"] == "not_generated"
    assert evidence_only["evidence"] and evidence_only["aspects"] and generator.calls == 0
    generator.bad = True
    fail = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert fail["status"] == "failed" and fail["usage"]["requests"] == 1
    generator.bad = False
    first = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert first["status"] == "generated" and first["usage"]["requests"] == 1
    second = trace_feature(
        db, package.repository_id, package.version_id, "verify", generator, generate=False
    )
    assert second["status"] == "cached" and second["usage"]["requests"] == 0
    assert generator.calls == 2


def test_cross_snapshot_cache_requires_identical_evidence_and_relationships(monkeypatch, package):
    class DB(MemoryDB):
        def scalars(self, stmt):
            if "JOIN repository_versions" in str(stmt):
                return list(self.entries.values())
            return []

    monkeypatch.setattr("app.intelligence.generation._source_integrity", lambda *a: True)
    db, generator = DB(), Generator()
    first = trace_feature(
        db, package.repository_id, package.version_id, "verify", generator, compiled=package
    )
    assert first["status"] == "generated"
    newer = package.model_copy(deep=True)
    newer.version_id = uuid4()
    newer.evidence[0].version_id = newer.version_id
    newer.evidence_hash = "d" * 64
    reused = trace_feature(
        db,
        newer.repository_id,
        newer.version_id,
        "verify",
        generator,
        compiled=newer,
        generate=False,
    )
    assert reused["cache_hit"] and reused["usage"]["requests"] == 0 and generator.calls == 1
    assert reused["evidence"][0]["version_id"] == str(newer.version_id)
    shifted = newer.model_copy(deep=True)
    shifted.version_id = uuid4()
    shifted.evidence[0].version_id = shifted.version_id
    shifted.evidence[0].start_line = 2
    shifted.evidence[0].end_line = 2
    shifted.evidence_hash = "e" * 64
    stale = trace_feature(
        db,
        shifted.repository_id,
        shifted.version_id,
        "verify",
        generator,
        compiled=shifted,
        generate=False,
    )
    assert stale["status"] == "not_generated" and not stale["cache_hit"]
    changed_relation = newer.model_copy(deep=True)
    changed_relation.version_id = uuid4()
    changed_relation.evidence[0].version_id = changed_relation.version_id
    changed_relation.evidence_hash = "f" * 64
    changed_relation.relationships = [{"source": "a", "target": "b", "kind": "calls"}]
    stale = trace_feature(
        db,
        changed_relation.repository_id,
        changed_relation.version_id,
        "verify",
        generator,
        compiled=changed_relation,
        generate=False,
    )
    assert stale["status"] == "not_generated" and not stale["cache_hit"]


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


def test_partial_refresh_and_changed_evidence_invalidate_cache(monkeypatch, package):
    monkeypatch.setattr("app.intelligence.generation.compile_context", lambda *a, **k: package)
    monkeypatch.setattr("app.intelligence.generation._source_integrity", lambda *a: True)
    db, generator = MemoryDB(), Generator()
    package.missing_evidence = ["An unresolved relationship remains."]
    assert (
        trace_feature(db, package.repository_id, package.version_id, "verify", generator)["status"]
        == "partial"
    )
    again = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert again["status"] == "partial" and again["usage"]["requests"] == 0
    trace_feature(db, package.repository_id, package.version_id, "verify", generator, refresh=True)
    assert generator.calls == 2
    package.evidence_hash = "c" * 64
    trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert generator.calls == 3


def test_incomplete_coverage_is_partial_and_cached(monkeypatch, package):
    monkeypatch.setattr("app.intelligence.generation.compile_context", lambda *a, **k: package)
    monkeypatch.setattr("app.intelligence.generation._source_integrity", lambda *a: True)

    class Incomplete(Generator):
        def generate_json_schema(self, *args, **kwargs):
            result = super().generate_json_schema(*args, **kwargs)
            result["coverage"] = []
            return result

    db, generator = MemoryDB(), Incomplete()
    first = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert first["status"] == "partial"
    assert first["data"]["coverage"][0]["status"] == "uncovered"
    again = trace_feature(db, package.repository_id, package.version_id, "verify", generator)
    assert again["status"] == "partial" and again["usage"]["requests"] == 0
