"""Anchor screen questions to literal navigation and indexed page exports."""

import re
from pathlib import PurePosixPath
from uuid import UUID, uuid5

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.intelligence.capability_map import is_product_source
from app.intelligence.form_actions import _text, walk
from app.intelligence.jsx_navigation import jsx_links
from app.intelligence.navigation_observations import navigation_observations
from app.intelligence.next_entries import next_app_roots, next_entries, next_route
from app.intelligence.screen_walkthrough import parse_screen
from app.repositories.models import SourceFile
from app.retrieval.search import Excerpt

_OPEN = re.compile(
    r"(?:what happens when i |where is )?(?:open |click (?:on )?)?"
    r'["“]([^"”]{1,96})["”](?: defined in the code)?[?]?',
    re.I,
)


def _excerpt(file: SourceFile, line: int, *, page: bool = False) -> Excerpt | None:
    lines = file.text.splitlines()
    first = max(1, line - (4 if page else 3))
    last = min(len(lines), line + (65 if page else 4))
    limit = 3000 if page else 900
    while first < last and len("\n".join(lines[first - 1 : last])) > limit:
        if last > line:
            last -= 1
        else:
            first += 1
    text = "\n".join(lines[first - 1 : last])
    if not text or len(text) > limit:
        return None
    return Excerpt(
        id=uuid5(file.version_id, f"screen:{file.id}:{first}:{last}"),
        file_id=file.id,
        path=file.path,
        language=file.language,
        start_line=first,
        end_line=last,
        symbol=None,
        text=text,
        score=1.0,
    )


def screen_evidence(
    db: Session,
    version_id: UUID,
    question: str,
    *,
    destinations: dict[UUID, list[str]] | None = None,
    page_calls: dict[UUID, list[int]] | None = None,
    language: str | None = None,
    path_prefix: str | None = None,
) -> list[Excerpt]:
    match = _OPEN.fullmatch(question.strip()) or re.fullmatch(
        r"what happens when i (?:open|click(?: on)?) ([^?]{1,96})[?]?", question.strip(), re.I
    )
    if not match:
        return []
    label = match[1].strip().lower()
    if not label:
        return []
    scope = select(SourceFile).where(
        SourceFile.version_id == version_id,
        SourceFile.language.in_(("javascript", "typescript", "jsx", "tsx")),
    )
    if language:
        scope = scope.where(SourceFile.language == language)
    if path_prefix:
        prefix = path_prefix.rstrip("/")
        scope = scope.where(
            or_(
                SourceFile.path == prefix, SourceFile.path.startswith(prefix + "/", autoescape=True)
            )
        )
    candidates = db.scalars(
        scope.where(SourceFile.text.icontains(label, autoescape=True))
        .order_by(SourceFile.path)
        .limit(32)
    )
    links = {}
    for file in candidates:
        if not is_product_source(file.path):
            continue
        for item in navigation_observations(file.path, file.text, include_route=True) + jsx_links(
            file.path, file.text, include_next=True
        ):
            if item["label"].lower() == label:
                if not item["route"].startswith("/") or item["route"].startswith("//"):
                    continue
                route = item["route"].split("?")[0].split("#")[0].rstrip("/") or "/"
                if route not in links:
                    links[route] = (file, item["line"])
        if len(links) >= 2:
            break
    if not links:
        return []
    pages = db.scalars(
        scope.with_only_columns(SourceFile.path)
        .where(SourceFile.path.contains("/page."))
        .order_by(SourceFile.path)
        .limit(501)
    ).all()
    results = []
    continuations = []
    for route, (file, line) in list(links.items())[:2]:
        if anchor := _excerpt(file, line):
            results.append(anchor)
            if destinations is not None:
                destinations.setdefault(anchor.id, []).append(route)
        if len(pages) > 500:
            continue
        manifests = [str(parent / "package.json") for parent in PurePosixPath(file.path).parents]
        manifest = db.execute(
            select(SourceFile.path, SourceFile.text).where(
                SourceFile.version_id == version_id, SourceFile.path.in_(manifests)
            )
        ).all()
        roots = next(
            (
                found
                for name in manifests
                for path, source in manifest
                if path == name and (found := next_app_roots(path, source))
            ),
            (),
        )
        matches = [path for path in pages if next_route(path, roots) == ("page", route)]
        if len(matches) != 1:
            continue
        page = db.scalar(scope.where(SourceFile.path == matches[0]))
        if page:
            for entry in next_entries(version_id, page.path, page.text, roots):
                if excerpt := _excerpt(page, entry["line"], page=True):
                    results.append(excerpt)
                    if destinations is not None:
                        destinations.setdefault(excerpt.id, []).append(route)
                    if page_calls is not None:
                        root = parse_screen(page.path, page.text)
                        page_calls[excerpt.id] = [
                            node.start_point.row + 1
                            for node in (walk(root) if root else ())
                            if node.type == "call_expression"
                            and excerpt.start_line <= node.start_point.row + 1 <= excerpt.end_line
                            and _text(node.child_by_field_name("function"))
                            in {"fetch", "window.fetch"}
                        ][:3]
                    # A page export often wraps the component that loads data.
                    if excerpt.end_line < len(page.text.splitlines()):
                        if more := _excerpt(
                            page, min(len(page.text.splitlines()), excerpt.end_line + 5), page=True
                        ):
                            if more.end_line > excerpt.end_line:
                                continuations.append(more)
    return results + continuations[:1]
