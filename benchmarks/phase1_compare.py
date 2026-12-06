"""Compare sequential Phase 1 endpoint replay arms without making requests."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import median

from understoodbench import (
    LABELS,
    ROOT,
    Span,
    _points,
    frozen,
    graph_edges,
    prepare_snapshot,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, required=True)
    parser.add_argument("--before", nargs="+", type=Path, required=True)
    parser.add_argument("--after", nargs="+", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(LABELS.read_text(encoding="utf-8"))
    tasks = {task["id"]: task for task in manifest["tasks"]}

    def read(paths):
        return [
            {row["id"]: row for row in json.loads(path.read_text(encoding="utf-8"))["endpoints"]}
            for path in paths
        ]

    before, after = read(args.before), read(args.after)
    overlap = [key for key, row in before[0].items() if row["duplicate_lines"]]
    for key in overlap:
        repo = tasks[key]["repo"]
        path = ROOT if repo == "understood" else args.repos / repo
        revision = manifest["repos"][repo]["revision"]
        projection = prepare_snapshot(frozen(path, repo, revision))
        packs = [[Span(**span) for span in run[key]["spans"]] for run in before + after]
        equal_lines = all(_points(pack) == _points(packs[0]) for pack in packs)
        indexed_edges = graph_edges(projection, packs[0])
        equal_edges = all(graph_edges(projection, pack) == indexed_edges for pack in packs)
        gold = {tuple(edge) for edge in tasks[key].get("edges", [])}
        print(
            key,
            "unique-line parity",
            equal_lines,
            "indexed-edge parity",
            equal_edges,
            "indexed",
            len(indexed_edges),
            "gold present/total",
            len(gold & set(indexed_edges)),
            len(gold),
        )
    for name, keys in (
        ("development", [key for key, task in tasks.items() if task["split"] == "tune"]),
        ("held-out", [key for key, task in tasks.items() if task["split"] == "held"]),
        ("overlap", overlap),
    ):
        for label, runs in (("before", before), ("after", after)):
            times = [sorted(run[key]["ms"] for key in keys) for run in runs]
            print(
                name, label, [(round(median(t)), round(t[ceil(0.95 * len(t)) - 1])) for t in times]
            )


if __name__ == "__main__":
    main()
