import re
from collections import defaultdict
from collections.abc import Sequence
from heapq import nsmallest
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased, defer

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.providers import Embedder, ProviderUnavailable
from app.repositories.models import SourceFile
from app.retrieval.index import index_snapshot, query_terms, terms
from app.retrieval.models import ChunkEmbedding, CodeChunk

type SearchMode = Literal["keyword", "semantic", "hybrid", "graph"]

RESULT_POOL = 40
EMBED_BATCH = 16
VECTOR_FETCH_SIZE = 128
CALL_SEED_LIMIT = 8
CALL_EVIDENCE_LIMIT = 2
RELATED_TERMS = {
    "access": "authorize authorization permission permissions",
    "permissions": "authorize authorization permission",
    "login": "authenticate authentication signin",
    "logout": "signout revoke",
    "signup": "register registration",
    "retrieve": "fetch lookup get",
    "persist": "save insert write",
    "remove": "delete destroy",
}
EXCERPT_FIELDS = (
    defer(SourceFile.text),
    defer(CodeChunk.search_vector),
    defer(CodeChunk.search_text),
)


class Excerpt(BaseModel):
    id: UUID
    file_id: UUID
    path: str
    language: str
    start_line: int
    end_line: int
    symbol: str | None
    text: str
    score: float


class SemanticCoverage(BaseModel):
    indexed: int = 0
    total: int = 0


class SearchResult(BaseModel):
    mode: SearchMode
    results: list[Excerpt]
    semantic_coverage: SemanticCoverage | None = None


def search(
    db: Session,
    version_id: UUID,
    query: str,
    *,
    language: str | None = None,
    path_prefix: str | None = None,
    preferred_path: str | None = None,
    preferred_line: int | None = None,
    limit: int = 8,
    mode: SearchMode = "hybrid",
    embedder: Embedder | None = None,
) -> SearchResult:
    base = (
        select(CodeChunk, SourceFile)
        .join(SourceFile, SourceFile.id == CodeChunk.file_id)
        .where(SourceFile.version_id == version_id)
    )
    # Support snapshots that were published before the retrieval migration.
    if db.scalar(base.with_only_columns(CodeChunk.id).limit(1)) is None:
        index_snapshot(db, version_id)
    if language:
        base = base.where(SourceFile.language == language)
    if path_prefix:
        prefix = path_prefix.rstrip("/")
        base = base.where(
            (SourceFile.path == prefix) | SourceFile.path.startswith(prefix + "/", autoescape=True)
        )
    keywords = (
        _keyword(db, base, query, prefer_phrase=True)
        if mode == "keyword"
        else _keyword(db, base, query)
    )
    # Only broaden empty results. Keep literal searches and embedding inputs intact.
    if not keywords and mode in {"graph", "hybrid"}:
        related = " ".join(RELATED_TERMS[t] for t in query_terms(query) if t in RELATED_TERMS)
        if related:
            keywords = _keyword(db, base, related)
    semantic = []
    coverage = None
    if mode != "keyword" and embedder is not None:
        try:
            semantic, coverage = _semantic(db, base, query, keywords, embedder)
        except ProviderUnavailable:
            # The local index remains available when a configured provider fails.
            pass

    if mode == "semantic" and semantic:
        selected = semantic
        effective: SearchMode = "semantic"
    elif semantic:
        selected = _fuse(keywords, semantic)
        effective = "hybrid"
    else:
        selected = keywords
        effective = "keyword"

    preferred_row = None
    if preferred_path and not path_prefix and limit > 1:
        # Keep one previous excerpt near the top without restricting repository-wide search.
        # The exact cited line also works for follow-ups with no useful lexical overlap.
        preferred = base.options(*EXCERPT_FIELDS).where(SourceFile.path == preferred_path)
        if preferred_line is not None:
            preferred = preferred.where(
                CodeChunk.start_line <= preferred_line, CodeChunk.end_line >= preferred_line
            )
        preferred_row = db.execute(
            preferred.order_by(CodeChunk.symbol.is_(None), CodeChunk.start_line).limit(1)
        ).first()

    follow_calls = mode == "hybrid" and bool(
        re.search(r"\b(?:calls?|called|callers?|callees?|invokes?|invoked)\b", query, re.I)
    )
    if (mode == "graph" or follow_calls) and (selected or preferred_row is not None) and limit > 1:
        # Follow calls from relevant candidates even if prose or file headers rank higher.
        callers = selected[: min(limit, CALL_SEED_LIMIT)]
        if preferred_row is not None:
            # Follow calls even when a short follow-up has no lexical overlap.
            anchor = (*preferred_row, 0.0)
            callers = [anchor, *(r for r in callers if r[0].id != anchor[0].id)][:CALL_SEED_LIMIT]
            if not selected:
                selected = [anchor]
        focused = [
            row
            for row in selected
            if row[0].symbol and row[0].symbol.casefold() in query.casefold()
        ]
        seeds = focused[:1] if focused else selected[: min(3, limit - 1)]
        expanded = _expand(db, base, version_id, seeds, query=query, symbols_only=bool(focused))
        neighbors = [row for row in expanded if row[0].id != selected[0][0].id]
        if neighbors:
            neighbor_ids = {row[0].id for row in neighbors}
            selected = (
                selected[:1]
                + neighbors
                + [row for row in selected[1:] if row[0].id not in neighbor_ids]
            )[:limit]
            effective = "graph"

        if limit >= 4 and (linked := _call_evidence(db, base, version_id, callers)):
            # Investigate one level beyond the initial helpers, within the same scope.
            # Keep the first hop ahead of deeper evidence and never revisit a chunk.
            known = {row[0].id for row in callers}
            helpers = [row for row in linked if row[0].id not in known]
            if helpers and limit > len(linked):
                known.update(row[0].id for row in linked)
                deeper = _call_evidence(db, base, version_id, helpers)
                linked.extend(row for row in deeper if row[0].id not in known)
            # Reserve a small slice for caller + helper, without replacing the leading hits.
            reserved = {row[0].id for row in linked}
            head = selected[:2]
            leading = {row[0].id for row in head}
            selected = [
                *head,
                *(row for row in linked if row[0].id not in leading),
                *(row for row in selected[2:] if row[0].id not in reserved),
            ]
            effective = "graph"

    if preferred_row is not None:
        row = preferred_row
        if not selected or selected[0][0].id != row[0].id:
            # When the top hit is a copy, keep the requested location as its provenance.
            if selected and selected[0][0].content_hash == row[0].content_hash:
                selected[0] = (*row, selected[0][2])
            else:
                selected = [
                    *selected[:1],
                    (*row, 0.0),
                    *(item for item in selected[1:] if item[0].id != row[0].id),
                ]

    seen = set()
    excerpts = []
    for chunk, file, score in selected:
        if chunk.content_hash in seen:
            continue
        seen.add(chunk.content_hash)
        excerpts.append(
            Excerpt(
                id=chunk.id,
                file_id=file.id,
                path=file.path,
                language=file.language,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                symbol=chunk.symbol,
                text=chunk.text,
                score=score,
            )
        )
        if len(excerpts) >= limit:
            break
    return SearchResult(mode=effective, results=excerpts, semantic_coverage=coverage)


type RankedChunk = tuple[CodeChunk, SourceFile, float]


def cited_calls(db: Session, version_id: UUID, citations: list[Excerpt]) -> list[dict]:
    """Only link calls whose call site and definition are both visible to the reader."""
    if len({item.path for item in citations}) < 2:
        return []

    def cited(path, line):
        return or_(
            *(
                and_(path == item.path, line.between(item.start_line, item.end_line))
                for item in citations
            )
        )

    links = db.execute(
        select(
            GraphEdge.path,
            GraphEdge.start_line,
            GraphNode.path,
            GraphNode.start_line,
            GraphEdge.provenance,
        )
        .join(
            GraphNode,
            and_(GraphNode.version_id == GraphEdge.version_id, GraphNode.id == GraphEdge.target),
        )
        .where(
            GraphEdge.version_id == version_id,
            GraphEdge.kind == "calls",
            GraphEdge.provenance.in_(("verified", "inferred")),
            GraphNode.kind.in_(("function", "method")),
            GraphEdge.path != GraphNode.path,
            cited(GraphEdge.path, GraphEdge.start_line),
            cited(GraphNode.path, GraphNode.start_line),
        )
        .distinct()
        .order_by(GraphEdge.path, GraphEdge.start_line, GraphNode.path, GraphNode.start_line)
        .limit(8)
    )
    return [
        {
            "from_path": source,
            "from_line": call,
            "to_path": target,
            "to_line": definition,
            "support": "direct" if provenance == "verified" else "inferred",
        }
        for source, call, target, definition, provenance in links
    ]


def _keyword(db: Session, base, query: str, *, prefer_phrase: bool = False) -> list[RankedChunk]:
    terms = query_terms(query)
    if not terms:
        return []
    ts_query = func.to_tsquery(text("'simple'::regconfig"), " | ".join(terms))
    score = func.ts_rank_cd(CodeChunk.search_vector, ts_query)
    statement = (
        base.options(*EXCERPT_FIELDS)
        .add_columns(score)
        .where(CodeChunk.search_vector.op("@@")(ts_query))
        .order_by(score.desc(), SourceFile.path, CodeChunk.start_line)
        .limit(RESULT_POOL)
    )
    rows = [(chunk, file, rank) for chunk, file, rank in db.execute(statement)]
    identifiers = list(
        dict.fromkeys(
            word
            for word in re.findall(r"\b[A-Za-z][\w]*(?:\.[A-Za-z_]\w*)?\b", query)
            if "_" in word
            or "." in word
            or any(c.isupper() for c in word[1:])
            or word.casefold() in terms
        )
    )[:24]
    paths = re.findall(r"(?<![\w./-])(?:[\w.-]+/)*[\w.-]+\.\w+\b", query)[:8]
    if identifiers or paths:
        exact = db.execute(
            base.options(*EXCERPT_FIELDS)
            .where(or_(CodeChunk.symbol.in_(identifiers), SourceFile.path.in_(paths)))
            .order_by(
                SourceFile.path.in_(paths).desc(),
                CodeChunk.symbol.in_(identifiers).desc(),
                SourceFile.path,
                CodeChunk.start_line,
            )
            .limit(8)
        )
        exact_rows = [(chunk, file, 1.0) for chunk, file in exact]
        ids = {chunk.id for chunk, _, _ in exact_rows}
        rows = exact_rows + [row for row in rows if row[0].id not in ids]
    normalized = query.casefold()
    examples = {term for term in terms if re.fullmatch(r"\d+[a-z]+", term)}
    words = re.findall(r"\w+", normalized)
    phrase = (
        re.compile(r"\b" + r"\s+".join(map(re.escape, words)) + r"\b")
        if prefer_phrase and 2 <= len(words) <= 6
        else None
    )
    rows.sort(
        key=lambda row: (
            row[1].path not in paths,
            not bool(phrase and phrase.search(row[0].text.casefold())),
            not bool(
                row[0].symbol and len(row[0].symbol) >= 4 and row[0].symbol.casefold() in normalized
            ),
            -len(examples.intersection(re.findall(r"\b\d+[a-z]+\b", row[0].text.lower())))
            if examples
            else 0,
            -row[2],
            row[1].path,
            row[0].start_line,
        )
    )
    # Example values often rank a parameterized test first. Pair it with a
    # unique same-language definition without claiming a verified call edge.
    if rows and (rows[0][0].symbol or "").startswith("test_"):
        test, source, _ = rows[0]
        name = test.symbol.removeprefix("test_")
        if name and name not in identifiers and test.symbol not in identifiers:
            implementations = db.execute(
                base.options(*EXCERPT_FIELDS)
                .where(
                    SourceFile.language == source.language,
                    SourceFile.id != source.id,
                    CodeChunk.symbol == name,
                )
                .order_by(SourceFile.path, CodeChunk.start_line)
                .limit(8)
            ).all()
            if len(implementations) < 8 and len({f.id for _, f in implementations}) == 1:
                chunk, file = implementations[0]
                rows = [rows[0], (chunk, file, 0.0), *(r for r in rows[1:] if r[0].id != chunk.id)]
    return rows


def _semantic(
    db: Session,
    base,
    query: str,
    keywords: list[RankedChunk],
    embedder: Embedder,
) -> tuple[list[RankedChunk], SemanticCoverage]:
    embedding_match = and_(
        ChunkEmbedding.content_hash == CodeChunk.content_hash,
        ChunkEmbedding.provider_key == embedder.key,
    )
    missing = base.outerjoin(ChunkEmbedding, embedding_match).where(
        ChunkEmbedding.provider_key.is_(None)
    )
    if keywords:
        keyword_ids = [row[0].id for row in keywords[:EMBED_BATCH]]
        missing = missing.order_by(CodeChunk.id.in_(keyword_ids).desc())
    pending = db.execute(
        missing.with_only_columns(CodeChunk.content_hash, CodeChunk.text)
        .order_by(SourceFile.path, CodeChunk.start_line)
        .limit(EMBED_BATCH)
    )
    unique = {digest: excerpt for digest, excerpt in pending}
    vectors = embedder.embed([query, *unique.values()])
    if len(vectors) != len(unique) + 1:
        raise ProviderUnavailable("Embedding batch size did not match.")
    if unique:
        records = [
            {"content_hash": digest, "provider_key": embedder.key, "vector": vector}
            for digest, vector in zip(unique, vectors[1:], strict=True)
        ]
        db.execute(insert(ChunkEmbedding).on_conflict_do_nothing(), records)

    candidates = db.execute(
        base.outerjoin(ChunkEmbedding, embedding_match)
        .with_only_columns(CodeChunk.id, ChunkEmbedding.vector)
        .execution_options(yield_per=VECTOR_FETCH_SIZE)
    )
    match = vectors[0]
    coverage = SemanticCoverage()

    def scores():
        for identifier, vector in candidates:
            coverage.total += 1
            if vector is None or len(match) != len(vector):
                continue
            coverage.indexed += 1
            yield identifier, sum(a * b for a, b in zip(match, vector, strict=True))

    # Stream all scoped vectors. Keep only the best hits, independent of file order.
    ranked = nsmallest(
        RESULT_POOL,
        scores(),
        key=lambda row: (-row[1], row[0]),
    )
    ranked = [(identifier, score) for identifier, score in ranked if score > 0]
    rows = db.execute(
        base.options(*EXCERPT_FIELDS).where(CodeChunk.id.in_([item[0] for item in ranked]))
    )
    by_id = {chunk.id: (chunk, file) for chunk, file in rows}
    return [(*by_id[identifier], score) for identifier, score in ranked], coverage


def _fuse(*streams: Sequence[RankedChunk]) -> list[RankedChunk]:
    scores: dict[UUID, float] = defaultdict(float)
    rows = {}
    for stream in streams:
        for rank, (chunk, file, _) in enumerate(stream, 1):
            rows[chunk.id] = (chunk, file)
            scores[chunk.id] += 1 / (60 + rank)
    ordering = sorted(scores, key=lambda key: (-scores[key], key))
    return [(*rows[identifier], scores[identifier]) for identifier in ordering]


def _call_evidence(
    db: Session, base, version_id: UUID, callers: list[RankedChunk]
) -> list[RankedChunk]:
    """Follow a bounded set of statically resolved cross-file calls in retrieved spans."""
    candidates = [
        (chunk, file, score)
        for chunk, file, score in callers
        if file.language not in {"markdown", "json", "text", "yaml", "toml"}
    ]
    if not candidates:
        return []
    call_spans = [
        and_(
            GraphEdge.path == file.path,
            GraphEdge.start_line.between(chunk.start_line, chunk.end_line),
        )
        for chunk, file, _ in candidates
    ]
    priority = case(*[(span, rank) for rank, span in enumerate(call_spans)], else_=len(call_spans))
    target = aliased(GraphNode)
    linked = db.execute(
        base.options(*EXCERPT_FIELDS)
        .join(
            target,
            and_(
                target.version_id == version_id,
                target.path == SourceFile.path,
                target.start_line.between(CodeChunk.start_line, CodeChunk.end_line),
            ),
        )
        .join(
            GraphEdge,
            and_(GraphEdge.target == target.id, GraphEdge.version_id == target.version_id),
        )
        .add_columns(priority.label("caller_rank"))
        .where(
            target.kind.in_(("function", "method")),
            GraphEdge.kind == "calls",
            GraphEdge.provenance != "unresolved",
            GraphEdge.path != target.path,
            or_(*call_spans),
        )
        .order_by(
            priority, GraphEdge.start_line, SourceFile.path, CodeChunk.start_line, CodeChunk.id
        )
        .limit(CALL_SEED_LIMIT * 2)
    )
    rows: dict[UUID, RankedChunk] = {}
    seen_helpers = set()
    for helper, file, rank in linked:
        if helper.id not in seen_helpers:
            seen_helpers.add(helper.id)
            caller = candidates[rank]
            rows.setdefault(caller[0].id, caller)
            rows.setdefault(helper.id, (helper, file, 0.0))
        if len(seen_helpers) >= CALL_EVIDENCE_LIMIT:
            break
    return list(rows.values())


def _expand(
    db: Session,
    base,
    version_id: UUID,
    seeds: list[RankedChunk],
    *,
    query: str,
    symbols_only: bool = False,
) -> list[RankedChunk]:
    paths = {row[1].path for row in seeds}
    # Edges already carry the source path. Resolve only the requested symbols and
    # their target IDs before reading definitions, even on a freshly built index
    # where the planner has no statistics for this snapshot.
    edges = select(GraphEdge.target).where(
        GraphEdge.version_id == version_id,
        GraphEdge.kind.in_(("calls", "imports", "reexports")),
        GraphEdge.path.in_(paths),
        GraphEdge.provenance != "unresolved",
    )
    if symbols_only:
        seed_symbols = {row[0].symbol for row in seeds if row[0].symbol}
        source_ids = list(
            db.scalars(
                select(GraphNode.id).where(
                    GraphNode.version_id == version_id,
                    GraphNode.path.in_(paths),
                    GraphNode.label.in_(seed_symbols),
                )
            )
        )
        edges = edges.where(GraphEdge.source.in_(source_ids))
    targets = list(db.scalars(edges.distinct()))
    if not targets:
        return []
    candidates = db.execute(
        select(GraphNode.path, GraphNode.start_line, GraphNode.kind)
        .where(
            GraphNode.version_id == version_id,
            GraphNode.id.in_(targets),
            GraphNode.path.not_in(paths),
            GraphNode.path.is_not(None),
        )
        .order_by(GraphNode.path, (GraphNode.kind == "file"), GraphNode.start_line)
        .limit(8)
    )
    selected = {}
    extra = []
    for path, line, kind in candidates:
        if path in selected:
            continue
        statement = base.options(*EXCERPT_FIELDS).where(SourceFile.path == path)
        if kind == "file":
            # A module import points to line 1, not to the code using that import.
            # Look for query-related implementation in a bounded set of chunks.
            query_words = query_terms(query)
            statement = statement.order_by(CodeChunk.symbol.is_(None))
            if query_words:
                ts_query = func.to_tsquery(text("'simple'::regconfig"), " | ".join(query_words))
                statement = statement.order_by(
                    func.ts_rank_cd(CodeChunk.search_vector, ts_query).desc()
                )
            options = list(db.execute(statement.order_by(CodeChunk.start_line).limit(24)))
            words = set(query_words)
            options.sort(
                key=lambda item: (
                    item[0].symbol is None,
                    -len(words.intersection(terms(item[0].text))),
                    -(item[0].end_line - item[0].start_line),
                    item[0].start_line,
                )
            )
            if options:
                selected[path] = (*options[0], 0.0)
                # A handler and its binding can fall into separate chunks.
                if len(options) > 1 and words.intersection(terms(options[1][0].text)):
                    extra.append((*options[1], 0.0))
        else:
            if line is not None:
                statement = statement.where(
                    CodeChunk.start_line <= line, CodeChunk.end_line >= line
                )
            row = db.execute(statement.order_by(CodeChunk.start_line).limit(1)).first()
            if row is not None:
                selected[path] = (*row, 0.0)
        if len(selected) == 2:
            break
    return [*selected.values(), *extra[:1]]
