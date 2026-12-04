from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EvidenceItem(BaseModel):
    id: str
    repository_id: UUID
    version_id: UUID
    commit_sha: str
    path: str
    start_line: int
    end_line: int
    content: str
    content_hash: str
    symbol_name: str | None = None
    evidence_type: Literal["source", "test", "configuration", "manifest", "documentation"]
    retrieval_reason: str
    partial: bool = False


class EvidenceAspect(BaseModel):
    id: str
    description: str
    kind: Literal["implementation", "success_path", "failure_path"]
    evidence_ids: list[str]


class EvidencePackage(BaseModel):
    task_type: str
    repository_id: UUID
    version_id: UUID
    target: str
    repository_summary: dict
    evidence: list[EvidenceItem]
    aspects: list[EvidenceAspect] = Field(default_factory=list)
    relationships: list[dict]
    missing_evidence: list[str]
    estimated_input_tokens: int
    evidence_hash: str
    diagnostics: dict = Field(default_factory=dict)


class GroundedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(min_length=1, max_length=8)
    support: Literal["direct", "inferred", "uncertain"]
