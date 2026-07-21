from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.core.config import get_settings
from app.models import (
    ApprovalRequest,
    CompanyActionRequest,
    CompanyOperatingCycle,
    CoreCommunicationRequest,
    CoreRuntimeArtifact,
    CustomerConversation,
    FinancePaymentRequest,
    FinanceRecord,
)
from app.schemas.core_runtime import (
    CommunicationRequestCreate,
    CommunicationRequestRead,
    CompanyActionRequestCreate,
    CompanyCycleCreate,
    CompanyCycleRead,
    CompanyPlanGenerate,
    CoreArtifactRead,
    CoreCapabilitiesRead,
    FinanceRecordCreate,
    FinanceRecordRead,
    FinanceSummaryGenerate,
    PaymentRequestCreate,
)
from app.services.audit import record_audit_event
from app.services.brain_storage import get_brain_storage
from app.services.core_runtime import (
    CoreRuntimeError,
    create_company_plan_job,
    create_finance_summary_job,
    ensure_communication_runtime_enabled,
    ensure_company_runtime_enabled,
    ensure_finance_runtime_enabled,
    validate_linked_account,
)

communication_router = APIRouter(prefix="/workspaces/{workspace}/communication", tags=["customer-communication-runtime"])
finance_router = APIRouter(prefix="/workspaces/{workspace}/finance-runtime", tags=["finance-runtime"])
company_router = APIRouter(prefix="/workspaces/{workspace}/company-runtime", tags=["autonomous-company-runtime"])
core_artifact_router = APIRouter(prefix="/workspaces/{workspace}/core-artifacts", tags=["core-runtime-artifacts"])


def _not_found(label: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{label} not found")


def _communication_read(item: CoreCommunicationRequest) -> CommunicationRequestRead:
    return CommunicationRequestRead(**{name: getattr(item, name) for name in CommunicationRequestRead.model_fields})


def _finance_read(item: FinanceRecord) -> FinanceRecordRead:
    return FinanceRecordRead(id=item.id, record_key=item.record_key, record_type=item.record_type, title=item.title, description=item.description, currency=item.currency, amount_microunits=item.amount_microunits, status=item.status, data_classification=item.data_classification, record_metadata=item.record_metadata or {}, created_at=item.created_at)


def _cycle_read(item: CompanyOperatingCycle) -> CompanyCycleRead:
    return CompanyCycleRead(id=item.id, cycle_key=item.cycle_key, horizon=item.horizon, objective=item.objective, status=item.status, data_classification=item.data_classification, evidence_snapshot=item.evidence_snapshot or {}, operating_plan=item.operating_plan or {}, ai_execution_id=item.ai_execution_id, cycle_metadata=item.cycle_metadata or {}, created_at=item.created_at)


@communication_router.get("/capabilities", response_model=CoreCapabilitiesRead)
def communication_capabilities(access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.view"))]) -> CoreCapabilitiesRead:
    settings = get_settings()
    return CoreCapabilitiesRead(runtime_enabled=settings.customer_communication_runtime_enabled, ai_enabled=settings.customer_communication_ai_drafting_enabled, external_execution_enabled=False)


@communication_router.get("/requests", response_model=list[CommunicationRequestRead])
def list_communication_requests(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.view"))]) -> list[CommunicationRequestRead]:
    ensure_communication_runtime_enabled()
    items = db.scalars(select(CoreCommunicationRequest).where(CoreCommunicationRequest.tenant_id == access.tenant.id).order_by(CoreCommunicationRequest.created_at.desc())).all()
    return [_communication_read(item) for item in items]


@communication_router.post("/requests", response_model=CommunicationRequestRead)
def create_communication_request(payload: CommunicationRequestCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> CommunicationRequestRead:
    ensure_communication_runtime_enabled()
    conversation = db.scalar(select(CustomerConversation).where(CustomerConversation.id == payload.conversation_id, CustomerConversation.tenant_id == access.tenant.id))
    if conversation is None:
        raise _not_found("Conversation")
    if db.scalar(select(CoreCommunicationRequest.id).where(CoreCommunicationRequest.tenant_id == access.tenant.id, CoreCommunicationRequest.request_key == payload.request_key)):
        raise HTTPException(status_code=409, detail="Communication request key already exists")
    approval = ApprovalRequest(tenant_id=access.tenant.id, requested_by_user_id=access.user.id, requested_by_agent_id=None, action_type="communication.delivery.request", risk_level="P2", status="pending", title=f"Approve {payload.channel} communication", summary="Approval intent only; no outbound delivery handler exists.", evidence={"conversation_id": conversation.id, "channel": payload.channel, "outbound_enabled": False}, required_permission="approvals.manage")
    db.add(approval); db.flush()
    item = CoreCommunicationRequest(tenant_id=access.tenant.id, conversation_id=conversation.id, reply_draft_id=payload.reply_draft_id, requested_by_user_id=access.user.id, approval_request_id=approval.id, request_key=payload.request_key, channel=payload.channel, recipient=payload.recipient, subject=payload.subject, body_text=payload.body_text, status="waiting_approval", delivery_mode="approval_only", outbound_enabled=False, request_metadata={"delivery_execution_available": False, "connector_credentials_accessed": False, "external_delivery_performed": False})
    db.add(item); db.flush()
    record_audit_event(db, tenant_id=access.tenant.id, actor_user_id=access.user.id, action="communication.delivery_request.created", resource_type="core_communication_request", resource_id=item.id, metadata={"approval_request_id": approval.id, "outbound_enabled": False})
    db.commit(); db.refresh(item)
    return _communication_read(item)


@finance_router.get("/capabilities", response_model=CoreCapabilitiesRead)
def finance_capabilities(access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))]) -> CoreCapabilitiesRead:
    settings = get_settings()
    return CoreCapabilitiesRead(runtime_enabled=settings.finance_runtime_enabled, ai_enabled=settings.finance_ai_summary_enabled, external_execution_enabled=False)


@finance_router.get("/records", response_model=list[FinanceRecordRead])
def list_finance_records(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))]) -> list[FinanceRecordRead]:
    ensure_finance_runtime_enabled()
    return [_finance_read(item) for item in db.scalars(select(FinanceRecord).where(FinanceRecord.tenant_id == access.tenant.id).order_by(FinanceRecord.created_at.desc())).all()]


@finance_router.post("/records", response_model=FinanceRecordRead)
def create_finance_record(payload: FinanceRecordCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))]) -> FinanceRecordRead:
    ensure_finance_runtime_enabled()
    validate_linked_account(db, tenant_id=access.tenant.id, account_id=payload.linked_account_id)
    if db.scalar(select(FinanceRecord.id).where(FinanceRecord.tenant_id == access.tenant.id, FinanceRecord.record_key == payload.record_key)):
        raise HTTPException(status_code=409, detail="Finance record key already exists")
    item = FinanceRecord(tenant_id=access.tenant.id, created_by_user_id=access.user.id, linked_account_id=payload.linked_account_id, record_key=payload.record_key, record_type=payload.record_type, title=payload.title, description=payload.description, currency=payload.currency.upper(), amount_microunits=payload.amount_microunits, status="draft", data_classification=payload.data_classification, record_metadata={**payload.metadata, "external_financial_actions": False})
    db.add(item); db.commit(); db.refresh(item)
    return _finance_read(item)


@finance_router.post("/records/{record_id}/generate")
def generate_finance_record_summary(record_id: str, payload: FinanceSummaryGenerate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))]) -> dict:
    record = db.scalar(select(FinanceRecord).where(FinanceRecord.id == record_id, FinanceRecord.tenant_id == access.tenant.id))
    if record is None:
        raise _not_found("Finance record")
    try:
        job = create_finance_summary_job(db, record=record, actor_user_id=access.user.id, instruction=payload.instruction, idempotency_key=payload.idempotency_key)
    except CoreRuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit(); db.refresh(job)
    return {"job_id": job.id, "status": job.status, "external_financial_action": False}


@finance_router.post("/payment-requests")
def create_payment_request(payload: PaymentRequestCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))]) -> dict:
    ensure_finance_runtime_enabled()
    record = db.scalar(select(FinanceRecord).where(FinanceRecord.id == payload.finance_record_id, FinanceRecord.tenant_id == access.tenant.id))
    if record is None:
        raise _not_found("Finance record")
    approval = ApprovalRequest(tenant_id=access.tenant.id, requested_by_user_id=access.user.id, requested_by_agent_id=None, action_type="finance.payment.request", risk_level="P3", status="pending", title=f"Approve finance action: {record.title}", summary="Approval intent only; no payment execution handler exists.", evidence={"finance_record_id": record.id, "payment_action": payload.payment_action, "execution_enabled": False}, required_permission="approvals.manage")
    db.add(approval); db.flush()
    item = FinancePaymentRequest(tenant_id=access.tenant.id, finance_record_id=record.id, requested_by_user_id=access.user.id, approval_request_id=approval.id, request_key=payload.request_key, provider=payload.provider, payment_action=payload.payment_action, amount_microunits=record.amount_microunits, currency=record.currency, status="waiting_approval", execution_mode="approval_only", execution_enabled=False, request_metadata={"payment_execution_available": False, "provider_credentials_accessed": False})
    db.add(item); db.commit(); db.refresh(item)
    return {"id": item.id, "approval_request_id": approval.id, "status": item.status, "execution_enabled": item.execution_enabled}


@company_router.get("/capabilities", response_model=CoreCapabilitiesRead)
def company_capabilities(access: Annotated[WorkspaceAccess, Depends(require_permission("agents.view"))]) -> CoreCapabilitiesRead:
    settings = get_settings()
    return CoreCapabilitiesRead(runtime_enabled=settings.autonomous_company_runtime_enabled, ai_enabled=settings.autonomous_company_ai_planning_enabled, external_execution_enabled=False)


@company_router.get("/cycles", response_model=list[CompanyCycleRead])
def list_company_cycles(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("agents.view"))]) -> list[CompanyCycleRead]:
    ensure_company_runtime_enabled()
    return [_cycle_read(item) for item in db.scalars(select(CompanyOperatingCycle).where(CompanyOperatingCycle.tenant_id == access.tenant.id).order_by(CompanyOperatingCycle.created_at.desc())).all()]


@company_router.post("/cycles", response_model=CompanyCycleRead)
def create_company_cycle(payload: CompanyCycleCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("agents.manage"))]) -> CompanyCycleRead:
    ensure_company_runtime_enabled()
    if db.scalar(select(CompanyOperatingCycle.id).where(CompanyOperatingCycle.tenant_id == access.tenant.id, CompanyOperatingCycle.cycle_key == payload.cycle_key)):
        raise HTTPException(status_code=409, detail="Operating cycle key already exists")
    item = CompanyOperatingCycle(tenant_id=access.tenant.id, created_by_user_id=access.user.id, cycle_key=payload.cycle_key, horizon=payload.horizon, objective=payload.objective, status="draft", data_classification=payload.data_classification, cycle_metadata={**payload.metadata, "external_actions": False})
    db.add(item); db.commit(); db.refresh(item)
    return _cycle_read(item)


@company_router.post("/cycles/{cycle_id}/generate")
def generate_company_cycle(cycle_id: str, payload: CompanyPlanGenerate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("agents.manage"))]) -> dict:
    cycle = db.scalar(select(CompanyOperatingCycle).where(CompanyOperatingCycle.id == cycle_id, CompanyOperatingCycle.tenant_id == access.tenant.id))
    if cycle is None:
        raise _not_found("Operating cycle")
    try:
        job = create_company_plan_job(db, cycle=cycle, actor_user_id=access.user.id, instruction=payload.instruction, idempotency_key=payload.idempotency_key)
    except CoreRuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit(); db.refresh(job)
    return {"job_id": job.id, "status": job.status, "external_actions": False}


@company_router.post("/action-requests")
def create_company_action_request(payload: CompanyActionRequestCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("agents.manage"))]) -> dict:
    ensure_company_runtime_enabled()
    cycle = db.scalar(select(CompanyOperatingCycle).where(CompanyOperatingCycle.id == payload.operating_cycle_id, CompanyOperatingCycle.tenant_id == access.tenant.id))
    if cycle is None:
        raise _not_found("Operating cycle")
    approval = ApprovalRequest(tenant_id=access.tenant.id, requested_by_user_id=access.user.id, requested_by_agent_id=None, action_type="company.external_action.request", risk_level=payload.risk_level, status="pending", title=payload.title, summary="Approval intent only; autonomous external execution is unavailable.", evidence={"operating_cycle_id": cycle.id, "action_type": payload.action_type, "execution_enabled": False}, required_permission="approvals.manage")
    db.add(approval); db.flush()
    item = CompanyActionRequest(tenant_id=access.tenant.id, operating_cycle_id=cycle.id, requested_by_user_id=access.user.id, approval_request_id=approval.id, request_key=payload.request_key, action_type=payload.action_type, title=payload.title, description=payload.description, risk_level=payload.risk_level, status="waiting_approval", execution_mode="approval_only", execution_enabled=False, request_metadata={"execution_available": False, "external_actions": False})
    db.add(item); db.commit(); db.refresh(item)
    return {"id": item.id, "approval_request_id": approval.id, "status": item.status, "execution_enabled": item.execution_enabled}


@core_artifact_router.get("", response_model=list[CoreArtifactRead])
def list_core_artifacts(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("audit.view"))]) -> list[CoreArtifactRead]:
    items = db.scalars(select(CoreRuntimeArtifact).where(CoreRuntimeArtifact.tenant_id == access.tenant.id).order_by(CoreRuntimeArtifact.created_at.desc())).all()
    return [CoreArtifactRead(**{name: getattr(item, name) for name in CoreArtifactRead.model_fields}) for item in items]


@core_artifact_router.get("/{artifact_id}/download")
def download_core_artifact(artifact_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("audit.view"))]):
    item = db.scalar(select(CoreRuntimeArtifact).where(CoreRuntimeArtifact.id == artifact_id, CoreRuntimeArtifact.tenant_id == access.tenant.id, CoreRuntimeArtifact.status == "ready"))
    if item is None:
        raise _not_found("Artifact")
    payload = get_brain_storage().get_bytes(item.storage_path)
    from fastapi.responses import Response
    return Response(content=payload, media_type=item.content_type, headers={"Content-Disposition": f'attachment; filename="{item.name}"', "X-Content-SHA256": item.checksum})
