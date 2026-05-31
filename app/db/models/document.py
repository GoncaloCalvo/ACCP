import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db._base import Base

if TYPE_CHECKING:
    from app.db.models.document_version import DocumentVersion
    from app.db.models.project import Project


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("idx_documents_project", "project_id"),
        Index("idx_documents_type", "document_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    # Allowed values: LORE | MECHANIC | CHARACTER | WORLD_STATE | OTHER
    document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # Circular FK to document_versions — emitted as ALTER TABLE after both tables exist.
    current_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "document_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_current_version",
            deferrable=True,
            initially="DEFERRED",
        ),
        nullable=True,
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

    project: Mapped["Project"] = relationship("Project", back_populates="documents")
    versions: Mapped[list["DocumentVersion"]] = relationship(
        "DocumentVersion",
        foreign_keys="[DocumentVersion.document_id]",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    # post_update avoids FK cycle during flush: sets current_version_id after version INSERT
    current_version: Mapped[Optional["DocumentVersion"]] = relationship(
        "DocumentVersion",
        foreign_keys="[Document.current_version_id]",
        post_update=True,
    )
