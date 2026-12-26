"""Import all models so SQLAlchemy metadata and Alembic see every table."""

from app.models.user import User, UserProfile
from app.models.restaurant import Restaurant, Dish
from app.models.cart import Cart, CartItem, DietaryConsent
from app.models.order import Order, OrderItem, OrderConfirmation
from app.models.chat import ChatSession, ChatMessage
from app.models.group_order import GroupOrder, GroupOrderItem

__all__ = [
    "User",
    "UserProfile",
    "Restaurant",
    "Dish",
    "Cart",
    "CartItem",
    "DietaryConsent",
    "Order",
    "OrderItem",
    "OrderConfirmation",
    "ChatSession",
    "ChatMessage",
    "GroupOrder",
    "GroupOrderItem",
]
