from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Concept(Base):
    __tablename__ = "concepts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), server_default="[]"
    )


class ConceptPrerequisite(Base):
    __tablename__ = "concept_prerequisites"

    concept_id: Mapped[str] = mapped_column(
        ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True
    )
    prerequisite_id: Mapped[str] = mapped_column(
        ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True
    )


class ConceptEvidence(Base):
    __tablename__ = "concept_evidence"
    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "concept_id",
            "path",
            "start_line",
            "end_line",
            name="uq_concept_evidence_location",
        ),
        ForeignKeyConstraint(
            ["version_id", "symbol_id"],
            ["graph_nodes.version_id", "graph_nodes.id"],
            name="fk_concept_evidence_symbol",
            ondelete="CASCADE",
        ),
        Index("ix_concept_evidence_version_concept", "version_id", "concept_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE")
    )
    concept_id: Mapped[str] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int]
    end_line: Mapped[int]
    explanation: Mapped[str] = mapped_column(Text)
    detection_method: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[str] = mapped_column(String(16))
    symbol_id: Mapped[str | None] = mapped_column(String(64))


class LearningEvent(Base):
    """Contextual learning history scoped to an indexed version and canonical concept."""

    __tablename__ = "learning_events"
    __table_args__ = (
        Index("ix_learning_events_version_concept", "version_id", "concept_id"),
        Index(
            "uq_learning_explored",
            "version_id",
            "concept_id",
            unique=True,
            postgresql_where=text("kind = 'explored'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE")
    )
    concept_id: Mapped[str] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))
    details: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
