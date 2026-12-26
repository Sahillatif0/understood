import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from hashlib import sha256
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.architecture.models import GraphNode
from app.experience.models import Briefing
from app.intelligence.providers import Embedder, ProviderUnavailable
from app.repositories.models import SourceFile
from app.retrieval.models import ChunkEmbedding, CodeChunk

MAX_LINES = 45
MAX_CHARS = 3200
EMBED_BATCH = 16
PUBLICATION_LIMIT = 512
CAMEL_CASE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
WORD = re.compile(r"[^\W_]+", re.UNICODE)
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")
STOP_WORDS = frozenset(
    "a an and are as at be by can could do does for from how i in is it "
    "me my of on or show the this to what when where which who why will with would".split()
)


def terms(text: str) -> list[str]:
    return WORD.findall(CAMEL_CASE.sub(" ", text).lower())


def query_terms(text: str) -> list[str]:
    return list(dict.fromkeys(term for term in terms(text) if term not in STOP_WORDS))[:24]


def index_snapshot(session: Session, version_id: UUID) -> None:
    symbols: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    rows = session.execute(
        select(GraphNode.path, GraphNode.start_line, GraphNode.end_line, GraphNode.label)
        .where(
            GraphNode.version_id == version_id,
            GraphNode.kind.in_(("class", "function", "method")),
        )
        .order_by(GraphNode.path, GraphNode.start_line, GraphNode.end_line, GraphNode.id)
    )
    for path, start, end, label in rows:
        if path is not None and start is not None and end is not None:
            symbols[path].append((start, end, label))

    files = session.scalars(select(SourceFile).where(SourceFile.version_id == version_id))
    for file in files:
        rows = list(_chunk_rows(file, symbols[file.path]))
        if rows:
            session.execute(
                insert(CodeChunk).on_conflict_do_nothing(constraint="uq_code_chunks_file_line"),
                rows,
            )


def _chunk_rows(file: SourceFile, symbols: Iterable[tuple[int, int, str]]) -> Iterator[dict]:
    # SourceFile text must use the same line slicing as source-navigation routes.
    lines = file.text.splitlines()
    boundaries = {1, len(lines) + 1}
    by_start: dict[int, list[tuple[int, int, str]]] = defaultdict(list)
    for start, end, label in symbols:
        if 1 <= start <= end <= len(lines):
            boundaries.update((start, end + 1))
            by_start[start].append((start, end, label))

    headings: dict[int, str] = {}
    if file.language == "markdown":
        for line, text in enumerate(lines, 1):
            if heading := HEADING.match(text):
                boundaries.add(line)
                headings[line] = heading.group(1)

    active: list[tuple[int, int, str]] = []
    heading_label = None
    ordered = sorted(boundaries)
    for start, end in zip(ordered, ordered[1:], strict=False):
        active = [item for item in active if item[1] >= end - 1]
        active.extend(by_start[start])
        heading_label = headings.get(start, heading_label)
        symbol = (
            min(active, key=lambda item: (item[1] - item[0], item[2]))[2]
            if active
            else heading_label
        )
        for low, high, excerpt in _bounded_spans(lines, start, end):
            if excerpt.strip():
                yield {
                    "file_id": file.id,
                    "start_line": low,
                    "end_line": high,
                    "symbol": symbol,
                    "text": excerpt,
                    "content_hash": sha256(excerpt.encode("utf-8")).hexdigest(),
                    "search_text": " ".join(terms(f"{file.path} {symbol or ''} {excerpt}")),
                }


def _bounded_spans(lines: list[str], start: int, stop: int) -> Iterator[tuple[int, int, str]]:
    low = start
    while low < stop:
        high = low
        excerpt = []
        size = 0
        while high < min(stop, low + MAX_LINES):
            line = lines[high - 1][:MAX_CHARS]
            if excerpt and size + len(line) + 1 > MAX_CHARS:
                break
            excerpt.append(line)
            size += len(line) + 1
            high += 1
        yield low, high - 1, "\n".join(excerpt)
        low = high


def embedding_lock(session: Session, version_id: UUID) -> bool:
    key = int.from_bytes(version_id.bytes[:8], "big", signed=True)
    return bool(session.scalar(select(func.pg_try_advisory_xact_lock(key))))


def embedding_coverage(session: Session, version_id: UUID, key: str | None) -> dict:
    total, ready = session.execute(
        select(func.count(CodeChunk.id), func.count(ChunkEmbedding.content_hash))
        .join(SourceFile, SourceFile.id == CodeChunk.file_id)
        .outerjoin(
            ChunkEmbedding,
            and_(
                ChunkEmbedding.content_hash == CodeChunk.content_hash,
                ChunkEmbedding.provider_key == key,
            ),
        )
        .where(SourceFile.version_id == version_id)
    ).one()
    status = session.get(Briefing, (version_id, f"embedding-status:{key}")) if key else None
    reason = status.document["reason"] if status and ready < total else None
    return {"total": total, "ready": ready if key else None, "reason": reason}


def record_embedding_run(session: Session, version_id: UUID, key: str, count: int, limit: int):
    document = {"reason": "limit" if count == limit else "provider"}
    session.merge(Briefing(version_id=version_id, key=f"embedding-status:{key}", document=document))
    session.flush()


def embed_snapshot(
    session: Session,
    version_id: UUID,
    embedder: Embedder,
    *,
    batch_size: int = EMBED_BATCH,
    max_chunks: int = PUBLICATION_LIMIT,
) -> int:
    """Populate missing ChunkEmbedding rows for a published version.

    Deduplicates chunks by content_hash so unchanged code across revisions is not
    re-embedded. Stops gracefully if the embedding provider becomes unavailable.
    """
    embedded = 0
    batch_size = max(1, min(EMBED_BATCH, batch_size))
    while embedded < max_chunks:
        remaining = max_chunks - embedded
        limit = min(batch_size, remaining)
        pending = list(
            session.execute(
                select(CodeChunk.content_hash, CodeChunk.text)
                .join(SourceFile, SourceFile.id == CodeChunk.file_id)
                .outerjoin(
                    ChunkEmbedding,
                    and_(
                        ChunkEmbedding.content_hash == CodeChunk.content_hash,
                        ChunkEmbedding.provider_key == embedder.key,
                    ),
                )
                .where(
                    SourceFile.version_id == version_id,
                    ChunkEmbedding.provider_key.is_(None),
                )
                .order_by(SourceFile.path, CodeChunk.start_line)
                .limit(limit * 2)
            )
        )
        unique: dict[str, str] = {}
        for digest, text in pending:
            if digest not in unique:
                unique[digest] = text
            if len(unique) >= limit:
                break
        if not unique:
            break
        try:
            vectors = embedder.embed(list(unique.values()))
        except ProviderUnavailable:
            break
        if len(vectors) != len(unique):
            break
        records = [
            {"content_hash": digest, "provider_key": embedder.key, "vector": vector}
            for digest, vector in zip(unique, vectors, strict=True)
        ]
        session.execute(insert(ChunkEmbedding).on_conflict_do_nothing(), records)
        embedded += len(records)
    return embedded
