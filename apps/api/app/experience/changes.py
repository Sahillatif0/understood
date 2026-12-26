import re
from collections.abc import Callable
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.http import Database, fail
from app.experience.routes import Evidence, _document, _generate, _mode, project_document, router
from app.ingestion.discovery import SECRET_PATTERN, candidate
from app.ingestion.github import SHA_PATTERN, parse_github_url, read_github_json
from app.ingestion.models import DEFAULT_LIMITS, Deadline, IngestionError
from app.learning.models import ConceptEvidence
from app.repositories.models import SourceFile
from app.repositories.routes import VERSION_PATH, get_repository, get_version


class Revision(BaseModel):
    sha: str
    title: str
    date: str | None = None


class History(BaseModel):
    revisions: list[Revision]


class ChangedFile(BaseModel):
    path: str
    status: str
    url: str
    evidence: Evidence | None = None
    signals: list[str] = Field(default_factory=list)


class ChangeGroup(BaseModel):
    title: str
    features: list[str]
    files: list[ChangedFile]


class ChangeText(BaseModel):
    summary: str = Field(min_length=1, max_length=650)
    implications: list[str] = Field(default_factory=list, max_length=4)
    concerns: list[str] = Field(default_factory=list, max_length=4)


class ChangeBrief(ChangeText):
    mode: str = "source"
    generation_error: str | None = None
    head: str
    base: str | None
    groups: list[ChangeGroup]
    concepts: list[str]
    truncated: bool = False


def _remote(repository, request: Callable[[str], object]):
    if not repository.source_key.startswith("github:"):
        raise fail(
            409, "history_unavailable", "Commit history is available for imported GitHub projects."
        )
    slug = parse_github_url(
        "https://github.com/" + repository.source_key.removeprefix("github:")
    ).slug
    try:
        return request(slug)
    except (IngestionError, httpx.HTTPError) as exc:
        raise fail(
            502, "history_unavailable", "GitHub history is temporarily unavailable. Try again."
        ) from exc


def _request[T](slug: str, path: str, expected: type[T]) -> T:
    with httpx.Client(
        trust_env=False,
        follow_redirects=False,
        headers={"User-Agent": "Understood/2", "Accept-Encoding": "identity"},
    ) as client:
        return read_github_json(
            client,
            f"https://api.github.com/repos/{slug}/{path}",
            Deadline(8),
            expected,
            max_bytes=2 * 1024 * 1024,
        )


def _history(slug: str, sha: str) -> History:
    revisions = []
    for entry in _request(slug, f"commits?sha={sha}&per_page=15", list):
        commit = entry.get("commit") or {}
        identifier = entry.get("sha", "")
        if SHA_PATTERN.fullmatch(identifier):
            revisions.append(
                Revision(
                    sha=identifier,
                    title=(commit.get("message") or "").split("\n", 1)[0][:240],
                    date=(commit.get("committer") or {}).get("date"),
                )
            )
    return History(revisions=revisions)


def _local_history(root_path: str, sha: str) -> History:
    import os
    import shutil
    import subprocess
    from pathlib import Path

    root = Path(root_path)
    if not root.is_dir():
        raise fail(409, "history_unavailable", "Local repository path is no longer accessible.")
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )
    executable = shutil.which("git")
    if executable is None:
        raise fail(502, "history_unavailable", "Git is unavailable on this host.")
    try:
        proc = subprocess.run(
            [
                executable,
                "--no-replace-objects",
                "-c",
                "core.fsmonitor=false",
                "-c",
                f"core.hooksPath={os.devnull}",
                "-C",
                str(root),
                "log",
                sha,
                "-n",
                "15",
                "--format=%H%x1f%s%x1f%cI",
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=6,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise fail(502, "history_unavailable", "Local git history is unavailable.") from exc
    if proc.returncode != 0:
        raise fail(409, "history_unavailable", "Commit history could not be read from local git.")
    revisions = []
    for raw in proc.stdout.splitlines():
        parts = raw.split("\x1f")
        if len(parts) >= 2 and SHA_PATTERN.fullmatch(parts[0]):
            revisions.append(
                Revision(
                    sha=parts[0],
                    title=parts[1][:240],
                    date=parts[2] if len(parts) > 2 else None,
                )
            )
    return History(revisions=revisions)


@router.get(VERSION_PATH + "/history")
def history(repository_id: UUID, version_id: UUID, db: Database) -> History:
    version = get_version(db, repository_id, version_id)
    repo = get_repository(db, repository_id)

    def _load() -> History:
        if repo.source_key.startswith("local:"):
            if not repo.local_path:
                raise fail(
                    409, "history_unavailable", "Local repository path is no longer available."
                )
            if version.commit_sha == "0" * 40:
                return History(revisions=[])
            return _local_history(repo.local_path, version.commit_sha)
        return _remote(repo, lambda slug: _history(slug, version.commit_sha))

    return _document(db, version_id, "history:1", History, _load)


def _category(path: str) -> str:
    if re.search(r"(^|/)(tests?|__tests__)(/|_)|\.test\.", path):
        return "Test coverage"
    if path.lower().endswith((".md", ".rst")):
        return "Documentation"
    if path.endswith((".json", ".toml", ".yaml", ".yml", ".lock")):
        return "Configuration and dependencies"
    return "Implementation"


def _span(patch: str) -> int:
    hunk = re.search(r"^@@ .* \+(\d+)", patch, re.M)
    if hunk is None:
        return 1
    line = int(hunk[1])
    for row in patch[hunk.end() :].splitlines()[1:]:
        if row.startswith("+"):
            return max(1, line)
        if row.startswith(" "):
            line += 1
        if row.startswith("@@"):
            break
    return max(1, line)


def _signals(path: str, patch: str) -> list[str]:
    raw = patch.encode()
    if not candidate(path, len(raw), DEFAULT_LIMITS) or SECRET_PATTERN.search(raw):
        return []
    declarations = re.compile(
        r"^[-+]\s*(?:export\s+)?(?:async\s+)?(?:def|function|class|interface)\s+(\w+)"
    )
    changes = []
    for line in patch.splitlines():
        match = declarations.match(line)
        if match:
            action = "Added declaration" if line.startswith("+") else "Removed declaration"
            changes.append(f"{action} for `{match[1][:100]}`")
        if path.endswith(("requirements.txt", "pyproject.toml", "package.json")):
            dependency = re.match(
                r'^([-+])\s*["\x27]([\w@./-]{1,80})["\x27]\s*:\s*["\x27][~^v]?\d', line
            )
            if dependency:
                action = (
                    "Added dependency entry" if dependency[1] == "+" else "Removed dependency entry"
                )
                changes.append(f"{action} for `{dependency[2]}`")
    return list(dict.fromkeys(changes))[:6]


def _brief(
    db: Database, version_id: UUID, indexed_sha: str, slug: str, head: str, base: str | None
):
    github = f"https://github.com/{slug}"
    if head == base:
        return ChangeBrief(
            summary="Both selections refer to the same revision.",
            head=head,
            base=base,
            groups=[],
            concepts=[],
        )
    target = f"compare/{base}...{head}" if base else f"commits/{head}"
    result = _request(slug, target, dict)
    entries = result.get("files", [])
    project = project_document(db, version_id)
    paths = [item["filename"] for item in entries[:60] if item.get("filename")]
    sources = {}
    if head == indexed_sha and paths:
        sources = dict(
            db.execute(
                select(SourceFile.path, SourceFile.text).where(
                    SourceFile.version_id == version_id,
                    SourceFile.path.in_(paths),
                )
            ).all()
        )
    groups: dict[str, ChangeGroup] = {}
    for item in entries[:60]:
        path = item.get("filename")
        if not isinstance(path, str):
            continue
        status = item.get("status", "changed")
        linked = [f for f in project.features if f.evidence.path == path]
        title = linked[0].title if linked else _category(path)
        group = groups.setdefault(
            title,
            ChangeGroup(
                title=title,
                features=[feature.id for feature in linked],
                files=[],
            ),
        )
        excerpt = None
        if path in sources and status != "removed":
            lines = sources[path].splitlines()
            if lines:
                start = min(_span(item.get("patch") or ""), len(lines))
                end = min(start + 7, len(lines))
                excerpt = Evidence(
                    path=path, start=start, end=end, code="\n".join(lines[start - 1 : end])[:1000]
                )
        group.files.append(
            ChangedFile(
                path=path,
                status=status,
                url=f"{github}/{target.replace('commits/', 'commit/')}",
                evidence=excerpt,
                signals=_signals(path, item.get("patch") or ""),
            )
        )
    concepts = (
        list(
            db.scalars(
                select(ConceptEvidence.concept_id)
                .where(
                    ConceptEvidence.version_id == version_id,
                    ConceptEvidence.path.in_(paths),
                )
                .distinct()
                .order_by(ConceptEvidence.concept_id)
                .limit(8)
            )
        )
        if sources
        else []
    )
    named = [group.title for group in groups.values() if group.features]
    summary = (
        "This revision touches the implementation of " + ", ".join(named[:4]) + "."
        if named
        else "The revision updates " + ", ".join(groups).lower() + "."
        if groups
        else "GitHub supplied no changed files for this selection."
    )
    generated = (
        _generate(
            ChangeText,
            'Return {"summary":"","implications":[],"concerns":[]}. Explain the functional and '
            "behavioral changes supported by the supplied evidence. Label uncertain impacts "
            "as potential. Use file status to distinguish added and removed files.",
            {
                "groups": [
                    {
                        "title": group.title,
                        "files": [file.model_dump(exclude={"url"}) for file in group.files[:2]],
                    }
                    for group in list(groups.values())[:4]
                ],
                "concepts": concepts,
            },
        )
        if groups
        else None
    )
    return ChangeBrief(
        **(generated.model_dump() if generated else {"summary": summary}),
        head=head,
        base=base,
        groups=list(groups.values()),
        concepts=concepts,
        mode="generated" if generated else "source",
        truncated=len(entries) > 60,
    )


Sha = Annotated[str, Query(pattern=r"^[0-9a-f]{40}$")]


@router.get(VERSION_PATH + "/changes")
def changes(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    head: Sha | None = None,
    base: Sha | None = None,
) -> ChangeBrief:
    version = get_version(db, repository_id, version_id)
    repository = get_repository(db, repository_id)
    head = head or version.commit_sha
    key = f"changes:2:{_mode()}:{base or 'parent'}:{head}"
    return _document(
        db,
        version_id,
        key,
        ChangeBrief,
        lambda: _remote(
            repository, lambda slug: _brief(db, version_id, version.commit_sha, slug, head, base)
        ),
    )
