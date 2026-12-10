import re
from collections.abc import Iterable
from hashlib import sha256
from pathlib import PurePosixPath

from pathspec import GitIgnoreSpec
from pathspec.patterns.gitignore.base import GitIgnorePatternError
from pathspec.patterns.gitignore.spec import GitIgnoreSpecPattern

from app.ingestion.models import Deadline, IngestionError, Language, Limits, SourceFile

LANGUAGES = {
    ".py": Language.PYTHON,
    ".js": Language.JAVASCRIPT,
    ".mjs": Language.JAVASCRIPT,
    ".cjs": Language.JAVASCRIPT,
    ".ts": Language.TYPESCRIPT,
    ".mts": Language.TYPESCRIPT,
    ".cts": Language.TYPESCRIPT,
    ".jsx": Language.JSX,
    ".tsx": Language.TSX,
    ".json": Language.JSON,
    ".yaml": Language.YAML,
    ".yml": Language.YAML,
    ".sql": Language.SQL,
    ".md": Language.MARKDOWN,
    ".mdx": Language.MARKDOWN,
    ".toml": Language.TOML,
    ".html": Language.HTML,
}
EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".next",
        ".venv",
        ".ssh",
        ".aws",
        ".tox",
        ".cache",
        "__pycache__",
        "build",
        "dist",
        "generated",
        "node_modules",
        "venv",
        "coverage",
        "vendor",
        "secrets",
        "credentials",
    }
)
EXCLUDED_NAMES = frozenset(
    {
        ".npmrc",
        ".netrc",
        ".pypirc",
        ".git-credentials",
        "credentials.json",
        "id_rsa",
        "id_ed25519",
        "package-lock.json",
        "npm-shrinkwrap.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "uv.lock",
        "poetry.lock",
        "pipfile.lock",
        "service-account.json",
    }
)
SECRET_PATTERN = re.compile(
    rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    rb"|gh[pousr]_[A-Za-z0-9]{30,}"
    rb"|github_pat_[A-Za-z0-9_]{50,}"
    rb"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    rb"|sk-(?:proj-)?[A-Za-z0-9_-]{32,}"
)


def validate_path(path: str) -> None:
    try:
        path_length = len(path.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise IngestionError("Repository contains an unsupported path.") from exc
    if (
        path_length > 1024
        or any(ord(char) < 32 or char in "\\:" for char in path)
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        raise IngestionError("Repository contains an unsupported path.")


def candidate(path: str, size: int, limits: Limits) -> bool:
    if not 0 <= size <= limits.max_file_bytes:
        return False
    parts = path.lower().split("/")
    name = parts[-1]
    if (
        any(part in EXCLUDED_DIRS for part in parts[:-1])
        or name in EXCLUDED_NAMES
        or name.startswith((".env", "credentials.", "service-account."))
        or ".generated." in name
        or name.endswith((".min.js", ".lock.json"))
    ):
        return False
    # Keep the source budget focused on entry documents, not generated HTML pages.
    if PurePosixPath(name).suffix == ".html":
        return name == "index.html"
    return path.rsplit("/", 1)[-1] == ".gitignore" or PurePosixPath(name).suffix in LANGUAGES


def discover(
    entries: Iterable[tuple[str, bytes]], limits: Limits, deadline: Deadline
) -> tuple[SourceFile, ...]:
    files: list[SourceFile] = []
    ignores: dict[str, GitIgnoreSpec] = {}
    total = 0
    for path, data in entries:
        deadline.remaining()
        total += len(data)
        if total > limits.max_source_bytes:
            raise IngestionError("Repository exceeds the source byte limit.")
        if b"\x00" in data or SECRET_PATTERN.search(data):
            continue
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        if PurePosixPath(path).name == ".gitignore":
            patterns = []
            for line in text.splitlines():
                deadline.remaining()
                try:
                    patterns.append(GitIgnoreSpecPattern(line))
                except GitIgnorePatternError:
                    # Git accepts unusable ignore lines without preventing discovery.
                    continue
            ignores[path.rpartition("/")[0]] = GitIgnoreSpec(patterns)
        else:
            language = LANGUAGES[PurePosixPath(path).suffix.lower()]
            files.append(SourceFile(path, language, text, sha256(data).hexdigest()))

    return tuple(
        file
        for file in sorted(files, key=lambda file: file.path)
        if not _ignored(file.path, ignores, deadline)
    )


def _ignored(path: str, ignores: dict[str, GitIgnoreSpec], deadline: Deadline) -> bool:
    deadline.remaining()
    parts = path.split("/")
    rules: list[tuple[int, GitIgnoreSpec]] = []
    for index in range(len(parts)):
        if rule := ignores.get("/".join(parts[:index])):
            rules.append((index, rule))
        ignored = False
        for start, rule in rules:
            relative = "/".join(parts[start : index + 1])
            if index < len(parts) - 1:
                relative += "/"
            result = rule.check_file(relative).include
            if result is not None:
                ignored = result
        if ignored:
            return True
    return False
