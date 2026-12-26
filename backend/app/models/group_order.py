"""GroupOrder and GroupOrderItem SQLAlchemy models for shared-link group ordering (Bonus)."""

from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GroupOrder(Base):
    __tablename__ = "group_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    host_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
    )
    restaurant_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)  # OPEN | IMPORTED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    items: Mapped[list["GroupOrderItem"]] = relationship(
        back_populates="group_order",
        cascade="all, delete-orphan",
        order_by="GroupOrderItem.id",
    )


class GroupOrderItem(Base):
    __tablename__ = "group_order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_order_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("group_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    participant_name: Mapped[str] = mapped_column(String(80), nullable=False)
    dish_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("dishes.id", ondelete="CASCADE"),
        nullable=False,
    )
    dish_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    group_order: Mapped[GroupOrder] = relationship(back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_group_order_items_quantity_positive"),
    )
