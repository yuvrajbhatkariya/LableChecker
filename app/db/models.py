"""Relational + pgvector models for LabelCompliance."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.db.base import Base


class Source(Base):
    """Regulatory issuing authority or Gazette source."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    documents: Mapped[list[Document]] = relationship(back_populates="source")


class Document(Base):
    """Ingested Gazette / regulatory PDF keyed by SHA-256 hash."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    document_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    notification_number: Mapped[str | None] = mapped_column(String(128))
    notification_date: Mapped[str | None] = mapped_column(String(64))
    signatory: Mapped[str | None] = mapped_column(String(255))
    advt_number: Mapped[str | None] = mapped_column(String(128))
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    official_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    mirror_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    local_pdf_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    source: Mapped[Source | None] = relationship(back_populates="documents")
    clauses: Mapped[list[Clause]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class Clause(Base):
    """Parsed legal provision, schedule item, or table record."""

    __tablename__ = "clauses"
    __table_args__ = (
        UniqueConstraint("document_sha256", "seq", name="uq_clauses_doc_sha256_seq"),
        Index("ix_clauses_doc_sha256_cite", "document_sha256", "cite"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    level: Mapped[str] = mapped_column(String(32), nullable=False)
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    number: Mapped[str | None] = mapped_column(String(64))
    cite: Mapped[str] = mapped_column(String(128), nullable=False)
    parent_cite: Mapped[str | None] = mapped_column(String(128))
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="native_unreviewed"
    )
    source_review: Mapped[str | None] = mapped_column(String(128))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(settings.embedding_dim))

    document: Mapped[Document] = relationship(back_populates="clauses")
    assets: Mapped[list[ClauseAsset]] = relationship(
        back_populates="clause", cascade="all, delete-orphan"
    )
    obligations: Mapped[list[Obligation]] = relationship(back_populates="clause")
    actionable: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="None=untriaged, True=needs obligation, False=definition/procedure/penalty",
    )


class ClauseAsset(Base):
    """Extracted figure/symbol image linked to a clause."""

    __tablename__ = "clause_assets"
    __table_args__ = (
        UniqueConstraint("clause_id", "sha256", name="uq_clause_assets_clause_sha256"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clause_id: Mapped[int] = mapped_column(
        ForeignKey("clauses.id", ondelete="CASCADE"), nullable=False
    )
    page: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox: Mapped[list[float] | dict[str, Any] | None] = mapped_column(JSONB)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)

    clause: Mapped[Clause] = relationship(back_populates="assets")


class Obligation(Base):
    """Atomic deterministic compliance rule anchored to a verified Clause."""

    __tablename__ = "obligations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    clause_id: Mapped[int | None] = mapped_column(ForeignKey("clauses.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="mandatory_declaration")
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="error")
    evaluator_type: Mapped[str] = mapped_column(String(64), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    applicability: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    clause: Mapped[Clause | None] = relationship(back_populates="obligations")
    findings: Mapped[list[Finding]] = relationship(back_populates="obligation")
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="draft",
        server_default="draft",
        index=True,
        comment="draft | verified | retired",
    )
    supersedes_id: Mapped[int | None] = mapped_column(
        ForeignKey("obligations.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_doc_sha256: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )


class Inspection(Base):
    """A single multi-view label compliance inspection run."""

    __tablename__ = "inspections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_name: Mapped[str | None] = mapped_column(String(255))
    product_category: Mapped[str] = mapped_column(String(64), nullable=False, default="packaged_food")
    user_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    profile_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    overall_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    extracted_facts: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    image_metadata: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    findings: Mapped[list[Finding]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan"
    )


class Finding(Base):
    """Deterministic compliance evaluation outcome for one Obligation on an Inspection."""

    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspections.id", ondelete="CASCADE")
    )
    obligation_id: Mapped[int | None] = mapped_column(
        ForeignKey("obligations.id", ondelete="SET NULL")
    )
    clause_id: Mapped[int | None] = mapped_column(
        ForeignKey("clauses.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    observed_value: Mapped[str | None] = mapped_column(Text)
    expected_rule: Mapped[str | None] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    inspection: Mapped[Inspection | None] = relationship(back_populates="findings")
    obligation: Mapped[Obligation | None] = relationship(back_populates="findings")


class AuditLog(Base):
    """Immutable audit trail for clause verification and inspection runs."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(128))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

class User(Base):
    """Registered email account for authenticated mobile/web access."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="consumer")
    organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class UserHealthProfile(Base):
    """Editable consumer health, dietary, and allergen preferences for personalized advisories."""

    __tablename__ = "user_health_profiles"

    user_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    dietary_preference: Mapped[str] = mapped_column(
        String(32), nullable=False, default="any", server_default="any"
    )
    allergens: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    health_conditions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    custom_avoid_list: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    other_allergies: Mapped[str | None] = mapped_column(Text, nullable=True)
    other_health_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )