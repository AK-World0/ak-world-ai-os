"""executive companion device foundation

Revision ID: dc6cd4e5eba4
Revises: b6c7d8e9f0a1
Create Date: 2026-09-11 16:44:54 UTC
"""

from alembic import op
import sqlalchemy as sa

revision = "dc6cd4e5eba4"
down_revision = "b6c7d8e9f0a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "executive_devices",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("device_key", sa.String(length=180), nullable=False),
        sa.Column("display_name", sa.String(length=180), nullable=False),
        sa.Column("platform", sa.String(length=40), nullable=False),
        sa.Column("device_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("trust_level", sa.String(length=32), nullable=False),
        sa.Column("public_key", sa.Text(), nullable=True),
        sa.Column("client_version", sa.String(length=80), nullable=True),
        sa.Column("os_version", sa.String(length=160), nullable=True),
        sa.Column("connection_state", sa.String(length=32), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "device_key", name="uq_executive_device_tenant_key"),
    )
    for col in ("tenant_id","owner_user_id","device_key","platform","device_type","status","trust_level","connection_state","last_seen_at","paired_at","created_at"):
        op.create_index(f"ix_executive_devices_{col}", "executive_devices", [col])

    op.create_table(
        "device_pairing_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("device_id", sa.String(length=36), sa.ForeignKey("executive_devices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("requested_name", sa.String(length=180), nullable=False),
        sa.Column("requested_platform", sa.String(length=40), nullable=False),
        sa.Column("requested_device_type", sa.String(length=40), nullable=False),
        sa.Column("requested_capabilities", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("tenant_id","requested_by_user_id","device_id","token_hash","status","expires_at","created_at"):
        op.create_index(f"ix_device_pairing_sessions_{col}", "device_pairing_sessions", [col])

    op.create_table(
        "device_credentials",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", sa.String(length=36), sa.ForeignKey("executive_devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("secret_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("secret_prefix", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    for col in ("tenant_id","device_id","secret_hash","secret_prefix","status","created_at","last_used_at"):
        op.create_index(f"ix_device_credentials_{col}", "device_credentials", [col])

    op.create_table(
        "device_capability_grants",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", sa.String(length=36), sa.ForeignKey("executive_devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("capability", sa.String(length=140), nullable=False),
        sa.Column("allowed", sa.Boolean(), nullable=False),
        sa.Column("approval_required", sa.Boolean(), nullable=False),
        sa.Column("granted_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("grant_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "device_id", "capability", name="uq_device_capability_grant"),
    )
    for col in ("tenant_id","device_id","capability","granted_by_user_id","created_at"):
        op.create_index(f"ix_device_capability_grants_{col}", "device_capability_grants", [col])


def downgrade() -> None:
    op.drop_table("device_capability_grants")
    op.drop_table("device_credentials")
    op.drop_table("device_pairing_sessions")
    op.drop_table("executive_devices")
