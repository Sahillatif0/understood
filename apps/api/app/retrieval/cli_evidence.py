"""Local, exact anchors for command-line option questions."""

import re
from uuid import UUID, uuid5

from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session

from app.repositories.models import SourceFile
from app.retrieval.index import query_terms, terms
from app.retrieval.models import CodeChunk
from app.retrieval.search import EXCERPT_FIELDS, Excerpt, _call_evidence

_OPTION = re.compile(r"(?<![\w-])--[A-Za-z][\w-]{0,39}(?![\w-])", re.ASCII)
_CODE_LANGUAGES = ("python", "shell", "javascript", "typescript", "go", "rust", "java")
_ERROR = re.compile(r"\b(?:raise|except|throw|error|retry)\b|try again", re.I)
_BRANCH = re.compile(r"^\s*(?:if|elif|else if|unless|case)\b")
_JSON_DUMPS = r"(^|[^[:alnum:]_])json[.]dumps[[:space:]]*[(]"
_MAX_MATCHES = 48


def cli_options(question: str) -> list[str]:
    return list(dict.fromkeys(_OPTION.findall(question)))[:4]


def _native_scope(version_id: UUID, language: str | None, path_prefix: str | None):
    base = (
        select(CodeChunk, SourceFile)
        .join(SourceFile, SourceFile.id == CodeChunk.file_id)
        .where(SourceFile.version_id == version_id, SourceFile.language.in_(_CODE_LANGUAGES))
        .options(*EXCERPT_FIELDS)
    )
    if language:
        base = base.where(SourceFile.language == language)
    if path_prefix:
        prefix = path_prefix.rstrip("/")
        base = base.where(
            (SourceFile.path == prefix) | SourceFile.path.startswith(prefix + "/", autoescape=True)
        )
    return base


def _is_test(path: str) -> bool:
    return any(piece in {"test", "tests", "spec", "__tests__"} for piece in path.split("/")) or (
        path.rsplit("/", 1)[-1].startswith("test_")
    )


def _window(version_id, chunk, file, line, *, lead=5, tail=7) -> Excerpt | None:
    lines = file.text.splitlines()
    first, last = max(1, line - lead), min(len(lines), line + tail)
    body = "\n".join(lines[first - 1 : last])
    while len(body) > 1_500 and first < last:
        if last - line >= line - first:
            last -= 1
        else:
            first += 1
        body = "\n".join(lines[first - 1 : last])
    if len(body) > 1_500:
        return None
    return Excerpt(
        id=uuid5(version_id, f"cli-evidence:{file.id}:{first}:{last}"),
        file_id=file.id,
        path=file.path,
        language=file.language,
        start_line=first,
        end_line=last,
        symbol=chunk.symbol,
        text=body,
        score=0.0,
    )


def option_evidence(
    db: Session,
    version_id: UUID,
    question: str,
    *,
    language: str | None = None,
    path_prefix: str | None = None,
) -> list[Excerpt]:
    flags = cli_options(question)
    if not flags:
        return []
    # PostgreSQL POSIX regex operator `~` is used below; skip gracefully on non-Postgres dialects.
    if db.get_bind().dialect.name != "postgresql":
        return []
    base = _native_scope(version_id, language, path_prefix)
    exact = [re.compile(rf"(?<![\w-]){re.escape(flag)}(?![\w-])") for flag in flags]
    bindings = [r"\b" + flag[2:].replace("-", "_") + r"\b" for flag in flags]
    guards = [re.compile(binding) for binding in bindings]
    sql_exact = [
        CodeChunk.text.op("~")(rf"(^|[^[:alnum:]_-]){flag}([^[:alnum:]_-]|$)") for flag in flags
    ]
    sql_guard = [
        CodeChunk.text.op("~")(
            rf"(^|[[:space:]])(if|elif|unless)[[:blank:]]+[^\r\n]*"
            rf"\m{flag[2:].replace('-', '_')}\M"
        )
        for flag in flags
    ]
    exact_count = sum(case((condition, 1), else_=0) for condition in sql_exact)
    rows = db.execute(
        base.where(or_(*sql_exact, *sql_guard))
        .order_by(
            SourceFile.path.startswith("tests/"),
            exact_count.desc(),
            SourceFile.path,
            CodeChunk.start_line,
        )
        .limit(_MAX_MATCHES)
    )
    mentions_error = bool(
        re.search(
            r"\b(?:without|combin\w*|can|both|error|retry|reject\w*|fail\w*)\b", question, re.I
        )
    )
    hits = []
    question_words = set(query_terms(question))
    for chunk, file in rows:
        symbol_overlap = len(question_words.intersection(terms(chunk.symbol or "")))
        lines = chunk.text.splitlines()
        for offset, line in enumerate(lines):
            literal = sum(pattern.search(line) is not None for pattern in exact)
            branch = _BRANCH.search(line) and any(pattern.search(line) for pattern in guards)
            if not (literal or branch):
                continue
            nearby = "\n".join(lines[max(offset - 3, 0) : offset + 5])
            neighborhood_coverage = sum(
                bool(e.search(nearby) or (branch and g.search(line)))
                for e, g in zip(exact, guards, strict=True)
            )
            validation = bool(_ERROR.search(nearby))
            hits.append(
                (
                    (
                        _is_test(file.path),
                        -neighborhood_coverage if mentions_error else 0,
                        -(validation if mentions_error else bool(branch)),
                        -symbol_overlap,
                        -literal if mentions_error else -int(bool(branch)),
                        -neighborhood_coverage,
                        chunk.start_line + offset,
                        file.path,
                    ),
                    chunk,
                    file,
                    chunk.start_line + offset,
                )
            )
    hits.sort(key=lambda item: item[0])
    selected = []
    seen = set()
    anchors = []
    for _, chunk, file, line in hits:
        if chunk.id in seen:
            continue
        seen.add(chunk.id)
        lead = 14 if mentions_error else 5
        if window := _window(version_id, chunk, file, line, lead=lead):
            anchors.append((chunk, file, 0.0))
            selected.append(window)
        if len(selected) >= 3:
            break

    # An explicit option can delegate the work to a helper that never names the option.
    for chunk, file, _ in _call_evidence(db, base, version_id, anchors):
        if chunk.id not in seen:
            seen.add(chunk.id)
            if window := _window(version_id, chunk, file, chunk.start_line, lead=10, tail=10):
                selected.append(window)
        if len(selected) >= 4:
            break

    # JSON representations are normally produced in library code, not the option parser.
    # On Python, an actual serializer call is a stronger anchor than prose about JSON.
    if re.search(r"\bjson\s+(?:text|string)\b|\bserializ\w*\b", question, re.I):
        serializers = []
        for chunk, file in db.execute(
            base.where(SourceFile.language == "python", CodeChunk.text.op("~")(_JSON_DUMPS))
            .order_by(SourceFile.path, CodeChunk.start_line)
            .limit(_MAX_MATCHES)
        ):
            lines = chunk.text.splitlines()
            for i, line in enumerate(lines):
                if "json.dumps" in line:
                    nearby = "\n".join(lines[max(0, i - 2) : i + 1])
                    serializers.append(
                        (
                            (
                                _is_test(file.path),
                                not bool(re.search(r"\blist\b", nearby)),
                                file.path,
                                chunk.start_line + i,
                            ),
                            chunk,
                            file,
                            i,
                        )
                    )
        if serializers:
            _, chunk, file, offset = min(serializers, key=lambda item: item[0])
            if window := _window(version_id, chunk, file, chunk.start_line + offset):
                selected.append(window)
    return selected
