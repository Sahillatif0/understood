import json
import math
from time import monotonic
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.providers import Embedder
from app.repositories.models import SourceFile
from app.retrieval.models import ChunkEmbedding, CodeChunk


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Query(Arguments):
    query: str = Field(min_length=1, max_length=200)


class Files(Arguments):
    prefix: str = Field(default="", max_length=200)


class Read(Arguments):
    path: str = Field(min_length=1, max_length=512)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1, description="Inclusive; at most start_line + 99.")

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_line < self.start_line or self.end_line - self.start_line >= 100:
            raise ValueError("Line range must be ordered and at most 100 lines.")
        return self


class Dependency(Arguments):
    path: str = Field(min_length=1, max_length=512)


ARGUMENTS = {
    "list_files": Files,
    "search_code": Query,
    "semantic_search": Query,
    "read_file": Read,
    "find_symbol": Query,
    "get_dependencies": Dependency,
}


class Evidence(BaseModel):
    id: str
    path: str
    start_line: int
    end_line: int
    text: str


class RepositoryTools:
    def __init__(self, db: Session, version_id: UUID, embedder: Embedder | None, limit: int):
        self.db, self.version_id, self.embedder, self.limit = db, version_id, embedder, limit
        self.evidence: dict[str, Evidence] = {}
        self.deadline: float | None = None

    def execute(self, name: str, args: Arguments) -> str:
        if self.deadline is not None:
            remaining = self.deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("Investigation time limit reached.")
            if self.db.get_bind().dialect.name == "postgresql":
                self.db.execute(
                    select(
                        func.set_config(
                            "statement_timeout", f"{max(1, int(remaining * 1000))}ms", True
                        )
                    )
                )
        items: list[dict] = []
        if name == "list_files":
            rows = self.db.scalars(
                select(SourceFile.path)
                .where(
                    SourceFile.version_id == self.version_id,
                    SourceFile.path.startswith(args.prefix, autoescape=True),
                )
                .order_by(SourceFile.path)
                .limit(30)
            )
            items = [{"path": path} for path in rows]
        elif name == "find_symbol":
            rows = self.db.scalars(
                select(GraphNode)
                .where(
                    GraphNode.version_id == self.version_id,
                    GraphNode.label.icontains(args.query, autoescape=True),
                    GraphNode.path.is_not(None),
                )
                .order_by(GraphNode.path, GraphNode.start_line)
                .limit(20)
            )
            items = [
                {
                    "name": n.label,
                    "kind": n.kind,
                    "path": n.path,
                    "start_line": n.start_line,
                    "end_line": n.end_line,
                }
                for n in rows
            ]
        elif name == "get_dependencies":
            source, target = aliased(GraphNode), aliased(GraphNode)
            rows = self.db.execute(
                select(GraphEdge, source, target)
                .join(
                    source,
                    (source.version_id == GraphEdge.version_id) & (source.id == GraphEdge.source),
                )
                .join(
                    target,
                    (target.version_id == GraphEdge.version_id) & (target.id == GraphEdge.target),
                )
                .where(
                    GraphEdge.version_id == self.version_id,
                    GraphEdge.kind.in_(("imports", "calls")),
                    or_(source.path == args.path, target.path == args.path),
                )
                .order_by(GraphEdge.path, GraphEdge.start_line)
                .limit(20)
            )
            items = [
                {
                    "kind": e.kind,
                    "source": s.label,
                    "source_path": s.path,
                    "target": t.label,
                    "target_path": t.path,
                    "path": e.path,
                    "line": e.start_line,
                }
                for e, s, t in rows
            ]
        elif name == "read_file":
            if args.end_line < args.start_line or args.end_line - args.start_line >= 100:
                return json.dumps({"error": "Line range must be ordered and at most 100 lines."})
            file = self.db.scalar(
                select(SourceFile).where(
                    SourceFile.version_id == self.version_id, SourceFile.path == args.path
                )
            )
            if file:
                self._add_source(
                    items,
                    file.path,
                    args.start_line,
                    file.text.splitlines()[args.start_line - 1 : args.end_line],
                )
        elif name == "search_code":
            files = self.db.scalars(
                select(SourceFile)
                .where(
                    SourceFile.version_id == self.version_id,
                    SourceFile.text.contains(args.query, autoescape=True),
                )
                .order_by(SourceFile.path)
                .limit(20)
            )
            for file in files:
                for number, line in enumerate(file.text.splitlines(), 1):
                    if args.query in line:
                        self._add_source(items, file.path, number, [line])
                        break
        elif name == "semantic_search":
            if self.embedder is None:
                return json.dumps({"error": "Semantic search is not configured."})
            vector = self.embedder.embed([args.query])[0]
            if self.deadline is not None:
                remaining = self.deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("Investigation time limit reached.")
                if self.db.get_bind().dialect.name == "postgresql":
                    self.db.execute(
                        select(
                            func.set_config(
                                "statement_timeout", f"{max(1, int(remaining * 1000))}ms", True
                            )
                        )
                    )
            rows = self.db.execute(
                select(CodeChunk, SourceFile, ChunkEmbedding.vector)
                .join(SourceFile, SourceFile.id == CodeChunk.file_id)
                .join(
                    ChunkEmbedding,
                    (ChunkEmbedding.content_hash == CodeChunk.content_hash)
                    & (ChunkEmbedding.provider_key == self.embedder.key),
                )
                .where(SourceFile.version_id == self.version_id)
                .order_by(SourceFile.path, CodeChunk.start_line)
                .limit(1000)
            )
            ranked = []
            for chunk, file, candidate in rows:
                if len(vector) == len(candidate):
                    score = sum(a * b for a, b in zip(vector, candidate, strict=True))
                    if math.isfinite(score):
                        ranked.append((score, file.path, chunk.start_line, chunk.text))
            for _, path, start, content in sorted(ranked, reverse=True)[:4]:
                self._add_source(items, path, start, content.splitlines())
            if not ranked:
                items.append({"notice": "No cached embeddings available for this revision."})
        result: list[dict] = []
        for item in items:
            if len(json.dumps(result + [item], ensure_ascii=False)) > self.limit:
                break
            result.append(item)
            if "id" in item:
                self.evidence[item["id"]] = Evidence.model_validate(item)
        return json.dumps(result, ensure_ascii=False)

    def _add_source(self, items: list[dict], path: str, start: int, lines: list[str]) -> None:
        # Only complete lines are citable; never claim a line range we did not return.
        selected: list[str] = []
        for line in lines:
            if (
                len(
                    json.dumps(
                        {
                            "id": "x" * 36,
                            "path": path,
                            "start_line": start,
                            "end_line": start + len(selected),
                            "text": "\n".join([*selected, line]),
                        },
                        ensure_ascii=False,
                    )
                )
                > self.limit - 4
            ):
                break
            selected.append(line)
        if selected:
            items.append(
                Evidence(
                    id=str(uuid4()),
                    path=path,
                    start_line=start,
                    end_line=start + len(selected) - 1,
                    text="\n".join(selected),
                ).model_dump()
            )
