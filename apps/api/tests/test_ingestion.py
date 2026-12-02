import gzip
import subprocess
import tarfile
from io import BytesIO
from pathlib import Path

import httpx
import pytest

from app.ingestion.github import load_github_snapshot, parse_github_url
from app.ingestion.local import load_local_snapshot
from app.ingestion.models import IngestionError, Limits

SHA = "a" * 40
URL = "https://github.com/example/demo"


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/example/demo",
        "https://github.com.evil.example/example/demo",
        "https://github.com@localhost/example/demo",
        "https://github.com:443/example/demo",
        "https://github.com/example/demo?redirect=1",
        "https://github.com/example/%2e%2e",
        "https://github.com/example/..",
        "https://github.com/example/demo/tree/main",
    ],
)
def test_github_url_rejects_invalid_origin_or_path(url: str) -> None:
    with pytest.raises(IngestionError):
        parse_github_url(url)


def test_github_url_normalizes_case_and_git_suffix() -> None:
    assert parse_github_url("https://GITHUB.com/Example/Demo.git/").slug == "example/demo"


def _archive(files: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w") as tar:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, BytesIO(data))
        link = tarfile.TarInfo("demo/link.py")
        link.type = tarfile.SYMTYPE
        link.linkname = "../elsewhere.py"
        tar.addfile(link)
    return gzip.compress(output.getvalue())


def _mock_github(monkeypatch: pytest.MonkeyPatch, archive: bytes) -> list[str]:
    requests: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.path == "/repos/example/demo":
            return httpx.Response(200, json={"default_branch": "team/main", "private": False})
        if request.url.path == "/repos/example/demo/git/ref/heads/team/main":
            return httpx.Response(
                200,
                json={
                    "ref": "refs/heads/team/main",
                    "object": {"type": "commit", "sha": SHA},
                },
            )
        assert request.url == f"https://codeload.github.com/example/demo/tar.gz/{SHA}"
        return httpx.Response(200, content=archive)

    client = httpx.Client
    monkeypatch.setattr(
        "app.ingestion.github.httpx.Client",
        lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs),
    )
    return requests


def test_github_reads_pinned_and_filtered_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = _mock_github(
        monkeypatch,
        _archive(
            {
                "demo/main.py": b"print('ok')",
                "demo/.gitignore": b"!\nscratch/\n*.tmp.py\n!kept.tmp.py\n",
                "demo/kept.tmp.py": b"keep = True",
                "demo/scratch/.gitignore": b"!child.py\n",
                "demo/scratch/child.py": b"ignored",
                "demo/pkg/.gitignore": b"/internal.ts\n",
                "demo/pkg/internal.ts": b"ignored",
                "demo/internal.ts": b"export {}",
                "demo/pkg/package-lock.json": b"{}",
                "demo/config/.env": b"SECRET=value",
                "demo/config/credentials.json": b"{}",
                "demo/binary.py": b"\0binary",
                "demo/key.md": b"-----BEGIN PRIVATE KEY-----",
                "demo/oversize.md": b" " * 1025,
            }
        ),
    )

    result = load_github_snapshot(URL, limits=Limits(max_file_bytes=1024))
    assert result.commit_sha == SHA
    assert result.branch == "team/main"
    assert requests[-1].endswith(SHA)
    assert [file.path for file in result.files] == ["internal.ts", "kept.tmp.py", "main.py"]


def test_github_rejects_traversal(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_github(monkeypatch, _archive({"demo/../outside.py": b"pass"}))
    with pytest.raises(IngestionError, match="unsupported path"):
        load_github_snapshot(URL)


@pytest.mark.parametrize(
    "limits",
    [
        Limits(max_download_bytes=8),
        Limits(max_archive_bytes=1024),
        Limits(max_entries=1),
        Limits(max_source_bytes=2),
    ],
)
def test_github_enforces_limits(monkeypatch: pytest.MonkeyPatch, limits: Limits) -> None:
    _mock_github(monkeypatch, _archive({"demo/main.py": b"print('ok')"}))
    with pytest.raises(IngestionError, match="limit"):
        load_github_snapshot(URL, limits=limits)


def test_local_reads_committed_files_and_pins_old_revision(tmp_path: Path) -> None:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-c", "commit.gpgsign=false", *args], cwd=tmp_path, text=True
        ).strip()

    git("init", "--initial-branch=main")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.test")
    directory = tmp_path / "src"
    directory.mkdir()
    source = directory / "main.py"
    source.write_text("value = 1\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text("ignored", encoding="utf-8")
    git("add", ".")
    git("add", "-f", "ignored.py")
    git("commit", "-m", "initial")
    first = git("rev-parse", "HEAD")
    source.write_text("value = 2\n", encoding="utf-8")
    git("add", "src/main.py")
    git("commit", "-m", "update")
    source.write_text("value = 3\n", encoding="utf-8")

    current = load_local_snapshot(directory)
    previous = load_local_snapshot(tmp_path, ref=first)
    assert current.source_key == previous.source_key
    assert current.branch == "main"
    assert previous.branch is None
    assert previous.commit_sha == first
    assert [file.path for file in current.files] == ["src/main.py"]
    assert current.files[0].text.strip() == "value = 2"
    assert previous.files[0].text.strip() == "value = 1"
    assert previous.files[0].content_hash != current.files[0].content_hash
