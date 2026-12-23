import gzip
import json
import re
import tarfile
from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from tempfile import TemporaryFile
from typing import BinaryIO
from urllib.parse import quote
from zlib import error as ZlibError

import httpx

from app.core.config import get_settings
from app.ingestion.discovery import candidate, discover, validate_path
from app.ingestion.models import DEFAULT_LIMITS, Deadline, IngestionError, Limits, Snapshot

SHA_PATTERN = re.compile(r"[0-9a-f]{40}")
REPOSITORY_URL = re.compile(
    r"https://github\.com/([a-z0-9](?:[a-z0-9-]{0,38}))"
    r"/([a-z0-9_.-]{1,104})/?",
    re.IGNORECASE | re.ASCII,
)


@dataclass(frozen=True, slots=True)
class GitHubRepository:
    owner: str
    name: str

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.name}"


def parse_github_url(url: str) -> GitHubRepository:
    match = REPOSITORY_URL.fullmatch(url)
    if match:
        owner, name = (part.lower() for part in match.groups())
        name = name.removesuffix(".git")
        if 1 <= len(name) <= 100 and name not in {".", ".."}:
            return GitHubRepository(owner, name)
    raise IngestionError(
        "Use an HTTPS GitHub repository URL, such as https://github.com/owner/repo."
    )


def load_github_snapshot(
    url: str, *, branch: str | None = None, limits: Limits = DEFAULT_LIMITS
) -> Snapshot:
    repository = parse_github_url(url)
    deadline = Deadline(limits.timeout_seconds)
    try:
        headers = {"User-Agent": "Understood/0.1", "Accept-Encoding": "identity"}
        token = get_settings().github_token
        if token is not None and token.get_secret_value().strip():
            headers["Authorization"] = f"Bearer {token.get_secret_value().strip()}"
        with httpx.Client(
            trust_env=False,
            follow_redirects=False,
            headers=headers,
        ) as client:
            origin = f"https://api.github.com/repos/{repository.slug}"
            metadata = _read_json(client, origin, deadline)
            if metadata.get("private") is not False:
                raise IngestionError("Only public GitHub repositories are supported.")
            ref = branch if branch is not None else metadata.get("default_branch")
            if not isinstance(ref, str) or not is_valid_branch(ref):
                raise IngestionError("Use a valid GitHub branch name or commit SHA.")
            if SHA_PATTERN.fullmatch(ref):
                resolved = _read_json(client, f"{origin}/commits/{ref}", deadline)
                sha = resolved.get("sha")
                if not isinstance(sha, str) or not SHA_PATTERN.fullmatch(sha) or sha != ref:
                    raise IngestionError("GitHub did not return that commit.")
            else:
                encoded_ref = quote(ref, safe="/")
                resolved = _read_json(client, f"{origin}/git/ref/heads/{encoded_ref}", deadline)
                target = resolved.get("object")
                if (
                    resolved.get("ref") != f"refs/heads/{ref}"
                    or not isinstance(target, dict)
                    or target.get("type") != "commit"
                    or not isinstance(sha := target.get("sha"), str)
                    or not SHA_PATTERN.fullmatch(sha)
                ):
                    raise IngestionError("GitHub did not return a commit for this branch.")

            download = f"https://codeload.github.com/{repository.slug}/tar.gz/{sha}"
            with client.stream("GET", download, timeout=min(15, deadline.remaining())) as response:
                _check_response(response)
                compressed = BytesIO()
                _copy_bounded(
                    response.iter_bytes(), compressed, limits.max_download_bytes, deadline
                )
        compressed.seek(0)
        with TemporaryFile() as archive, gzip.GzipFile(fileobj=compressed) as uncompressed:
            _copy_bounded(
                iter(lambda: uncompressed.read(65536), b""),
                archive,
                limits.max_archive_bytes,
                deadline,
            )
            archive.seek(0)
            files = discover(_archive_entries(archive, limits, deadline), limits, deadline)
        return Snapshot(f"github:{repository.slug}", repository.name, ref, sha, files)
    except httpx.TimeoutException as exc:
        raise IngestionError("Timed out contacting GitHub. Try again.") from exc
    except httpx.HTTPError as exc:
        raise IngestionError("Could not reach GitHub. Check connectivity and try again.") from exc
    except (tarfile.TarError, OSError, EOFError, ZlibError, RecursionError) as exc:
        raise IngestionError("Could not read the GitHub source archive.") from exc


def is_valid_branch(branch: str) -> bool:
    return (
        0 < len(branch) <= 255
        and branch != "@"
        and not branch.startswith("-")
        and not branch.endswith(".")
        and ".." not in branch
        and "@{" not in branch
        and all(ord(char) > 32 and char not in "~^:?*[\\\x7f" for char in branch)
        and all(
            part and not part.startswith(".") and not part.endswith(".lock")
            for part in branch.split("/")
        )
    )


def _read_json(client: httpx.Client, url: str, deadline: Deadline) -> dict:
    return read_github_json(client, url, deadline, dict)


def read_github_json[T](
    client: httpx.Client,
    url: str,
    deadline: Deadline,
    expected: type[T],
    *,
    max_bytes: int = 256 * 1024,
) -> T:
    body = BytesIO()
    with client.stream("GET", url, timeout=min(5, deadline.remaining())) as response:
        _check_response(response)
        _copy_bounded(response.iter_bytes(), body, max_bytes, deadline)
    try:
        result = json.loads(body.getvalue())
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise IngestionError("GitHub returned invalid repository metadata.") from exc
    if not isinstance(result, expected):
        raise IngestionError("GitHub returned invalid repository metadata.")
    return result


def _check_response(response: httpx.Response) -> None:
    if response.status_code in {403, 429}:
        raise IngestionError("GitHub denied the request or applied a rate limit. Try again later.")
    if response.status_code == 404:
        raise IngestionError("GitHub could not find this public repository or branch.")
    if response.status_code != 200:
        raise IngestionError("GitHub could not serve this repository. Check the URL and try again.")
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise IngestionError("GitHub returned an unsupported content encoding.")


def _copy_bounded(
    chunks: Iterator[bytes], destination: BinaryIO, maximum: int, deadline: Deadline
) -> None:
    written = 0
    for chunk in chunks:
        deadline.remaining()
        written += len(chunk)
        if written > maximum:
            raise IngestionError("Repository exceeds the download or archive byte limit.")
        destination.write(chunk)


def _archive_entries(
    archive: BinaryIO, limits: Limits, deadline: Deadline
) -> Iterator[tuple[str, bytes]]:
    root = None
    seen: set[str] = set()
    with tarfile.open(fileobj=archive, mode="r:") as source:
        for count, member in enumerate(source, 1):
            deadline.remaining()
            if count > limits.max_entries:
                raise IngestionError("Repository exceeds the archive entry limit.")
            validate_path(member.name)
            prefix, separator, path = member.name.partition("/")
            if root is None:
                root = prefix
            if root != prefix or member.name in seen or (not separator and not member.isdir()):
                raise IngestionError("GitHub archive contains inconsistent paths.")
            seen.add(member.name)
            if (
                separator
                and member.type in {tarfile.REGTYPE, tarfile.AREGTYPE}
                and member.sparse is None
                and candidate(path, member.size, limits)
            ):
                blob = source.extractfile(member)
                if blob is None:
                    raise IngestionError("GitHub archive contains an invalid file.")
                with blob:
                    yield path, blob.read()
