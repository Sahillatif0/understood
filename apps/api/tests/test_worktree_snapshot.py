import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.architecture.indexing import analyze_snapshot
from app.ingestion.changes import compare_worktrees
from app.ingestion.local import (
    _open_root,
    _read_anchored,
    load_worktree_snapshot,
    worktree_access_supported,
)
from app.ingestion.models import IngestionError
from app.intelligence.providers import (
    OpenAICompatible,
    ProviderSettings,
    ProviderUnavailable,
    automatic_generation_allowed,
    configured_embedder,
    configured_generator,
    configured_v3_generator,
    remote_source_allowed,
    remote_source_repository,
)
from app.repositories.models import RepositoryVersion


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_worktree_revision_identity_is_distinct_from_head():
    engine = create_engine("sqlite://")
    RepositoryVersion.__table__.create(engine)
    repo = uuid4()
    with Session(engine) as db:
        db.add_all(
            [
                RepositoryVersion(repository_id=repo, commit_sha="a" * 40),
                RepositoryVersion(repository_id=repo, commit_sha="a" * 40, snapshot_hash="b" * 64),
                RepositoryVersion(repository_id=repo, commit_sha="a" * 40, snapshot_hash="c" * 64),
            ]
        )
        db.commit()
        db.add(RepositoryVersion(repository_id=repo, commit_sha="a" * 40, snapshot_hash="b" * 64))
        with pytest.raises(IntegrityError):
            db.flush()


def test_disabled_local_source_sharing_disables_all_remote_providers(monkeypatch):
    import httpx

    from app.intelligence.chatgpt import ChatGPTResponses

    provider = OpenAICompatible(
        ProviderSettings(
            _env_file=None,
            allow_source_sharing=True,
            model_base_url="https://example.com/v1",
            embedding_model="test",
            chat_model="test",
        )
    )
    chatgpt = ChatGPTResponses("test", source_authorized=True)
    requests = []
    client = httpx.Client

    def respond(request):
        requests.append(request)
        body = json.dumps({"data": [{"index": 0, "embedding": [1.0]}]}).encode()
        return httpx.Response(200, stream=httpx.ByteStream(body))

    monkeypatch.setattr(
        "app.intelligence.providers.httpx.Client",
        lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs),
    )
    token = remote_source_allowed.set(False)
    try:
        assert configured_embedder() is None
        assert configured_generator() is None
        assert configured_v3_generator() is None
        with pytest.raises(ProviderUnavailable, match="disabled"):
            provider.embed(["private source"])
        with pytest.raises(ProviderUnavailable, match="disabled"):
            provider.generate_structured("system", {"source": "private"})
        with pytest.raises(ProviderUnavailable, match="authorization"):
            chatgpt.generate_structured("system", {"source": "private"})
        assert requests == []
        remote_source_allowed.set(True)
        assert provider.embed(["permitted"]) == [[1.0]]
        assert len(requests) == 1
        remote_source_allowed.set(False)
        with pytest.raises(ProviderUnavailable, match="disabled"):
            provider.embed(["revoked"])
        assert len(requests) == 1
    finally:
        remote_source_allowed.reset(token)


def test_repository_consent_is_replaced_for_each_selected_version(monkeypatch):
    from types import SimpleNamespace

    from app.repositories import routes

    repository = SimpleNamespace(source_kind="local", allow_remote_source=False)
    monkeypatch.setattr(routes, "get_repository", lambda *_: repository)
    db = SimpleNamespace(scalar=lambda *_: object())
    token = remote_source_allowed.set(True)
    repo_token = remote_source_repository.set(None)
    auto_token = automatic_generation_allowed.set(True)
    try:
        routes.get_version(db, uuid4(), uuid4())
        assert not remote_source_allowed.get()
        repository.allow_remote_source = True
        routes.get_version(db, uuid4(), uuid4())
        assert remote_source_allowed.get()
        repository.allow_remote_source = False
        routes.get_version(db, uuid4(), uuid4())
        assert not remote_source_allowed.get()
        repository.source_kind = "github"
        routes.get_version(db, uuid4(), uuid4())
        assert remote_source_allowed.get()
    finally:
        automatic_generation_allowed.reset(auto_token)
        remote_source_repository.reset(repo_token)
        remote_source_allowed.reset(token)


def test_transport_rechecks_local_consent_before_each_request(monkeypatch):
    from app.intelligence.providers import source_sharing_permitted

    permissions = {"one": True, "two": False}
    monkeypatch.setattr(
        "app.intelligence.providers._repository_remote_permission", lambda key: permissions[key]
    )
    token = remote_source_allowed.set(True)
    repo_token = remote_source_repository.set("one")
    try:
        assert source_sharing_permitted()
        permissions["one"] = False
        assert not source_sharing_permitted()
        remote_source_repository.set("two")
        assert not source_sharing_permitted()
        permissions["two"] = True
        assert source_sharing_permitted()
    finally:
        remote_source_repository.reset(repo_token)
        remote_source_allowed.reset(token)


def test_local_refresh_does_not_trigger_legacy_automatic_generation(monkeypatch):
    from app.experience import routes

    def forbidden():
        pytest.fail("Automatic generation must not access a provider for local source.")

    monkeypatch.setattr(routes, "configured_v3_generator", forbidden)
    token = automatic_generation_allowed.set(False)
    try:
        assert routes._mode() == "source"
        assert routes._generate(routes.OverviewText, "instructions", {}) is None
    finally:
        automatic_generation_allowed.reset(token)


@pytest.mark.skipif(not worktree_access_supported(), reason="safe worktree access unavailable")
def test_worktree_snapshot_tracks_changes_without_mutating_head(tmp_path):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "module.py").write_text("def value():\n    return 1\n")
    (tmp_path / "delete.py").write_text("value = 1\n")
    (tmp_path / ".gitignore").write_text("ignored.py\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "initial")
    baseline = load_worktree_snapshot(tmp_path)
    assert baseline == load_worktree_snapshot(tmp_path)
    (tmp_path / "module.py").write_text("def value():\n    return 2\n")
    git(tmp_path, "add", "module.py")
    (tmp_path / "module.py").write_text("def value():\n    return 3\n")
    (tmp_path / "delete.py").unlink()
    (tmp_path / "new.py").write_text("value = 4\n")
    (tmp_path / "ignored.py").write_text("value = 5\n")
    (tmp_path / ".env").write_text("SECRET=example\n")
    (tmp_path / "sensitive.py").write_text("-----BEGIN PRIVATE KEY-----\n")
    (tmp_path / "binary.py").write_bytes(b"x\0y")
    (tmp_path / "large.py").write_bytes(b"x" * (512 * 1024 + 1))
    changed = load_worktree_snapshot(tmp_path)
    assert changed.head_sha == baseline.head_sha
    assert changed.snapshot_hash != baseline.snapshot_hash
    assert changed == load_worktree_snapshot(tmp_path)
    (tmp_path / "module.py").write_text("def value():\n    return 4\n")
    git(tmp_path, "add", "module.py")
    (tmp_path / "module.py").write_text("def value():\n    return 3\n")
    restaged = load_worktree_snapshot(tmp_path)
    assert restaged.files == changed.files and restaged.changes == changed.changes
    assert restaged.index_hash != changed.index_hash
    assert restaged.snapshot_hash != changed.snapshot_hash
    assert {f.path for f in changed.files} == {"module.py", "new.py"}
    assert any(status == "MM" and path == "module.py" for status, path, _ in changed.changes)
    assert any(status == " D" and path == "delete.py" for status, path, _ in changed.changes)
    assert any(status == "??" and path == "new.py" for status, path, _ in changed.changes)
    assert not (
        {"sensitive.py", "binary.py", "large.py"} & {path for _, path, _ in changed.changes}
    )
    before_analysis, _ = analyze_snapshot(baseline)
    after_analysis, reused = analyze_snapshot(changed, before_analysis)
    delta = compare_worktrees(baseline, changed, before_analysis, after_analysis)
    assert reused == 0
    assert delta.added_files == ("new.py",)
    assert delta.modified_files == ("module.py",)
    assert delta.removed_files == ("delete.py",)
    assert delta.modified_symbols == (("module.py", "value"),)
    command = subprocess.run(
        [sys.executable, "-m", "app.ingestion", "local", str(tmp_path), "--working-tree"],
        check=True,
        capture_output=True,
        text=True,
    )
    output = json.loads(command.stdout)
    assert output["head_sha"] == changed.head_sha
    assert output["working_tree_snapshot"] == restaged.snapshot_hash
    assert output["commit_sha"] is None


@pytest.mark.skipif(not worktree_access_supported(), reason="safe worktree access unavailable")
def test_worktree_rename_branch_and_symlink_exclusion(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "Test")
    (root / "old.py").write_text("value = 1\n")
    git(root, "add", ".")
    git(root, "commit", "-m", "initial")
    baseline = load_worktree_snapshot(root)
    git(root, "checkout", "-b", "other")
    git(root, "mv", "old.py", "renamed.py")
    outside = tmp_path / "outside.py"
    outside.write_text("secret = 'outside'\n")
    try:
        (root / "linked.py").symlink_to(outside)
    except OSError:
        pass  # Windows may disallow creating symlinks for this user.
    changed = load_worktree_snapshot(root)
    assert changed.branch == "other" and changed.head_sha == baseline.head_sha
    assert changed.snapshot_hash != baseline.snapshot_hash
    assert any(path == "renamed.py" and old == "old.py" for _, path, old in changed.changes)
    assert {f.path for f in changed.files} == {"renamed.py"}


def test_unsupported_platform_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr("app.ingestion.local.worktree_access_supported", lambda: False)
    with pytest.raises(IngestionError, match="unavailable on this platform"):
        load_worktree_snapshot(tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX descriptors")
def test_anchored_reads_reject_links_substitution_special_files_and_oversize(tmp_path):
    import os

    root = tmp_path / "root"
    root.mkdir()
    inner = root / "inner"
    inner.mkdir()
    (inner / "source.py").write_text("inside")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "source.py").write_text("outside")
    fd = _open_root(root)
    try:
        assert _read_anchored(fd, "inner/source.py", 100) == b"inside"
        inner.rename(root / "old")
        inner.symlink_to(outside, target_is_directory=True)
        assert _read_anchored(fd, "inner/source.py", 100) is None
        (root / "link.py").symlink_to(outside / "source.py")
        assert _read_anchored(fd, "link.py", 100) is None
        os.mkfifo(root / "pipe.py")
        assert _read_anchored(fd, "pipe.py", 100) is None
        (root / "large.py").write_bytes(b"x" * 101)
        assert _read_anchored(fd, "large.py", 100) is None
    finally:
        os.close(fd)


def test_local_roots_require_exact_preconfigured_authorization(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.ingestion import local_authorization

    approved = tmp_path / "approved"
    approved.mkdir()
    child = approved / "child"
    child.mkdir()
    monkeypatch.setattr(local_authorization, "worktree_access_supported", lambda: True)
    monkeypatch.setattr(
        local_authorization,
        "get_settings",
        lambda: SimpleNamespace(local_repository_roots=(str(approved),)),
    )
    assert local_authorization.authorized_local_root(str(approved)) == approved.resolve()
    with pytest.raises(IngestionError, match="not an authorized"):
        local_authorization.authorized_local_root(str(child))
    with pytest.raises(IngestionError, match="not an authorized"):
        local_authorization.authorized_local_root("relative")


def test_staged_index_identity_changes_even_when_working_file_does_not(tmp_path, monkeypatch):
    import os

    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    source = tmp_path / "a.py"
    source.write_text("value = 1\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "initial")
    # This isolates the identity algorithm; native unsupported platforms remain disabled.
    monkeypatch.setattr("app.ingestion.local.worktree_access_supported", lambda: True)
    monkeypatch.setattr(
        "app.ingestion.local._open_root", lambda _: os.open(os.devnull, os.O_RDONLY)
    )
    monkeypatch.setattr(
        "app.ingestion.local._read_anchored",
        lambda _fd, path, limit: (tmp_path / path).read_bytes(),
    )
    source.write_text("value = 2\n")
    git(tmp_path, "add", "a.py")
    source.write_text("value = 3\n")
    first = load_worktree_snapshot(tmp_path)
    source.write_text("value = 4\n")
    git(tmp_path, "add", "a.py")
    source.write_text("value = 3\n")
    second = load_worktree_snapshot(tmp_path)
    assert first.files == second.files and first.changes == second.changes
    assert first.index_hash != second.index_hash and first.snapshot_hash != second.snapshot_hash
    assert "+value = 2" in first.git_patches["staged"][0]["text"]
    assert "-value = 2" in first.git_patches["unstaged"][0]["text"]
    assert "+value = 4" in second.git_patches["staged"][0]["text"]
    assert "-value = 4" in second.git_patches["unstaged"][0]["text"]
    assert load_worktree_snapshot(tmp_path) == second


@pytest.mark.skipif(not worktree_access_supported(), reason="safe worktree access unavailable")
def test_patches_cover_rename_deletion_and_additions_without_excluded_source(tmp_path):
    git(tmp_path, "init")
    git(tmp_path, "config", "core.autocrlf", "false")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "old.py").write_text("x = 1\n")
    (tmp_path / "deleted.py").write_text("y = 2\n")
    (tmp_path / "secret.py").write_text("token = None\n")
    (tmp_path / ".gitignore").write_text("ignored.py\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "initial")
    git(tmp_path, "mv", "old.py", "new.py")
    (tmp_path / "deleted.py").unlink()
    (tmp_path / "new.py").write_text("x = 3\n")
    (tmp_path / "untracked.py").write_text("z = 4")
    (tmp_path / "added.py").write_text("a = 5\n")
    (tmp_path / "ignored.py").write_text("ignored = 6\n")
    (tmp_path / "secret.py").write_text("token = 'sk-" + "a" * 40 + "'\n")
    git(tmp_path, "add", "added.py", "secret.py")
    (tmp_path / "secret.py").write_text("token = None\n")
    git(tmp_path, "add", "-f", "ignored.py")
    patches = load_worktree_snapshot(tmp_path).git_patches
    staged = {patch["path"]: patch for patch in patches["staged"]}
    unstaged = {patch["path"]: patch for patch in patches["unstaged"]}
    assert set(staged) == {"added.py", "new.py"}
    assert set(unstaged) == {"deleted.py", "untracked.py", "new.py"}
    assert staged["new.py"]["previous_path"] == "old.py"
    assert "rename from old.py" in staged["new.py"]["text"]
    assert "--- /dev/null" in staged["added.py"]["text"]
    assert "+++ /dev/null" in unstaged["deleted.py"]["text"]
    assert "+x = 3" in unstaged["new.py"]["text"]
    assert "+z = 4\n\\ No newline" in unstaged["untracked.py"]["text"]


def test_local_registration_requires_authorization_and_supported_platform(tmp_path, monkeypatch):
    from fastapi import HTTPException

    from app.ingestion import local_authorization
    from app.repositories.routes import LocalImportRequest, import_local_repository

    with pytest.raises(HTTPException) as denied:
        import_local_repository(LocalImportRequest(path=str(tmp_path), authorized=False), None)
    assert denied.value.status_code == 403
    monkeypatch.setattr(local_authorization, "worktree_access_supported", lambda: False)
    with pytest.raises(HTTPException) as unsupported:
        import_local_repository(LocalImportRequest(path=str(tmp_path), authorized=True), None)
    assert unsupported.value.status_code == 422


def test_repository_summary_does_not_send_private_source_diffs():
    from datetime import UTC, datetime

    from app.repositories.routes import _version_summary

    version = RepositoryVersion(
        id=uuid4(),
        repository_id=uuid4(),
        commit_sha="a" * 40,
        published_at=datetime.now(UTC),
        change_inventory={
            "files": {"added": [], "modified": [], "removed": []},
            "source_diffs": {"private.py": {"text": "private source"}},
        },
    )
    summary = _version_summary(version)
    assert "source_diffs" not in summary.change_inventory
    assert "source_diffs" in version.change_inventory
