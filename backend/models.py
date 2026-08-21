"""
models.py — SQLAlchemy ORM models for RazorGrowth Agent.

Tables:
  - Product:  skincare catalog items with price, stock, skin_type, concern
  - Order:    shopping carts validated by the policy layer
  - AuditLog: immutable log of every agent/policy/system action
"""

import datetime
import json

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from database import Base


# ---------------------------------------------------------------------------
# Product
# ---------------------------------------------------------------------------
class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    brand = Column(String(255), nullable=False)
    category = Column(String(100), nullable=False)          # cleanser, moisturizer, serum, …
    skin_type = Column(String(100), nullable=False)          # oily, dry, combination, sensitive, all
    concern = Column(String(255), nullable=False)            # acne, aging, pigmentation, hydration, …
    price = Column(Integer, nullable=False)                  # price in PAISE (₹1 = 100 paise)
    stock = Column(Integer, nullable=False, default=50)
    description = Column(Text, nullable=True)
    image_url = Column(String(512), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "brand": self.brand,
            "category": self.category,
            "skin_type": self.skin_type,
            "concern": self.concern,
            "price": self.price,
            "price_display": f"₹{self.price / 100:.2f}",
            "stock": self.stock,
            "description": self.description,
            "image_url": self.image_url,
        }


# ---------------------------------------------------------------------------
# Order
# ---------------------------------------------------------------------------
class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    cart_json = Column(Text, nullable=False)                 # JSON-serialised cart
    total_amount = Column(Integer, nullable=False)           # total in paise
    status = Column(
        String(50),
        nullable=False,
        default="pending",
    )  # pending | pending_approval | approved | paid | failed
    idempotency_key = Column(String(255), unique=True, nullable=False, index=True)
    razorpay_order_id = Column(String(255), nullable=True)
    razorpay_payment_link_id = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    audit_logs = relationship("AuditLog", back_populates="order", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "cart": json.loads(self.cart_json),
            "total_amount": self.total_amount,
            "total_display": f"₹{self.total_amount / 100:.2f}",
            "status": self.status,
            "idempotency_key": self.idempotency_key,
            "razorpay_order_id": self.razorpay_order_id,
            "razorpay_payment_link_id": self.razorpay_payment_link_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ---------------------------------------------------------------------------
# AuditLog
# ---------------------------------------------------------------------------
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    actor = Column(String(50), nullable=False)               # agent | policy | system | human
    action = Column(String(255), nullable=False)
    details_json = Column(Text, nullable=True)               # JSON blob with context
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)

    order = relationship("Order", back_populates="audit_logs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "actor": self.actor,
            "action": self.action,
            "details": json.loads(self.details_json) if self.details_json else None,
            "order_id": self.order_id,
        }
