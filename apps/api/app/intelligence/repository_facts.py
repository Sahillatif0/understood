import re
from collections import defaultdict
from hashlib import sha256
from itertools import islice
from pathlib import PurePosixPath
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.context_compiler import _digest, _kind
from app.intelligence.contracts import EvidenceItem, EvidencePackage
from app.intelligence.form_actions import form_actions
from app.repositories.models import SourceFile


class RepositoryFact(BaseModel):
    id: str
    repository_id: UUID
    version_id: UUID
    commit_sha: str
    kind: str
    path: str
    symbol_id: str | None = None
    label: str | None = None
    method: str | None = None
    route: str | None = None
    evidence_ids: list[str]
    provenance: str


class RelationshipFact(BaseModel):
    id: str
    repository_id: UUID
    version_id: UUID
    commit_sha: str
    kind: str
    source_id: str
    target_id: str | None
    status: Literal["resolved", "inferred", "unmatched", "unresolved"]
    evidence_ids: list[str]
    provenance: str
    detail: str


class ComponentCandidate(BaseModel):
    id: str
    repository_id: UUID
    version_id: UUID
    commit_sha: str
    responsibility: str
    member_files: list[str]
    symbol_ids: list[str]
    evidence_ids: list[str]
    relationship_ids: list[str]
    provenance: str


class CapabilityCandidate(BaseModel):
    id: str
    repository_id: UUID
    version_id: UUID
    commit_sha: str
    responsibility: str
    entry_point_symbol_ids: list[str]
    related_symbol_ids: list[str]
    component_ids: list[str]
    evidence_ids: list[str]
    relationship_ids: list[str]
    unresolved_boundaries: list[str]
    trace_target: str | None
    trace_options: dict
    provenance: str


class RepositoryUnderstandingInput(BaseModel):
    repository_id: UUID
    version_id: UUID
    commit_sha: str
    facts: list[RepositoryFact] = Field(default_factory=list)
    relationships: list[RelationshipFact] = Field(default_factory=list)
    components: list[ComponentCandidate] = Field(default_factory=list)
    capabilities: list[CapabilityCandidate] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def _id(prefix: str, *parts: object) -> str:
    return prefix + sha256("\0".join(str(p) for p in parts).encode()).hexdigest()[:14]


def route_matches(method: str, route: str, request_method: str, request: str) -> bool:
    if (
        method.upper() != request_method.upper()
        or not route.startswith("/")
        or not request.startswith("/")
    ):
        return False
    if any(x in route + request for x in ("?", "#", "${", "*")):
        return False
    left, right = route.strip("/").split("/"), request.strip("/").split("/")
    if len(left) != len(right):
        return False
    return all(
        a == b or bool(re.fullmatch(r"\{[A-Za-z_]\w*(?::[^}]+)?\}|:[A-Za-z_]\w*", a))
        for a, b in zip(left, right, strict=True)
    )


def _select_structural_entries(structural, limit=120):
    """Preserve route coverage and add bounded space for screens and workers."""
    ordered = sorted(structural, key=lambda x: (x[0], x[1].path, x[1].start_line))
    selected = []
    for priority, quota in ((0, 80), (1, 10), (2, 30)):
        matches = [item for item in ordered if item[0] == priority]
        if priority == 2:
            # Avoid exhausting the interface budget on a single directory or file.
            groups = defaultdict(list)
            for item in matches:
                groups[str(PurePosixPath(item[1].path).parent)].append(item)
            matches = []
            while any(groups.values()):
                for group in groups.values():
                    if group:
                        matches.append(group.pop(0))
        selected.extend(matches[:quota])
    selected_ids = {item[1].id for item in selected}
    selected.extend(item for item in ordered if item[1].id not in selected_ids)
    return selected[:limit]


def build_repository_facts(db: Session, package: EvidencePackage) -> RepositoryUnderstandingInput:
    evidence = package.evidence
    # Discover indexed entry points before choosing source excerpts. Evidence for
    # selected entries is attached to the package, so citations and cache keys
    # remain tied to the actual revision.
    scope = package.repository_summary.get("scope", ".")
    source_query = select(SourceFile).where(SourceFile.version_id == package.version_id)
    if scope != ".":
        source_query = source_query.where(
            SourceFile.path.startswith(scope.rstrip("/") + "/", autoescape=True)
        )
    files = list(db.scalars(source_query.order_by(SourceFile.path).limit(5000)))
    file_map = {f.path: f for f in files}
    indexed = list(
        db.scalars(
            select(GraphNode)
            .where(GraphNode.version_id == package.version_id, GraphNode.path.in_(file_map))
            .order_by(GraphNode.path, GraphNode.start_line, GraphNode.id)
            .limit(10000)
        )
    )
    structural = []
    for node in indexed:
        if node.kind not in ("function", "method") or not node.start_line or not node.end_line:
            continue
        file = file_map[node.path]
        if any(
            part.lower() in {"benchmarks", "fixtures", "examples"} for part in file.path.split("/")
        ):
            continue
        lines = file.text.splitlines()
        preceding = "\n".join(lines[max(0, node.start_line - 5) : node.start_line])
        body = "\n".join(lines[node.start_line - 1 : node.end_line])
        if _kind(file.path) != "source":
            continue
        if re.search(r"@\w+\.(?:get|post|put|patch|delete)\(", preceding, re.I):
            structural.append((0, node, max(1, node.start_line - 4)))
        elif re.search(r"\b(?:while\s+True|skip_locked|with_for_update|sqlite3\.connect)\b", body):
            structural.append((1, node, node.start_line))
        elif file.path.endswith((".tsx", ".jsx")) and re.search(r"<\w+", body):
            structural.append((2, node, node.start_line))
    added = False
    for priority, node, start in _select_structural_entries(structural):
        if any(
            e.path == node.path
            and e.start_line <= start <= e.end_line
            and e.start_line <= node.start_line <= e.end_line
            for e in evidence
        ):
            continue
        lines = file_map[node.path].text.splitlines()
        # Keep a conditional user-facing link alongside its collection rendering.
        body = "\n".join(lines[start - 1 : min(node.end_line, start + 31)])
        limit = 1850 if priority == 2 and ".map(" in body and "href=" in body else 900
        selected = []
        for line in lines[start - 1 : node.end_line]:
            if len("\n".join([*selected, line]).encode()) > limit:
                break
            selected.append(line)
        if not selected:
            continue
        content = "\n".join(selected)
        evidence.append(
            EvidenceItem(
                id=_id("E", package.version_id, node.id, start),
                repository_id=package.repository_id,
                version_id=package.version_id,
                commit_sha=evidence[0].commit_sha if evidence else "",
                path=node.path,
                start_line=start,
                end_line=start + len(selected) - 1,
                content=content,
                content_hash=sha256(content.encode()).hexdigest(),
                symbol_name=node.label,
                evidence_type="source",
                retrieval_reason="Indexed structural entry point",
                partial=True,
            )
        )
        added = True
    forms = []
    for client_path, imported, form, called, server_path, export, declared in islice(
        form_actions(file_map), 12
    ):
        owners = [
            node
            for node in indexed
            if node.path == client_path
            and node.kind == "function"
            and node.start_line
            and node.end_line
            and node.start_line <= form <= called <= node.end_line
        ]
        servers = [
            node
            for node in indexed
            if node.path == server_path
            and node.kind == "function"
            and node.label == export
            and node.start_line == declared
        ]
        if not owners or len(servers) != 1:
            continue
        client = min(owners, key=lambda node: node.end_line - node.start_line)
        server = servers[0]
        anchors = [
            (client_path, imported),
            (client_path, client.start_line),
            (client_path, form),
            (client_path, called),
            (server_path, 1),
            (server_path, declared),
        ]
        proof = []
        for path, line in anchors:
            item = next(
                (
                    row
                    for row in evidence
                    if row.path == path
                    and not row.partial
                    and row.start_line <= line <= row.end_line
                ),
                None,
            )
            if item is None:
                lines = file_map[path].text.splitlines()
                content = "\n".join(lines[line - 1 : line + 2])
                if len(content.encode()) > 900:
                    break
                item = EvidenceItem(
                    id=_id("E", package.version_id, path, line, "form"),
                    repository_id=package.repository_id,
                    version_id=package.version_id,
                    commit_sha=evidence[0].commit_sha if evidence else "",
                    path=path,
                    start_line=line,
                    end_line=min(len(lines), line + 2),
                    content=content,
                    content_hash=sha256(content.encode()).hexdigest(),
                    evidence_type="source",
                    retrieval_reason="Client form and server action anchors",
                    partial=False,
                )
                evidence.append(item)
                added = True
            proof.append(item.id)
        else:
            forms.append((client, server, sorted(set(proof))))
    if added:
        package.evidence_hash = _digest([e.model_dump(mode="json") for e in evidence])
        package.missing_evidence.append(
            "Structural entry-point excerpts are bounded and may be partial."
        )
    sha = evidence[0].commit_sha if evidence else ""
    base = {
        "repository_id": package.repository_id,
        "version_id": package.version_id,
        "commit_sha": sha,
    }
    out = RepositoryUnderstandingInput(**base)
    paths = {e.path for e in evidence}
    nodes = list(
        db.scalars(
            select(GraphNode)
            .where(GraphNode.version_id == package.version_id, GraphNode.path.in_(paths))
            .order_by(GraphNode.path, GraphNode.start_line, GraphNode.id)
            .limit(5000)
        )
    )
    nodes = [
        n
        for n in nodes
        if any(
            e.path == n.path and n.start_line and e.start_line <= n.start_line <= e.end_line
            for e in evidence
        )
    ]
    by_id = {n.id: n for n in nodes}

    def add_fact(kind, e, **kwargs):
        fact = RepositoryFact(
            id=_id(
                "F",
                package.version_id,
                kind,
                e.path,
                kwargs.get("method"),
                kwargs.get("route"),
                kwargs.get("symbol_id"),
            ),
            **base,
            kind=kind,
            path=e.path,
            evidence_ids=[e.id],
            provenance="source",
            **kwargs,
        )
        if all(x.id != fact.id for x in out.facts):
            out.facts.append(fact)
        return fact

    node_fact = {}
    for n in nodes:
        ev = next(
            e
            for e in evidence
            if e.path == n.path and n.start_line and e.start_line <= n.start_line <= e.end_line
        )
        node_fact[n.id] = add_fact("symbol", ev, symbol_id=n.id, label=n.label)
    route_facts = []
    request_facts = []
    for e in evidence:
        lines = e.content.splitlines()
        prefixes = dict(
            re.findall(
                r"\b(\w+)\s*=\s*APIRouter\(\s*prefix\s*=\s*['\"](/[^'\"]*)['\"]",
                e.content,
            )
        )
        for index, line in enumerate(lines):
            route = re.search(
                r"(?:@\w+|\b(?:app|router))\.(get|post|put|patch|delete)\(\s*['\"](/[^'\"]*)['\"]",
                line,
                re.I,
            )
            if route:
                method, path = route.group(1).upper(), route.group(2)
                owner = re.search(r"@?(\w+)\.(?:get|post|put|patch|delete)\(", line, re.I)
                if owner and owner.group(1) in prefixes:
                    path = prefixes[owner.group(1)].rstrip("/") + path
                candidates = [
                    n
                    for n in nodes
                    if n.path == e.path and n.kind in {"function", "method"} and n.start_line
                ]
                if e.path.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")):
                    # A registration call names its handler. Proximity to a
                    # function definition says nothing about this binding.
                    handler = re.fullmatch(
                        r"\s*,\s*([\w$]+)\s*\)\s*;?\s*(?://.*)?", line[route.end() :]
                    )
                    source_lines = file_map[e.path].text.splitlines()
                    matches = [
                        n
                        for n in candidates
                        if handler
                        and n.label == handler[1]
                        and re.match(
                            r"^(?:export\s+(?:default\s+)?)?(?:async\s+)?function\b",
                            source_lines[n.start_line - 1],
                        )
                    ]
                    symbol = matches[0].id if len(matches) == 1 else None
                else:
                    nearby = [
                        n
                        for n in candidates
                        if e.start_line + index <= n.start_line <= e.start_line + index + 5
                    ]
                    symbol = min(nearby, key=lambda n: n.start_line).id if nearby else None
                route_facts.append(
                    add_fact("route", e, method=method, route=path, symbol_id=symbol)
                )
            req = re.search(r"\b(?:fetch|request|httpRequest)\(\s*['\"](/[^'\"]*)['\"]", line)
            if req:
                context = "\n".join(lines[index : index + 4]).split(";", 1)[0]
                method_match = re.search(
                    r"\bmethod\s*:\s*['\"](GET|POST|PUT|PATCH|DELETE)['\"]", context, re.I
                )
                method = (
                    method_match.group(1).upper()
                    if method_match
                    else None
                    if re.search(r"\bmethod\s*:", context)
                    else "GET"
                )
                request_facts.append(
                    add_fact("client_request", e, method=method, route=req.group(1))
                )
            elif re.search(r"\b(?:fetch|request|httpRequest)\(\s*[^'\"\s]", line):
                request_facts.append(add_fact("client_request", e, method=None, route=None))
        if re.search(
            r"\b(?:sqlite3\.connect|create_engine|prisma|mongoose|psycopg\.connect)\b",
            e.content,
            re.I,
        ):
            add_fact("persistence_boundary", e)
        if re.search(
            r"\b(?:Depends\(|middleware|authenticate|authorize|validation)\b", e.content, re.I
        ):
            add_fact("access_or_validation", e)
        if e.evidence_type == "test":
            add_fact("test", e)

    def relation(kind, source, target, status, provenance, detail, ids):
        relationship_id = _id("R", package.version_id, kind, source, target, status)
        if any(existing.id == relationship_id for existing in out.relationships):
            return
        out.relationships.append(
            RelationshipFact(
                id=relationship_id,
                **base,
                kind=kind,
                source_id=source,
                target_id=target,
                status=status,
                provenance=provenance,
                detail=detail,
                evidence_ids=sorted(set(ids)),
            )
        )

    for request in request_facts:
        if request.method is None or request.route is None:
            relation(
                "http_match",
                request.id,
                None,
                "unresolved",
                "dynamic_expression",
                "A request uses a dynamic path or method; its destination is not established.",
                request.evidence_ids,
            )
            continue
        matches = [
            r
            for r in route_facts
            if route_matches(r.method, r.route, request.method, request.route)
        ]
        if matches:
            for route in matches:
                relation(
                    "http_match",
                    request.id,
                    route.id,
                    "inferred",
                    "static_path_match",
                    f"{request.method} {request.route} matches {route.method} {route.route}; "
                    "runtime not verified.",
                    request.evidence_ids + route.evidence_ids,
                )
        else:
            relation(
                "http_match",
                request.id,
                None,
                "unmatched",
                "static_path_match",
                f"No selected route matches {request.method} {request.route}; "
                "other servers or prefixes may exist.",
                request.evidence_ids,
            )
    for route in route_facts:
        if route.symbol_id and route.symbol_id in node_fact:
            relation(
                "route_handler",
                route.id,
                node_fact[route.symbol_id].id,
                "resolved",
                "source_declaration",
                "Route declaration names the handler.",
                route.evidence_ids,
            )
        else:
            relation(
                "route_handler",
                route.id,
                None,
                "unresolved",
                "source_declaration",
                "Route handler could not be resolved.",
                route.evidence_ids,
            )
    edges = list(
        db.scalars(
            select(GraphEdge)
            .where(
                GraphEdge.version_id == package.version_id,
                GraphEdge.source.in_(by_id),
                GraphEdge.kind.in_(("calls", "imports")),
            )
            .order_by(GraphEdge.path, GraphEdge.start_line, GraphEdge.id)
            .limit(1000)
        )
    )
    unknown_ids = {edge.target for edge in edges if edge.target not in node_fact}
    unknown_nodes = {
        node.id: node
        for node in db.scalars(
            select(GraphNode)
            .where(GraphNode.version_id == package.version_id, GraphNode.id.in_(unknown_ids))
            .limit(1000)
        )
    }
    unresolved_count = 0
    for edge in edges:
        if (
            edge.source in node_fact
            and edge.target not in node_fact
            and edge.provenance == "unresolved"
            and unresolved_count < 12
            and any(
                e.path == edge.path and e.start_line <= edge.start_line <= e.end_line
                for e in evidence
            )
        ):
            source = node_fact[edge.source]
            target = unknown_nodes.get(edge.target)
            label = target.label if target else "unknown target"
            relation(
                edge.kind,
                source.id,
                None,
                "unresolved",
                "static_analysis",
                f"Static analysis could not resolve {label}; runtime is not established.",
                source.evidence_ids,
            )
            unresolved_count += 1
            continue
        if (
            edge.source in node_fact
            and edge.target in node_fact
            and any(
                e.path == edge.path and e.start_line <= edge.start_line <= e.end_line
                for e in evidence
            )
        ):
            src, dst = node_fact[edge.source], node_fact[edge.target]
            status = "resolved" if edge.provenance == "static" else "inferred"
            relation(
                edge.kind,
                src.id,
                dst.id,
                status,
                edge.provenance,
                f"Static analysis recorded {edge.kind}; runtime execution is not verified.",
                src.evidence_ids + dst.evidence_ids,
            )
            if any(e.id in src.evidence_ids and e.evidence_type == "test" for e in evidence):
                relation(
                    "test_reference",
                    src.id,
                    dst.id,
                    status,
                    edge.provenance,
                    "A selected test references the implementation.",
                    src.evidence_ids + dst.evidence_ids,
                )
    for client, server, proof in forms:
        if client.id not in node_fact or server.id not in node_fact:
            continue
        relation(
            "form_action",
            node_fact[client.id].id,
            node_fact[server.id].id,
            "resolved",
            "source_declaration",
            "An inline form submit handler contains a call to a named local server-action import.",
            proof,
        )
    groups = defaultdict(set)
    for e in evidence:
        if e.evidence_type != "source":
            continue
        if any(f.path == e.path and f.kind == "route" for f in route_facts):
            groups["HTTP interface"].add(e.path)
        elif any(f.path == e.path and f.kind == "client_request" for f in request_facts) or (
            e.path.endswith((".tsx", ".jsx")) and re.search(r"<\w+", e.content)
        ):
            groups["Web interface"].add(e.path)
        elif re.search(r"\bwhile\s+True\s*:", e.content):
            groups["Background processing"].add(e.path)
        elif any(f.path == e.path and f.kind == "persistence_boundary" for f in out.facts):
            groups["Data access"].add(e.path)
        elif re.search(r"\b(?:session|db)\.(?:add|execute|flush)\(", e.content):
            groups["Data access"].add(e.path)
        elif re.search(r"\b(?:class|def|function|export function)\b", e.content):
            groups["Core implementation"].add(e.path)
    for role, member in sorted(groups.items()):
        symbol_ids = [n.id for n in nodes if n.path in member]
        ids = [e.id for e in evidence if e.path in member]
        rid = [r.id for r in out.relationships if set(r.evidence_ids) & set(ids)]
        out.components.append(
            ComponentCandidate(
                id=_id("C", package.version_id, role, *sorted(member)),
                **base,
                responsibility=role,
                member_files=sorted(member),
                symbol_ids=symbol_ids,
                evidence_ids=ids,
                relationship_ids=rid,
                provenance="source_grouping",
            )
        )
    cap_groups = defaultdict(list)
    for route in route_facts:
        parts = [x for x in route.route.split("/") if x and not x.startswith(("{", ":"))]
        namespace = (
            (parts[1] if len(parts) > 1 and parts[0].lower() in {"api", "v1", "v2"} else parts[0])
            if parts
            else "root"
        )
        cap_groups[namespace.lower()].append(route)
    for namespace, routes in sorted(cap_groups.items()):
        related = [
            r for r in out.relationships if any(x.id in (r.source_id, r.target_id) for x in routes)
        ]
        request_by_id = {request.id: request for request in request_facts}
        for relationship in out.relationships:
            request = request_by_id.get(relationship.source_id)
            if relationship.status != "unmatched" or request is None or not request.route:
                continue
            segments = [part.lower() for part in request.route.split("/") if part]
            if namespace in segments[:2] and relationship not in related:
                related.append(relationship)
        route_symbols = {node_fact[x.symbol_id].id for x in routes if x.symbol_id in node_fact}
        related += [
            r
            for r in out.relationships
            if r.kind in {"calls", "imports"} and r.source_id in route_symbols and r not in related
        ]
        for _ in range(2):
            frontier = {r.target_id for r in related if r.target_id}
            related += [
                r
                for r in out.relationships
                if r.kind in {"calls", "imports", "test_reference"}
                and (
                    r.source_id in frontier
                    or (r.kind == "test_reference" and r.target_id in frontier)
                )
                and r not in related
            ]
        ids = sorted(
            {e for r in routes for e in r.evidence_ids}
            | {e for r in related for e in r.evidence_ids}
        )
        symbols = [r.symbol_id for r in routes if r.symbol_id]
        fact_to_symbol = {f.id: f.symbol_id for f in out.facts if f.symbol_id}
        related_symbols = sorted(
            set(
                symbols
                + [fact_to_symbol[r.target_id] for r in related if r.target_id in fact_to_symbol]
            )
        )
        components = [c.id for c in out.components if set(c.evidence_ids) & set(ids)]
        first = by_id.get(symbols[0]) if symbols else None
        out.capabilities.append(
            CapabilityCandidate(
                id=_id("CAP", package.version_id, namespace, *sorted(x.id for x in routes)),
                **base,
                responsibility=f"HTTP operations under /{namespace}",
                entry_point_symbol_ids=symbols,
                related_symbol_ids=related_symbols,
                component_ids=components,
                evidence_ids=ids,
                relationship_ids=[r.id for r in related],
                unresolved_boundaries=[
                    r.detail for r in related if r.status in {"unmatched", "unresolved"}
                ],
                trace_target=first.label if first else None,
                trace_options={"seed_path": first.path} if first else {},
                provenance="route_namespace",
            )
        )
    for client, server, proof in forms:
        if client.id not in node_fact or server.id not in node_fact:
            continue
        candidate_id = _id("CAP", package.version_id, "form", client.id, server.id)
        if any(item.id == candidate_id for item in out.capabilities):
            continue
        out.capabilities.append(
            CapabilityCandidate(
                id=candidate_id,
                **base,
                responsibility=f"Submit form in {client.label}",
                entry_point_symbol_ids=[client.id],
                related_symbol_ids=[client.id, server.id],
                component_ids=[
                    component.id
                    for component in out.components
                    if {client.path, server.path}.intersection(component.member_files)
                ],
                evidence_ids=proof,
                relationship_ids=[
                    _id(
                        "R",
                        package.version_id,
                        "form_action",
                        node_fact[client.id].id,
                        node_fact[server.id].id,
                        "resolved",
                    )
                ],
                unresolved_boundaries=["Static form wiring does not establish runtime outcomes."],
                trace_target=client.label,
                trace_options={"seed_path": client.path},
                provenance="client_form_action",
            )
        )
    if not route_facts and not forms:
        public_exports = {}
        exception_names = {"Exception", "BaseException", "ValueError", "RuntimeError"}
        declarations = [
            pair for e in evidence for pair in re.findall(r"(?m)^class\s+(\w+)\((\w+)\)", e.content)
        ]
        for _ in range(4):
            exception_names.update(
                name for name, parent in declarations if parent in exception_names
            )
        for e in evidence:
            if not e.path.endswith("/__init__.py"):
                continue
            package_path = PurePosixPath(e.path).parent
            for module, name in re.findall(
                r"(?m)^from\s+\.(\w+)\s+import\s+([A-Za-z]\w*)(?=\s|$)", e.content
            ):
                if name in exception_names:
                    continue
                paths = {
                    str(package_path / (module + ".py")),
                    str(package_path / module / "__init__.py"),
                }
                matches = [
                    n
                    for n in nodes
                    if n.kind in {"class", "function"}
                    and n.label == name
                    and n.path in paths
                    and (
                        not n.parent_id
                        or (n.parent_id in by_id and by_id[n.parent_id].kind == "file")
                    )
                ]
                if len(matches) == 1:
                    node = matches[0]
                    public_exports.setdefault(node.id, (e, node))
        for export, node in list(public_exports.values())[:8]:
            source_ids = sorted({export.id} | {e.id for e in evidence if e.path == node.path})
            out.capabilities.append(
                CapabilityCandidate(
                    id=_id("CAP", package.version_id, "public", node.id),
                    **base,
                    responsibility=f"Public library interface {node.label}",
                    entry_point_symbol_ids=[node.id],
                    related_symbol_ids=[node.id],
                    component_ids=[
                        c.id for c in out.components if set(c.evidence_ids) & set(source_ids)
                    ],
                    evidence_ids=source_ids,
                    relationship_ids=[],
                    unresolved_boundaries=["Public interface behavior is sampled."],
                    trace_target=node.label,
                    trace_options={"seed_path": node.path},
                    provenance="public_export",
                )
            )
        if not public_exports:
            out.limitations.append(
                "No supported public capabilities were established from selected evidence."
            )
    out.limitations += [
        r.detail for r in out.relationships if r.status in {"unmatched", "unresolved"}
    ]
    return out
