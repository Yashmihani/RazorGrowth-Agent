"""
policy.py — Deterministic policy layer for RazorGrowth Agent.

This module contains ZERO LLM calls.  Every check is pure Python logic
operating against the current database state.

Main entry point:
    validate_and_process_cart(proposed_cart, db) -> PolicyResult
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field

from sqlalchemy.orm import Session

from models import AuditLog, Order, Product

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SPEND_CAP_PAISE = 500_000        # ₹5,000 — hard rejection above this
APPROVAL_THRESHOLD_PAISE = 200_000  # ₹2,000 — needs human approval above this


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------
@dataclass
class PolicyResult:
    approved: bool
    needs_approval: bool
    reason: str
    order_id: int | None = None
    cart_details: list[dict] = field(default_factory=list)
    total_amount: int = 0  # paise

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _generate_idempotency_key(cart: list[dict]) -> str:
    """Deterministic key from sorted (product_id, quantity) pairs."""
    canonical = sorted(
        [(item["product_id"], item["quantity"]) for item in cart]
    )
    raw = json.dumps(canonical, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _log(db: Session, *, actor: str, action: str, details: dict, order_id: int | None = None):
    """Write an immutable AuditLog entry."""
    entry = AuditLog(
        actor=actor,
        action=action,
        details_json=json.dumps(details, default=str),
        order_id=order_id,
    )
    db.add(entry)
    db.flush()  # ensure the entry gets an ID immediately


# ---------------------------------------------------------------------------
# Main validation function
# ---------------------------------------------------------------------------
def validate_and_process_cart(proposed_cart: list[dict], db: Session) -> PolicyResult:
    """
    Validate a proposed cart against the current database state.

    Each item in proposed_cart must be:
        {"product_id": int, "quantity": int, "price": int}

    Returns a PolicyResult indicating whether the cart was approved,
    needs human approval, or was rejected (with a reason).
    """

    if not proposed_cart:
        _log(db, actor="policy", action="cart_rejected",
             details={"reason": "Empty cart submitted"})
        db.commit()
        return PolicyResult(approved=False, needs_approval=False,
                            reason="Cart is empty — nothing to process.")

    cart_details: list[dict] = []
    total_paise = 0

    # ── 1. Product existence + price verification + stock check ──────────
    for item in proposed_cart:
        pid = item.get("product_id")
        qty = item.get("quantity", 1)
        proposed_price = item.get("price")

        product = db.query(Product).filter(Product.id == pid).first()

        if product is None:
            reason = f"Product ID {pid} does not exist in the catalog."
            _log(db, actor="policy", action="cart_rejected",
                 details={"reason": reason, "product_id": pid})
            db.commit()
            return PolicyResult(approved=False, needs_approval=False, reason=reason)

        # Price mismatch check
        if proposed_price is not None and proposed_price != product.price:
            reason = (
                f"Price mismatch for '{product.name}' (ID {pid}): "
                f"agent proposed ₹{proposed_price/100:.2f} but current price is ₹{product.price/100:.2f}."
            )
            _log(db, actor="policy", action="cart_rejected",
                 details={"reason": reason, "product_id": pid,
                          "proposed_price": proposed_price, "actual_price": product.price})
            db.commit()
            return PolicyResult(approved=False, needs_approval=False, reason=reason)

        # Stock check
        if product.stock < qty:
            reason = (
                f"Insufficient stock for '{product.name}' (ID {pid}): "
                f"requested {qty}, only {product.stock} available."
            )
            _log(db, actor="policy", action="cart_rejected",
                 details={"reason": reason, "product_id": pid,
                          "requested": qty, "available": product.stock})
            db.commit()
            return PolicyResult(approved=False, needs_approval=False, reason=reason)

        line_total = product.price * qty
        total_paise += line_total
        cart_details.append({
            "product_id": product.id,
            "name": product.name,
            "brand": product.brand,
            "category": product.category,
            "quantity": qty,
            "unit_price": product.price,
            "line_total": line_total,
            "unit_price_display": f"₹{product.price/100:.2f}",
            "line_total_display": f"₹{line_total/100:.2f}",
        })

    # ── 2. Spend cap ─────────────────────────────────────────────────────
    if total_paise > SPEND_CAP_PAISE:
        reason = (
            f"Order total ₹{total_paise/100:.2f} exceeds the spend cap of "
            f"₹{SPEND_CAP_PAISE/100:.2f}. Order rejected."
        )
        _log(db, actor="policy", action="cart_rejected",
             details={"reason": reason, "total_paise": total_paise,
                      "cap_paise": SPEND_CAP_PAISE})
        db.commit()
        return PolicyResult(approved=False, needs_approval=False, reason=reason,
                            cart_details=cart_details, total_amount=total_paise)

    # ── 3. Idempotency ───────────────────────────────────────────────────
    idem_key = _generate_idempotency_key(proposed_cart)
    existing_order = db.query(Order).filter(Order.idempotency_key == idem_key).first()
    if existing_order:
        reason = (
            f"Duplicate submission detected — an identical cart was already "
            f"processed as Order #{existing_order.id} (status: {existing_order.status})."
        )
        _log(db, actor="policy", action="duplicate_rejected",
             details={"reason": reason, "idempotency_key": idem_key,
                      "existing_order_id": existing_order.id})
        db.commit()
        return PolicyResult(approved=False, needs_approval=False, reason=reason,
                            order_id=existing_order.id,
                            cart_details=cart_details, total_amount=total_paise)

    # ── 4. Approval threshold ────────────────────────────────────────────
    needs_approval = total_paise > APPROVAL_THRESHOLD_PAISE

    if needs_approval:
        status = "pending_approval"
        reason = (
            f"Order total ₹{total_paise/100:.2f} exceeds ₹{APPROVAL_THRESHOLD_PAISE/100:.2f}. "
            f"Flagged for human approval before payment is created."
        )
    else:
        status = "approved"
        reason = (
            f"Order total ₹{total_paise/100:.2f} is within auto-approval threshold. "
            f"Order approved."
        )

    # ── 5. Create Order ──────────────────────────────────────────────────
    order = Order(
        cart_json=json.dumps(cart_details, default=str),
        total_amount=total_paise,
        status=status,
        idempotency_key=idem_key,
    )
    db.add(order)
    db.flush()  # get order.id

    # ── 6. Deduct stock (only for auto-approved orders) ──────────────────
    if not needs_approval:
        for item in proposed_cart:
            product = db.query(Product).filter(Product.id == item["product_id"]).first()
            if product:
                product.stock -= item["quantity"]

    # ── 7. Audit logging ─────────────────────────────────────────────────
    log_action = "order_pending_approval" if needs_approval else "order_approved"
    _log(db, actor="policy", action=log_action,
         details={
             "reason": reason,
             "total_paise": total_paise,
             "total_display": f"₹{total_paise/100:.2f}",
             "items_count": len(cart_details),
             "idempotency_key": idem_key,
         },
         order_id=order.id)

    db.commit()
    db.refresh(order)

    return PolicyResult(
        approved=not needs_approval,
        needs_approval=needs_approval,
        reason=reason,
        order_id=order.id,
        cart_details=cart_details,
        total_amount=total_paise,
    )
