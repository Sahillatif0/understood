"""Score local models and an external BM25 baseline on identical indexed chunks."""

import argparse
import json
import os
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter

MODELS = {
    "potion-code-16M": "1b0ff71095656b23306542bbad34a09109673720",
    "potion-code-16M-v2": "e9d2a44ca6a05ac6685f3b23709ea57eb7352d5b",
}
ASSET_SHA256 = {
    "potion-code-16M": {
        "config.json": "edf07552b5d768d556ded176d19f3a34f25360548de3a246d226ce8e28647914",
        "model.safetensors": "ca6159081a6e96cebe4ad878e5e8437bfccc761e8db16223370149cd2faa6c0b",
        "tokenizer.json": "8e84217af15e70e8127c855435fc3d8a4cd91d7bbe686f72e75f188118ec78ae",
    },
    "potion-code-16M-v2": {
        "config.json": "148e5691a6fcc553437156859701fba017a1ba5d340b170f17e0f3668fb861a7",
        "model.safetensors": "75cf7a6c2171b230ad19b1e7d8e0b1aee86da5a02af8e7cacedd9921d227623c",
        "tokenizer.json": "107bbdcbad4bff1d299b7a4c3a2fb17c52890688b7dd0e4c9deab79d3c4f3d45",
    },
}


def milliseconds(started):
    return round((perf_counter() - started) * 1000, 3)


def words(text):
    return re.findall(r"\w+", text.casefold())


def validate_assets(folder, model_name):
    if (folder / "revision.txt").read_text(encoding="utf-8").strip() != MODELS[model_name]:
        raise ValueError("Model revision differs from the frozen benchmark.")
    for name, expected in ASSET_SHA256[model_name].items():
        with (folder / name).open("rb") as stream:
            actual = sha256()
            for piece in iter(lambda: stream.read(1024 * 1024), b""):
                actual.update(piece)
        if actual.hexdigest() != expected:
            raise ValueError(f"Unexpected model asset hash: {model_name}/{name}")


def evaluate(data, model_name, assets):
    import numpy as np
    from psutil import Process

    process = Process()
    before = process.memory_info().rss
    started = perf_counter()
    if model_name == "rank-bm25":
        from rank_bm25 import BM25Okapi
    else:
        from model2vec import StaticModel

        folder = assets / model_name
        validate_assets(folder, model_name)
        model = StaticModel.from_pretrained(folder)
    load_ms = milliseconds(started)
    loaded = process.memory_info().rss
    measures, ranked = {}, {}
    for repo, chunks in data["chunks"].items():
        started = perf_counter()
        texts = {chunk["hash"]: chunk["text"] for chunk in chunks}
        if model_name == "rank-bm25":
            index = BM25Okapi([words(chunk["text"]) for chunk in chunks])
            index_bytes = None
        else:
            vectors = model.encode(list(texts.values()), max_length=512)
            by_hash = dict(zip(texts, vectors, strict=True))
            index = np.asarray([by_hash[chunk["hash"]] for chunk in chunks], dtype=np.float32)
            index_bytes = index.nbytes
        index_ms = milliseconds(started)
        indexed = process.memory_info().rss
        cold_ms = None
        warm = []
        for task in (item for item in data["tasks"] if item["repo"] == repo):
            for run in range(2):
                started = perf_counter()
                if model_name == "rank-bm25":
                    scores = index.get_scores(words(task["query"]))
                    order = np.argsort(-scores, kind="stable")
                    rank = [int(i) for i in order if scores[i] > 0][:20]
                else:
                    query = model.encode([task["query"]])[0]
                    scores = index @ query
                    rank = np.argsort(-scores, kind="stable")[:20].tolist()
                elapsed = milliseconds(started)
                if cold_ms is None:
                    cold_ms = elapsed
                if run == 1:
                    warm.append(elapsed)
                    ranked[task["id"]] = {"rank": rank, "ms": elapsed}
        row = {
            "chunks": len(chunks),
            "unique_hashes": len(texts),
            "index_ms": index_ms,
            "matrix_bytes": index_bytes,
            "rss_after_index_bytes": indexed,
            "first_query_ms": cold_ms,
            "warm_median_ms": median(warm),
        }
        if model_name != "rank-bm25":
            started = perf_counter()
            added_source = "def benchmark_new(): return None"
            refreshed = {**texts, sha256(added_source.encode()).hexdigest(): added_source}
            missing = {key: value for key, value in refreshed.items() if key not in by_hash}
            added = model.encode(list(missing.values()))
            updated = {**by_hash, **dict(zip(missing, added, strict=True))}
            if not all(updated[key] is by_hash[key] for key in texts):
                raise RuntimeError("Unchanged embeddings were recomputed.")
            row.update(
                reused=len(texts), refreshed_new=len(missing), refresh_ms=milliseconds(started)
            )
        measures[repo] = row
    return {
        "rows": ranked,
        "repositories": measures,
        "load_ms": load_ms,
        "rss_before_bytes": before,
        "rss_loaded_bytes": loaded,
        "asset_bytes": (
            sum(path.stat().st_size for path in folder.iterdir() if path.is_file())
            if model_name in MODELS
            else None
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker", choices=(*MODELS, "rank-bm25"))
    args = parser.parse_args()
    if args.worker:
        sys.path.insert(0, str(args.deps.resolve()))
        data = json.loads(args.chunks.read_text(encoding="utf-8"))
        print(json.dumps(evaluate(data, args.worker, args.assets)))
        return
    modes = [*MODELS, "rank-bm25"]
    ranks, metrics = {}, {}
    environment = {**os.environ, "HF_HUB_OFFLINE": "1", "OPENBLAS_NUM_THREADS": "1"}
    for mode in modes:
        output = subprocess.check_output(
            [sys.executable, __file__, *sys.argv[1:], "--worker", mode],
            env=environment,
            timeout=90,
        )
        result = json.loads(output)
        ranks[mode] = result.pop("rows")
        metrics[mode] = result
    corpus = json.loads(args.chunks.read_text(encoding="utf-8"))
    hashes = {
        repo: [chunk["hash"] for chunk in chunks] for repo, chunks in corpus["chunks"].items()
    }
    args.output.write_text(
        json.dumps(
            {"modes": modes, "queries": ranks, "metrics": metrics, "chunk_hashes": hashes},
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
