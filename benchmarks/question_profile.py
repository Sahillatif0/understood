"""Offline timing of the existing question handler on pinned benchmark snapshots."""

import json
from collections import Counter
from time import perf_counter
from unittest.mock import patch

import understoodbench as bench
from app.intelligence import context_compiler
from app.retrieval import answers, routes
from app.retrieval import search as retrieval
from httpx import URL, Client
from sqlalchemy import event, select


def main():
    config = json.loads(bench.LABELS.read_text(encoding="utf-8"))
    engine = bench.get_session_factory().kw["bind"]
    calls = Counter()
    timings = Counter()
    build_request = Client.build_request

    def profile_request(client, method, url, **kwargs):
        started = perf_counter()
        result = build_request(client, method, url, **kwargs)
        if URL(url).path == "/v1/responses":
            timings["provider_request_build"] += perf_counter() - started
            calls["provider_request_build"] += 1
        return result

    def before_sql(conn, _cursor, _statement, _parameters, _context, _many):
        conn.info["question_profile_start"] = perf_counter()

    def after_sql(conn, _cursor, statement, _parameters, _context, _many):
        elapsed = perf_counter() - conn.info.pop("question_profile_start")
        timings["sql"] += elapsed
        if "FROM graph_edges" in statement and "JOIN graph_nodes" in statement:
            timings["graph_join_sql"] += elapsed
        elif "FROM code_chunks JOIN source_files" in statement:
            timings["chunk_sql"] += elapsed
        calls["sql"] += 1

    def wrap(module, name, stage):
        operation = getattr(module, name)

        def profile(*a, **kw):
            start = perf_counter()
            try:
                return operation(*a, **kw)
            finally:
                timings[stage] += perf_counter() - start
                calls[stage] += 1

        return patch.object(module, name, profile)

    def run(db, version, task, base, sources):
        for attempt in range(3):
            timings.clear()
            calls.clear()
            event.listen(engine, "before_cursor_execute", before_sql)
            event.listen(engine, "after_cursor_execute", after_sql)
            start = perf_counter()
            try:
                with (
                    patch.object(Client, "build_request", profile_request),
                    wrap(retrieval, "_keyword", "candidate"),
                    wrap(retrieval, "_expand", "graph"),
                    wrap(routes, "compile_context", "compiler"),
                    wrap(routes, "search", "search"),
                    wrap(routes, "answer_question", "answer"),
                    wrap(context_compiler, "uncovered_ranges", "compiler_overlap"),
                    wrap(answers, "uncovered_ranges", "answer_overlap"),
                ):
                    row = bench.endpoint_row(db, version, task, base, sources)
            finally:
                event.remove(engine, "before_cursor_execute", before_sql)
                event.remove(engine, "after_cursor_execute", after_sql)
            print(
                json.dumps(
                    {
                        "task": task["id"],
                        "attempt": attempt + 1,
                        "endpoint_ms": row["ms"],
                        "two_requests_ms": round((perf_counter() - start) * 1000, 2),
                        "ms": {k: round(v * 1000, 2) for k, v in timings.items()},
                        "calls": dict(calls),
                    }
                ),
                flush=True,
            )
        return row

    with bench.get_session_factory()() as db:
        workspace = db.scalar(select(bench.Workspace).where(bench.Workspace.slug == "local"))
        if workspace is None:
            workspace = bench.Workspace(slug="local")
            db.add(workspace)
            db.flush()
        repo = bench.Repository(
            workspace_id=workspace.id,
            name="profile",
            source_kind="local",
            source_key="bench:profile",
        )
        db.add(repo)
        db.flush()
        snapshot = bench.frozen(bench.ROOT, "understood", config["repos"]["understood"]["revision"])
        version, *_ = bench.index(db, repo, snapshot)
        sources = {("after", f.path): f.text.splitlines() for f in snapshot.files}
        for task in config["tasks"]:
            if task["id"] in {"U2", "U3", "U5"}:
                run(db, version, task, None, sources)


if __name__ == "__main__":
    main()
