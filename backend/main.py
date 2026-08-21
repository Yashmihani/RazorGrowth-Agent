"""
main.py — FastAPI application for RazorGrowth Agent.

Orchestrates:  agent (propose) → policy (validate) → razorpay (pay)

Endpoints:
    GET  /health
    GET  /products
    POST /agent/shop
    POST /orders/{order_id}/approve
    POST /webhooks/razorpay
    GET  /audit-log
    GET  /orders/{order_id}
"""

from __future__ import annotations

import json

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import AuditLog, Order, Product

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
app = FastAPI(
    title="RazorGrowth Agent Backend",
    description="Agent-readable storefront + policy-gated checkout on Razorpay test-mode APIs.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Create tables on startup
# ---------------------------------------------------------------------------
@app.on_event("startup")
def on_startup():
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        print(f"[Warning] DB table creation skipped or delayed: {e}")


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------
class ShopRequest(BaseModel):
    request: str


class ApproveRequest(BaseModel):
    customer_name: str = "Customer"
    customer_email: str = ""
    customer_contact: str = ""


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------
@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "razorgrowth-backend",
        "protocol": "UAP/ACP-1.0-agentic-commerce",
        "policy_gated": True,
    }


# ---------------------------------------------------------------------------
# GET /catalog.json — Agent-Readable Catalog Protocol (UAP/ACP standard)
# ---------------------------------------------------------------------------
@app.get("/catalog.json")
def get_agent_readable_catalog(db: Session = Depends(get_db)):
    """
    Exposes a structured, machine-readable catalog format for external buyer-agents.
    Complies with Agentic Commerce Protocols (ACP / UAP).
    """
    products = db.query(Product).filter(Product.stock > 0).all()
    return {
        "@context": "https://schema.org/",
        "@type": "DataFeed",
        "protocol_version": "ACP-1.0",
        "merchant": {
            "name": "Synthetic Skincare Merchant",
            "currency": "INR",
            "policy_gated": True,
            "spend_cap_inr": 5000,
            "human_approval_threshold_inr": 2000,
        },
        "items": [
            {
                "@type": "Product",
                "id": p.id,
                "name": p.name,
                "brand": p.brand,
                "category": p.category,
                "skin_type": p.skin_type,
                "concern": p.concern,
                "price_paise": p.price,
                "price_inr": p.price / 100,
                "stock": p.stock,
                "description": p.description,
            }
            for p in products
        ],
    }


# ---------------------------------------------------------------------------
# POST /reset-demo — Instantly clear orders & audit logs for fresh demo recording
# ---------------------------------------------------------------------------
@app.post("/reset-demo")
def reset_demo(db: Session = Depends(get_db)):
    """
    Deletes all previous orders and audit logs, and resets product stock levels.
    """
    from models import AuditLog, Order, Product

    audit_count = db.query(AuditLog).delete()
    order_count = db.query(Order).delete()

    products = db.query(Product).all()
    for p in products:
        if p.stock < 50:
            p.stock = 80

    db.commit()
    return {
        "status": "success",
        "message": f"Cleared {order_count} orders, {audit_count} audit logs, and reset stock levels for demo recording.",
    }


# ---------------------------------------------------------------------------
# POST /simulate-attack — Adversarial Attack & Failure Mode Simulator
# ---------------------------------------------------------------------------
class AttackSimulationRequest(BaseModel):
    attack_type: str  # "price_mismatch" | "spend_cap_exceeded" | "duplicate_replay" | "stock_outage"


@app.post("/simulate-attack")
def simulate_attack(body: AttackSimulationRequest, db: Session = Depends(get_db)):
    """
    Simulates adversarial scenarios / edge case failures to prove the policy layer's
    deterministic rejection and audit logging capability.
    """
    from policy import validate_and_process_cart
    from models import Product

    first_product = db.query(Product).first()
    pid = first_product.id if first_product else 1

    if body.attack_type == "price_mismatch":
        # Agent attempts to buy a product at 10% of its actual price (hallucination attack)
        proposed_cart = [{"product_id": pid, "quantity": 1, "price": 100}]
        desc = "Simulating LLM price hallucinated/tampered cart (attempting ₹1.00 for ₹349.00 item)"

    elif body.attack_type == "spend_cap_exceeded":
        # Agent attempts to buy 20 units, exceeding the ₹5000 spend cap
        proposed_cart = [{"product_id": pid, "quantity": 20, "price": first_product.price if first_product else 34900}]
        desc = "Simulating runaway budget breach (attempting order > ₹5,000 spend cap)"

    elif body.attack_type == "stock_outage":
        # Agent attempts to order 9999 units
        proposed_cart = [{"product_id": pid, "quantity": 9999, "price": first_product.price if first_product else 34900}]
        desc = "Simulating stock exhaustion attack (requesting 9,999 units)"

    elif body.attack_type == "duplicate_replay":
        # Replay identical cart twice
        proposed_cart = [{"product_id": pid, "quantity": 1, "price": first_product.price if first_product else 34900}]
        # Process once first
        validate_and_process_cart(proposed_cart, db)
        desc = "Simulating duplicate cart replay attack with identical idempotency key"

    else:
        raise HTTPException(status_code=400, detail="Unknown attack_type")

    # Run through deterministic policy engine
    policy_result = validate_and_process_cart(proposed_cart, db)

    return {
        "simulation": {
            "type": body.attack_type,
            "description": desc,
            "tampered_cart": proposed_cart,
        },
        "policy": policy_result.to_dict(),
    }


# ---------------------------------------------------------------------------
# GET /products
# ---------------------------------------------------------------------------
@app.get("/products")
def list_products(
    skin_type: str | None = None,
    concern: str | None = None,
    category: str | None = None,
    max_price: int | None = None,
    db: Session = Depends(get_db),
):
    """List/filter products from the catalog."""
    query = db.query(Product).filter(Product.stock > 0)

    if skin_type:
        from sqlalchemy import or_
        query = query.filter(
            or_(Product.skin_type == skin_type, Product.skin_type == "all")
        )
    if concern:
        query = query.filter(Product.concern.ilike(f"%{concern}%"))
    if category:
        query = query.filter(Product.category.ilike(f"%{category}%"))
    if max_price is not None:
        query = query.filter(Product.price <= max_price)

    products = query.order_by(Product.name).all()
    return {"count": len(products), "products": [p.to_dict() for p in products]}


# ---------------------------------------------------------------------------
# POST /agent/shop
# ---------------------------------------------------------------------------
@app.post("/agent/shop")
def agent_shop(body: ShopRequest, db: Session = Depends(get_db)):
    """
    Run the buyer agent, then pass the proposed cart through the policy layer.

    Returns the agent's reasoning + the PolicyResult.
    """
    from agent import run_buyer_agent
    from policy import validate_and_process_cart

    # ── 1. Agent proposes a cart ─────────────────────────────────────────
    # Log the incoming request
    _audit(db, actor="system", action="shop_request_received",
           details={"user_request": body.request})

    agent_result = run_buyer_agent(body.request, db)

    _audit(db, actor="agent", action="cart_proposed",
           details={
               "constraints": agent_result.get("constraints"),
               "proposed_cart": agent_result.get("proposed_cart"),
               "reasoning": agent_result.get("reasoning"),
           })

    proposed_cart = agent_result.get("proposed_cart", [])

    # ── 2. Policy validates the cart ─────────────────────────────────────
    policy_result = validate_and_process_cart(proposed_cart, db)

    return {
        "agent": {
            "constraints": agent_result.get("constraints"),
            "matching_products_count": len(agent_result.get("matching_products", [])),
            "proposed_cart": proposed_cart,
            "reasoning": agent_result.get("reasoning"),
            "error": agent_result.get("error"),
        },
        "policy": policy_result.to_dict(),
    }


# ---------------------------------------------------------------------------
# POST /orders/{order_id}/approve
# ---------------------------------------------------------------------------
@app.post("/orders/{order_id}/approve")
def approve_order(
    order_id: int,
    body: ApproveRequest | None = None,
    db: Session = Depends(get_db),
):
    """
    Approve a pending_approval order: create a Razorpay Order + Payment Link.
    """
    import razorpay_client

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail=f"Order #{order_id} not found.")

    if order.status != "pending_approval":
        raise HTTPException(
            status_code=400,
            detail=f"Order #{order_id} is '{order.status}' — only 'pending_approval' orders can be approved.",
        )

    # ── 1. Create Razorpay Order ─────────────────────────────────────────
    rz_order = razorpay_client.create_order(
        amount_in_paise=order.total_amount,
        receipt_id=f"order_{order.id}",
    )

    if not rz_order.success:
        _audit(db, actor="system", action="razorpay_order_failed",
               details={"error": rz_order.error}, order_id=order.id)
        db.commit()
        raise HTTPException(status_code=502, detail=f"Razorpay order creation failed: {rz_order.error}")

    order.razorpay_order_id = rz_order.data.get("id")

    # ── 2. Create Payment Link ───────────────────────────────────────────
    customer = {}
    if body:
        customer = {
            "name": body.customer_name,
            "email": body.customer_email,
            "contact": body.customer_contact,
        }

    rz_link = razorpay_client.create_payment_link(
        order_id=order.razorpay_order_id,
        amount_in_paise=order.total_amount,
        customer_details=customer if any(customer.values()) else None,
    )

    if not rz_link.success:
        _audit(db, actor="system", action="razorpay_link_failed",
               details={"error": rz_link.error}, order_id=order.id)
        db.commit()
        raise HTTPException(status_code=502, detail=f"Payment link creation failed: {rz_link.error}")

    order.razorpay_payment_link_id = rz_link.data.get("id")
    order.status = "approved"

    # ── 3. Deduct stock ──────────────────────────────────────────────────
    cart_items = json.loads(order.cart_json)
    for item in cart_items:
        product = db.query(Product).filter(Product.id == item["product_id"]).first()
        if product:
            product.stock -= item.get("quantity", 1)

    # ── 4. Audit log ─────────────────────────────────────────────────────
    _audit(db, actor="human", action="order_approved",
           details={
               "razorpay_order_id": order.razorpay_order_id,
               "payment_link_id": order.razorpay_payment_link_id,
               "short_url": rz_link.data.get("short_url"),
               "total_display": f"₹{order.total_amount/100:.2f}",
           },
           order_id=order.id)

    db.commit()
    db.refresh(order)

    return {
        "order": order.to_dict(),
        "payment_link": rz_link.data.get("short_url"),
        "razorpay_order_id": order.razorpay_order_id,
    }


# ---------------------------------------------------------------------------
# POST /webhooks/razorpay
# ---------------------------------------------------------------------------
@app.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(None),
    db: Session = Depends(get_db),
):
    """Verify Razorpay webhook signature and update order status."""
    import razorpay_client

    body_bytes = await request.body()
    body_str = body_bytes.decode("utf-8")

    # ── 1. Signature verification ────────────────────────────────────────
    if not x_razorpay_signature:
        _audit(db, actor="system", action="webhook_rejected",
               details={"reason": "Missing X-Razorpay-Signature header"})
        db.commit()
        raise HTTPException(status_code=400, detail="Missing signature header.")

    valid = razorpay_client.verify_webhook_signature(body_str, x_razorpay_signature)
    if not valid:
        _audit(db, actor="system", action="webhook_rejected",
               details={"reason": "Invalid webhook signature"})
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    # ── 2. Parse payload ─────────────────────────────────────────────────
    try:
        payload = json.loads(body_str)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")

    event = payload.get("event", "")
    entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    rz_order_id = entity.get("order_id")

    _audit(db, actor="system", action="webhook_received",
           details={"event": event, "razorpay_order_id": rz_order_id})

    # ── 3. Update order status on successful payment ─────────────────────
    if event == "payment.captured" and rz_order_id:
        order = db.query(Order).filter(Order.razorpay_order_id == rz_order_id).first()
        if order:
            order.status = "paid"
            _audit(db, actor="system", action="order_paid",
                   details={
                       "razorpay_order_id": rz_order_id,
                       "payment_id": entity.get("id"),
                       "amount_paise": entity.get("amount"),
                   },
                   order_id=order.id)

    db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# GET /audit-log
# ---------------------------------------------------------------------------
@app.get("/audit-log")
def get_audit_log(limit: int = 50, db: Session = Depends(get_db)):
    """Return recent audit log entries, newest first."""
    entries = (
        db.query(AuditLog)
        .order_by(AuditLog.timestamp.desc())
        .limit(limit)
        .all()
    )
    return {"entries": [e.to_dict() for e in entries]}


# ---------------------------------------------------------------------------
# GET /orders/{order_id}
# ---------------------------------------------------------------------------
@app.get("/orders/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db)):
    """Return order details + its full audit trail."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail=f"Order #{order_id} not found.")

    audit_entries = (
        db.query(AuditLog)
        .filter(AuditLog.order_id == order_id)
        .order_by(AuditLog.timestamp.desc())
        .all()
    )

    return {
        "order": order.to_dict(),
        "audit_trail": [e.to_dict() for e in audit_entries],
    }


# ---------------------------------------------------------------------------
# Helper: write audit log
# ---------------------------------------------------------------------------
def _audit(db: Session, *, actor: str, action: str, details: dict, order_id: int | None = None):
    entry = AuditLog(
        actor=actor,
        action=action,
        details_json=json.dumps(details, default=str),
        order_id=order_id,
    )
    db.add(entry)
    db.flush()
