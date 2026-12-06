"""Drive one real worker job in the isolated Field Guide review container."""

import argparse
import os
from pathlib import Path
from time import sleep
from unittest.mock import patch
from uuid import UUID

FIXTURE = Path("/tmp/understood-m5-controlled")
PROBE = FIXTURE / "field_guide_work_review_probe.py"
PROBE_SOURCE = "def field_guide_review_probe():\n    return 'new indexed snapshot'\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    process = commands.add_parser("process")
    process.add_argument("job", type=UUID)
    process.add_argument("--fail", action="store_true")
    process.add_argument("--hold", type=int, choices=range(31), default=8)
    commands.add_parser("add-probe")
    commands.add_parser("remove-probe")
    args = parser.parse_args()

    from app.core.config import get_settings
    from app.ingestion import worker

    if (
        get_settings().local_repository_roots != (str(FIXTURE),)
        or not (FIXTURE / ".git").is_dir()
    ):
        parser.error("Run only inside the isolated Field Guide review fixture.")
    if any(
        os.environ.get(name, "").lower() != "false"
        for name in (
            "UNDERSTOOD_ALLOW_SOURCE_SHARING",
            "UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING",
        )
    ):
        parser.error("Both external source-sharing gates must be disabled.")

    if args.command == "add-probe":
        with PROBE.open("x", encoding="utf-8") as stream:
            stream.write(PROBE_SOURCE)
        return
    if args.command == "remove-probe":
        if PROBE.is_symlink() or PROBE.read_text(encoding="utf-8") != PROBE_SOURCE:
            parser.error("Refusing to remove a file other than the review probe.")
        PROBE.unlink()
        return

    claim_next = worker.claim_next
    load_snapshot = worker.load_worktree_snapshot

    def claim_review_job(session):
        claim = claim_next(session)
        if claim and (
            claim.id != args.job
            or claim.local_path != str(FIXTURE)
            or not claim.source_key.startswith("local:")
        ):
            raise SystemExit(
                "The next job is outside this review. The claim was rolled back."
            )
        return claim

    def load_review_snapshot(root, **kwargs):
        print(
            "Worker claimed the review job. Observe the fetching state now.", flush=True
        )
        sleep(args.hold)
        if args.fail:
            raise worker.IngestionError(
                "Controlled offline review: repository read failed."
            )
        return load_snapshot(root, **kwargs)

    with (
        patch.object(worker, "claim_next", claim_review_job),
        patch.object(worker, "load_worktree_snapshot", load_review_snapshot),
        patch.object(
            worker, "load_github_snapshot", side_effect=RuntimeError("Offline fixture")
        ),
    ):
        completed = worker.run_once(
            worker.get_session_factory(),
            prepare_projection=worker._prepare,
            index_revision=worker.INDEX_REVISION,
        )
    if not completed:
        parser.error("No review job was available to claim.")


if __name__ == "__main__":
    main()
