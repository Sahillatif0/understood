import ast
import symtable
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import PurePosixPath
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from tree_sitter import Node as SyntaxNode
from tree_sitter import Parser

from app.architecture.indexing import Projection
from app.ingestion.models import Language, Snapshot
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite
from app.learning.taxonomy import ALIASES, TAXONOMY
from app.parsing.javascript import GRAMMARS

MAX_EVIDENCE_PER_CONCEPT = 24
SECONDARY_PATH_PARTS = frozenset({"tests", "test", "migrations", "alembic", "generated"})

PYTHON_SYNTAX = {
    ast.Await: ("async", "An await expression can suspend execution."),
    ast.Try: ("exceptions", "A try statement specifies exception handling or cleanup."),
    ast.TryStar: ("exceptions", "A try statement handles exception groups."),
    ast.ListComp: ("comprehensions", "A comprehension builds a list from an iterable."),
    ast.SetComp: ("comprehensions", "A comprehension builds a set from an iterable."),
    ast.DictComp: ("comprehensions", "A comprehension builds a mapping from an iterable."),
    ast.With: ("context-managers", "A with statement manages acquisition and cleanup."),
    ast.AsyncWith: ("context-managers", "An async with statement manages asynchronous cleanup."),
    ast.Yield: ("generators", "A yield expression produces a value and suspends the function."),
    ast.YieldFrom: ("generators", "A yield from expression delegates iteration."),
    ast.AnnAssign: ("type-annotations", "An assignment includes an explicit annotation."),
}
JS_SYNTAX = {
    "await_expression": ("async", "An await expression waits for an asynchronous result."),
    "try_statement": ("exceptions", "A try statement declares exception handling or cleanup."),
    "type_annotation": ("type-annotations", "An explicit annotation describes the expected type."),
    "interface_declaration": ("type-annotations", "An interface declares an expected type shape."),
    "extends_clause": ("inheritance", "An extends clause names a base type."),
    "jsx_element": ("component-composition", "A JSX element contains other JSX elements."),
    "yield_expression": (
        "generators",
        "A yield expression produces a value and suspends execution.",
    ),
}
FRAMEWORK_CALLS = {
    ("React", "useState"): ("state-management", "The useState call declares component state."),
    ("React", "useReducer"): (
        "state-management",
        "The useReducer call updates state via a reducer.",
    ),
    ("React", "useEffect"): ("react-effects", "The useEffect call declares an effect."),
    ("FastAPI", "Depends"): ("dependency-injection", "The Depends call declares a collaborator."),
}
ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "route"}


@dataclass(frozen=True, slots=True)
class Evidence:
    concept_id: str
    path: str
    start_line: int
    end_line: int
    explanation: str
    detection_method: str = "static_analysis"
    confidence: str = "direct"
    symbol_id: str | None = None


def _is_secondary_path(path: str) -> bool:
    parts = {part.lower() for part in PurePosixPath(path.replace("\\", "/")).parts}
    return bool(parts & SECONDARY_PATH_PARTS)


def _occurrence_key(item: Evidence) -> tuple[int, int, int, int]:
    """Rank occurrences within a file by teaching relevance, then location."""
    return (
        int(item.confidence != "direct"),
        int(item.symbol_id is None),
        item.start_line,
        item.end_line,
    )


def _ranked_evidence(items: Iterable[Evidence]) -> list[Evidence]:
    """Order evidence with round-robin diversity across files within each tier."""
    by_path: dict[str, list[Evidence]] = defaultdict(list)
    for item in items:
        by_path[item.path].append(item)

    keyed: list[tuple[tuple[int, int, str, tuple[int, int, int, int]], Evidence]] = []
    for path, group in by_path.items():
        tier = int(_is_secondary_path(path))
        group.sort(key=_occurrence_key)
        for occurrence_rank, item in enumerate(group):
            keyed.append(((tier, occurrence_rank, path, _occurrence_key(item)), item))
    keyed.sort(key=lambda pair: pair[0])
    return [item for _, item in keyed]


def evidence_priority(item: Evidence) -> tuple[int, str, int, int]:
    """Favor project code while preserving a stable order within each tier."""
    return (int(_is_secondary_path(item.path)), item.path, item.start_line, item.end_line)


def extract_concepts(snapshot: Snapshot, projection: Projection) -> tuple[Evidence, ...]:
    evidence: dict[str, dict[tuple[str, int, int], Evidence]] = defaultdict(dict)
    nodes = {node.id: node for node in projection.nodes}
    symbol_starts = {
        (node.path, node.start_line): node.id
        for node in projection.nodes
        if node.kind in {"class", "function", "method"}
    }

    def add(candidate: Evidence) -> None:
        matches = evidence[candidate.concept_id]
        location = (candidate.path, candidate.start_line, candidate.end_line)
        existing = matches.get(location)
        if existing is None or _occurrence_key(candidate) < _occurrence_key(existing):
            matches[location] = candidate
        if len(matches) > MAX_EVIDENCE_PER_CONCEPT:
            least_useful = _ranked_evidence(matches.values())[-1]
            del matches[(least_useful.path, least_useful.start_line, least_useful.end_line)]

    frameworks: dict[str, set[str]] = defaultdict(set)
    for edge in projection.edges:
        if edge.kind == "implements":
            frameworks[edge.path].add(nodes[edge.target].label)
            if PurePosixPath(edge.path).name in {"package.json", "pyproject.toml"}:
                add(
                    Evidence(
                        "dependency-management",
                        edge.path,
                        edge.start_line,
                        edge.end_line,
                        "The package manifest declares a framework dependency.",
                    )
                )
        elif edge.kind in {"imports", "reexports"}:
            source = nodes[edge.source]
            add(
                Evidence(
                    "modules",
                    edge.path,
                    edge.start_line,
                    edge.end_line,
                    "The import or re-export declares a reference across module boundaries.",
                    symbol_id=source.id if source.signature else None,
                )
            )

    for node in projection.nodes:
        if node.path is None or node.start_line is None:
            continue
        if node.kind in {"class", "function", "method"}:
            topic = "classes" if node.kind == "class" else "functions"
            add(
                Evidence(
                    topic,
                    node.path,
                    node.start_line,
                    node.start_line,
                    f"This source declares a {node.kind}.",
                    symbol_id=node.id,
                )
            )
            if node.signature and node.signature.startswith("async "):
                add(
                    Evidence(
                        "async",
                        node.path,
                        node.start_line,
                        node.start_line,
                        "The declaration creates an asynchronous callable.",
                        symbol_id=node.id,
                    )
                )

    for file in snapshot.files:
        declared_frameworks = frameworks[file.path]
        if file.language == Language.PYTHON:
            facts = _python_facts(file.path, file.text, declared_frameworks)
        elif file.language in GRAMMARS:
            facts = _javascript_facts(file.path, file.text, file.language, declared_frameworks)
        else:
            facts = ()
        for fact in facts:
            add(
                Evidence(
                    fact.concept_id,
                    fact.path,
                    fact.start_line,
                    fact.end_line,
                    fact.explanation,
                    fact.detection_method,
                    fact.confidence,
                    symbol_starts.get((fact.path, fact.start_line)),
                )
            )

    return tuple(
        item
        for topic in TAXONOMY
        for item in _ranked_evidence(evidence[topic.id].values())
    )


def _ast_fact(path: str, node: ast.AST, topic: str, explanation: str) -> Evidence:
    line = getattr(node, "lineno", 1)
    return Evidence(topic, path, line, line, explanation)


def _python_facts(path: str, source: str, frameworks: set[str]) -> list[Evidence]:
    try:
        tree = ast.parse(source, filename=path)
    except (SyntaxError, RecursionError):
        return []
    facts = []
    for node in ast.walk(tree):
        if syntax := PYTHON_SYNTAX.get(type(node)):
            facts.append(_ast_fact(path, node, *syntax))
        if isinstance(node, ast.ClassDef) and node.bases:
            facts.append(_ast_fact(path, node, "inheritance", "This class declares a base class."))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            for decorator in node.decorator_list:
                facts.append(
                    _ast_fact(path, decorator, "decorators", "A decorator wraps the declaration.")
                )
                function = decorator.func if isinstance(decorator, ast.Call) else decorator
                if (
                    isinstance(function, ast.Attribute)
                    and function.attr in ROUTE_METHODS
                    and (frameworks & {"FastAPI", "Flask"})
                ):
                    facts.append(
                        Evidence(
                            "http-routing",
                            path,
                            decorator.lineno,
                            decorator.lineno,
                            "A framework-style route decorator accepts an HTTP method or path.",
                            "framework_convention",
                            "inferred",
                        )
                    )
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and (
            node.returns
            or any(
                argument.annotation
                for argument in ast.walk(node.args)
                if isinstance(argument, ast.arg)
            )
        ):
            facts.append(
                _ast_fact(
                    path,
                    node,
                    "type-annotations",
                    "The function declares parameter or return types.",
                )
            )
        if (
            "FastAPI" in frameworks
            and isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "Depends"
        ):
            topic, explanation = FRAMEWORK_CALLS["FastAPI", "Depends"]
            facts.append(
                Evidence(
                    topic,
                    path,
                    node.lineno,
                    node.lineno,
                    explanation,
                    "framework_convention",
                    "inferred",
                )
            )

    try:
        table = symtable.symtable(source, path, "exec")
        scopes = list(table.get_children())
        while scopes:
            scope = scopes.pop()
            scopes.extend(scope.get_children())
            if isinstance(scope, symtable.Function) and scope.get_frees():
                line = scope.get_lineno()
                facts.append(
                    Evidence(
                        "closures",
                        path,
                        line,
                        line,
                        "The compiler reports references to free variables in this function scope.",
                    )
                )
    except (SyntaxError, RecursionError):
        pass
    return facts


def _javascript_facts(
    path: str, source: str, language: Language, frameworks: set[str]
) -> list[Evidence]:
    tree = Parser(GRAMMARS[language]).parse(source.encode())
    if tree.root_node.has_error:
        return []
    facts = []
    nodes = [tree.root_node]
    while nodes:
        node: SyntaxNode = nodes.pop()
        nodes.extend(reversed(node.named_children))
        line = node.start_point.row + 1
        if syntax := JS_SYNTAX.get(node.type):
            if node.type != "jsx_element" or any(
                child.type in {"jsx_element", "jsx_self_closing_element"}
                for child in node.named_children
            ):
                facts.append(Evidence(syntax[0], path, line, line, syntax[1]))
        if node.type == "call_expression" and "React" in frameworks:
            callee = node.child_by_field_name("function")
            if callee and callee.text:
                name = callee.text.decode().removeprefix("React.")
                if hook := FRAMEWORK_CALLS.get(("React", name)):
                    facts.append(
                        Evidence(
                            hook[0], path, line, line, hook[1], "framework_convention", "inferred"
                        )
                    )
    return facts


def persist_concepts(session: Session, version_id: UUID, evidence: tuple[Evidence, ...]) -> None:
    values = [
        {
            "id": topic.id,
            "name": topic.name,
            "category": topic.category,
            "description": topic.description,
            "aliases": list(ALIASES.get(topic.id, ())),
        }
        for topic in TAXONOMY
    ]
    topics = insert(Concept).values(values)
    session.execute(
        topics.on_conflict_do_update(
            index_elements=[Concept.id],
            set_={"aliases": topics.excluded.aliases},
            where=Concept.aliases.is_distinct_from(topics.excluded.aliases),
        )
    )
    prerequisites = [
        {"concept_id": topic.id, "prerequisite_id": parent}
        for topic in TAXONOMY
        for parent in topic.prerequisites
    ]
    session.execute(insert(ConceptPrerequisite).values(prerequisites).on_conflict_do_nothing())
    if evidence:
        session.execute(
            insert(ConceptEvidence)
            .values([{"version_id": version_id, **asdict(item)} for item in evidence])
            .on_conflict_do_nothing(constraint="uq_concept_evidence_location")
        )
