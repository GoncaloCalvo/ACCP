import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db._base import Base

if TYPE_CHECKING:
    from app.db.models.continuity_rule import AnalysisReport, ContinuityRule
    from app.db.models.document import Document
    from app.db.models.project import User


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_version_per_document"),
        UniqueConstraint("document_id", "sha256_hash", name="uq_document_hash"),
        Index("idx_docver_document", "document_id"),
        Index("idx_docver_status", "status"),
        Index("idx_docver_hash", "sha256_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # State machine: PENDING → EXTRACTING → VECTORIZING → READY | FAILED
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING", server_default="PENDING"
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    chroma_collection_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    document: Mapped["Document"] = relationship(
        "Document",
        foreign_keys="[DocumentVersion.document_id]",
        back_populates="versions",
    )
    uploaded_by_user: Mapped["User"] = relationship(
        "User",
        foreign_keys="[DocumentVersion.uploaded_by]",
        back_populates="uploaded_versions",
    )
    analysis_reports: Mapped[list["AnalysisReport"]] = relationship(
        "AnalysisReport",
        foreign_keys="[AnalysisReport.target_version_id]",
        back_populates="target_version",
    )
    sourced_rules: Mapped[list["ContinuityRule"]] = relationship(
        "ContinuityRule",
        foreign_keys="[ContinuityRule.source_version_id]",
        back_populates="source_version",
    )
