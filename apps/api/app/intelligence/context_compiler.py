import json
import re
from collections import Counter, deque
from functools import cache
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.contracts import EvidenceAspect, EvidenceItem, EvidencePackage
from app.intelligence.source_bindings import module_bindings
from app.repositories.models import RepositoryVersion, SourceFile

TOKEN = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
SUPPORTED_TASKS = {
    "project_overview",
    "feature_discovery",
    "architecture",
    "feature_walkthrough",
    "code_explanation",
    "repository_question",
    "change_analysis",
    "concept_explanation",
    "reflection_generation",
    "answer_evaluation",
    "today_briefing",
}


def _digest(value: object) -> str:
    return sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def repository_map(files: list[SourceFile], nodes: list[GraphNode]) -> dict:
    languages = Counter(f.language for f in files)
    directories = Counter(f.path.split("/", 1)[0] for f in files)
    interfaces = [n for n in nodes if n.kind in ("route", "endpoint") and n.path]
    return {
        "file_count": len(files),
        "languages": dict(sorted(languages.items())),
        "directories": dict(sorted(directories.items())),
        "manifests": sorted(
            f.path
            for f in files
            if f.path.rsplit("/", 1)[-1]
            in {"pyproject.toml", "package.json", "requirements.txt", "Cargo.toml", "go.mod"}
        )[:20],
        "entry_points": sorted(
            f.path
            for f in files
            if f.path.rsplit("/", 1)[-1]
            in {"main.py", "app.py", "__main__.py", "main.ts", "index.ts", "server.ts"}
        )[:20],
        "interfaces": [{"name": n.label, "path": n.path} for n in interfaces[:30]],
        "test_files": sum(1 for f in files if _kind(f.path) == "test"),
    }


def _kind(path: str) -> str:
    low = path.lower()
    name = low.rsplit("/", 1)[-1]
    if (
        low.startswith(("tests/", "test/"))
        or "/test" in low
        or name.startswith("test_")
        or ".test." in name
    ):
        return "test"
    if name in {"package.json", "pyproject.toml", "requirements.txt", "go.mod", "cargo.toml"}:
        return "manifest"
    if name.endswith((".md", ".rst", ".txt")):
        return "documentation"
    if name.endswith((".toml", ".yaml", ".yml", ".json", ".ini")):
        return "configuration"
    return "source"


def behavioral_aspects(evidence: list[EvidenceItem]) -> list[EvidenceAspect]:
    aspects: list[EvidenceAspect] = []

    def add(description: str, kind: str, ids: list[str]) -> None:
        aspects.append(
            EvidenceAspect(
                id=f"A{len(aspects) + 1:03}", description=description, kind=kind, evidence_ids=ids
            )
        )

    for item in evidence:
        if item.evidence_type == "source" and item.symbol_name:
            add(f"Behavior implemented by {item.symbol_name}", "implementation", [item.id])
    success = [
        e.id
        for e in evidence
        if e.evidence_type == "source" and re.search(r"\breturn\b", e.content)
    ]
    failure = [e.id for e in evidence if re.search(r"\b(?:raise|except|raises)\b", e.content)]
    if success:
        add("Observable successful return paths", "success_path", success)
    if failure:
        add("Observable failure and exception paths", "failure_path", failure)
    return aspects


def uncovered_ranges(
    start: int,
    stop: int,
    covered: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Subtract inclusive ranges from one revision and path, retaining source order."""
    remaining = []
    for first, last in sorted(covered):
        if last < start:
            continue
        if first > stop:
            break
        if first > start:
            remaining.append((start, first - 1))
        start = max(start, last + 1)
        if start > stop:
            break
    if start <= stop:
        remaining.append((start, stop))
    return remaining


def compile_context(
    db: Session,
    repository_id: UUID,
    version_id: UUID,
    task_type: str,
    target: str,
    options: dict | None = None,
) -> EvidencePackage:
    options = options or {}
    if task_type not in SUPPORTED_TASKS:
        raise ValueError("Unsupported intelligence task.")
    target = target.strip()
    if not target or len(target) > 800:
        raise ValueError("Target must contain 1 to 800 characters.")
    version = db.scalar(
        select(RepositoryVersion).where(
            RepositoryVersion.id == version_id,
            RepositoryVersion.repository_id == repository_id,
            RepositoryVersion.published_at.is_not(None),
        )
    )
    if version is None:
        raise ValueError("Published repository revision not found.")
    files = list(
        db.scalars(
            select(SourceFile)
            .where(SourceFile.version_id == version_id)
            .order_by(SourceFile.path)
            .limit(5000)
        )
    )
    nodes = list(
        db.scalars(
            select(GraphNode)
            .where(GraphNode.version_id == version_id)
            .order_by(GraphNode.path, GraphNode.start_line, GraphNode.id)
            .limit(10000)
        )
    )
    edges = list(
        db.scalars(
            select(GraphEdge)
            .where(GraphEdge.version_id == version_id)
            .order_by(GraphEdge.path, GraphEdge.start_line, GraphEdge.id)
            .limit(20000)
        )
    )
    file_by_path = {f.path: f for f in files}
    by_id = {n.id: n for n in nodes}
    by_label: dict[str, list[GraphNode]] = {}
    for node in nodes:
        if node.path and node.kind in ("method", "function", "class"):
            by_label.setdefault(node.label.lower(), []).append(node)
    target_lower = target.lower()
    seed_path = options.get("seed_path")
    if seed_path is not None and (not isinstance(seed_path, str) or seed_path not in file_by_path):
        raise ValueError("Requested seed path is not in the selected revision.")
    words = set(x.lower() for x in TOKEN.findall(target) if len(x) >= 3)
    exact = [
        n
        for n in nodes
        if n.path
        and (seed_path is None or n.path == seed_path)
        and (not options.get("seed_symbol_id") or n.id == options["seed_symbol_id"])
        and n.kind in ("method", "function", "class")
        and (n.label.lower() == target_lower or n.label.lower() in target_lower)
    ]
    exact.sort(key=lambda n: (-len(n.label), n.path, n.start_line or 0, n.id))
    # Prefer fully qualified exact symbols over unrelated identically named methods.
    seeds = exact[:1]
    if not seeds:
        candidates = [
            n
            for n in nodes
            if n.path
            and n.kind in ("method", "function", "class")
            and (seed_path is None or n.path == seed_path)
        ]

        def score(n):
            label = set(x.lower() for x in TOKEN.findall(n.label))
            return len(words & label)

        seeds = sorted(
            (n for n in candidates if score(n)),
            key=lambda n: (-score(n), n.path, n.start_line or 0, n.id),
        )[:3]
    outgoing: dict[str, list[GraphEdge]] = {}
    for edge in edges:
        if edge.kind in {"calls", "imports"}:
            outgoing.setdefault(edge.source, []).append(edge)
    for values in outgoing.values():
        values.sort(key=lambda e: (e.provenance == "unresolved", e.path, e.start_line, e.id))
    incoming: dict[str, list[GraphEdge]] = {}
    for edge in edges:
        if edge.kind == "calls" and edge.provenance != "unresolved":
            incoming.setdefault(edge.target, []).append(edge)
    queue = deque((n, 0, "exact target" if exact else "lexical target") for n in seeds)
    visited: set[str] = set()
    ranked: list[tuple[int, GraphNode, str]] = []
    relationships: list[dict] = []
    missing: list[str] = []
    while queue and len(visited) < 60:
        node, depth, reason = queue.popleft()
        if node.id in visited or not node.path or node.path not in file_by_path:
            continue
        visited.add(node.id)
        ranked.append((depth, node, reason))
        if depth >= 2:
            continue
        for edge in outgoing.get(node.id, [])[:20]:
            neighbor = by_id.get(edge.target)
            if not neighbor:
                continue
            if neighbor.path and neighbor.kind in ("method", "function", "class"):
                relationships.append(
                    {
                        "source": node.label,
                        "target": neighbor.label,
                        "kind": edge.kind,
                        "provenance": edge.provenance,
                        "path": edge.path,
                        "line": edge.start_line,
                        **(
                            {"target_path": neighbor.path, "target_line": neighbor.start_line}
                            if task_type == "feature_walkthrough"
                            else {}
                        ),
                    }
                )
                queue.append((neighbor, depth + 1, f"{edge.kind} relationship from {node.label}"))
            elif edge.provenance == "unresolved" and edge.kind == "calls":
                called = neighbor.label.rsplit(".", 1)[-1].lower()
                matches = [
                    n
                    for label, values in by_label.items()
                    if label == called or label.endswith("." + called)
                    for n in values
                ]
                if neighbor.label.startswith("self."):
                    matches = [n for n in matches if n.parent_id == node.parent_id]
                matches.sort(key=lambda n: (len(n.label), n.path or "", n.start_line or 0, n.id))
                if len(matches) == 1:
                    for match in matches:
                        queue.append(
                            (
                                match,
                                depth + 1,
                                f"unresolved call candidate {neighbor.label} from {node.label}",
                            )
                        )
                    relationships.append(
                        {
                            "source": node.label,
                            "target": neighbor.label,
                            "kind": "unresolved_call",
                            "provenance": "unresolved",
                            "path": edge.path,
                            "line": edge.start_line,
                        }
                    )
                else:
                    missing.append(f"Unresolved call {neighbor.label} in {node.label}.")

    # A producer that adds a model instance and a consumer that selects the same
    # model are evidence of a possible persisted-work boundary. This remains an
    # inference: source alone does not establish which process runs at runtime.
    @cache
    def source_lines(path: str) -> list[str]:
        return file_by_path[path].text.splitlines()

    def body(node: GraphNode) -> str:
        lines = source_lines(node.path)
        return "\n".join(lines[node.start_line - 1 : node.end_line])

    queue_links = []
    for _, producer, _ in ranked:
        if not producer.start_line or not producer.end_line:
            continue
        text = body(producer)
        assigned = re.findall(r"\b(\w+)\s*=\s*([A-Z]\w*)\(", text)
        models = [
            model
            for variable, model in assigned
            if re.search(r"\b(?:session|db)\.add\(\s*" + re.escape(variable) + r"\s*\)", text)
        ]
        for model in models:
            for consumer in nodes:
                if (
                    not consumer.path
                    or consumer.path not in file_by_path
                    or consumer.kind not in ("function", "method")
                    or not consumer.start_line
                    or not consumer.end_line
                    or consumer.id == producer.id
                    or _kind(consumer.path) != "source"
                ):
                    continue
                candidate = body(consumer)
                if (
                    re.search(r"\bselect\(\s*" + re.escape(model) + r"\b", candidate)
                    and re.search(r"\b(?:with_for_update|skip_locked)\b", candidate)
                    and re.search(r"\b" + re.escape(model) + r"\.status\b", candidate)
                    and re.search(r"\.status\s*=\s*['\"]running['\"]", candidate)
                ):
                    queue_links.append((producer, consumer, model))
    for producer, consumer, model in queue_links[:2]:
        ranked = [
            (1, node, f"persisted {model} producer")
            if node.id == producer.id
            else (depth, node, reason)
            for depth, node, reason in ranked
        ]
        ranked.append((1, consumer, f"inferred persisted {model} consumer"))
        relationships.insert(
            0,
            {
                "source": producer.label,
                "target": consumer.label,
                "kind": "persisted_work",
                "provenance": "inferred",
                "path": producer.path,
                "line": producer.start_line,
                "source_path": producer.path,
                "target_path": consumer.path,
                "detail": f"Both use persisted {model}; runtime handoff is not verified.",
            },
        )
        callers = [
            by_id[e.source]
            for e in incoming.get(consumer.id, [])
            if e.source in by_id
            and by_id[e.source].path
            and _kind(by_id[e.source].path) == "source"
        ]
        for caller in callers[:2]:
            ranked.append((1, caller, f"indexed caller of {consumer.label}"))
            for calling_edge in incoming.get(caller.id, []):
                entry = by_id.get(calling_edge.source)
                if (
                    not entry
                    or not entry.path
                    or entry.path != caller.path
                    or not entry.start_line
                    or not entry.end_line
                ):
                    continue
                entry_body = body(entry)
                callbacks = set(re.findall(r"\b\w+\s*=\s*([A-Za-z_]\w*)\b", entry_body))
                for callback in sorted(callbacks):
                    matches = [
                        n
                        for n in by_label.get(callback.lower(), [])
                        if n.path == caller.path and n.id != caller.id
                    ]
                    if len(matches) == 1:
                        ranked.append((2, matches[0], f"callback configured by {entry.label}"))
                        for callback_edge in outgoing.get(matches[0].id, [])[:20]:
                            implementation = by_id.get(callback_edge.target)
                            if (
                                callback_edge.kind == "calls"
                                and callback_edge.provenance != "unresolved"
                                and implementation
                                and implementation.path
                                and implementation.kind in ("function", "method")
                            ):
                                ranked.append(
                                    (
                                        3,
                                        implementation,
                                        f"callback implementation from {matches[0].label}",
                                    )
                                )
            for edge in outgoing.get(caller.id, [])[:30]:
                callee = by_id.get(edge.target)
                if (
                    callee
                    and callee.path
                    and callee.kind in ("function", "method")
                    and edge.provenance != "unresolved"
                    and callee.id != consumer.id
                ):
                    ranked.append((2, callee, f"worker call from {caller.label}"))
    if seeds:
        symbol = seeds[0].label.rsplit(".", 1)[-1]
        test_candidates = []
        for node in nodes:
            if (
                node.path not in file_by_path
                or _kind(node.path) != "test"
                or node.kind not in ("method", "function")
                or not node.start_line
                or not node.end_line
            ):
                continue
            lines = source_lines(node.path)
            content = "\n".join(lines[node.start_line - 1 : node.end_line])
            if re.search(r"\b" + re.escape(symbol) + r"\s*\(", content):
                test_candidates.append((0 if "raises(" in content else 1, node))
        if not test_candidates and seeds[0].path and seeds[0].start_line:
            lines = source_lines(seeds[0].path)
            decorators = "\n".join(lines[max(0, seeds[0].start_line - 5) : seeds[0].start_line])
            route = re.search(
                r"@\w+\.(get|post|put|patch|delete)\(\s*['\"](/[^'\"]+)",
                decorators,
                re.I,
            )
            if route:
                for node in nodes:
                    if (
                        not node.path
                        or node.path not in file_by_path
                        or _kind(node.path) != "test"
                        or node.kind not in ("method", "function")
                        or not node.start_line
                        or not node.end_line
                    ):
                        continue
                    test = body(node)
                    if (
                        re.search(r"\." + route.group(1) + r"\s*\(", test, re.I)
                        and route.group(2) in test
                    ):
                        mentions_caller = any(
                            re.search(r"\b" + re.escape(caller.label) + r"\s*\(", test)
                            for _, consumer, _ in queue_links
                            for edge in incoming.get(consumer.id, [])
                            if (caller := by_id.get(edge.source)) is not None
                        )
                        test_candidates.append(
                            (
                                0
                                if mentions_caller and re.search(r"\bassert\b", test)
                                else 1
                                if re.search(r"\bassert\b", test)
                                else 2,
                                node,
                            )
                        )
        test_candidates.sort(
            key=lambda item: (
                item[0],
                item[1].end_line - item[1].start_line,
                item[1].path,
                item[1].start_line,
            )
        )
        for _, node in test_candidates[:1]:
            ranked.append((2, node, f"test references {seeds[0].label}"))
    ranked.sort(
        key=lambda x: (
            (
                0
                if x[2] == "exact target"
                else 1
                if "persisted " in x[2] and "producer" in x[2]
                else 2
                if x[2].startswith("inferred persisted ")
                else 3
                if x[2].startswith("indexed caller")
                else 4
                if x[2].startswith("calls relationship from " + seeds[0].label)
                and x[1].path != seeds[0].path
                and re.search(r"\b(?:session|db)\.(?:execute|add|flush)\(", body(x[1]))
                else 5
                if x[2].startswith("test references ")
                else 6
                if x[2].startswith("callback configured by ")
                else 7
                if x[2].startswith("worker call")
                and re.search(r"\.published_at\b|\b(?:insert|update)\(", body(x[1]))
                else 8
                if x[2].startswith("callback implementation")
                else 9
                if x[2].startswith("worker call") and re.search(r"\bhttpx\.Client\(", body(x[1]))
                else 10
                if x[2].startswith("worker call")
                else 11
            )
            if queue_links and seeds
            else x[0],
            0 if x[2] == "exact target" else 1,
            0 if "unresolved call candidate self." in x[2] else 1,
            0 if seeds and x[1].path != seeds[0].path else 1,
            x[1].path or "",
            x[1].start_line or 0,
            x[1].id,
        )
    )
    max_chars = max(1200, min(int(options.get("evidence_characters", 6000)), 7500))
    max_items = max(1, min(int(options.get("max_items", 16)), 24))
    evidence: list[EvidenceItem] = []
    covered: dict[tuple[UUID, str], list[tuple[int, int]]] = {}
    protected = {endpoint.id for first, second, _ in queue_links for endpoint in (first, second)}
    used = 0
    per_file: Counter = Counter()
    for _depth, node, reason in ranked:
        if len(evidence) >= max_items or per_file[node.path] >= 5:
            missing.append(f"Selection limit excluded {node.label}.")
            continue
        file = file_by_path[node.path]
        lines = source_lines(file.path)
        start, stop = node.start_line or 1, min(node.end_line or node.start_line or 1, len(lines))
        if reason.startswith("worker call"):
            publication = next(
                (
                    number
                    for number in range(start, stop + 1)
                    if re.search(r"\b(?:insert|update)\(", lines[number - 1])
                ),
                None,
            )
            if publication and any(
                ".published_at" in line for line in lines[publication - 1 : stop]
            ):
                start = max(start, publication - 3)
            elif re.search(r"\bhttpx\.Client\(", body(node)):
                origin = next(
                    (
                        number
                        for number in range(start, stop + 1)
                        if "https://api." in lines[number - 1]
                    ),
                    None,
                )
                if origin:
                    start = max(start, origin - 2)
        if reason.startswith("inferred persisted"):
            status_line = next(
                (
                    number
                    for number in range(start, stop + 1)
                    if re.search(r"\.status\s*=\s*['\"]running['\"]", lines[number - 1])
                ),
                None,
            )
            if status_line:
                start = max(start, status_line - 14)
        if reason.startswith("indexed caller"):
            start = min(stop, start + 4)
        if start < 1 or start > stop:
            continue
        available = min(
            (
                900
                if reason.startswith("indexed caller")
                else 700
                if reason.startswith("inferred persisted")
                else 850
                if reason.startswith("worker call")
                and not re.search(r"\bhttpx\.Client\(", body(node))
                else 300
                if reason.startswith("callback implementation")
                else 450
                if reason.startswith("worker call")
                else 400
                if reason.startswith("test references")
                else 700
            )
            if queue_links
            else 2600,
            max_chars - used,
        )
        path_coverage = covered.setdefault((version_id, node.path), [])
        ranges = (
            [(start, stop)]
            if node.id in protected
            else uncovered_ranges(start, stop, path_coverage)
        )
        for first, last in ranges:
            if len(evidence) >= max_items or per_file[node.path] >= 5:
                missing.append(f"Selection limit excluded {node.label}.")
                break
            selected = []
            length = 0
            for line in lines[first - 1 : last]:
                size = len(line) + bool(selected)
                if length + size > available:
                    break
                selected.append(line)
                length += size
            if not selected:
                missing.append(f"Budget excluded {node.label}.")
                break
            content = "\n".join(selected)
            end = first + len(selected) - 1
            path_coverage.append((first, end))
            used += length
            available -= length
            per_file[node.path] += 1
            evidence.append(
                EvidenceItem(
                    id=f"E{len(evidence) + 1:03}",
                    repository_id=repository_id,
                    version_id=version_id,
                    commit_sha=version.commit_sha,
                    path=node.path,
                    start_line=first,
                    end_line=end,
                    content=content,
                    content_hash=sha256(content.encode()).hexdigest(),
                    symbol_name=node.label,
                    evidence_type=_kind(node.path),
                    retrieval_reason=reason,
                    partial=first > start or end < stop,
                )
            )
            if end < last:
                break
        if (
            reason == "exact target"
            and task_type in {"repository_question", "code_explanation"}
            and evidence
            and evidence[0].symbol_name == node.label
        ):
            for first, last, binding in module_bindings(
                file.text, file.language, start, stop, node.label
            ):
                content = "\n".join(lines[first - 1 : last])
                if (
                    len(evidence) >= max_items
                    or per_file[node.path] >= 5
                    or used + len(content) > max_chars
                    or uncovered_ranges(first, last, path_coverage) != [(first, last)]
                ):
                    missing.append(f"Selection limit excluded declaration of {binding}.")
                    continue
                used += len(content)
                per_file[node.path] += 1
                path_coverage.append((first, last))
                evidence.append(
                    EvidenceItem(
                        id=f"E{len(evidence) + 1:03}",
                        repository_id=repository_id,
                        version_id=version_id,
                        commit_sha=version.commit_sha,
                        path=node.path,
                        start_line=first,
                        end_line=last,
                        content=content,
                        content_hash=sha256(content.encode()).hexdigest(),
                        symbol_name=binding,
                        evidence_type=_kind(node.path),
                        retrieval_reason=f"Module declaration read by {node.label}",
                    )
                )
    if not seeds:
        missing.append("No matching indexed symbol was found.")
    if not any(e.evidence_type == "test" for e in evidence):
        missing.append("Relevant test evidence was not established.")
    if any(r["kind"] == "unresolved_call" for r in relationships):
        missing.append(
            "Some call targets are lexical candidates, not resolved runtime relationships."
        )
    summary = repository_map(files, nodes)
    relationships = relationships[:4] if queue_links else relationships[:8]
    for relationship in relationships:
        if relationship["kind"] == "persisted_work":
            supporting = [
                item.id
                for item in evidence
                if (item.path, item.symbol_name)
                in {
                    (relationship["source_path"], relationship["source"]),
                    (relationship["target_path"], relationship["target"]),
                }
            ]
            relationship["evidence_ids"] = supporting
            if len(supporting) != 2:
                relationship["provenance"] = "unresolved"
                missing.append("A persisted-work relationship lacks both source excerpts.")
    diagnostic_omissions = sorted(set(missing))
    missing = sorted(set(missing), key=lambda item: ("not resolved" not in item, item))[:3]
    canonical = {
        "repository_id": str(repository_id),
        "version_id": str(version_id),
        "task_type": task_type,
        "target": target,
        "evidence": [e.model_dump(mode="json") for e in evidence],
        "relationships": relationships,
        "missing": missing,
    }
    canonical["aspects"] = [a.model_dump() for a in behavioral_aspects(evidence)]

    def cite_call_endpoints() -> None:
        for relationship in relationships:
            if "target_line" not in relationship:
                continue
            anchors = (
                (relationship["path"], relationship["line"]),
                (relationship["target_path"], relationship["target_line"]),
            )
            matched = [
                next(
                    (
                        item.id
                        for item in evidence
                        if not item.partial
                        and item.path == path
                        and line is not None
                        and item.start_line <= line <= item.end_line
                    ),
                    None,
                )
                for path, line in anchors
            ]
            relationship["evidence_ids"] = list(dict.fromkeys(item for item in matched if item))
            relationship["evidence_coverage"] = "both_endpoints" if all(matched) else "incomplete"

    def estimate_request() -> int:
        # Generation sends source and citation metadata once. Database identity
        # and content hashes are used for integrity, not transmitted per excerpt.
        from app.intelligence.generation import PROMPT, walkthrough_schema

        cite_call_endpoints()
        compact = {
            "target": target,
            "repository_summary": summary,
            "evidence": [
                {
                    "id": e.id,
                    "path": e.path,
                    "start_line": e.start_line,
                    "end_line": e.end_line,
                    "symbol": e.symbol_name,
                    "content": e.content,
                    "reason": e.retrieval_reason,
                    "partial": e.partial,
                }
                for e in evidence
            ],
            "relationships": relationships,
            "missing_evidence": missing,
            "aspects": [a.model_dump() for a in behavioral_aspects(evidence)],
        }
        return (
            len(json.dumps(compact, ensure_ascii=False).encode())
            + len(PROMPT.encode())
            + len(json.dumps(walkthrough_schema()).encode())
            + 2
        ) // 3 + 1900

    estimate = estimate_request()
    while estimate > 6500 and len(evidence) > 1:
        helper = next(
            (
                i
                for i in range(len(evidence) - 1, 0, -1)
                if not queue_links
                and evidence[i].retrieval_reason.startswith("calls relationship")
                and "." not in (evidence[i].symbol_name or "")
            ),
            None,
        )
        if not queue_links and helper is None and any(e.evidence_type == "test" for e in evidence):
            helper = next(
                (
                    i
                    for i in range(len(evidence) - 1, 0, -1)
                    if evidence[i].evidence_type == "source"
                    and evidence[i].path == evidence[0].path
                ),
                None,
            )
        removed = evidence.pop(helper if helper is not None else -1)
        missing = sorted(set([*missing, f"Budget excluded {removed.symbol_name}."]))
        canonical["evidence"] = [e.model_dump(mode="json") for e in evidence]
        canonical["missing"] = missing
        canonical["aspects"] = [a.model_dump() for a in behavioral_aspects(evidence)]
        estimate = estimate_request()
    # Trimming can remove one side of an inferred handoff. Never retain a
    # citation to evidence that is no longer present in the final package.
    valid_ids = {item.id for item in evidence}
    for relationship in relationships:
        if relationship["kind"] == "persisted_work":
            relationship["evidence_ids"] = [
                item for item in relationship["evidence_ids"] if item in valid_ids
            ]
            if len(relationship["evidence_ids"]) != 2:
                relationship["provenance"] = "unresolved"
                missing.append("A persisted-work relationship lacks both source excerpts.")
    missing = sorted(set(missing))
    canonical["missing"] = missing
    canonical["relationships"] = relationships
    aspects = behavioral_aspects(evidence) if task_type == "feature_walkthrough" else []
    return EvidencePackage(
        task_type=task_type,
        repository_id=repository_id,
        version_id=version_id,
        target=target,
        repository_summary=summary,
        evidence=evidence,
        aspects=aspects,
        relationships=relationships,
        missing_evidence=missing,
        estimated_input_tokens=estimate,
        evidence_hash=_digest(canonical),
        diagnostics={
            "query": target,
            "normalized_target": target_lower,
            "candidates": [
                {"symbol": node.label, "path": node.path, "depth": depth, "reason": reason}
                for depth, node, reason in ranked[:40]
            ],
            "selected": [
                {
                    "id": item.id,
                    "symbol": item.symbol_name,
                    "path": item.path,
                    "reason": item.retrieval_reason,
                    "partial": item.partial,
                }
                for item in evidence
            ],
            "omitted": sorted(set([*diagnostic_omissions, *missing])),
            "relationship_statuses": [
                {
                    "source": r.get("source"),
                    "target": r.get("target"),
                    "kind": r.get("kind"),
                    "provenance": r.get("provenance"),
                }
                for r in relationships
            ],
        },
    )
