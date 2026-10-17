import asyncio
import uuid
from typing import Annotated, Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import CurrentUserId, DbSession
from app.db.models.continuity_rule import ContinuityRule
from app.db.models.project import Project
from app.schemas.rule import (
    ALLOWED_RULE_TYPES,
    RuleCreate,
    RuleListResponse,
    RuleResponse,
    RuleUpdate,
)
from app.services.vectorization_service import VectorizationService

# Rules are nested under their owning project so every path carries the
# tenant boundary (project_id) explicitly.
router = APIRouter(prefix="/projects/{project_id}/rules", tags=["rules"])

# Constructed once; the underlying ChromaDB HttpClient connects lazily on first
# use, so importing this module never touches the network (mirrors the analysis
# and documents routers).
_vectorization_svc = VectorizationService()


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _assert_project_owned(
    project_id: uuid.UUID, user_id: uuid.UUID, db: DbSession
) -> None:
    """Verify the project exists AND belongs to the caller.

    Returns 404 (not 403) for both the missing-project and wrong-owner cases so
    we never disclose the existence of another tenant's project — the same
    non-enumerable policy the projects/analysis routers use.
    """
    owned = await db.execute(
        select(Project.id).where(
            Project.id == project_id, Project.owner_id == user_id
        )
    )
    if owned.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )


async def _index_rule(rule: ContinuityRule) -> str:
    """Push the rule's current payload into the tenant-isolated ChromaDB
    collection (``rules_{project_id}``) and return the chroma chunk id.

    VectorizationService.index_continuity_rule is synchronous (blocking Gemini
    embedding + ChromaDB upsert), so it runs in a worker thread to avoid
    stalling the event loop on the request path.
    """
    return await asyncio.to_thread(
        _vectorization_svc.index_continuity_rule,
        rule_id=rule.id,
        project_id=rule.project_id,
        rule_text=rule.rule_text,
        rule_key=rule.rule_key,
        rule_type=rule.rule_type,
    )


def _validate_rule_type(rule_type: str) -> None:
    if rule_type not in ALLOWED_RULE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Invalid rule_type '{rule_type}'. "
                f"Allowed: {', '.join(sorted(ALLOWED_RULE_TYPES))}."
            ),
        )


# ── POST /projects/{project_id}/rules ─────────────────────────────────────────


@router.post("", response_model=RuleResponse, status_code=201)
async def create_rule(
    project_id: uuid.UUID,
    body: RuleCreate,
    db: DbSession,
    user_id: CurrentUserId,
) -> ContinuityRule:
    await _assert_project_owned(project_id, user_id, db)
    _validate_rule_type(body.rule_type)

    rule = ContinuityRule(
        project_id=project_id,
        source_version_id=body.source_version_id,
        rule_type=body.rule_type,
        rule_key=body.rule_key,
        rule_text=body.rule_text,
        priority=body.priority,
        metadata_=body.metadata,
    )
    db.add(rule)

    # Flush first so the unique (project_id, rule_key) constraint surfaces as a
    # 409 *before* we spend a Gemini embedding call on a doomed insert.
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A rule with that rule_key already exists in this project.",
        )

    # Vector hook: index the new rule so it is immediately retrievable by future
    # semantic analysis runs.
    rule.chroma_chunk_id = await _index_rule(rule)

    await db.commit()
    await db.refresh(rule)
    return rule


# ── GET /projects/{project_id}/rules ──────────────────────────────────────────


@router.get("", response_model=RuleListResponse)
async def list_rules(
    project_id: uuid.UUID,
    db: DbSession,
    user_id: CurrentUserId,
    rule_type: Annotated[Optional[str], Query()] = None,
    is_active: Annotated[Optional[bool], Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> RuleListResponse:
    await _assert_project_owned(project_id, user_id, db)

    filters = [ContinuityRule.project_id == project_id]
    if rule_type is not None:
        filters.append(ContinuityRule.rule_type == rule_type)
    if is_active is not None:
        filters.append(ContinuityRule.is_active.is_(is_active))

    total = (
        await db.execute(
            select(func.count()).select_from(ContinuityRule).where(*filters)
        )
    ).scalar_one()

    rows = (
        await db.execute(
            select(ContinuityRule)
            .where(*filters)
            .order_by(ContinuityRule.priority.desc(), ContinuityRule.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return RuleListResponse(
        items=[RuleResponse.model_validate(r) for r in rows], total=total
    )


# ── GET /projects/{project_id}/rules/{rule_id} ────────────────────────────────


@router.get("/{rule_id}", response_model=RuleResponse)
async def get_rule(
    project_id: uuid.UUID,
    rule_id: uuid.UUID,
    db: DbSession,
    user_id: CurrentUserId,
) -> ContinuityRule:
    await _assert_project_owned(project_id, user_id, db)
    rule = await _fetch_owned_rule(project_id, rule_id, db)
    return rule


# ── PUT|PATCH /projects/{project_id}/rules/{rule_id} ──────────────────────────
# Both verbs map to the same partial-update handler: PATCH is the contract in the
# MDD (§4.4) and README; PUT is what the SPA's ruleService.update already calls.
# The body is partial (model_dump(exclude_unset)) so the semantics match PATCH
# regardless of which verb the client uses.


@router.put("/{rule_id}", response_model=RuleResponse)
@router.patch("/{rule_id}", response_model=RuleResponse)
async def update_rule(
    project_id: uuid.UUID,
    rule_id: uuid.UUID,
    body: RuleUpdate,
    db: DbSession,
    user_id: CurrentUserId,
) -> ContinuityRule:
    await _assert_project_owned(project_id, user_id, db)
    rule = await _fetch_owned_rule(project_id, rule_id, db)

    updates = body.model_dump(exclude_unset=True)
    if "rule_type" in updates:
        _validate_rule_type(updates["rule_type"])

    for field, value in updates.items():
        # metadata maps to the metadata_ ORM attribute (renamed to dodge
        # SQLAlchemy's reserved .metadata).
        setattr(rule, "metadata_" if field == "metadata" else field, value)

    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A rule with that rule_key already exists in this project.",
        )

    # Vector hook: re-index so the updated payload replaces the stale vector in
    # the tenant's rules collection (upsert keyed on rule_{id}).
    rule.chroma_chunk_id = await _index_rule(rule)

    await db.commit()
    await db.refresh(rule)
    return rule


# ── DELETE /projects/{project_id}/rules/{rule_id} ─────────────────────────────


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(
    project_id: uuid.UUID,
    rule_id: uuid.UUID,
    db: DbSession,
    user_id: CurrentUserId,
) -> None:
    await _assert_project_owned(project_id, user_id, db)
    rule = await _fetch_owned_rule(project_id, rule_id, db)
    # Read BEFORE db.delete: post-delete ORM attribute access hits an expired
    # instance (MissingGreenlet in async).
    chunk_id = rule.chroma_chunk_id
    # Purge the vector first (best-effort, off the event loop), mirroring
    # delete_document. An orphaned vector keeps winning top_k slots in retrieval
    # while the DB re-load drops it, shrinking the rule set the LLM sees.
    if chunk_id is not None:
        await asyncio.to_thread(
            _vectorization_svc.delete_continuity_rule_index, project_id, chunk_id
        )
    await db.delete(rule)
    await db.commit()


# ── Shared rule lookup ────────────────────────────────────────────────────────


async def _fetch_owned_rule(
    project_id: uuid.UUID, rule_id: uuid.UUID, db: DbSession
) -> ContinuityRule:
    """Fetch a rule constrained to the (already ownership-verified) project.

    The project_id predicate is the second tenant gate: even with a valid rule
    UUID, a rule belonging to a different project of the same owner — or any
    other tenant — resolves to 404.
    """
    result = await db.execute(
        select(ContinuityRule).where(
            ContinuityRule.id == rule_id,
            ContinuityRule.project_id == project_id,
        )
    )
    rule = result.scalar_one_or_none()
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found.",
        )
    return rule
