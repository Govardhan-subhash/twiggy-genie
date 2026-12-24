"""Restaurant and Dish SQLAlchemy models preserving original dataset IDs."""

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # e.g. R001
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    open_hours: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "10:00-23:00" or "18:00-02:00"
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    price_band: Mapped[int] = mapped_column(Integer, nullable=False)  # Actual dataset values: 1-3

    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_restaurants_city_cuisine_open", "city", "cuisine", "is_open"),
    )


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # e.g. D0001
    restaurant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    veg_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # veg, egg, nonveg
    jain_friendly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    spice_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # Actual dataset values: 0-5
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")

    __table_args__ = (
        Index("ix_dishes_rest_veg_price", "restaurant_id", "veg_type", "price"),
    )
