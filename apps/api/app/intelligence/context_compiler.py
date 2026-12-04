import json
import re
from collections import Counter, deque
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.contracts import EvidenceAspect, EvidenceItem, EvidencePackage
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
            lines = file_by_path[node.path].text.splitlines()
            content = "\n".join(lines[node.start_line - 1 : node.end_line])
            if re.search(r"\b" + re.escape(symbol) + r"\s*\(", content):
                test_candidates.append((0 if "raises(" in content else 1, node))
        test_candidates.sort(key=lambda item: (item[0], item[1].path, item[1].start_line))
        for _, node in test_candidates[:1]:
            ranked.append((2, node, f"test references {seeds[0].label}"))
    ranked.sort(
        key=lambda x: (
            x[0],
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
    seen: set[tuple] = set()
    used = 0
    per_file: Counter = Counter()
    for _depth, node, reason in ranked:
        if len(evidence) >= max_items or per_file[node.path] >= 5:
            continue
        file = file_by_path[node.path]
        lines = file.text.splitlines()
        start, stop = node.start_line or 1, min(node.end_line or node.start_line or 1, len(lines))
        if start < 1 or start > stop:
            continue
        selected = []
        available = min(2600, max_chars - used)
        for line in lines[start - 1 : stop]:
            if len("\n".join([*selected, line])) > available:
                break
            selected.append(line)
        if not selected:
            missing.append(f"Budget excluded {node.label}.")
            continue
        content = "\n".join(selected)
        key = (node.path, start, start + len(selected) - 1, sha256(content.encode()).hexdigest())
        if key in seen:
            continue
        seen.add(key)
        used += len(content)
        per_file[node.path] += 1
        evidence.append(
            EvidenceItem(
                id=f"E{len(evidence) + 1:03}",
                repository_id=repository_id,
                version_id=version_id,
                commit_sha=version.commit_sha,
                path=node.path,
                start_line=start,
                end_line=start + len(selected) - 1,
                content=content,
                content_hash=key[3],
                symbol_name=node.label,
                evidence_type=_kind(node.path),
                retrieval_reason=reason,
                partial=start + len(selected) - 1 < stop,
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
    relationships = relationships[:8]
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
    estimate = (len(json.dumps(canonical, ensure_ascii=False).encode()) + 2) // 3 + 3000
    while estimate > 6500 and len(evidence) > 1:
        helper = next(
            (
                i
                for i in range(len(evidence) - 1, 0, -1)
                if evidence[i].retrieval_reason.startswith("calls relationship")
                and "." not in (evidence[i].symbol_name or "")
            ),
            None,
        )
        if helper is None and any(e.evidence_type == "test" for e in evidence):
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
        estimate = (len(json.dumps(canonical, ensure_ascii=False).encode()) + 2) // 3 + 3000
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
    )
