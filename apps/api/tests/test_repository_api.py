import asyncio
import os
from statistics import median, quantiles
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.architecture.models import GraphNode
from app.core.database import Base, get_engine
from app.ingestion.models import Language, Snapshot, SourceFile
from app.ingestion.worker import INDEX_REVISION, _prepare, run_once
from app.main import app
from app.repositories.models import RepositoryVersion

PREFIX = "/api/v1"


def test_local_api_rejects_untrusted_host_and_origin() -> None:
    async def scenario() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            assert (await client.get("/healthz", headers={"Host": "evil.test"})).status_code == 400
            response = await client.post(
                PREFIX + "/repositories", headers={"Origin": "https://evil.test"}, json={}
            )
            assert response.status_code == 403
            assert response.json()["code"] == "invalid_origin"
            assert response.headers["cache-control"] == "no-store"
            for headers in (
                {"Origin": "http://localhost:3100"},
                {"Origin": "http://localhost:invalid"},
                {"Origin": "http://localhost:3000", "Sec-Fetch-Site": "cross-site"},
            ):
                blocked = await client.post(PREFIX + "/repositories", headers=headers, json={})
                assert blocked.status_code == 403
            for origin in ("http://127.0.0.1:3000", "http://localhost:8000"):
                invalid = await client.post(
                    PREFIX + "/repositories", headers={"Origin": origin}, json={}
                )
                assert invalid.status_code == 422
                assert invalid.headers["cache-control"] == "no-store"

    asyncio.run(scenario())


def test_busy_database_response(monkeypatch: pytest.MonkeyPatch):
    def unavailable():
        raise PoolTimeout("private database diagnostics")

    monkeypatch.setattr("app.core.http.get_session_factory", unavailable)

    async def scenario():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            response = await client.get(PREFIX + "/repositories")
            assert response.status_code == 503
            assert response.headers["retry-after"] == "3"
            assert response.headers["cache-control"] == "no-store"
            assert response.json()["code"] == "database_busy"
            assert "private" not in response.text

    asyncio.run(scenario())


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_publish_explore_and_delete_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UNDERSTOOD_ALLOW_SOURCE_SHARING", "false")
    monkeypatch.setenv("UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING", "false")
    engine = get_engine()
    schema = f"api_test_{uuid4().hex}"
    isolated = engine.execution_options(schema_translate_map={None: schema})
    factory = sessionmaker(isolated, expire_on_commit=False)
    monkeypatch.setattr("app.core.http.get_session_factory", lambda: factory)

    async def scenario() -> None:
        name = uuid4().hex
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            result = await client.post(
                PREFIX + "/repositories", json={"url": f"https://github.com/fixtures/{name}"}
            )
            assert result.status_code == 202, result.text
            job = result.json()
            repository = f"/repositories/{job['repository_id']}"
            try:
                status = await client.get(PREFIX + f"/ingestion-jobs/{job['job_id']}")
                assert status.json()["status"] == "queued"
                assert (await client.get(PREFIX + repository + "/versions")).json() == []

                snapshot = Snapshot(
                    f"github:fixtures/{name}",
                    name,
                    "main",
                    "a" * 40,
                    (
                        SourceFile(
                            "lib.py", Language.PYTHON, "def hello():\n    return 1\n", "b" * 64
                        ),
                        SourceFile(
                            "ui.py",
                            Language.PYTHON,
                            "def checked_state(saved):\n    return bool(saved)\n",
                            "c" * 64,
                        ),
                    ),
                )
                monkeypatch.setattr(
                    "app.ingestion.worker.load_github_snapshot", lambda *_args, **_kwargs: snapshot
                )
                assert run_once(factory, prepare_projection=_prepare)

                details = (await client.get(PREFIX + repository)).json()
                version_id = details["latest_version"]["id"]
                base = PREFIX + repository + f"/versions/{version_id}"
                data = (await client.get(base + "/files")).json()
                assert data[0]["path"] == "lib.py"
                excerpt = (await client.get(base + f"/files/{data[0]['id']}?start=2")).json()
                assert excerpt["text"] == "    return 1"
                symbol_data = (await client.get(base + "/symbols")).json()
                hello = next(item for item in symbol_data if item["label"] == "hello")
                graph = await client.get(base + "/graph", params={"focus": hello["id"]})
                assert graph.status_code == 200, graph.text
                assert graph.json()["edges"]
                with factory.begin() as session:
                    session.add(
                        GraphNode(
                            id="stale",
                            version_id=UUID(version_id),
                            kind="external",
                            label="outdated module",
                            provenance="unresolved",
                        )
                    )
                repeat = await client.post(PREFIX + repository + "/reindex")
                assert repeat.status_code == 202, repeat.text
                assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)
                with factory() as session:
                    saved = session.get(RepositoryVersion, UUID(version_id))
                    assert saved is not None and saved.index_revision == INDEX_REVISION
                    assert session.get(GraphNode, (UUID(version_id), "stale")) is None
                    assert session.get(GraphNode, (UUID(version_id), hello["id"])) is not None
                search = await client.post(base + "/search", json={"query": "hello"})
                assert search.status_code == 200, search.text
                assert search.json()["results"][0]["path"] == "lib.py"
                question = {"question": "What does hello return?", "context": "hello"}
                offline = await client.post(base + "/questions", json=question)
                assert offline.status_code == 200
                assert offline.json()["evidence_status"] == "unverified"
                assert offline.json()["insufficient_evidence"]
                assert offline.json()["citations"][0]["path"] == "lib.py"
                local = {**question, "local_only": True}
                before = engine.pool.checkedout()
                stream = await client.post(base + "/questions/stream", json=local)
                assert stream.headers["cache-control"] == "no-store"
                assert "event: complete" in stream.text and "lib.py" in stream.text
                assert engine.pool.checkedout() == before

                async def read(index):
                    started = perf_counter()
                    if index % 2:
                        result = await client.post(base + "/questions", json=local)
                        assert result.status_code == 200
                        assert result.json()["citations"][0]["path"] == "lib.py"
                    else:
                        result = await client.get(base + f"/files/{data[0]['id']}?start=2")
                        assert result.status_code == 200
                        assert result.json()["text"] == "    return 1"
                    assert result.headers["cache-control"] == "no-store"
                    return (perf_counter() - started) * 1000

                # Mixed local reads in three waves. Timings vary by runner.
                timings = []
                for _ in range(3):
                    timings.extend(await asyncio.gather(*(read(i) for i in range(8))))
                p95 = quantiles(timings, n=100, method="inclusive")[94]
                print(
                    f"24 local reads at concurrency 8: p50={median(timings):.1f}ms p95={p95:.1f}ms"
                )
                assert engine.pool.checkedout() == before

                class Grounded:
                    def generate_structured(self, _system, payload):
                        item = payload["evidence"][0]
                        assert item["text"].endswith("return 1")
                        return {
                            "insufficient_evidence": False,
                            "claims": [
                                {
                                    "text": "hello returns 1.",
                                    "citation_ids": [item["id"]],
                                    "support": "direct",
                                }
                            ],
                        }

                monkeypatch.setattr(
                    "app.retrieval.routes.configured_v3_generator", lambda: Grounded()
                )
                supported = await client.post(base + "/questions", json=question)
                assert supported.status_code == 200
                assert supported.json()["evidence_status"] == "sufficient"
                assert not supported.json()["insufficient_evidence"]
                calls = []

                class MultiPart:
                    def generate_structured(self, _system, payload):
                        files = {item["path"]: item["id"] for item in payload["evidence"]}
                        calls.append(set(files))
                        answer = {
                            "insufficient_evidence": False,
                            "claims": [
                                {"text": "hello returns 1.", "citation_ids": [files["lib.py"]]}
                            ],
                        }
                        if "ui.py" in files:
                            answer["claims"].append(
                                {
                                    "text": "The checked state follows the saved selection.",
                                    "citation_ids": [files["ui.py"]],
                                }
                            )
                        else:
                            answer["limitation"] = (
                                "The checkbox implementation is outside this file."
                            )
                        return answer

                monkeypatch.setattr(
                    "app.retrieval.routes.configured_v3_generator", lambda: MultiPart()
                )
                parts = {
                    "question": (
                        "What value does the hello function return? "
                        "When does the picker mark a saved value checked?"
                    ),
                    "director": True,
                }
                combined = await client.post(base + "/questions", json=parts)
                assert combined.status_code == 200, combined.text
                assert combined.json()["evidence_status"] == "sufficient"
                assert combined.json()["diagnostics"]["question_parts"] == 2
                assert calls == [{"lib.py", "ui.py"}]
                scoped = await client.post(
                    base + "/questions", json={**parts, "path_prefix": "lib.py"}
                )
                assert scoped.status_code == 200, scoped.text
                assert scoped.json()["evidence_status"] == "partial"
                assert calls == [{"lib.py", "ui.py"}, {"lib.py"}]

                wrong_version = base.rsplit("/", 1)[0] + f"/{uuid4()}"
                assert (
                    await client.post(wrong_version + "/questions", json=question)
                ).status_code == 404
            finally:
                assert (await client.delete(PREFIX + repository)).status_code == 204
            deleted = await client.get(PREFIX + f"/ingestion-jobs/{job['job_id']}")
            assert deleted.status_code == 404

    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated)
        asyncio.run(scenario())
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
