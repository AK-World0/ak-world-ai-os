from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import PromptTemplate
from app.schemas.prompt_templates import PromptTemplateCreate, PromptTemplateRead, PromptTemplateUpdate
from app.services.audit import record_audit_event

router = APIRouter(prefix="/workspaces/{workspace}/prompt-templates", tags=["prompt-templates"])


def serialize_prompt_template(item: PromptTemplate) -> PromptTemplateRead:
    return PromptTemplateRead(
        id=item.id, template_key=item.template_key, title=item.title, description=item.description,
        category=item.category, industry=item.industry, difficulty=item.difficulty,
        variables=list(item.variables or []), prompt=item.prompt, access_tier=item.access_tier,
        is_builtin=item.is_builtin, is_active=item.is_active, created_by_user_id=item.created_by_user_id,
        metadata=dict(item.prompt_metadata or {}), created_at=item.created_at, updated_at=item.updated_at,
    )


@router.get("", response_model=list[PromptTemplateRead])
def list_prompt_templates(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("prompts.view"))]) -> list[PromptTemplateRead]:
    items = db.scalars(
        select(PromptTemplate)
        .where(PromptTemplate.tenant_id == access.membership.tenant_id, PromptTemplate.is_active.is_(True))
        .order_by(PromptTemplate.is_builtin.desc(), PromptTemplate.updated_at.desc())
    ).all()
    return [serialize_prompt_template(item) for item in items]


@router.post("", response_model=PromptTemplateRead, status_code=status.HTTP_201_CREATED)
def create_prompt_template(payload: PromptTemplateCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("prompts.manage"))]) -> PromptTemplateRead:
    tenant_id = access.membership.tenant_id
    existing = db.scalar(select(PromptTemplate).where(PromptTemplate.tenant_id == tenant_id, PromptTemplate.template_key == payload.template_key))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Prompt template key already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = PromptTemplate(tenant_id=tenant_id, created_by_user_id=access.user.id, is_builtin=False, is_active=True, prompt_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(db, tenant_id=tenant_id, actor_user_id=access.user.id, action="prompt_template.created", resource_type="prompt_template", resource_id=item.id, metadata={"template_key": item.template_key, "category": item.category, "is_builtin": False})
    db.commit()
    db.refresh(item)
    return serialize_prompt_template(item)


@router.patch("/{template_id}", response_model=PromptTemplateRead)
def update_prompt_template(template_id: str, payload: PromptTemplateUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("prompts.manage"))]) -> PromptTemplateRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(PromptTemplate).where(PromptTemplate.id == template_id, PromptTemplate.tenant_id == tenant_id, PromptTemplate.is_active.is_(True)))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found")
    if item.is_builtin:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Built-in prompt templates are read-only; create a custom template to modify content")
    changes = payload.model_dump(exclude_unset=True)
    if "metadata" in changes:
        item.prompt_metadata = changes.pop("metadata")
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(db, tenant_id=tenant_id, actor_user_id=access.user.id, action="prompt_template.updated", resource_type="prompt_template", resource_id=item.id, metadata={"fields": sorted(payload.model_fields_set), "template_key": item.template_key})
    db.commit()
    db.refresh(item)
    return serialize_prompt_template(item)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt_template(template_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("prompts.manage"))]) -> Response:
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(PromptTemplate).where(PromptTemplate.id == template_id, PromptTemplate.tenant_id == tenant_id, PromptTemplate.is_active.is_(True)))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found")
    if item.is_builtin:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Built-in prompt templates cannot be deleted")
    item.is_active = False
    record_audit_event(db, tenant_id=tenant_id, actor_user_id=access.user.id, action="prompt_template.deleted", resource_type="prompt_template", resource_id=item.id, metadata={"template_key": item.template_key, "soft_delete": True})
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
