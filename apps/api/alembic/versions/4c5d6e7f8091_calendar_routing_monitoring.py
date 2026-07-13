"""calendar routing and monitoring

Revision ID: 4c5d6e7f8091
Revises: 3b4c5d6e7f80
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
revision: str = "4c5d6e7f8091"
down_revision: Union[str, None] = "3b4c5d6e7f80"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table("integration_calendar_events", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("connection_id", sa.String(36), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False), sa.Column("external_event_id", sa.String(320), nullable=False), sa.Column("calendar_id", sa.String(320), nullable=False), sa.Column("title", sa.String(320), nullable=False), sa.Column("description", sa.Text(), nullable=False), sa.Column("location", sa.String(500), nullable=False), sa.Column("start_at", sa.DateTime(timezone=True), nullable=False), sa.Column("end_at", sa.DateTime(timezone=True), nullable=False), sa.Column("organizer_email", sa.String(320)), sa.Column("attendees", sa.JSON(), nullable=False), sa.Column("meeting_url", sa.String(1000)), sa.Column("provider_status", sa.String(40), nullable=False), sa.Column("visibility", sa.String(40), nullable=False), sa.Column("updated_at_provider", sa.DateTime(timezone=True)), sa.Column("event_metadata", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("connection_id", "external_event_id", name="uq_calendar_event_provider"))
    op.create_table("integration_routing_rules", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("rule_key", sa.String(160), nullable=False), sa.Column("name", sa.String(220), nullable=False), sa.Column("source_type", sa.String(40), nullable=False), sa.Column("destination", sa.String(60), nullable=False), sa.Column("priority", sa.Integer(), nullable=False), sa.Column("enabled", sa.Boolean(), nullable=False), sa.Column("conditions", sa.JSON(), nullable=False), sa.Column("action_mode", sa.String(40), nullable=False), sa.Column("requires_human_review", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("tenant_id", "rule_key", name="uq_integration_route_rule"))
    op.create_table("integration_route_decisions", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("rule_id", sa.String(36), sa.ForeignKey("integration_routing_rules.id", ondelete="SET NULL")), sa.Column("source_type", sa.String(40), nullable=False), sa.Column("source_record_id", sa.String(36), nullable=False), sa.Column("destination", sa.String(60), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("confidence", sa.Integer(), nullable=False), sa.Column("evidence", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))

def downgrade() -> None:
    op.drop_table("integration_route_decisions"); op.drop_table("integration_routing_rules"); op.drop_table("integration_calendar_events")
