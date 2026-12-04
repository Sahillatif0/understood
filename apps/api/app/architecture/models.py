from uuid import UUID

from sqlalchemy import JSON, ForeignKey, ForeignKeyConstraint, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FileAnalysisCache(Base):
    __tablename__ = "file_analysis_cache"

    repository_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True
    )
    path: Mapped[str] = mapped_column(String(1024), primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    language: Mapped[str] = mapped_column(String(24), primary_key=True)
    analysis_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    document: Mapped[dict] = mapped_column(JSON)


class GraphNode(Base):
    __tablename__ = "graph_nodes"

    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(Text)
    path: Mapped[str | None] = mapped_column(Text)
    start_line: Mapped[int | None]
    end_line: Mapped[int | None]
    provenance: Mapped[str] = mapped_column(String(16))
    signature: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[str | None] = mapped_column(String(64))


class GraphEdge(Base):
    __tablename__ = "graph_edges"
    __table_args__ = (
        ForeignKeyConstraint(
            ["version_id", "source"],
            ["graph_nodes.version_id", "graph_nodes.id"],
            name="fk_graph_edge_source",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["version_id", "target"],
            ["graph_nodes.version_id", "graph_nodes.id"],
            name="fk_graph_edge_target",
            ondelete="CASCADE",
        ),
        Index("ix_graph_edges_version_source", "version_id", "source"),
        Index("ix_graph_edges_version_target", "version_id", "target"),
    )

    version_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(24))
    path: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int]
    end_line: Mapped[int]
    provenance: Mapped[str] = mapped_column(String(16))
