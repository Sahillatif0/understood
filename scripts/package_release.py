"""Build the local release from a single committed Git snapshot."""

import argparse
import hashlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

FILES = (
    "launch.py",
    ".env.example",
    "docker-compose.yml",
    "docs/QUICKSTART.md",
    "docs/security.md",
    "docs/DEVELOPER_BETA.md",
    "apps/api/alembic.ini",
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "apps/web/next.config.mjs",
    "apps/web/postcss.config.mjs",
    "apps/web/tsconfig.json",
    "apps/web/package.json",
    "apps/web/package-lock.json",
)
TREES = {
    "apps/api/app": (".py",),
    "apps/api/migrations": (".py", ".py.mako"),
    "apps/web/app": (".ts", ".tsx", ".css"),
    "apps/web/public": (".svg", ".webp", ".woff2", "-OFL.txt"),
}


def runtime_path(path: str) -> bool:
    if path in FILES:
        return True
    parts = path.lower().split("/")
    if any(
        not part
        or part.startswith(".")
        or part.endswith((" ", "."))
        or part
        in {"tests", "test", "__tests__", "scripts", "prototypes", "node_modules"}
        or not part.isprintable()
        or "\\" in part
        or ":" in part
        for part in parts
    ):
        return False
    name = parts[-1]
    if name.startswith("test_") or any(
        tag in name for tag in (".test.", ".spec.", "_test.")
    ):
        return False
    return any(
        path.startswith(tree + "/") and path.endswith(suffixes)
        for tree, suffixes in TREES.items()
    )


def build(root: Path) -> Path:
    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=root)

    commit = git("rev-parse", "--verify", "HEAD").decode().strip()
    paths = (*FILES, *TREES)
    listing = git("ls-tree", "-rz", commit, "--", *paths)
    expected = set()
    for record in listing.decode().rstrip("\0").split("\0"):
        if not record:
            continue
        metadata, path = record.split("\t", 1)
        if metadata.split()[0] not in {"100644", "100755"} or not runtime_path(path):
            raise ValueError(f"Unsafe or unexpected release entry: {path!r}")
        expected.add(path)
    missing = [path for path in FILES if path not in expected]
    missing.extend(
        tree for tree in TREES if not any(p.startswith(tree + "/") for p in expected)
    )
    if missing:
        raise ValueError("Missing from HEAD: " + ", ".join(missing))
    if len({p.casefold() for p in expected}) != len(expected):
        raise ValueError("Release paths collide on case-insensitive filesystems")

    output = root / "artifacts"
    output.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=output) as staging:
        archive = Path(staging) / "understood-local.zip"
        git(
            "archive",
            "--format=zip",
            "--prefix=understood/",
            f"--output={archive}",
            commit,
            "--",
            *paths,
        )
        with ZipFile(archive) as zipped:
            files = [
                entry.filename for entry in zipped.infolist() if not entry.is_dir()
            ]
            if sorted(files) != sorted("understood/" + path for path in expected):
                raise ValueError("Archive contents differ from the release manifest")
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksum = archive.with_suffix(".zip.sha256")
        checksum.write_text(
            f"{digest}  {archive.name}\n", encoding="ascii", newline="\n"
        )
        archive.replace(output / archive.name)
        checksum.replace(output / checksum.name)
    return output / archive.name


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__,
        epilog="Replaces artifacts/understood-local.zip and its SHA-256 checksum.",
    ).parse_args()
    try:
        print(build(Path(__file__).resolve().parents[1]))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Release failed: {error}") from error
