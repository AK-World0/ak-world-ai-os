from app.core.config import Settings
from app.core.database import Base
from app.models import CompanyActionRequest, CoreCommunicationRequest, FinancePaymentRequest
from app.services.ai_gateway import SAFE_TASK_TYPES
from app.services.core_runtime import communication_boundary, company_boundary, finance_boundary
from app.services.job_runtime import SAFE_HANDLER_KEYS


def test_remaining_core_runtime_foundation_contract() -> None:
    assert {"core_communication_requests", "finance_records", "finance_payment_requests", "company_operating_cycles", "company_action_requests", "core_runtime_artifacts"} <= set(Base.metadata.tables)
    assert CoreCommunicationRequest.__table__.c.outbound_enabled.default.arg is False
    assert FinancePaymentRequest.__table__.c.execution_enabled.default.arg is False
    assert CompanyActionRequest.__table__.c.execution_enabled.default.arg is False
    assert {"text.customer_reply_draft", "text.finance_operating_summary", "text.company_operating_plan"} <= SAFE_TASK_TYPES
    assert {"communication.generate_reply_draft", "finance.generate_operating_summary", "company.generate_operating_plan"} <= SAFE_HANDLER_KEYS
    assert communication_boundary()["email_sent"] is False
    assert finance_boundary()["payment_captured"] is False
    assert company_boundary()["external_action_executed"] is False


def test_remaining_core_runtime_config_fails_closed() -> None:
    for kwargs in ({"customer_communication_outbound_enabled": True}, {"finance_payment_execution_enabled": True}, {"autonomous_company_external_actions_enabled": True}, {"customer_communication_ai_drafting_enabled": True, "customer_communication_runtime_enabled": False}, {"finance_ai_summary_enabled": True, "finance_runtime_enabled": False}, {"autonomous_company_ai_planning_enabled": True, "autonomous_company_runtime_enabled": False}):
        try:
            Settings(app_env="test", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)
