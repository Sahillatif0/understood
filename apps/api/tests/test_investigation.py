import json
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.chatgpt import ChatGPTResponses
from app.intelligence.providers import (
    AnthropicMessages,
    OpenAICompatible,
    ProviderSettings,
    ProviderUnavailable,
)
from app.investigation.service import Limits, run_investigation
from app.investigation.tools import ARGUMENTS, RepositoryTools
from app.repositories.models import SourceFile


@pytest.fixture
def tools():
    engine = create_engine("sqlite://")
    for table in (SourceFile.__table__, GraphNode.__table__, GraphEdge.__table__):
        table.create(engine)
    version, other = uuid4(), uuid4()
    with Session(engine) as db:
        for vid, path, text in (
            (
                version,
                "api.py",
                "from service import greet\ndef endpoint(name):\n    return greet(name)",
            ),
            (version, "service.py", "def greet(name):\n    return 'Hello ' + name"),
            (other, "secret.py", "private"),
        ):
            db.add(
                SourceFile(
                    id=uuid4(),
                    version_id=vid,
                    path=path,
                    language="python",
                    content_hash="a" * 64,
                    text=text,
                )
            )
        db.add_all(
            [
                GraphNode(
                    version_id=version,
                    id="api",
                    kind="function",
                    label="endpoint",
                    path="api.py",
                    start_line=2,
                    end_line=3,
                    provenance="parser",
                ),
                GraphNode(
                    version_id=version,
                    id="service",
                    kind="function",
                    label="greet",
                    path="service.py",
                    start_line=1,
                    end_line=2,
                    provenance="parser",
                ),
                GraphEdge(
                    version_id=version,
                    id="edge",
                    source="api",
                    target="service",
                    kind="calls",
                    path="api.py",
                    start_line=3,
                    end_line=3,
                    provenance="parser",
                ),
            ]
        )
        db.flush()
        yield RepositoryTools(db, version, None, 2000)


def execute(tools, name, **kwargs):
    return tools.execute(name, ARGUMENTS[name].model_validate(kwargs))


def test_scoped_tools(tools):
    assert "api.py" in execute(tools, "list_files")
    assert "secret.py" not in execute(tools, "list_files")
    assert "service.py" in execute(tools, "find_symbol", query="greet")
    assert "service.py" in execute(tools, "get_dependencies", path="api.py")
    assert "endpoint" in execute(tools, "search_code", query="def endpoint")
    assert "Hello" in execute(tools, "read_file", path="service.py", start_line=1, end_line=2)
    assert execute(tools, "read_file", path="secret.py", start_line=1, end_line=2) == "[]"
    with pytest.raises(ValueError, match="at most 100 lines"):
        execute(tools, "read_file", path="api.py", start_line=1, end_line=101)
    assert "not configured" in execute(tools, "semantic_search", query="greeting")


def test_semantic_search_projects_ranking_columns_and_breaks_ties_by_location(tools, monkeypatch):
    class Embedder:
        key = "fake"

        def embed(self, texts):
            assert texts == ["greeting"]
            return [[1.0, 0.0]]

    def candidates(statement):
        assert [(column.table.name, column.name) for column in statement.selected_columns] == [
            ("code_chunks", "start_line"),
            ("code_chunks", "text"),
            ("source_files", "path"),
            ("chunk_embeddings", "vector"),
        ]
        return iter(
            [
                (1, "low", "a.py", [0.0, 1.0]),
                (2, "second", "b.py", [0.5, 0.5]),
                (5, "later", "a.py", [0.5, 0.5]),
                (3, "earlier", "a.py", [0.5, 0.5]),
                (4, "incompatible", "c.py", [2.0]),
                (6, "best", "z.py", [1.0, 0.0]),
            ]
        )

    tools.embedder = Embedder()
    monkeypatch.setattr(tools.db, "execute", candidates)
    hits = json.loads(execute(tools, "semantic_search", query="greeting"))
    assert [(hit["path"], hit["start_line"], hit["text"]) for hit in hits] == [
        ("z.py", 6, "best"),
        ("a.py", 3, "earlier"),
        ("a.py", 5, "later"),
        ("b.py", 2, "second"),
    ]


class Scripted:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.payloads = []

    def generate_structured(self, system, payload):
        self.payloads.append(payload)
        reply = next(self.replies)
        return reply(payload) if callable(reply) else reply


def answer(payload, citation=None):
    return {
        "answer": {
            "direct_answer": "The endpoint calls greet.",
            "behavior": "It returns a greeting.",
            "components": ["endpoint", "greet"],
            "relationships": ["endpoint calls greet"],
            "uncertainties": [],
            "citation_ids": [citation or payload["evidence_catalog"][0]["id"]],
        }
    }


def call(name, **arguments):
    return {"name": name, "arguments": arguments}


def action(name="", **kwargs):
    return {
        "notes": "",
        "done": not name,
        "name": name,
        "arguments_json": json.dumps(kwargs) if name else "",
    }


def test_dynamic_investigation_and_duplicate_calls(tools):
    generator = Scripted(
        [
            action("read_file", path="api.py", start_line=1, end_line=3),
            action("read_file", path="api.py", start_line=1, end_line=3),
            action("read_file", path="service.py", start_line=1, end_line=2),
            action(),
            answer,
        ]
    )
    result = run_investigation("How does endpoint work?", generator, tools, Limits(_env_file=None))
    assert result.status == "complete"
    assert result.model_requests == 5
    assert len(result.tool_history) == 2
    assert result.citations[0].path == "api.py"
    assert "Duplicate" in str(generator.payloads[2])
    assert "return greet" not in str(generator.payloads[3])


def test_invalid_citation_and_tool_budget(tools):
    generator = Scripted(
        [
            action("read_file", path="api.py", start_line=1, end_line=3),
            action(),
            lambda payload: answer(payload, "invented"),
        ]
    )
    result = run_investigation("Explain", generator, tools, Limits(_env_file=None))
    assert result.status == "partial" and result.answer is None
    assert "citations" in result.uncertainties[0]
    generator = Scripted([action("read_file", path="api.py", start_line=1, end_line=3), answer])
    result = run_investigation("Explain", generator, tools, Limits(_env_file=None, tool_calls=1))
    assert result.model_requests == 2 and len(result.tool_history) == 1
    assert result.status == "partial"


def test_invalid_arguments_can_be_corrected(tools):
    generator = Scripted(
        [
            action("read_file", path="api.py", start_line=1, end_line=400),
            action("read_file", path="api.py", start_line=1, end_line=3),
            action(),
            answer,
        ]
    )
    result = run_investigation("Explain", generator, tools, Limits(_env_file=None))
    assert result.status == "complete"
    assert result.tool_history[0].outcome == "error"
    assert "100 lines" in str(generator.payloads[1])
    assert result.tool_history[1].outcome == "executed"


def test_letter_actions_dispatch_to_existing_tools(tools):
    generator = Scripted([action("E", path="api.py", start_line=1, end_line=3), action(), answer])
    result = run_investigation("Explain", generator, tools, Limits(_env_file=None))
    assert result.tool_history[0].name == "read_file"
    assert generator.payloads[1]["latest_results"][0]["name"] == "E"
    assert result.citations[0].path == "api.py"


def test_provider_failure_is_partial(tools):
    class Broken:
        def generate_structured(self, system, payload):
            raise ProviderUnavailable("Provider unavailable.")

    result = run_investigation("Explain", Broken(), tools, Limits(_env_file=None))
    assert result.status == "partial" and result.answer is None
    assert result.uncertainties == ["Provider unavailable."]


def test_input_budget_reserves_final_request(tools):
    generator = Scripted(
        [
            action("read_file", path="api.py", start_line=1, end_line=3),
            answer,
        ]
    )
    result = run_investigation(
        "Explain", generator, tools, Limits(_env_file=None, input_tokens=1900)
    )
    assert result.input_tokens_estimate <= 1900
    assert result.model_requests <= 2
    assert result.status == "partial"


def test_result_limit_preserves_citation_ranges(tools):
    tools.limit = 300
    output = execute(tools, "read_file", path="api.py", start_line=1, end_line=3)
    assert len(output) <= 300
    evidence = next(iter(tools.evidence.values()))
    assert evidence.end_line == evidence.start_line + len(evidence.text.splitlines()) - 1


@pytest.mark.parametrize("adapter", [AnthropicMessages, OpenAICompatible, ChatGPTResponses])
def test_investigation_shares_deadline_before_first_request(tools, monkeypatch, adapter):
    settings = ProviderSettings(_env_file=None)
    generator = (
        ChatGPTResponses("test", source_authorized=True)
        if adapter is ChatGPTResponses
        else adapter(settings)
    )
    tools.embedder = OpenAICompatible(settings)
    observed = []

    def fake_request(*args):
        observed.append((generator.request_deadline, tools.embedder.request_deadline))
        raise ProviderUnavailable("offline test")

    monkeypatch.setattr(generator, "generate_json_schema", fake_request)
    monkeypatch.setattr("app.investigation.service.monotonic", lambda: 100.0)
    limits = Limits(_env_file=None, timeout_seconds=7)
    run_investigation("Find greet", generator, tools, limits, tools.embedder)
    assert tools.deadline == 107.0
    assert observed == [(tools.deadline, tools.deadline)]


def test_expired_tool_deadline_does_not_run_query(tools):
    tools.deadline = 0
    with pytest.raises(TimeoutError):
        execute(tools, "list_files")


def test_read_file_tool_documents_and_validates_its_range():
    assert (
        "start_line + 99"
        in ARGUMENTS["read_file"].model_json_schema()["properties"]["end_line"]["description"]
    )
    assert (
        ARGUMENTS["read_file"]
        .model_validate({"path": "api.py", "start_line": 2, "end_line": 101})
        .end_line
        == 101
    )
    with pytest.raises(ValueError, match="at most 100 lines"):
        ARGUMENTS["read_file"].model_validate({"path": "api.py", "start_line": 2, "end_line": 102})


def read(path):
    return {"path": path, "start_line": 1, "end_line": 3}


def test_batch_reads_both_files_before_next_turn(tools):
    gen = Scripted([action("G", reads=[read("api.py"), read("service.py")]), action(), answer])
    result = run_investigation("Trace the call", gen, tools, Limits(_env_file=None))
    assert result.status == "complete"
    assert result.model_requests == 3
    assert [step.arguments["path"] for step in result.tool_history] == ["api.py", "service.py"]
    assert len(gen.payloads[1]["latest_results"]) == 2
    assert {row.path for row in tools.evidence.values()} == {"api.py", "service.py"}
    assert len(json.dumps(gen.payloads[1]["latest_results"], ensure_ascii=False)) <= 3000


def test_batch_preserves_scope_deduplication_and_limits(tools):
    gen = Scripted(
        [
            action("G", reads=[read("api.py"), read("api.py"), read("secret.py")]),
            answer,
        ]
    )
    result = run_investigation("Trace the call", gen, tools, Limits(_env_file=None, tool_calls=2))
    assert result.model_requests == 2
    assert len(result.tool_history) == 2
    assert "Duplicate" in str(gen.payloads[1]["latest_results"])
    assert {row.path for row in tools.evidence.values()} == {"api.py"}


def test_oversized_or_malformed_batch_cannot_read_any_source(tools):
    gen = Scripted(
        [
            action("G", reads=[read("api.py")] * 4),
            action(
                "G", reads=[read("api.py"), {"path": "service.py", "start_line": 0, "end_line": 5}]
            ),
            action("E", **read("api.py")),
            action(),
            answer,
        ]
    )
    result = run_investigation("Trace the call", gen, tools, Limits(_env_file=None))
    assert result.status == "complete"
    assert [step.arguments["path"] for step in result.tool_history] == ["api.py"]
    assert "two or three" in str(gen.payloads[1]["latest_results"])
    assert "two or three" in str(gen.payloads[2]["latest_results"])


def test_disabled_semantic_search_is_not_offered_or_dispatched(tools):
    class Record(Scripted):
        def generate_structured(self, system, payload):
            assert "C: search by meaning" not in system
            return super().generate_structured(system, payload)

    gen = Record([action("C", query="greet"), action("B", query="def endpoint"), action(), answer])
    result = run_investigation("Explain", gen, tools, Limits(_env_file=None))
    assert result.status == "complete"
    assert "unavailable" in str(gen.payloads[1]["latest_results"])
    assert all(
        step.outcome != "executed" for step in result.tool_history if step.name == "semantic_search"
    )


def test_local_code_search_anchors_in_matching_body_and_scopes_paths(tools):
    rows = json.loads(execute(tools, "search_code", query="DEF ENDPOINT", path_prefix="api.py"))
    assert len(rows) == 1
    assert rows[0]["path"] == "api.py"
    assert (rows[0]["start_line"], rows[0]["end_line"]) == (2, 3)
    assert "return greet" in rows[0]["text"]
    assert execute(tools, "search_code", query="def endpoint", path_prefix="service.py") == "[]"
    assert execute(tools, "search_code", query="private", path_prefix="secret.py") == "[]"
