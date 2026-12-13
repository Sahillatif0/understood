import os
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest

from app.core.database import get_session_factory
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace
from app.retrieval.cli_evidence import cli_options, option_evidence
from app.retrieval.index import index_snapshot


def test_cli_option_tokens_respect_word_boundaries_and_are_bounded():
    assert cli_options("Can `--dry-run` work with '--from-file'? --dry-run again.") == [
        "--dry-run",
        "--from-file",
    ]
    assert cli_options("foo--bar is not a flag") == []
    assert cli_options("--one --two --three --four --five") == [
        "--one",
        "--two",
        "--three",
        "--four",
    ]


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_cli_validation_window_crosses_chunks_without_leaving_snapshot_or_file_scope():
    code = (
        "def import_data(flatten, csv):\n"
        + "    # other input handling\n" * 43
        + "    if csv and flatten:\n"
        + '        raise ValueError("--flatten cannot be used with --csv")\n'
        + "    return flatten\n"
    )
    with get_session_factory()() as db:
        workspace = Workspace(slug=f"cli-evidence-{uuid4()}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="github",
            source_key="github:fixtures/cli",
            name="cli",
        )
        db.add(repo)
        db.flush()
        versions = [
            RepositoryVersion(
                repository_id=repo.id, commit_sha=hexkey * 40, published_at=datetime.now(UTC)
            )
            for hexkey in ("a", "b")
        ]
        db.add_all(versions)
        db.flush()
        current, previous = versions
        files = [
            (current, "tool.py", code),
            (current, "other.py", 'raise ValueError("--flatten-more")\n'),
            (previous, "legacy.py", 'raise ValueError("--flatten cannot be used with --csv")\n'),
        ]
        for version, path, source in files:
            db.add(
                SourceFile(
                    version_id=version.id,
                    path=path,
                    language="python",
                    text=source,
                    content_hash=sha256(source.encode()).hexdigest(),
                )
            )
        db.flush()
        index_snapshot(db, current.id)
        index_snapshot(db, previous.id)
        q = "Can I combine --flatten and --csv without errors?"
        evidence = option_evidence(db, current.id, q)
        assert evidence and {item.path for item in evidence} == {"tool.py"}
        lines = code.splitlines()
        for item in evidence:
            assert item.text == "\n".join(lines[item.start_line - 1 : item.end_line])
        assert any(
            "if csv and flatten:" in item.text and 'raise ValueError("--flatten' in item.text
            for item in evidence
        )
        assert option_evidence(db, current.id, q, path_prefix="other.py") == []
        assert option_evidence(db, current.id, q, language="typescript") == []
        assert {item.path for item in option_evidence(db, previous.id, q)} == {"legacy.py"}
