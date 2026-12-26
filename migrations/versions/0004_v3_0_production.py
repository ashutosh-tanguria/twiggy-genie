"""V3.0 Production Edition: Food Passport, Autopilot, Scoped MCP Tokens & Rescue Events.

Revision ID: 0004_v3_0_production
Revises: 0003_v2_0_intelligence
Create Date: 2026-12-26 22:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_v3_0_production"
down_revision = "0003_v2_0_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend profiles with Food Passport structured preferences (additive, safe defaults)
    op.add_column(
        "profiles",
        sa.Column("preferred_cuisines", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "profiles",
        sa.Column("preferred_spice_level", sa.Integer(), nullable=True),
    )
    op.add_column(
        "profiles",
        sa.Column("delivery_notes", sa.String(length=240), nullable=False, server_default=""),
    )
    op.add_column(
        "profiles",
        sa.Column("household_preferences", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.add_column(
        "profiles",
        sa.Column("passport_version", sa.Integer(), nullable=False, server_default="1"),
    )

    # 2. Versioned Food Passport snapshots
    op.create_table(
        "food_passport_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="update"),
        sa.Column("snapshot_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_passport_snapshots_user_ver", "food_passport_snapshots", ["user_id", "version"])

    # 3. Genie Autopilot saved & recurring meal plans (NEVER auto-orders)
    op.create_table(
        "saved_meal_plans",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("schedule_type", sa.String(length=32), nullable=False, server_default="weekdays"),
        sa.Column("schedule_days", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("meal_slot", sa.String(length=24), nullable=False, server_default="lunch"),
        sa.Column("prompt_text", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("budget_cap", sa.Integer(), nullable=False, server_default="400"),
        sa.Column("cuisine", sa.String(length=64), nullable=True),
        sa.Column("diners_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reminder_opt_in", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_suggested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_saved_meal_plans_user", "saved_meal_plans", ["user_id", "is_active"])

    # 4. Genie Secure Connect — scoped MCP access token audit registry (no raw tokens stored)
    op.create_table(
        "mcp_access_tokens",
        sa.Column("jti", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False, server_default="Personal MCP Client"),
        sa.Column("token_prefix", sa.String(length=32), nullable=False),
        sa.Column("scopes_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_mcp_access_tokens_user", "mcp_access_tokens", ["user_id", "created_at"])

    # 5. Genie Rescue — durable execution reconciliation state records
    op.create_table(
        "recovery_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("state", sa.String(length=24), nullable=False, server_default="DETECTED"),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recovery_events_user_state", "recovery_events", ["user_id", "state", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_recovery_events_user_state", table_name="recovery_events")
    op.drop_table("recovery_events")
    op.drop_index("ix_mcp_access_tokens_user", table_name="mcp_access_tokens")
    op.drop_table("mcp_access_tokens")
    op.drop_index("ix_saved_meal_plans_user", table_name="saved_meal_plans")
    op.drop_table("saved_meal_plans")
    op.drop_index("ix_passport_snapshots_user_ver", table_name="food_passport_snapshots")
    op.drop_table("food_passport_snapshots")
    op.drop_column("profiles", "passport_version")
    op.drop_column("profiles", "household_preferences")
    op.drop_column("profiles", "delivery_notes")
    op.drop_column("profiles", "preferred_spice_level")
    op.drop_column("profiles", "preferred_cuisines")
