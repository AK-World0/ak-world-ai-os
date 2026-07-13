"""controlled worker runtime

Revision ID: c4d5e6f7a8b9
Revises: 8b6c7d9e0f12
"""
from alembic import op
import sqlalchemy as sa

revision = "c4d5e6f7a8b9"
down_revision = "8b6c7d9e0f12"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("job_runs") as batch:
        batch.add_column(sa.Column("handler_key", sa.String(length=140), nullable=False, server_default="internal.system_snapshot"))
        batch.add_column(sa.Column("queue_name", sa.String(length=80), nullable=False, server_default="default"))
        batch.add_column(sa.Column("idempotency_key", sa.String(length=180), nullable=True))
        batch.add_column(sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("approval_request_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("locked_by", sa.String(length=160), nullable=True))
        batch.add_column(sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("last_enqueued_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("result", sa.JSON(), nullable=False, server_default="{}"))
        batch.create_foreign_key("fk_job_runs_approval_request", "approval_requests", ["approval_request_id"], ["id"], ondelete="SET NULL")
        batch.create_unique_constraint("uq_job_runs_tenant_idempotency", ["tenant_id", "idempotency_key"])
        batch.create_index("ix_job_runs_handler_key", ["handler_key"])
        batch.create_index("ix_job_runs_queue_name", ["queue_name"])
        batch.create_index("ix_job_runs_idempotency_key", ["idempotency_key"])
        batch.create_index("ix_job_runs_approval_request_id", ["approval_request_id"])
        batch.create_index("ix_job_runs_locked_by", ["locked_by"])

    op.create_table(
        "job_run_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_run_id", sa.String(length=36), sa.ForeignKey("job_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("level", sa.String(length=24), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ["tenant_id", "job_run_id", "event_type", "level", "created_at"]:
        op.create_index(f"ix_job_run_events_{col}", "job_run_events", [col])

    op.create_table(
        "worker_heartbeats",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("worker_key", sa.String(length=160), nullable=False, unique=True),
        sa.Column("queue_name", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_job_id", sa.String(length=36), sa.ForeignKey("job_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("worker_metadata", sa.JSON(), nullable=False),
    )
    for col in ["worker_key", "queue_name", "status", "current_job_id", "last_seen_at"]:
        op.create_index(f"ix_worker_heartbeats_{col}", "worker_heartbeats", [col], unique=(col == "worker_key"))

    op.create_table(
        "job_schedules",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("schedule_key", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("handler_key", sa.String(length=140), nullable=False),
        sa.Column("queue_name", sa.String(length=80), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False),
        sa.Column("job_payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "schedule_key", name="uq_job_schedules_tenant_key"),
    )
    for col in ["tenant_id", "schedule_key", "handler_key", "queue_name", "enabled", "next_run_at", "created_at"]:
        op.create_index(f"ix_job_schedules_{col}", "job_schedules", [col])


def downgrade() -> None:
    op.drop_table("job_schedules")
    op.drop_table("worker_heartbeats")
    op.drop_table("job_run_events")
    with op.batch_alter_table("job_runs") as batch:
        batch.drop_constraint("uq_job_runs_tenant_idempotency", type_="unique")
        batch.drop_constraint("fk_job_runs_approval_request", type_="foreignkey")
        for col in ["result", "last_enqueued_at", "heartbeat_at", "locked_at", "locked_by", "approval_request_id", "requires_approval", "idempotency_key", "queue_name", "handler_key"]:
            batch.drop_column(col)
