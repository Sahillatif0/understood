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
    ".rst": Language.MARKDOWN,
    ".toml": Language.TOML,
    ".html": Language.HTML,
    ".go": Language.GO,
    ".rs": Language.RUST,
    ".java": Language.JAVA,
    ".sh": Language.SHELL,
    ".prisma": Language.PRISMA,
    ".graphql": Language.GRAPHQL,
    ".gql": Language.GRAPHQL,
}
NAMED_FILES = {
    "dockerfile": Language.DOCKERFILE,
    "makefile": Language.MAKEFILE,
    "requirements.txt": Language.TEXT,
    "go.mod": Language.TEXT,
    "readme.txt": Language.MARKDOWN,
    ".env.example": Language.TEXT,
    ".env.sample": Language.TEXT,
}
SOURCE_ROOT_DIRS = frozenset({"src", "lib", "app", "pkg", "internal", "packages"})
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


def _is_excluded_dir(dirs: list[str]) -> bool:
    for idx, part in enumerate(dirs):
        if part == "build":
            # Keep Python/JS package source directories like src/build or lib/build.
            if idx > 0 and dirs[idx - 1] in SOURCE_ROOT_DIRS:
                continue
            return True
        if part in EXCLUDED_DIRS:
            return True
    return False


def _detect_language(name: str) -> Language | None:
    lower = name.lower()
    if lower in NAMED_FILES:
        return NAMED_FILES[lower]
    return LANGUAGES.get(PurePosixPath(lower).suffix)


def candidate(path: str, size: int, limits: Limits) -> bool:
    if not 0 <= size <= limits.max_file_bytes:
        return False
    parts = path.lower().split("/")
    name = parts[-1]
    is_env_template = name in {".env.example", ".env.sample"}
    if (
        _is_excluded_dir(parts[:-1])
        or name in EXCLUDED_NAMES
        or (not is_env_template and name.startswith((".env", "credentials.", "service-account.")))
        or ".generated." in name
        or name.endswith((".min.js", ".lock.json"))
    ):
        return False
    # Keep the source budget focused on entry documents, not generated HTML pages.
    if PurePosixPath(name).suffix == ".html":
        return name == "index.html"
    return path.rsplit("/", 1)[-1] == ".gitignore" or _detect_language(name) is not None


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
            language = _detect_language(PurePosixPath(path).name)
            if language is None:
                continue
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
