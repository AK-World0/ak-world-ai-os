from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CoreCapabilitiesRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    runtime_enabled: bool
    ai_enabled: bool
    external_execution_enabled: bool
    approval_required: bool = True


class CommunicationRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str
    reply_draft_id: str | None = None
    request_key: str = Field(min_length=1, max_length=180)
    channel: Literal["email", "chat", "sms", "whatsapp", "internal"] = "email"
    recipient: str = Field(default="", max_length=320)
    subject: str = Field(default="", max_length=300)
    body_text: str = Field(default="", max_length=20000)


class CommunicationRequestRead(BaseModel):
    id: str
    conversation_id: str
    reply_draft_id: str | None
    approval_request_id: str | None
    request_key: str
    channel: str
    recipient: str
    subject: str
    body_text: str
    status: str
    delivery_mode: str
    outbound_enabled: bool
    request_metadata: dict[str, Any]
    created_at: datetime


class FinanceRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_key: str = Field(min_length=1, max_length=180)
    record_type: Literal["invoice", "expense", "revenue", "credit", "refund", "adjustment"]
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=12000)
    currency: str = Field(default="USD", min_length=3, max_length=12)
    amount_microunits: int = Field(ge=0)
    linked_account_id: str | None = None
    data_classification: Literal["public", "internal"] = "internal"
    metadata: dict[str, Any] = Field(default_factory=dict)


class FinanceRecordRead(BaseModel):
    id: str
    record_key: str
    record_type: str
    title: str
    description: str
    currency: str
    amount_microunits: int
    status: str
    data_classification: str
    record_metadata: dict[str, Any]
    created_at: datetime


class FinanceSummaryGenerate(BaseModel):
    instruction: str = Field(default="Create a governed finance operating summary.", max_length=6000)
    idempotency_key: str | None = Field(default=None, max_length=180)


class PaymentRequestCreate(BaseModel):
    finance_record_id: str
    request_key: str = Field(min_length=1, max_length=180)
    provider: str = Field(default="manual", max_length=80)
    payment_action: Literal["collect", "pay", "refund", "credit"] = "collect"


class CompanyCycleCreate(BaseModel):
    cycle_key: str = Field(min_length=1, max_length=180)
    horizon: Literal["daily", "weekly", "monthly", "quarterly"] = "weekly"
    objective: str = Field(min_length=1, max_length=12000)
    data_classification: Literal["public", "internal"] = "internal"
    metadata: dict[str, Any] = Field(default_factory=dict)


class CompanyCycleRead(BaseModel):
    id: str
    cycle_key: str
    horizon: str
    objective: str
    status: str
    data_classification: str
    evidence_snapshot: dict[str, Any]
    operating_plan: dict[str, Any]
    ai_execution_id: str | None
    cycle_metadata: dict[str, Any]
    created_at: datetime


class CompanyPlanGenerate(BaseModel):
    instruction: str = Field(default="Create a governed cross-company operating plan.", max_length=6000)
    idempotency_key: str | None = Field(default=None, max_length=180)


class CompanyActionRequestCreate(BaseModel):
    operating_cycle_id: str
    request_key: str = Field(min_length=1, max_length=180)
    action_type: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=12000)
    risk_level: Literal["P1", "P2", "P3"] = "P2"


class CoreArtifactRead(BaseModel):
    id: str
    artifact_key: str
    artifact_type: str
    name: str
    content_type: str
    byte_size: int
    checksum: str
    status: str
    artifact_metadata: dict[str, Any]
    created_at: datetime
