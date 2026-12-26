"""Add group_orders and group_order_items tables.

Revision ID: 0002_group_orders
Revises: 0001_initial_schema
Create Date: 2026-12-26
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_group_orders"
down_revision: Union[str, None] = "0002_dietary_cart_consent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("share_code", sa.String(length=24), nullable=False),
        sa.Column("host_user_id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.String(length=20), nullable=False),
        sa.Column("restaurant_name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["host_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_group_orders_share_code", "group_orders", ["share_code"], unique=True)
    op.create_index("ix_group_orders_host_user_id", "group_orders", ["host_user_id"])

    op.create_table(
        "group_order_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_order_id", sa.Integer(), nullable=False),
        sa.Column("participant_name", sa.String(length=80), nullable=False),
        sa.Column("dish_id", sa.String(length=20), nullable=False),
        sa.Column("dish_name", sa.String(length=200), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_group_order_items_quantity_positive"),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_order_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_group_order_items_group_order_id", "group_order_items", ["group_order_id"])


def downgrade() -> None:
    op.drop_table("group_order_items")
    op.drop_table("group_orders")
