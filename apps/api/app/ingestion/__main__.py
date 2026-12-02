import argparse
import json
from pathlib import Path

from app.ingestion.github import load_github_snapshot
from app.ingestion.local import load_local_snapshot
from app.ingestion.models import IngestionError


def main() -> None:
    cli = argparse.ArgumentParser(description="Inspect a commit-pinned repository inventory.")
    sources = cli.add_subparsers(dest="source", required=True)
    github = sources.add_parser("github")
    github.add_argument("url")
    github.add_argument("--branch")
    local = sources.add_parser("local")
    local.add_argument("directory", type=Path)
    local.add_argument("--ref", default="HEAD")
    args = cli.parse_args()

    try:
        snapshot = (
            load_local_snapshot(args.directory, ref=args.ref)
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
                "commit_sha": snapshot.commit_sha,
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
