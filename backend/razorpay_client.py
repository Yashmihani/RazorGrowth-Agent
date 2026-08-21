"""
razorpay_client.py — Thin wrapper around the official Razorpay Python SDK.

Uses TEST-MODE credentials from .env:
    RAZORPAY_KEY_ID
    RAZORPAY_KEY_SECRET
    RAZORPAY_WEBHOOK_SECRET

This module is ONLY called AFTER policy.py approves an order —
never called directly by the agent.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import razorpay
from dotenv import load_dotenv

load_dotenv()

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")

if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
    import warnings
    warnings.warn(
        "RAZORPAY_KEY_ID or RAZORPAY_KEY_SECRET not set in .env — "
        "Razorpay API calls will fail.",
        stacklevel=2,
    )

_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------
@dataclass
class RazorpayResult:
    success: bool
    data: dict = field(default_factory=dict)
    error: str | None = None


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------
def create_order(amount_in_paise: int, receipt_id: str) -> RazorpayResult:
    """
    Create a Razorpay Order (test mode).

    Args:
        amount_in_paise: Order amount in paise (₹1 = 100 paise).
        receipt_id:      A unique receipt string (e.g. "order_42").

    Returns:
        RazorpayResult with the Razorpay Order object on success.
    """
    try:
        order = _client.order.create(
            data={
                "amount": amount_in_paise,
                "currency": "INR",
                "receipt": receipt_id,
            }
        )
        return RazorpayResult(success=True, data=order)
    except razorpay.errors.BadRequestError as exc:
        return RazorpayResult(success=False, error=f"Razorpay BadRequest: {exc}")
    except razorpay.errors.ServerError as exc:
        return RazorpayResult(success=False, error=f"Razorpay ServerError: {exc}")
    except Exception as exc:
        return RazorpayResult(success=False, error=f"Razorpay unexpected error: {exc}")


def create_payment_link(
    order_id: str,
    amount_in_paise: int,
    customer_details: dict | None = None,
    description: str = "RazorGrowth Agent — Skincare Order",
) -> RazorpayResult:
    """
    Create a Razorpay Payment Link tied to an order.

    Args:
        order_id:         Razorpay order ID (e.g. "order_abc123").
        amount_in_paise:  Amount in paise.
        customer_details: Optional dict with keys: name, email, contact.
        description:      Human-readable description for the link.

    Returns:
        RazorpayResult with `short_url` in data on success.
    """
    try:
        payload: dict = {
            "amount": amount_in_paise,
            "currency": "INR",
            "description": description,
            "reference_id": order_id,
        }

        if customer_details:
            payload["customer"] = {
                "name": customer_details.get("name", "Customer"),
                "email": customer_details.get("email", ""),
                "contact": customer_details.get("contact", ""),
            }

        # Razorpay SDK: create a payment link
        link = _client.payment_link.create(payload)
        return RazorpayResult(success=True, data=link)

    except razorpay.errors.BadRequestError as exc:
        return RazorpayResult(success=False, error=f"Razorpay BadRequest: {exc}")
    except razorpay.errors.ServerError as exc:
        return RazorpayResult(success=False, error=f"Razorpay ServerError: {exc}")
    except Exception as exc:
        return RazorpayResult(success=False, error=f"Razorpay unexpected error: {exc}")


def verify_webhook_signature(payload_body: str, signature: str) -> bool:
    """
    Verify a Razorpay webhook signature.

    Args:
        payload_body: Raw request body as a string.
        signature:    Value of the X-Razorpay-Signature header.

    Returns:
        True if the signature is valid, False otherwise.
    """
    if not RAZORPAY_WEBHOOK_SECRET:
        return False

    try:
        _client.utility.verify_webhook_signature(
            payload_body, signature, RAZORPAY_WEBHOOK_SECRET
        )
        return True
    except razorpay.errors.SignatureVerificationError:
        return False
    except Exception:
        return False
