"""
test_policy.py — Unit tests for the RazorGrowth deterministic policy engine.

Uses an isolated, fast in-memory SQLite database so tests run without
requiring a network connection or Supabase PostgreSQL instance.

Tests cover:
  a) Non-existent product rejection
  b) Proposed price != DB price rejection (price hallucination protection)
  c) Insufficient stock rejection
  d) Spend cap breach rejection (> ₹5,000)
  e) Duplicate idempotency key rejection (replay attack protection)
  f) Auto-approval for carts <= ₹2,000
  g) Flagging for human approval for carts > ₹2,000 and <= ₹5,000
"""

import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend directory is in python import path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database import Base
from models import AuditLog, Order, Product
from policy import PolicyResult, validate_and_process_cart


@pytest.fixture
def db_session():
    """Create a fresh in-memory SQLite database session for each test."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Seed test products
    session.add_all([
        Product(
            id=1,
            name="Foaming Cleanser",
            brand="SkinLab",
            category="cleanser",
            skin_type="all",
            concern="cleansing",
            price=35000,   # ₹350.00
            stock=10,
            description="Gentle daily cleanser.",
        ),
        Product(
            id=2,
            name="Vitamin C Serum",
            brand="GlowUp",
            category="serum",
            skin_type="all",
            concern="brightening",
            price=150000,  # ₹1,500.00
            stock=5,
            description="Brightening serum.",
        ),
        Product(
            id=3,
            name="Luxury Night Cream",
            brand="Aura",
            category="moisturizer",
            skin_type="dry",
            concern="anti-aging",
            price=300000,  # ₹3,000.00
            stock=5,
            description="Premium anti-aging moisturizer.",
        ),
        Product(
            id=4,
            name="Out of Stock Sunscreen",
            brand="SunShield",
            category="sunscreen",
            skin_type="all",
            concern="sun protection",
            price=49900,   # ₹499.00
            stock=0,
            description="SPF 50 Sunscreen.",
        ),
    ])
    session.commit()

    yield session

    session.close()


def test_product_does_not_exist(db_session):
    """a) Cart rejected when product ID does not exist in the database."""
    cart = [{"product_id": 9999, "quantity": 1, "price": 10000}]
    result = validate_and_process_cart(cart, db_session)

    assert result.approved is False
    assert result.needs_approval is False
    assert "Product ID 9999 does not exist" in result.reason
    assert result.order_id is None

    # Verify audit log entry was created
    audit = db_session.query(AuditLog).filter(AuditLog.action == "cart_rejected").first()
    assert audit is not None
    assert "9999" in audit.details_json


def test_price_mismatch_hallucination_rejection(db_session):
    """b) Cart rejected when proposed price != DB price (LLM hallucination attack)."""
    # Product 1 actual price is ₹350 (35,000 paise). Agent proposes ₹1.00 (100 paise).
    cart = [{"product_id": 1, "quantity": 1, "price": 100}]
    result = validate_and_process_cart(cart, db_session)

    assert result.approved is False
    assert result.needs_approval is False
    assert "Price mismatch" in result.reason
    assert "agent proposed ₹1.00 but current price is ₹350.00" in result.reason

    # Verify audit log
    audit = db_session.query(AuditLog).filter(AuditLog.action == "cart_rejected").first()
    assert audit is not None
    assert "Price mismatch" in audit.details_json


def test_insufficient_stock_rejection(db_session):
    """c) Cart rejected when requested quantity > available stock."""
    # Product 4 stock is 0. Requesting quantity 1.
    cart = [{"product_id": 4, "quantity": 1, "price": 49900}]
    result = validate_and_process_cart(cart, db_session)

    assert result.approved is False
    assert result.needs_approval is False
    assert "Insufficient stock" in result.reason

    # Product 2 stock is 5. Requesting quantity 10.
    cart2 = [{"product_id": 2, "quantity": 10, "price": 150000}]
    result2 = validate_and_process_cart(cart2, db_session)

    assert result2.approved is False
    assert "requested 10, only 5 available" in result2.reason


def test_spend_cap_exceeded_rejection(db_session):
    """d) Cart rejected when total amount > ₹5,000 spend cap."""
    # Product 3 is ₹3,000. Ordering 2 units = ₹6,000 (exceeds ₹5,000 spend cap).
    cart = [{"product_id": 3, "quantity": 2, "price": 300000}]
    result = validate_and_process_cart(cart, db_session)

    assert result.approved is False
    assert result.needs_approval is False
    assert "exceeds the spend cap of ₹5000.00" in result.reason
    assert result.total_amount == 600000


def test_duplicate_idempotency_key_rejection(db_session):
    """e) Cart rejected / deduplicated when an identical idempotency key is submitted twice."""
    cart = [{"product_id": 1, "quantity": 1, "price": 35000}]

    # Process first time — should succeed (auto-approved)
    res1 = validate_and_process_cart(cart, db_session)
    assert res1.approved is True
    assert res1.order_id is not None

    # Submit identical cart a second time
    res2 = validate_and_process_cart(cart, db_session)
    assert res2.approved is False
    assert res2.needs_approval is False
    assert "Duplicate submission detected" in res2.reason
    assert res2.order_id == res1.order_id

    # Verify duplicate_rejected audit log
    audit = db_session.query(AuditLog).filter(AuditLog.action == "duplicate_rejected").first()
    assert audit is not None
    assert str(res1.order_id) in audit.details_json


def test_auto_approved_cart_under_threshold(db_session):
    """f) Cart auto-approved when total amount <= ₹2,000 threshold."""
    # Product 1 (₹350) + Product 2 (₹1,500) = ₹1,850 (<= ₹2,000)
    cart = [
        {"product_id": 1, "quantity": 1, "price": 35000},
        {"product_id": 2, "quantity": 1, "price": 150000},
    ]
    result = validate_and_process_cart(cart, db_session)

    assert result.approved is True
    assert result.needs_approval is False
    assert "within auto-approval threshold" in result.reason
    assert result.total_amount == 185000
    assert result.order_id is not None

    # Verify DB order record
    order = db_session.query(Order).filter(Order.id == result.order_id).first()
    assert order is not None
    assert order.status == "approved"

    # Verify stock was deducted
    p1 = db_session.query(Product).filter(Product.id == 1).first()
    assert p1.stock == 9  # started at 10


def test_human_approval_required_over_threshold(db_session):
    """g) Cart flagged for human approval when total > ₹2,000 and <= ₹5,000."""
    # Product 3 is ₹3,000 (between ₹2,000 and ₹5,000)
    cart = [{"product_id": 3, "quantity": 1, "price": 300000}]
    result = validate_and_process_cart(cart, db_session)

    assert result.approved is False
    assert result.needs_approval is True
    assert "Flagged for human approval" in result.reason
    assert result.total_amount == 300000
    assert result.order_id is not None

    # Verify DB order record is set to pending_approval
    order = db_session.query(Order).filter(Order.id == result.order_id).first()
    assert order is not None
    assert order.status == "pending_approval"
