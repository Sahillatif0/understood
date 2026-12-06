"""Run TypeScript semantic negatives and positives against the native graph."""

# ruff: noqa: E402
import argparse
import json
import subprocess
import sys
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "apps/api"))

from app.architecture.indexing import analyze_snapshot, prepare_snapshot
from app.ingestion.models import Language, Snapshot, SourceFile
from understoodbench import frozen

STORE = "export function lookup(id: number) { return id; }"


def request(files, path, word, target, *, aliases=None, references=None, state=None, line=None):
    return (
        {
            "files": files,
            "aliases": aliases or {},
            "queries": [
                {
                    "path": path,
                    "word": word,
                    "access": "references" if references else "definition",
                    **({"line": line} if line is not None else {}),
                }
            ],
        },
        {
            "state": state or ("static_definition" if target else "unresolved"),
            "definition": target,
            "reference_paths": references or [],
        },
    )


def cases(clones):
    def imported(module):
        return f'import {{ lookup }} from "{module}"; export const result = lookup(1);'

    snap = frozen(clones / "idb", "idb", "77dd8bebf3669bbce9628e470a021ff63eb4acaf")
    real = {f.path: f.text for f in snap.files if f.path.endswith(".ts")}
    web = frozen(HERE.parent, "understood", "4eca6ee111152e46537e521db8cd5038f18ac0a4")
    web_files = {
        f.path: f.text
        for f in web.files
        if f.path.startswith("apps/web/app/") and f.path.endswith((".ts", ".tsx"))
    }
    return {
        "relative": request(
            {"src/main.ts": imported("./store"), "src/store.ts": STORE},
            "src/main.ts",
            "lookup",
            "src/store.ts",
        ),
        "alias": request(
            {"src/main.ts": imported("@app/store"), "src/store.ts": STORE},
            "src/main.ts",
            "lookup",
            "src/store.ts",
            aliases={"@app/*": ["src/*"]},
        ),
        "reexport": request(
            {
                "src/main.ts": imported("./entry"),
                "src/store.ts": STORE,
                "src/entry.ts": "export { lookup } from './store';",
            },
            "src/main.ts",
            "lookup",
            "src/store.ts",
        ),
        "missing": request(
            {"src/main.ts": imported("./absent"), "src/store.ts": STORE},
            "src/main.ts",
            "lookup",
            None,
        ),
        "ambiguous": request(
            {
                "src/main.ts": imported("./entry"),
                "src/store.ts": STORE,
                "src/other.ts": STORE,
                "src/entry.ts": "export * from './store'; export * from './other';",
            },
            "src/main.ts",
            "lookup",
            None,
            state="ambiguous",
        ),
        "type_only": request(
            {
                "src/main.ts": "import type { Entry } from './types'; export type Value = Entry;",
                "src/types.ts": "export interface Entry { id: string }",
            },
            "src/main.ts",
            "Entry",
            "src/types.ts",
        ),
        "references": request(
            {
                "src/main.ts": imported("./store"),
                "src/store.ts": STORE,
                "src/other.ts": imported("./store"),
            },
            "src/store.ts",
            "lookup",
            "src/store.ts",
            references=["src/main.ts", "src/other.ts"],
        ),
        "frozen_idb": request(
            real,
            "test/open.ts",
            "openDB",
            "src/entry.ts",
            references=["test/open.ts", "src/entry.ts"],
        ),
        "idb_wrap_call": request(real, "src/entry.ts", "wrap", "src/wrap-idb-value.ts", line=71),
        "understood_api_call": request(
            web_files,
            "apps/web/app/changes.tsx",
            "api",
            "apps/web/app/api.ts",
        ),
        "interface_dispatch": request(
            {
                "types.ts": "export interface Store { lookup(): number }",
                "handler.ts": "import type { Store } from './types';\nexport function handler(store: Store) { return store.lookup(); }",
                "stores.ts": "export class A { lookup() { return 1; } }\nexport class B { lookup() { return 2; } }",
            },
            "handler.ts",
            "lookup",
            "types.ts",
        ),
        "registered_handler": request(
            {
                "handlers.ts": "export function show() { return 'ok'; }",
                "routes.ts": "import { show } from './handlers';\ndeclare const router: { get(path: string, handler: Function): void };\nrouter.get('/items', show);",
            },
            "routes.ts",
            "show",
            "handlers.ts",
        ),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repos", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    samples = cases(args.repos)
    final = {}
    exact_lines = {
        "idb_wrap_call": 186,
        "understood_api_call": 50,
        "interface_dispatch": 1,
        "registered_handler": 1,
    }
    for name, (case, gold) in samples.items():
        started = perf_counter()
        sources = tuple(
            SourceFile(
                path,
                Language.TSX if path.endswith(".tsx") else Language.TYPESCRIPT,
                content,
                sha256(content.encode()).hexdigest(),
            )
            for path, content in case["files"].items()
        )
        snapshot = Snapshot(f"bench:{name}", name, None, "a" * 40, sources)
        analyses, _ = analyze_snapshot(snapshot)
        projection = prepare_snapshot(snapshot, analyses=analyses)
        native_ms = round((perf_counter() - started) * 1000, 3)
        started = perf_counter()
        cached, reused = analyze_snapshot(snapshot, analyses)
        prepare_snapshot(snapshot, analyses=cached)
        incremental_ms = round((perf_counter() - started) * 1000, 3)
        edited_text = sources[0].text + "\n// revision benchmark\n"
        edited_file = replace(
            sources[0], text=edited_text, content_hash=sha256(edited_text.encode()).hexdigest()
        )
        edited = replace(snapshot, files=(edited_file, *sources[1:]), commit_sha="b" * 40)
        started = perf_counter()
        edited_analyses, edited_reused = analyze_snapshot(edited, analyses)
        prepare_snapshot(edited, analyses=edited_analyses)
        edited_ms = round((perf_counter() - started) * 1000, 3)
        nodes = {node.id: node for node in projection.nodes}
        query = case["queries"][0]
        native = sorted(
            {
                (edge.kind, str(nodes[edge.target].path), edge.provenance)
                for edge in projection.edges
                if edge.path == query["path"]
                and (nodes[edge.target].label == query["word"] or edge.kind == "imports")
            }
        )
        final[name] = {
            "gold": gold,
            "native": native,
            "native_call_anchors": sorted(
                {
                    (str(nodes[edge.target].path), nodes[edge.target].start_line, edge.provenance)
                    for edge in projection.edges
                    if edge.path == query["path"]
                    and edge.kind == "calls"
                    and edge.provenance != "unresolved"
                    and nodes[edge.target].label == query["word"]
                }
            ),
            "expected_declaration_line": exact_lines.get(name),
            "native_ms": native_ms,
            "native_unchanged_ms": incremental_ms,
            "native_reused_files": reused,
            "native_one_edit_ms": edited_ms,
            "native_one_edit_reused_files": edited_reused,
        }
    response = json.loads(
        subprocess.check_output(
            ["node", str(HERE / "semantic_adapter.cjs")],
            input=json.dumps([case for case, _ in samples.values()]).encode(),
            timeout=45,
        )
    )
    for (name, (sample, gold)), result in zip(samples.items(), response["results"], strict=True):
        paths = {item["path"] for item in result[0]["definitions"]}
        refs = {item["path"] for item in result[0]["references"]}
        final[name].update(
            {
                "semantic": result[0],
                "declaration_line_match": (
                    any(
                        d["path"] == gold["definition"] and d["line"] == exact_lines[name]
                        for d in result[0]["definitions"]
                    )
                    if name in exact_lines
                    else None
                ),
                "citation_errors": [
                    d
                    for d in result[0]["definitions"]
                    if d["path"] not in sample["files"]
                    or not 1 <= d["line"] <= len(sample["files"][d["path"]].splitlines())
                    or sample["queries"][0]["word"]
                    not in sample["files"][d["path"]].splitlines()[d["line"] - 1]
                ],
                "semantic_pass": paths == ({gold["definition"]} if gold["definition"] else set())
                and gold["state"] == result[0]["status"]
                and set(gold["reference_paths"]) <= refs
                and (
                    name != "type_only"
                    or all(d["role"] == "type" for d in result[0]["definitions"])
                ),
            }
        )
    response["results"] = final
    args.output.write_text(json.dumps(response, indent=2), encoding="utf-8")
    print(json.dumps({name: case["semantic_pass"] for name, case in final.items()}))


if __name__ == "__main__":
    main()
