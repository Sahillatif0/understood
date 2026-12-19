"""Measure the repository graph and scoped retrieval on a manually labeled fixture."""

# The standalone script adds the API package to sys.path before app imports.
# ruff: noqa: E402

import argparse
import json
import sys
from datetime import UTC, datetime
from hashlib import sha1, sha256
from math import ceil
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "apps" / "api"))

from app.architecture.indexing import Projection, persist_projection, prepare_snapshot
from app.core.database import get_session_factory
from app.ingestion.models import Language, Snapshot, SourceFile
from app.intelligence.providers import configured_embedder
from app.repositories.models import Repository, RepositoryVersion, Workspace
from app.repositories.models import SourceFile as StoredFile
from app.retrieval.answers import Answer, answer_question
from app.retrieval.index import index_snapshot
from app.retrieval.routes import QuestionRequest, resolve_question_symbol
from app.retrieval.search import SearchMode, search
from sqlalchemy import text

LANGUAGES = {
    ".md": Language.MARKDOWN,
    ".py": Language.PYTHON,
    ".ts": Language.TYPESCRIPT,
    ".tsx": Language.TSX,
}
TOP_K = 5


def load_fixture(project: bool = False) -> Snapshot:
    root = HERE.parent / "apps" / "api" if project else HERE / "fixture"
    paths = (root / "app").rglob("*.py") if project else root.rglob("*")
    files = []
    for path in sorted(paths):
        if path.suffix in LANGUAGES and path.is_file() and not path.is_symlink():
            content = path.read_bytes().replace(b"\r\n", b"\n")
            files.append(
                SourceFile(
                    path.relative_to(root).as_posix(),
                    LANGUAGES[path.suffix],
                    content.decode("utf-8"),
                    sha256(content).hexdigest(),
                )
            )
    # This is a fixture revision, derived from its paths and bytes rather than Git.
    identity = sha1(usedforsecurity=False)
    for file in files:
        identity.update(file.path.encode() + b"\0" + file.content_hash.encode())
    return Snapshot(
        "local:benchmark-api" if project else "local:benchmark-orders",
        "Understood API" if project else "Order history",
        None,
        identity.hexdigest(),
        tuple(files),
    )


def compare(measured: set[tuple], expected: list[list]) -> dict:
    truth = {tuple(item) for item in expected}
    overlap = measured & truth
    return {
        "precision": len(overlap) / len(measured) if measured else 0.0,
        "recall": len(overlap) / len(truth) if truth else 0.0,
        "predicted": len(measured),
        "expected": len(truth),
        "missing": sorted(truth - measured),
        "unexpected": sorted(measured - truth),
    }


def graph_results(projection: Projection, expected: dict) -> dict:
    by_id = {node.id: node for node in projection.nodes}
    symbols = {
        (node.path, node.kind, node.label)
        for node in projection.nodes
        if node.kind in {"class", "function", "method"}
    }
    resolved = set()
    unresolved = set()
    frameworks = set()
    for edge in projection.edges:
        if edge.kind in {"imports", "calls", "reexports"}:
            rows = unresolved if edge.provenance == "unresolved" else resolved
            rows.add(
                (
                    edge.kind,
                    by_id[edge.source].label,
                    by_id[edge.target].label,
                    edge.provenance,
                    edge.path,
                    edge.start_line,
                )
            )
        if edge.kind == "implements":
            frameworks.add((by_id[edge.target].label, edge.path, edge.start_line))

    return {
        "symbols": compare(symbols, expected["symbols"]),
        "relationships": compare(resolved, expected["relationships"]),
        "unresolved": compare(unresolved, expected["unresolved"]),
        "frameworks": compare(frameworks, expected["frameworks"]),
    }


def evaluate_retrieval(
    snapshot: Snapshot, projection: Projection, expected: dict, args: argparse.Namespace
) -> dict:
    with get_session_factory()() as db:
        workspace = Workspace(slug=f"benchmark-{uuid4()}")
        db.add(workspace)
        db.flush()
        repository = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=snapshot.source_key,
            name=snapshot.name,
        )
        db.add(repository)
        db.flush()
        version = RepositoryVersion(
            repository_id=repository.id,
            commit_sha=snapshot.commit_sha,
            published_at=datetime.now(UTC),
        )
        db.add(version)
        db.flush()
        db.add_all(
            StoredFile(
                version_id=version.id,
                path=file.path,
                language=file.language,
                content_hash=file.content_hash,
                text=file.text,
            )
            for file in snapshot.files
        )
        db.flush()
        persist_projection(db, version.id, projection)
        index_snapshot(db, version.id)
        chunks, storage = db.execute(
            text(
                "SELECT count(*), coalesce(sum(pg_column_size(c)), 0) "
                "FROM code_chunks c JOIN source_files f ON c.file_id = f.id "
                "WHERE f.version_id = :version"
            ),
            {"version": version.id},
        ).one()
        embedder = configured_embedder() if args.with_model else None
        modes: list[SearchMode] = ["keyword", "graph"]
        if embedder:
            # Warm the fixture embedding cache before measuring query latency.
            search(
                db,
                version.id,
                expected["queries"][0]["query"],
                mode="semantic",
                embedder=embedder,
            )
            modes.extend(("semantic", "hybrid", "graph"))
        statistics = {}
        for index, mode in enumerate(modes):
            provider = embedder if index > 1 else None
            label = "graph_hybrid" if mode == "graph" and provider else mode
            timings = []
            queries = []
            for case in expected["queries"]:
                returned = None
                for _ in range(args.runs):
                    start = perf_counter()
                    returned = search(
                        db,
                        version.id,
                        case["query"],
                        limit=TOP_K,
                        mode=mode,
                        embedder=provider,
                    )
                    timings.append((perf_counter() - start) * 1000)
                paths = [item.path for item in returned.results]
                relevant = set(case["paths"])
                first = next(
                    (position for position, path in enumerate(paths, 1) if path in relevant),
                    None,
                )
                queries.append(
                    {
                        "query": case["query"],
                        "effective_mode": returned.mode,
                        "recall": len(set(paths) & relevant) / len(relevant),
                        "reciprocal_rank": 1 / first if first else 0,
                        "returned_paths": paths,
                    }
                )
            statistics[label] = {
                "recall_at_5": mean(case["recall"] for case in queries),
                "mrr_at_5": mean(case["reciprocal_rank"] for case in queries),
                "latency_p50_ms": round(median(timings), 3),
                "latency_p95_ms": round(sorted(timings)[ceil(len(timings) * 0.95) - 1], 3),
                "timed_queries": len(timings),
                "queries": queries,
            }

        unanswerable = search(
            db, version.id, expected["unknown_question"], mode="keyword", limit=TOP_K
        )
        citations = []
        for case in expected["queries"]:
            excerpts = search(db, version.id, case["query"], mode="graph", limit=TOP_K).results
            citations.extend(answer_question(case["query"], excerpts, None).citations)
        lines = {file.path: file.text.splitlines() for file in snapshot.files}
        valid = sum(
            citation.text
            == "\n".join(lines[citation.path][citation.start_line - 1 : citation.end_line])
            for citation in citations
        )
        answerability = {}
        if "ambiguous_question" in expected:
            request = QuestionRequest(question=expected["ambiguous_question"])
            result = resolve_question_symbol(db, version.id, request)
            answerability["ambiguous_symbol_refused"] = (
                isinstance(result, Answer)
                and result.diagnostics.get("answerability") == "ambiguous_symbol"
            )
        return {
            **answerability,
            "unknown_question_matches": len(unanswerable.results),
            "chunks": chunks,
            "table_row_bytes": storage,
            "modes": statistics,
            "extractive_citations": {"valid": valid, "total": len(citations)},
            "unanswerable_question_refused": answer_question(
                expected["unknown_question"], unanswerable.results, None
            ).insufficient_evidence,
            "embedding_provider_configured_for_run": embedder is not None,
        }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", action="store_true", help="Evaluate this API checkout offline.")
    cli.add_argument("--runs", type=int, default=5, help="Timed repetitions per query and mode.")
    cli.add_argument(
        "--with-model",
        action="store_true",
        help="Use the configured embedding provider.",
    )
    args = cli.parse_args()
    if not 1 <= args.runs <= 50:
        cli.error("--runs must be between 1 and 50")
    if args.project and args.with_model:
        cli.error("--project is offline only")
    snapshot = load_fixture(args.project)
    labels = "project_expected.json" if args.project else "expected.json"
    expected = json.loads((HERE / labels).read_text(encoding="utf-8"))
    start = perf_counter()
    projection = prepare_snapshot(snapshot)
    analysis_ms = (perf_counter() - start) * 1000
    report = {
        "fixture_revision": snapshot.commit_sha,
        "source_files": len(snapshot.files),
        "static_analysis_ms": round(analysis_ms, 3),
        "static": {} if args.project else graph_results(projection, expected),
        "retrieval": evaluate_retrieval(snapshot, projection, expected, args),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if any(row["missing"] or row["unexpected"] for row in report["static"].values()):
        raise SystemExit(1)
    retrieval = report["retrieval"]
    if args.project and (
        not retrieval["ambiguous_symbol_refused"]
        or retrieval["unknown_question_matches"]
        or not retrieval["unanswerable_question_refused"]
        or retrieval["extractive_citations"]["valid"] != retrieval["extractive_citations"]["total"]
        or not retrieval["extractive_citations"]["total"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
