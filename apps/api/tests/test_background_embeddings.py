"""Unit tests for batched background embedding indexing."""

from uuid import uuid4

from app.intelligence.providers import ProviderUnavailable
from app.retrieval.index import embed_snapshot


class FakeEmbedder:
    def __init__(self, *, fail_after: int | None = None):
        self.key = "fake-embedder-v1"
        self.calls: list[list[str]] = []
        self.fail_after = fail_after

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise ProviderUnavailable("Provider offline")
        return [[1.0, 0.0] for _ in texts]


class FakeSession:
    def __init__(self, batches: list[list[tuple[str, str]]]):
        self.batches = list(batches)
        self.inserted: list[dict] = []

    def execute(self, stmt, params=None):
        if params is not None:
            self.inserted.extend(params)
            return None
        if self.batches:
            return self.batches.pop(0)
        return []


def test_embed_snapshot_deduplicates_and_batches():
    session = FakeSession(
        [
            [("h1", "def a(): pass"), ("h1", "def a(): pass"), ("h2", "def b(): pass")],
            [("h3", "def c(): pass")],
            [],
        ]
    )
    embedder = FakeEmbedder()
    count = embed_snapshot(session, uuid4(), embedder, batch_size=2, max_chunks=10)
    assert count == 3
    assert [row["content_hash"] for row in session.inserted] == ["h1", "h2", "h3"]
    assert len(embedder.calls) == 2


def test_embed_snapshot_stops_gracefully_on_provider_error():
    session = FakeSession(
        [
            [("h1", "one")],
            [("h2", "two")],
        ]
    )
    embedder = FakeEmbedder(fail_after=1)
    count = embed_snapshot(session, uuid4(), embedder, batch_size=1, max_chunks=10)
    assert count == 1
    assert len(session.inserted) == 1
