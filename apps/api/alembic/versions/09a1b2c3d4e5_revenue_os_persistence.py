"""Revenue OS persistence: intelligence, leads, CRM pipeline and governed sales work

Revision ID: 09a1b2c3d4e5
Revises: f8a9b0c1d2e3
"""
from alembic import op
import sqlalchemy as sa

revision = "09a1b2c3d4e5"
down_revision = "f8a9b0c1d2e3"
branch_labels = None
depends_on = None


def _index(table: str, column: str) -> None:
    op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    op.create_table(
        "revenue_accounts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_key", sa.String(length=120), nullable=False),
        sa.Column("duplicate_key", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("domain", sa.String(length=220), nullable=True),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("industry", sa.String(length=160), nullable=False),
        sa.Column("country", sa.String(length=120), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("employee_band", sa.String(length=80), nullable=False),
        sa.Column("source", sa.String(length=160), nullable=False),
        sa.Column("lifecycle_status", sa.String(length=40), nullable=False),
        sa.Column("account_health", sa.String(length=40), nullable=False),
        sa.Column("icp_score", sa.Integer(), nullable=False),
        sa.Column("owner_type", sa.String(length=32), nullable=False),
        sa.Column("owner_id", sa.String(length=120), nullable=True),
        sa.Column("account_metadata", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "account_key", name="uq_revenue_account_tenant_key"),
        sa.UniqueConstraint("tenant_id", "duplicate_key", name="uq_revenue_account_duplicate"),
    )
    for column in ["tenant_id", "name", "domain", "country", "lifecycle_status", "account_health", "icp_score", "owner_id", "is_active", "created_at"]:
        _index("revenue_accounts", column)

    op.create_table(
        "revenue_contacts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_key", sa.String(length=120), nullable=False),
        sa.Column("duplicate_key", sa.String(length=360), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("job_title", sa.String(length=180), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=80), nullable=True),
        sa.Column("relationship_role", sa.String(length=80), nullable=False),
        sa.Column("verification_status", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=160), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("contact_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "contact_key", name="uq_revenue_contact_tenant_key"),
        sa.UniqueConstraint("tenant_id", "duplicate_key", name="uq_revenue_contact_duplicate"),
    )
    for column in ["tenant_id", "account_id", "full_name", "email", "verification_status", "created_at"]:
        _index("revenue_contacts", column)

    op.create_table(
        "revenue_leads",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", sa.String(length=36), sa.ForeignKey("revenue_contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_key", sa.String(length=140), nullable=False),
        sa.Column("duplicate_fingerprint", sa.String(length=360), nullable=False),
        sa.Column("company_name", sa.String(length=220), nullable=False),
        sa.Column("domain", sa.String(length=220), nullable=True),
        sa.Column("market", sa.String(length=160), nullable=False),
        sa.Column("source", sa.String(length=160), nullable=False),
        sa.Column("source_url", sa.String(length=800), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("fit_score", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("buying_signals", sa.JSON(), nullable=False),
        sa.Column("qualification_summary", sa.Text(), nullable=False),
        sa.Column("qualification_evidence", sa.JSON(), nullable=False),
        sa.Column("duplicate_status", sa.String(length=40), nullable=False),
        sa.Column("owner_type", sa.String(length=32), nullable=False),
        sa.Column("owner_id", sa.String(length=120), nullable=True),
        sa.Column("next_action", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lead_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "lead_key", name="uq_revenue_lead_tenant_key"),
        sa.UniqueConstraint("tenant_id", "duplicate_fingerprint", name="uq_revenue_lead_duplicate"),
    )
    for column in ["tenant_id", "account_id", "contact_id", "company_name", "domain", "market", "status", "fit_score", "duplicate_status", "owner_id", "due_at", "created_at"]:
        _index("revenue_leads", column)

    op.create_table(
        "revenue_opportunities",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("primary_contact_id", sa.String(length=36), sa.ForeignKey("revenue_contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_lead_id", sa.String(length=36), sa.ForeignKey("revenue_leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("opportunity_key", sa.String(length=140), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("value_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("probability", sa.Integer(), nullable=False),
        sa.Column("service_scope", sa.JSON(), nullable=False),
        sa.Column("owner_type", sa.String(length=32), nullable=False),
        sa.Column("owner_id", sa.String(length=120), nullable=True),
        sa.Column("next_action", sa.Text(), nullable=False),
        sa.Column("expected_close_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("loss_reason", sa.Text(), nullable=False),
        sa.Column("opportunity_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "opportunity_key", name="uq_revenue_opportunity_tenant_key"),
    )
    for column in ["tenant_id", "account_id", "primary_contact_id", "source_lead_id", "stage", "owner_id", "expected_close_at", "closed_at", "created_at"]:
        _index("revenue_opportunities", column)

    op.create_table(
        "revenue_signals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("signal_key", sa.String(length=140), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("revenue_leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("signal_type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("market", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("source_label", sa.String(length=180), nullable=False),
        sa.Column("source_url", sa.String(length=800), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("signal_metadata", sa.JSON(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "signal_key", name="uq_revenue_signal_tenant_key"),
    )
    for column in ["tenant_id", "account_id", "lead_id", "signal_type", "market", "score", "status", "detected_at"]:
        _index("revenue_signals", column)

    op.create_table(
        "revenue_activities",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", sa.String(length=36), sa.ForeignKey("revenue_contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("revenue_leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("activity_type", sa.String(length=80), nullable=False),
        sa.Column("channel", sa.String(length=80), nullable=False),
        sa.Column("direction", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=240), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("actor_type", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.String(length=120), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_id", sa.String(length=220), nullable=True),
        sa.Column("activity_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ["tenant_id", "account_id", "contact_id", "lead_id", "opportunity_id", "activity_type", "channel", "status", "actor_id", "due_at", "external_id", "created_at"]:
        _index("revenue_activities", column)

    op.create_table(
        "revenue_followups",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", sa.String(length=36), sa.ForeignKey("revenue_contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("purpose", sa.String(length=240), nullable=False),
        sa.Column("owner_type", sa.String(length=32), nullable=False),
        sa.Column("owner_id", sa.String(length=120), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("followup_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ["tenant_id", "account_id", "contact_id", "opportunity_id", "status", "owner_id", "scheduled_at", "created_at"]:
        _index("revenue_followups", column)

    op.create_table(
        "revenue_meetings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("meeting_key", sa.String(length=140), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attendees", sa.JSON(), nullable=False),
        sa.Column("agenda", sa.Text(), nullable=False),
        sa.Column("prep_brief", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("follow_up_summary", sa.Text(), nullable=False),
        sa.Column("meeting_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "meeting_key", name="uq_revenue_meeting_tenant_key"),
    )
    for column in ["tenant_id", "account_id", "opportunity_id", "status", "starts_at", "created_at"]:
        _index("revenue_meetings", column)

    op.create_table(
        "revenue_proposals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("revenue_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approval_request_id", sa.String(length=36), sa.ForeignKey("approval_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("proposal_number", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("value_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("executive_summary", sa.Text(), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proposal_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "proposal_number", name="uq_revenue_proposal_number"),
    )
    for column in ["tenant_id", "account_id", "opportunity_id", "approval_request_id", "status", "valid_until", "created_at"]:
        _index("revenue_proposals", column)


def downgrade() -> None:
    op.drop_table("revenue_proposals")
    op.drop_table("revenue_meetings")
    op.drop_table("revenue_followups")
    op.drop_table("revenue_activities")
    op.drop_table("revenue_signals")
    op.drop_table("revenue_opportunities")
    op.drop_table("revenue_leads")
    op.drop_table("revenue_contacts")
    op.drop_table("revenue_accounts")
