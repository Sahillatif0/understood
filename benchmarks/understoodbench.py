"""Offline retrieval evaluation over frozen Git objects. Never imports target code."""

# ruff: noqa: E402

import argparse
import io
import json
import math
import re
import subprocess
import sys
import tarfile
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))

import httpx
from app.architecture.indexing import persist_projection, prepare_snapshot
from app.core.database import get_session_factory
from app.core.http import session
from app.ingestion.discovery import candidate, discover, validate_path
from app.ingestion.models import DEFAULT_LIMITS, Deadline, Snapshot
from app.intelligence import chatgpt
from app.intelligence.context_compiler import compile_context
from app.intelligence.development import analyze_changes
from app.intelligence.project_context import compile_project_context
from app.main import app
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace
from app.retrieval import routes as question_routes
from app.retrieval.answers import CONTEXT_CHARACTERS
from app.retrieval.index import index_snapshot
from app.retrieval.models import ChunkEmbedding, CodeChunk
from app.retrieval.search import search
from fastapi.testclient import TestClient
from sqlalchemy import select

LABELS = Path(__file__).with_name("understoodbench.json")
TASKS = (
    "exact",
    "walkthrough",
    "architecture",
    "change",
    "impact",
    "tests",
    "question",
)
MODES = (
    "keyword",
    "graph",
    "compiler",
    "reverse",
    "adaptive",
    "progressive",
    "adaptive-budget",
    "hybrid",
)


@dataclass(frozen=True)
class Span:
    side: str
    path: str
    first: int
    last: int
    symbol: str | None = None


def frozen(repo, name, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Supply a pinned Git commit.")
    cmd = ["git", "-c", f"safe.directory={repo.resolve().as_posix()}", "-C", str(repo)]
    data = subprocess.check_output(cmd + ["archive", "--format=tar", revision], timeout=30)
    if len(data) > DEFAULT_LIMITS.max_archive_bytes:
        raise ValueError("Benchmark archive exceeds the size cap.")
    deadline = Deadline(30)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        entries = []
        for member in archive:
            deadline.remaining()
            if not member.isfile() or not candidate(member.name, member.size, DEFAULT_LIMITS):
                continue
            validate_path(member.name)
            with archive.extractfile(member) as stream:
                entries.append((member.name, stream.read()))
        files = discover(entries, DEFAULT_LIMITS, deadline)
    return Snapshot(f"bench:{name}", name, None, revision, files)


def index(db, repo, snapshot):
    started = perf_counter()
    projection = prepare_snapshot(snapshot)
    parsed = _ms(started)
    version = RepositoryVersion(
        repository_id=repo.id,
        commit_sha=snapshot.commit_sha,
        published_at=datetime.now(UTC),
    )
    db.add(version)
    db.flush()
    db.add_all(
        SourceFile(
            version_id=version.id,
            path=file.path,
            language=file.language,
            text=file.text,
            content_hash=file.content_hash,
        )
        for file in snapshot.files
    )
    db.flush()
    persist_projection(db, version.id, projection)
    index_snapshot(db, version.id)
    chunks = list(
        db.execute(
            select(CodeChunk, SourceFile.path)
            .join(SourceFile)
            .where(SourceFile.version_id == version.id)
            .order_by(
                SourceFile.path,
                CodeChunk.start_line,
                CodeChunk.end_line,
                CodeChunk.content_hash,
            )
        )
    )
    return (
        version,
        projection,
        chunks,
        {
            "files": len(snapshot.files),
            "chunks": len(chunks),
            "analysis_ms": parsed,
            "index_ms": _ms(started),
        },
    )


def tokens(value):
    return max(1, math.ceil(len(value.encode("utf-8")) / 4))


def _ms(start):
    return round((perf_counter() - start) * 1000, 3)


def pack(spans, sources, budget, *, dedup=False, progressive=False):
    """Clamp all methods to the same estimate, preserving exact source locations."""
    used, packed, included = 0, [], set()
    banks = [spans]
    if progressive:
        banks = [
            [Span(s.side, s.path, s.first, min(s.last, s.first + 11), s.symbol) for s in spans],
            spans,
        ]
    for bank in banks:
        for span in bank:
            lines = sources.get((span.side, span.path), ())
            first, last = max(1, span.first), min(len(lines), span.last)
            started = None
            for n in range(first, last + 2):
                keep = n <= last and (not dedup or (span.side, span.path, n) not in included)
                charge = tokens(lines[n - 1] + chr(10)) if keep else 0
                if keep and started is None:
                    charge += tokens(f"{span.side}:{span.path}:{n}")
                if keep and used + charge <= budget:
                    started = started or n
                    included.add((span.side, span.path, n))
                    used += charge
                    continue
                if started:
                    packed.append(Span(span.side, span.path, started, n - 1, span.symbol))
                    started = None
                if keep:
                    break
    return packed, used


def _points(spans):
    return {(s.side, s.path, n) for s in spans for n in range(s.first, s.last + 1)}


def _ratio(num, den):
    return num / den if den else None


def score(task, spans, relationships, used, observed_state):
    truth = [Span(*row) for row in task["ranges"]]
    required = _points(truth)
    actual = _points(spans)
    target_paths = {(span.side, span.path) for span in truth}
    ranked = list(dict.fromkeys((s.side, s.path) for s in spans))
    relevant = [position for position, item in enumerate(ranked, 1) if item in target_paths]
    known_symbols = {(s.side, s.path, s.symbol) for s in truth if s.symbol}
    found_symbols = {(s.side, s.path, s.symbol) for s in spans if s.symbol}
    # A range also establishes a named symbol when it covers the annotated definition anchor.
    found_symbols.update(
        (s.side, s.path, s.symbol)
        for s in truth
        if s.symbol and (s.side, s.path, s.first) in actual
    )
    gold_edges = {tuple(edge) for edge in task.get("edges", [])}
    actual_edges = set(relationships)
    dcg = sum(1 / math.log2(rank + 1) for rank in relevant)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, len(target_paths) + 1))
    covered = len(required & actual)
    return {
        "file_recall": _ratio(len(set(ranked) & target_paths), len(target_paths)),
        "symbol_recall": _ratio(len(known_symbols & found_symbols), len(known_symbols)),
        "line_recall": _ratio(covered, len(required)),
        "line_precision": _ratio(covered, len(actual)),
        "essential_lines_per_1k_tokens": _ratio(covered * 1000, used),
        "mrr": (1 / relevant[0] if relevant else 0) if target_paths else None,
        "ndcg": _ratio(dcg, ideal),
        "relationship_recall": _ratio(len(gold_edges & actual_edges), len(gold_edges)),
        "relationship_precision": _ratio(len(gold_edges & actual_edges), len(actual_edges))
        if gold_edges
        else None,
        "expected_state": task["state"],
        "state": observed_state,
        "state_correct": task["state"] == observed_state,
        "missed_ranges": [
            list(row)
            for row, s in zip(task["ranges"], truth, strict=True)
            if not _points([s]).issubset(actual)
        ],
    }


def spans_from_package(package):
    return [
        Span("after", e.path, e.start_line, e.end_line, e.symbol_name) for e in package.evidence
    ]


def graph_edges(projection, packed):
    """Credit an edge only if its origin and indexed target have cited source."""
    lines = _points(packed)
    nodes = {node.id: node for node in projection.nodes}
    return sorted(
        {
            (
                edge.kind,
                nodes[edge.source].label,
                nodes[edge.target].label,
                edge.provenance,
            )
            for edge in projection.edges
            if edge.kind in {"calls", "imports", "reexports"}
            and ("after", edge.path, edge.start_line) in lines
            and ("after", nodes[edge.target].path, nodes[edge.target].start_line) in lines
        }
    )


def select_spans(db, v, graph, task, mode, baseline, budget):
    if mode == "hybrid":
        adaptive, state, _ = select_spans(db, v, graph, task, "adaptive", baseline, budget)
        if state == "ambiguous" or task["kind"] == "change":
            return adaptive, state, mode
        keyword, _, _ = select_spans(db, v, graph, task, "keyword", baseline, budget)
        return hybrid_spans(keyword, adaptive), "supported", mode
    anchors = [
        node
        for node in graph.nodes
        if task.get("anchor")
        and (node.label == task["anchor"] or node.label.rsplit(".", 1)[-1] == task["anchor"])
        and node.start_line
        and (not task.get("focus") or node.path == task["focus"])
    ]
    if mode not in {"keyword", "graph"} and len(anchors) > 1:
        return [], "ambiguous", "abstained"
    if mode == "exact":
        spans = [
            Span("after", node.path, node.start_line, node.end_line, node.label) for node in anchors
        ]
        return spans, "supported" if spans else "insufficient", mode
    if mode in {"adaptive", "progressive"}:
        if task["kind"] == "architecture":
            return (
                spans_from_package(compile_project_context(db, v.repository_id, v.id)),
                "supported",
                "project",
            )
        if task["kind"] == "change" and baseline:
            compared = analyze_changes(db, baseline, v)
            spans = [
                Span(e["side"], e["path"], e["start_line"], e["end_line"])
                for group in compared["groups"]
                for e in group["evidence"]
            ]
            return spans, "supported" if spans else "insufficient", "paired_change"
        if task["kind"] in {"impact", "tests"}:
            mode = "reverse"
        elif task["kind"] == "exact" and anchors:
            return select_spans(db, v, graph, task, "exact", baseline, budget)
        elif task["kind"] == "question" and not anchors:
            mode = "keyword"
    if mode in {"compiler", "reverse", "adaptive", "progressive"} and task.get("anchor"):
        target = task["anchor"]
        options = {"evidence_characters": min(budget * 4, 7500)}
        if task.get("focus"):
            options["seed_path"] = task["focus"]
        package = compile_context(db, v.repository_id, v.id, "feature_walkthrough", target, options)
        spans = spans_from_package(package)
        if mode == "reverse":
            nodes = {node.id: node for node in graph.nodes}
            ids = {node.id for node in anchors}
            callers = {
                nodes[e.source].id: nodes[e.source]
                for e in graph.edges
                if e.target in ids
                and e.kind == "calls"
                and e.provenance != "unresolved"
                and nodes[e.source].start_line
            }
            ranked = sorted(
                callers.values(),
                key=lambda node: (
                    ("/test" not in node.path and not node.path.startswith("test"))
                    if task["kind"] == "tests"
                    else False,
                    node.path,
                    node.start_line,
                ),
            )
            prefix = [Span("after", n.path, n.start_line, n.end_line, n.label) for n in anchors]
            spans = (
                prefix
                + [Span("after", n.path, n.start_line, n.end_line, n.label) for n in ranked[:6]]
                + spans
            )
        return spans, "supported" if spans else "insufficient", mode
    fallback = "graph" if mode == "graph" else "keyword"
    found = search(db, v.id, task["query"], limit=20, mode=fallback, embedder=None)
    spans = [Span("after", e.path, e.start_line, e.end_line, e.symbol) for e in found.results]
    return spans, "supported" if spans else "insufficient", found.mode


def hybrid_spans(keyword, adaptive):
    """Give lexical files a short anchor while preserving adaptive ordering."""
    heads = {}
    for span in keyword:
        heads.setdefault((span.side, span.path), span)
    seeds = [
        Span(s.side, s.path, s.first, min(s.last, s.first + 7), s.symbol)
        for s in list(heads.values())[:4]
    ]
    return seeds + adaptive + keyword


def endpoint_row(db, version, task, before, sources):
    """Exercise HTTP routes on the same rollback-only index, with providers disabled."""
    base = f"/api/v1/repositories/{version.repository_id}/versions/{version.id}"
    started = perf_counter()
    request_pack = None
    wire = {}
    app.dependency_overrides[session] = lambda: db
    try:
        with (
            patch.object(question_routes, "configured_embedder", return_value=None),
            patch.object(question_routes, "configured_v3_generator", return_value=None),
            TestClient(app, base_url="http://localhost") as client,
        ):
            if task["kind"] == "change":
                result = client.get(f"{base}/development", params={"baseline": str(before.id)})
                lane = "development"
            elif task["kind"] == "architecture":
                result = client.get(f"{base}/intelligence/project")
                lane = "project"
            elif task["kind"] == "walkthrough":
                project_response = client.get(f"{base}/intelligence/project")
                project_response.raise_for_status()
                project = project_response.json()
                candidates = (project.get("data") or {}).get("features", [])
                match = next(
                    (c for c in candidates if c["trace_target"] == task.get("anchor")),
                    None,
                )
                owner = task.get("anchor", "").partition(".")[0]
                parent = next((c for c in candidates if c["trace_target"] == owner), None)
                result = (
                    client.get(f"{base}/intelligence/features/{match['id']}")
                    if match
                    else client.get(
                        f"{base}/intelligence/features/{parent['id']}",
                        params={"focus": task["anchor"]},
                    )
                    if parent
                    else None
                )
                lane = "walkthrough"
            else:
                body = {"question": task["query"]}
                if task.get("anchor"):
                    body["context"] = task["anchor"]
                result = client.post(f"{base}/questions", json=body)
                lane = "question"
                elapsed = _ms(started)

                def capture(request):
                    nonlocal request_pack
                    assert (
                        request.method == "POST" and str(request.url) == chatgpt.API + "/responses"
                    )
                    posted = json.loads(request.content)
                    request_pack = json.loads(posted["input"][0]["content"])["evidence"]
                    wire["request_bytes"] = len(request.content)
                    wire["instructions_bytes"] = len(posted["instructions"].encode("utf-8"))
                    wire["input_bytes"] = len(
                        json.dumps(
                            {name: posted[name] for name in ("instructions", "input")},
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ).encode("utf-8")
                    )
                    events = [
                        {
                            "type": "response.output_text.delta",
                            "delta": json.dumps({"insufficient_evidence": True, "claims": []}),
                        },
                        {
                            "type": "response.completed",
                            "response": {"status": "completed"},
                        },
                    ]
                    return httpx.Response(
                        200,
                        text="".join(f"data: {json.dumps(event)}\n\n" for event in events),
                    )

                adapter = chatgpt.ChatGPTResponses("offline-model", source_authorized=True)
                offline = httpx.Client(transport=httpx.MockTransport(capture), trust_env=False)
                with (
                    patch.object(question_routes, "configured_v3_generator", return_value=adapter),
                    patch.object(chatgpt, "_access_token", return_value="offline"),
                    patch.object(chatgpt, "_models", return_value={adapter.model: adapter.model}),
                    patch.object(chatgpt, "source_sharing_permitted", return_value=True),
                    patch.object(chatgpt.httpx, "Client", return_value=offline),
                ):
                    mocked = client.post(f"{base}/questions", json=body)
                    mocked.raise_for_status()
                    wire["mock_evidence_status"] = mocked.json().get("evidence_status")
                offline.close()
    finally:
        app.dependency_overrides.pop(session)
    if lane != "question":
        elapsed = _ms(started)
    data = result.json() if result is not None else {}
    if result is not None and not result.is_success and result.status_code != 404:
        result.raise_for_status()
    records = data.get("evidence", [])
    if lane == "development":
        records = [item for group in data.get("groups", []) for item in group["evidence"]]
    if lane == "question":
        records = request_pack or data["citations"]
    spans, cost, citation_errors = [], 0, []
    for item in records:
        side = item.get("side", "after")
        expected_id = str(before.id if side == "before" else version.id)
        path, first, last = item["path"], item["start_line"], item["end_line"]
        content = item.get("content", item.get("text"))
        original = sources.get((side, path), [])[first - 1 : last]
        if (
            item.get("version_id", expected_id) != expected_id
            or first < 1
            or len(original) != last - first + 1
            or content != "\n".join(original)
        ):
            citation_errors.append([side, path, first, last])
        spans.append(Span(side, path, first, last, item.get("symbol_name", item.get("symbol"))))
        cost += tokens(f"{side}:{path}:{first}") + sum(
            tokens(line + "\n") for line in (content or "").splitlines()
        )
    state = (
        "ambiguous"
        if data.get("diagnostics", {}).get("answerability") == "ambiguous_symbol"
        else "insufficient"
        if data.get("insufficient_evidence") or not spans
        else "supported"
    )
    request_characters = (
        sum(len(item["text"]) + len(item["path"]) + 100 for item in request_pack)
        if request_pack is not None
        else None
    )
    return {
        "id": task["id"],
        "split": task["split"],
        "lane": lane,
        "status": data.get("status", data.get("mode", "unavailable")),
        "effective_mode": data.get("diagnostics", {}).get("retrieval_mode"),
        "ms": elapsed,
        "tokens": cost,
        "duplicate_lines": sum(span.last - span.first + 1 for span in spans) - len(_points(spans)),
        "citation_errors": citation_errors,
        "budget_used": request_characters,
        "budget_limit": CONTEXT_CHARACTERS if request_characters is not None else None,
        "answerability": state if lane == "question" else None,
        "evidence_status": data.get("evidence_status"),
        **wire,
        "spans": [asdict(span) for span in spans],
        **score(task, spans, [], cost, state),
    }


def validate_tasks(config, sources):
    for task in config["tasks"]:
        for row in task["ranges"]:
            s = Span(*row)
            version = (
                config["repos"][task["repo"]]["revision"] if s.side == "after" else task["base"]
            )
            if not 1 <= s.first <= s.last <= len(sources[task["repo"], version][s.path]):
                raise ValueError(f"Invalid frozen range: {task['id']} {s}")
        if task["state"] == "supported" and not task["ranges"]:
            raise ValueError(f"Missing gold evidence: {task['id']}")


def summaries(rows):
    result = {}
    keys = (
        "file_recall",
        "symbol_recall",
        "line_recall",
        "line_precision",
        "mrr",
        "ndcg",
        "relationship_recall",
        "relationship_precision",
        "essential_lines_per_1k_tokens",
    )
    for split in ("tune", "held"):
        result[split] = {}
        for mode in sorted({row["mode"] for row in rows}):
            values = [r for r in rows if r["mode"] == mode and r["split"] == split]
            if not values:
                continue
            result[split][mode] = {
                key: round(mean(nums), 4)
                if (nums := [r[key] for r in values if r[key] is not None])
                else None
                for key in keys
            } | {
                "mean_tokens": round(mean(r["tokens"] for r in values), 2),
                "p50_ms": round(median(r["ms"] for r in values), 3),
                "p95_ms": sorted(r["ms"] for r in values)[math.ceil(len(values) * 0.95) - 1],
                "states_correct": sum(r["state_correct"] for r in values),
                "effective_modes": dict(Counter(r["effective_mode"] for r in values)),
                "fallbacks": sum(r["fallback"] for r in values),
            }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repos", type=Path, required=True, help="Directory with pinned Git clones."
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--budget", type=int, default=900)
    parser.add_argument("--split", choices=("all", "tune", "held"), default="all")
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=(*MODES, "exact", "dedup"),
        default=[*MODES, "exact", "dedup"],
    )
    parser.add_argument("--chunks-output", type=Path)
    parser.add_argument("--external", type=Path, help="Offline ranks produced by embedding probe.")
    parser.add_argument(
        "--endpoints", action="store_true", help="Also capture offline HTTP routes."
    )
    args = parser.parse_args()
    if not 128 <= args.budget <= 1500:
        parser.error("Budget must be between 128 and 1500 estimated tokens.")
    config = json.loads(LABELS.read_text(encoding="utf-8"))
    tasks = [t for t in config["tasks"] if args.split in ("all", t["split"])]
    ranks = json.loads(args.external.read_text(encoding="utf-8")) if args.external else {}
    rows, overhead, files, all_chunks = [], {}, {}, {}
    endpoint_rows = []
    with get_session_factory()() as db:
        workspace = (
            db.scalar(select(Workspace).where(Workspace.slug == "local"))
            if args.endpoints
            else None
        )
        if workspace is None:
            workspace = Workspace(slug="local" if args.endpoints else f"understoodbench-{uuid4()}")
            db.add(workspace)
            db.flush()
        for name, conf in config["repos"].items():
            repo = Repository(
                workspace_id=workspace.id,
                name=name,
                source_kind="local",
                source_key=f"bench:{name}:{uuid4()}" if args.endpoints else f"bench:{name}",
            )
            db.add(repo)
            db.flush()
            repo_path = ROOT if name == "understood" else args.repos / name
            states = {}
            for revision in sorted(
                {
                    conf["revision"],
                    *(t["base"] for t in tasks if t["repo"] == name and t.get("base")),
                }
            ):
                snap = frozen(repo_path, name, revision)
                files[name, revision] = {f.path: f.text.splitlines() for f in snap.files}
                v, graph, chunks, overhead[f"{name}:{revision}"] = index(db, repo, snap)
                states[revision] = (v, graph, chunks)
            revision = conf["revision"]
            v, graph, chunks = states[revision]
            chunk_spans = [
                Span("after", path, c.start_line, c.end_line, c.symbol) for c, path in chunks
            ]
            all_chunks[name] = [
                {"path": path, "text": c.text, "hash": c.content_hash} for c, path in chunks
            ]
            if ranks and ranks["chunk_hashes"][name] != [c.content_hash for c, _ in chunks]:
                raise ValueError(f"Offline ranks do not match the frozen chunks for {name}.")
            for t in (item for item in tasks if item["repo"] == name):
                sources = {("after", p): ls for p, ls in files[name, revision].items()}
                base = states[t["base"]][0] if t.get("base") else None
                if base:
                    sources.update({("before", p): ls for p, ls in files[name, t["base"]].items()})
                if args.endpoints:
                    endpoint_rows.append(endpoint_row(db, v, t, base, sources))
                for mode in [*args.modes, *ranks.get("modes", [])]:
                    started = perf_counter()
                    cap = (
                        min(args.budget, 450)
                        if mode == "adaptive-budget" and t["kind"] in {"exact", "question"}
                        else args.budget
                    )
                    if mode in ranks.get("modes", []):
                        entry = ranks["queries"][mode][t["id"]]
                        spans = [chunk_spans[i] for i in entry["rank"]]
                        state, effective = (
                            "supported" if spans else "insufficient",
                            mode,
                        )
                    else:
                        spans, state, effective = select_spans(
                            db,
                            v,
                            graph,
                            t,
                            "adaptive" if mode in {"dedup", "adaptive-budget"} else mode,
                            base,
                            cap,
                        )
                    packed, used = pack(
                        spans,
                        sources,
                        cap,
                        dedup=mode in {"dedup", "progressive", "hybrid"},
                        progressive=mode == "progressive",
                    )
                    if state == "supported" and not packed:
                        state = "insufficient"
                    if mode in ranks.get("modes", []):
                        elapsed = round(entry["ms"] + _ms(started), 3)
                    else:
                        elapsed = _ms(started)
                    edges = graph_edges(graph, packed)
                    rows.append(
                        {
                            "id": t["id"],
                            "split": t["split"],
                            "kind": t["kind"],
                            "mode": mode,
                            "effective_mode": effective,
                            "fallback": (
                                mode in {"graph", "compiler", "reverse"} and effective == "keyword"
                            ),
                            "tokens": used,
                            "budget": cap,
                            "ms": elapsed,
                            "spans": [asdict(s) for s in packed],
                            "relationships": edges,
                            **score(t, packed, edges, used, state),
                        }
                    )
        validate_tasks({**config, "tasks": tasks}, files)
        matches = db.execute(
            select(ChunkEmbedding.provider_key, ChunkEmbedding.content_hash).where(
                ChunkEmbedding.content_hash.in_(
                    {c["hash"] for chunks in all_chunks.values() for c in chunks}
                )
            )
        )
        remote_coverage = dict(Counter(provider for provider, _ in matches))
    report = {
        "budget": args.budget,
        "index": overhead,
        "cache_matches_by_provider": remote_coverage,
        "macro": summaries(rows),
        "rows": rows,
    }
    if args.endpoints:
        report["endpoints"] = endpoint_rows
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.chunks_output:
        args.chunks_output.write_text(
            json.dumps({"chunks": all_chunks, "tasks": tasks}), encoding="utf-8"
        )
    print(json.dumps({"tasks": len(tasks), "index": overhead, "macro": report["macro"]}, indent=2))


if __name__ == "__main__":
    main()
