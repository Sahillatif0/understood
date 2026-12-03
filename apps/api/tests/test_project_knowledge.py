from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.architecture.models import GraphNode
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


class MemoryDB:
    def __init__(self, nodes):
        self.entries = {}
        self.nodes = nodes

    def get(self, model, key):
        return self.entries.get(key)

    def get_bind(self):
        return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    def scalars(self, stmt):
        return self.nodes if "graph_nodes" in str(stmt) else []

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
        claim = {"text": "Serves order records.", "evidence_ids": ["E001"], "support": "direct"}
        return {
            "project": {
                "name": "Orders",
                "purpose": claim,
                "overview": [claim],
                "technology_responsibilities": [],
                "important_decisions": [],
                "recommended_learning": [],
                "limitations": [],
            },
            "features": [
                {
                    "name": "View order history",
                    "description": "Returns an order record.",
                    "category": "user_capability",
                    "entry_points": ["load_order"],
                    "related_components": ["api"],
                    "related_symbols": ["load_order"],
                    "evidence_ids": ["E001"],
                    "limitations": [],
                }
            ],
            "architecture": {
                "components": [
                    {
                        "id": "api",
                        "name": "API",
                        "responsibility": "Serves orders.",
                        "evidence_ids": ["E001"],
                    }
                ],
                "relationships": [],
                "limitations": [],
            },
        }


@pytest.fixture
def package():
    repo, version = uuid4(), uuid4()
    item = EvidenceItem(
        id="E001",
        repository_id=repo,
        version_id=version,
        commit_sha="a" * 40,
        path="backend/app.py",
        start_line=1,
        end_line=2,
        content="def load_order():\n return {}",
        content_hash="b" * 64,
        symbol_name="load_order",
        evidence_type="source",
        retrieval_reason="interface",
    )
    return EvidencePackage(
        task_type="project_overview",
        repository_id=repo,
        version_id=version,
        target="project",
        repository_summary={},
        evidence=[item],
        relationships=[],
        missing_evidence=[],
        estimated_input_tokens=3000,
        evidence_hash="c" * 64,
    )


def test_project_schema_and_reference_validation(package):
    _validate_schema(schema())
    raw = Generator().generate_json_schema("", {}, {})
    assert validate_knowledge(raw, package).features[0].name == "View order history"
    raw["features"][0]["related_components"] = ["unknown"]
    with pytest.raises(ValueError, match="unknown components"):
        validate_knowledge(raw, package)
    raw["features"][0]["related_components"] = ["api"]
    raw["features"][0]["entry_points"] = ["invented"]
    with pytest.raises(ValueError, match="symbol not present"):
        validate_knowledge(raw, package)


def test_relationship_certainty_requires_supporting_static_graph(package):
    other = package.evidence[0].model_copy(update={"id": "E002", "path": "backend/store.py"})
    package.evidence.append(other)
    raw = Generator().generate_json_schema("", {}, {})
    raw["architecture"]["components"].append(
        {
            "id": "store",
            "name": "Store",
            "responsibility": "Stores records.",
            "evidence_ids": ["E002"],
        }
    )
    raw["architecture"]["relationships"].append(
        {
            "source": "api",
            "target": "store",
            "description": "Imports the store.",
            "support": "resolved",
            "evidence_ids": ["E001", "E002"],
        }
    )
    assert validate_knowledge(raw, package).architecture.relationships[0].support == "inferred"
    package.relationships = [
        {
            "source_path": "backend/app.py",
            "target_path": "backend/store.py",
            "path": "backend/app.py",
            "kind": "imports",
            "provenance": "static",
        }
    ]
    assert validate_knowledge(raw, package).architecture.relationships[0].support == "resolved"
    raw["architecture"]["relationships"][0]["description"] = "Uses the store at runtime."
    assert validate_knowledge(raw, package).architecture.relationships[0].support == "inferred"


def test_invalid_relationship_is_omitted_with_limitation(package):
    raw = Generator().generate_json_schema("", {}, {})
    raw["architecture"]["relationships"].append(
        {
            "source": "api",
            "target": "not-a-component",
            "description": "Calls unknown.",
            "support": "resolved",
            "evidence_ids": ["E001"],
        }
    )
    checked = validate_knowledge(raw, package)
    assert checked.architecture.relationships == []
    assert "omitted" in checked.architecture.limitations[0]
    raw["architecture"]["relationships"][0]["evidence_ids"] = []
    assert validate_knowledge(raw, package).architecture.relationships == []


def test_unmatched_client_route_does_not_establish_project_connection(package):
    package.evidence[0].content = '@app.get("/orders/{order_id}")\ndef load_order(): pass'
    package.evidence.append(
        package.evidence[0].model_copy(
            update={"id": "E002", "path": "frontend/orders.ts", "content": 'request("/orders")'}
        )
    )
    raw = Generator().generate_json_schema("", {}, {})
    raw["project"]["purpose"]["evidence_ids"] = ["E001", "E002"]
    result = validate_knowledge(raw, package)
    assert result.project.purpose.support == "uncertain"
    assert "connection is not established" in result.project.purpose.text
    assert any("paths do not match" in item for item in result.project.limitations)


def test_file_qualified_entry_point_must_match_cited_source(package):
    raw = Generator().generate_json_schema("", {}, {})
    raw["features"][0]["entry_points"] = ["backend/app.py:load_order"]
    assert validate_knowledge(raw, package).features[0].entry_points
    raw["features"][0]["entry_points"] = ["backend/app.py:invented"]
    with pytest.raises(ValueError, match="symbol not present"):
        validate_knowledge(raw, package)


def test_combined_sections_cache_trace_and_invalidation(monkeypatch, package):
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: package
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)
    node = GraphNode(
        version_id=package.version_id,
        id="a",
        kind="function",
        label="load_order",
        path="backend/app.py",
        start_line=1,
        end_line=2,
        provenance="static",
    )
    db, g = MemoryDB([node]), Generator()
    project = understand_project(db, package.repository_id, package.version_id, generator=g)
    features = discover_features(db, package.repository_id, package.version_id, generator=g)
    architecture = explain_architecture(db, package.repository_id, package.version_id, generator=g)
    assert project["status"] == "generated" and features["status"] == "cached"
    assert project["artifact"]["evidence"] == package.evidence_hash
    assert project["artifact"]["prompt"] and project["artifact"]["schema"]
    assert architecture["usage"]["requests"] == 0 and g.calls == 1
    assert (
        project["usage"]["finish_reason"] == "stop" and project["usage"]["reasoning_tokens"] == 10
    )
    assert features["data"][0]["trace_target"] == "load_order"
    assert features["data"][0]["trace_options"] == {"seed_path": "backend/app.py"}
    stable = features["data"][0]["id"]
    package.evidence_hash = "d" * 64
    newer = discover_features(db, package.repository_id, package.version_id, generator=g)
    assert g.calls == 2 and newer["data"][0]["id"] == stable


def test_failed_generation_remains_retryable(monkeypatch, package):
    monkeypatch.setattr(
        "app.intelligence.project_knowledge.compile_project_context", lambda *a, **k: package
    )
    monkeypatch.setattr("app.intelligence.project_knowledge._source_integrity", lambda *a: True)
    db, g = MemoryDB([]), Generator()
    g.bad = True
    assert (
        understand_project(db, package.repository_id, package.version_id, generator=g)["status"]
        == "failed"
    )
    g.bad = False
    assert (
        understand_project(db, package.repository_id, package.version_id, generator=g)["data"]
        is not None
    )
    assert g.calls == 2
