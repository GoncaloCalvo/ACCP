import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

# Allowed values for ContinuityRule.rule_type (MDD Section 3.5).
ALLOWED_RULE_TYPES = {"WORLD_STATE", "CHARACTER_TRAIT", "FACTION_BELIEF", "MECHANIC"}


class RuleCreate(BaseModel):
    rule_type: str
    rule_key: str = Field(min_length=1, max_length=255)
    rule_text: str = Field(min_length=1)
    priority: int = Field(default=50, ge=1, le=100)
    source_version_id: Optional[uuid.UUID] = None
    metadata: dict[str, Any] = {}


class RuleUpdate(BaseModel):
    """Full update payload for PUT. Every field is optional; only the fields
    supplied in the request body are applied (the rest keep their stored value)."""

    rule_type: Optional[str] = None
    rule_key: Optional[str] = Field(default=None, min_length=1, max_length=255)
    rule_text: Optional[str] = Field(default=None, min_length=1)
    priority: Optional[int] = Field(default=None, ge=1, le=100)
    is_active: Optional[bool] = None
    metadata: Optional[dict[str, Any]] = None


class RuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    source_version_id: Optional[uuid.UUID]
    rule_type: str
    rule_key: str
    rule_text: str
    is_active: bool
    priority: int
    chroma_chunk_id: Optional[str]
    created_at: datetime
    updated_at: datetime


class RuleListResponse(BaseModel):
    items: list[RuleResponse]
    total: int
