"""Run TypeScript semantic negatives and positives against the native graph."""

# ruff: noqa: E402
import argparse
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "apps/api"))

from app.architecture.indexing import prepare_snapshot
from app.ingestion.models import Language, Snapshot, SourceFile
from understoodbench import frozen

STORE = "export function lookup(id: number) { return id; }"


def request(files, path, word, target, *, aliases=None, references=None, state=None):
    return (
        {
            "files": files,
            "aliases": aliases or {},
            "queries": [
                {"path": path, "word": word, "access": "references" if references else "definition"}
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
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repos", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    samples = cases(args.repos)
    response = json.loads(
        subprocess.check_output(
            ["node", str(HERE / "semantic_adapter.cjs")],
            input=json.dumps([case for case, _ in samples.values()]).encode(),
            timeout=45,
        )
    )
    final = {}
    for (name, (case, gold)), result in zip(samples.items(), response["results"], strict=True):
        started = perf_counter()
        sources = tuple(
            SourceFile(path, Language.TYPESCRIPT, content, sha256(content.encode()).hexdigest())
            for path, content in case["files"].items()
        )
        projection = prepare_snapshot(Snapshot(f"bench:{name}", name, None, "a" * 40, sources))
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
        paths = {item["path"] for item in result[0]["definitions"]}
        refs = {item["path"] for item in result[0]["references"]}
        final[name] = {
            "gold": gold,
            "semantic": result[0],
            "native": native,
            "semantic_pass": paths == ({gold["definition"]} if gold["definition"] else set())
            and gold["state"] == result[0]["status"]
            and set(gold["reference_paths"]) <= refs
            and (name != "type_only" or all(d["role"] == "type" for d in result[0]["definitions"])),
            "native_ms": round((perf_counter() - started) * 1000, 3),
        }
    response["results"] = final
    args.output.write_text(json.dumps(response, indent=2), encoding="utf-8")
    print(json.dumps({name: case["semantic_pass"] for name, case in final.items()}))


if __name__ == "__main__":
    main()
