import os
import subprocess

import pytest

from app.ingestion.local import load_worktree_snapshot
from app.ingestion.models import IngestionError, Limits


def test_folder_preview_filters_and_refresh(tmp_path):
    root = tmp_path / "sample"
    root.mkdir()
    source = root / "app.py"
    source.write_text("value = 1")
    (root / ".env").write_text("secret")
    (root / ".gitignore").write_text("ignored.py\n")
    (root / "ignored.py").write_text("ignored")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "package.js").write_text("generated")
    (root / "key.py").write_text("-----BEGIN PRIVATE KEY-----")
    excluded = []
    first = load_worktree_snapshot(root, excluded=excluded)
    assert [file.path for file in first.files] == ["app.py"]
    assert set(excluded) == {"node_modules", ".env", ".gitignore", "ignored.py", "key.py"}
    assert first == load_worktree_snapshot(root)
    source.write_text("value = 2")
    assert first.snapshot_hash != load_worktree_snapshot(root).snapshot_hash
    with pytest.raises(IngestionError, match="entry limit"):
        load_worktree_snapshot(root, limits=Limits(max_entries=1))


def test_folder_does_not_follow_directory_links(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.py").write_text("private")
    root = tmp_path / "project"
    root.mkdir()
    link = root / "link"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True)
    else:
        link.symlink_to(outside, target_is_directory=True)
    assert not load_worktree_snapshot(root).files


def test_git_before_first_commit(tmp_path):
    subprocess.run(["git", "init", str(tmp_path)], check=True)
    (tmp_path / "main.py").write_text("x = 1")
    assert load_worktree_snapshot(tmp_path).files[0].path == "main.py"


def test_picker_preview_requires_confirmation_and_binds_folder(tmp_path, monkeypatch):
    from fastapi import HTTPException

    from app.ingestion import local_authorization as auth
    from app.repositories import routes

    monkeypatch.setattr(auth, "_GRANTS", tmp_path / "access")
    project = tmp_path / "project"
    project.mkdir()
    (project / "hello.py").write_text("print('hello')")
    monkeypatch.setattr(routes, "choose_folder", lambda: None)
    assert routes.preview_local_folder(routes.LocalPreviewRequest()) is None
    monkeypatch.setattr(routes, "choose_folder", lambda: project)
    preview = routes.preview_local_folder(routes.LocalPreviewRequest())
    assert preview["files"] == ["hello.py"]
    assert not preview["git"]
    token = preview["selection"]
    with pytest.raises(IngestionError):
        auth.authorized_local_root(str(project))
    with pytest.raises(IngestionError):
        auth.approve_selection(str(tmp_path), token)
    with pytest.raises(HTTPException):
        routes.import_local_repository(
            routes.LocalImportRequest(path=str(project), authorized=False, selection=token), None
        )
    assert not auth._GRANTS.exists()
    auth.approve_selection(str(project), token)
    assert auth.authorized_local_root(str(project)) == project
    fingerprint = routes.LocalPreviewRequest(path=str(project), fingerprint_only=True)
    assert routes.preview_local_folder(fingerprint) == {
        "hash": load_worktree_snapshot(project).snapshot_hash
    }
    auth.revoke_selection(str(project))
    with pytest.raises(IngestionError):
        auth.authorized_local_root(str(project))
    auth.approve_selection(str(project), token)
    project.rename(tmp_path / "old")
    project.mkdir()
    with pytest.raises(IngestionError):
        auth.authorized_local_root(str(project))
    with pytest.raises(IngestionError):
        auth.approve_selection(str(project), token)
