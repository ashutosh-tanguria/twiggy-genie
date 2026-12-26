"""V1.1 preference reset timestamp and composite query performance indexes.

Revision ID: 0002_v1_1_prefs_indexes
Revises: 0001_initial
Create Date: 2026-12-26 20:25:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_v1_1_prefs_indexes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "profiles",
        sa.Column("preferences_cleared_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_dishes_restaurant_veg_price", "dishes", ["restaurant_id", "veg_type", "price"])
    op.create_index("ix_orders_user_placed", "orders", ["user_id", "placed_at"])
    op.create_index("ix_confirmations_cart_active", "confirmations", ["cart_id", "consumed_at", "invalidated_at"])
    op.create_index("ix_chat_messages_conv_id", "chat_messages", ["conversation_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_chat_messages_conv_id", table_name="chat_messages")
    op.drop_index("ix_confirmations_cart_active", table_name="confirmations")
    op.drop_index("ix_orders_user_placed", table_name="orders")
    op.drop_index("ix_dishes_restaurant_veg_price", table_name="dishes")
    op.drop_column("profiles", "preferences_cleared_at")
