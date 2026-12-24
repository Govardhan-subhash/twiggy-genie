"""Add scoped dietary consent for chat-assisted cart additions.

Revision ID: 0002_dietary_cart_consent
Revises: 0001_initial_schema
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_dietary_cart_consent"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("carts", sa.Column("dietary_override", sa.String(length=30), nullable=True))
    op.create_table(
        "dietary_consents",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("requested_diet", sa.String(length=30), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cart_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["cart_id"], ["carts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["session_id"], ["chat_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dietary_consents_user_id", "dietary_consents", ["user_id"])
    op.create_index("ix_dietary_consents_session_id", "dietary_consents", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_dietary_consents_session_id", table_name="dietary_consents")
    op.drop_index("ix_dietary_consents_user_id", table_name="dietary_consents")
    op.drop_table("dietary_consents")
    op.drop_column("carts", "dietary_override")
