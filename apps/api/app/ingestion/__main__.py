import argparse
import json
from pathlib import Path

from app.ingestion.github import load_github_snapshot
from app.ingestion.local import load_local_snapshot, load_worktree_snapshot
from app.ingestion.models import IngestionError


def main() -> None:
    cli = argparse.ArgumentParser(description="Inspect a commit-pinned repository inventory.")
    sources = cli.add_subparsers(dest="source", required=True)
    github = sources.add_parser("github")
    github.add_argument("url")
    github.add_argument("--branch")
    local = sources.add_parser("local")
    local.add_argument("directory", type=Path)
    selection = local.add_mutually_exclusive_group()
    selection.add_argument("--ref", default="HEAD")
    selection.add_argument(
        "--working-tree", action="store_true", help="Inspect uncommitted source."
    )
    args = cli.parse_args()

    try:
        snapshot = (
            (
                load_worktree_snapshot(args.directory)
                if args.working_tree
                else load_local_snapshot(args.directory, ref=args.ref)
            )
            if args.source == "local"
            else load_github_snapshot(args.url, branch=args.branch)
        )
    except IngestionError as exc:
        cli.exit(1, f"{exc}\n")
    print(
        json.dumps(
            {
                "source_key": snapshot.source_key,
                "name": snapshot.name,
                "branch": snapshot.branch,
                "commit_sha": getattr(snapshot, "commit_sha", None),
                "head_sha": getattr(snapshot, "head_sha", None),
                "working_tree_snapshot": getattr(snapshot, "snapshot_hash", None),
                "changes": getattr(snapshot, "changes", ()),
                "files": [
                    {
                        "path": file.path,
                        "language": file.language,
                        "content_hash": file.content_hash,
                    }
                    for file in snapshot.files
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
