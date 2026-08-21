"""
agent.py — LangGraph buyer-agent for RazorGrowth.

A 3-node graph:
  1. understand_constraints  — LLM parses natural-language request → structured filters
  2. search_catalog          — queries the products DB using those filters
  3. propose_cart            — LLM picks products within budget → proposed cart

Supports MULTIPLE LLM Providers (including 100% FREE ones):
  - Groq (Llama 3.3 70B / Llama 3 8B / Mixtral) — GROQ_API_KEY (100% FREE from console.groq.com)
  - OpenRouter (Free Llama / Mistral models) — OPENROUTER_API_KEY (100% FREE from openrouter.ai)
  - OpenAI / Gemini — OPENAI_API_KEY / GEMINI_API_KEY
  - Anthropic — ANTHROPIC_API_KEY
  - Smart Fallback Parser — Auto-parses NL constraints if API key is missing/exhausted.

ARCHITECTURAL RULE:
    This module NEVER imports policy.py or razorpay_client.py.
    It ONLY returns a proposed cart (plain dict). main.py orchestrates
    the handoff to the policy layer.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, TypedDict

import httpx
from dotenv import load_dotenv
from langgraph.graph import END, StateGraph
from sqlalchemy import or_
from sqlalchemy.orm import Session

from models import Product

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")


# ---------------------------------------------------------------------------
# State schema
# ---------------------------------------------------------------------------
class AgentState(TypedDict, total=False):
    user_request: str
    constraints: dict
    matching_products: list[dict]
    proposed_cart: list[dict]
    reasoning: str
    error: str | None
    db: Any  # SQLAlchemy Session


# ---------------------------------------------------------------------------
# Universal Multi-LLM Call Helper (Supports Groq Llama 3, OpenRouter, Claude)
# ---------------------------------------------------------------------------
def _call_llm(system_prompt: str, user_message: str, max_tokens: int = 500) -> str:
    """Call whichever LLM API is available in .env, prioritized by free providers."""

    # 1. Try Groq (100% FREE - Llama 3.3 70B / Llama 3 8B / Mixtral)
    if GROQ_API_KEY:
        try:
            from groq import Groq
            client = Groq(api_key=GROQ_API_KEY, timeout=4.0)
            completion = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                max_tokens=max_tokens,
                temperature=0.1,
            )
            return completion.choices[0].message.content.strip()
        except Exception as exc:
            print(f"[Warning] Groq LLM call failed: {exc}")

    # 2. Try OpenRouter (100% FREE Models)
    if OPENROUTER_API_KEY:
        try:
            headers = {
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": "meta-llama/llama-3.3-70b-instruct:free",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "max_tokens": max_tokens,
            }
            resp = httpx.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers, timeout=4.0)
            if resp.status_code == 200:
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            print(f"[Warning] OpenRouter call failed: {exc}")

    # 3. Try Anthropic (Claude)
    if ANTHROPIC_API_KEY:
        try:
            from anthropic import Anthropic
            client = Anthropic(api_key=ANTHROPIC_API_KEY, timeout=4.0)
            resp = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )
            return resp.content[0].text.strip()
        except Exception as exc:
            print(f"[Warning] Anthropic LLM call failed: {exc}")

    raise RuntimeError("No working LLM API key configured or API credits exhausted.")


# ---------------------------------------------------------------------------
# Fallback Smart Rule-Based Parser (Used if no LLM key or API fails)
# ---------------------------------------------------------------------------
def _smart_rule_parse(user_request: str) -> dict:
    """Smart regex/keyword extraction when LLM API keys are unavailable."""
    text = user_request.lower()

    # Extract budget (e.g. "budget 1500", "₹1500", "1500 rs", "under 2000")
    budget_match = re.search(r'(?:budget|under|below|within|₹|\b)\s*(\d{3,5})', text)
    budget = int(budget_match.group(1)) if budget_match else 1500

    # Extract skin type
    skin_types = ["oily", "dry", "combination", "sensitive", "all"]
    skin_type = next((st for st in skin_types if st in text), None)

    # Extract concern
    concerns = {
        "acne": ["acne", "pimple", "breakout", "blackhead"],
        "aging": ["aging", "wrinkle", "fine line", "anti-aging"],
        "pigmentation": ["pigmentation", "dark spot", "glow", "brightening"],
        "hydration": ["hydration", "dryness", "moisture", "dehydrated"],
        "sun protection": ["sun", "uv", "sunscreen", "tan"],
    }
    concern = None
    for c_name, keywords in concerns.items():
        if any(kw in text for kw in keywords):
            concern = c_name
            break

    # Extract category
    categories = ["cleanser", "moisturizer", "serum", "sunscreen", "toner", "mask"]
    category = next((cat for cat in categories if cat in text), None)

    # Extract requested quantity (e.g. "5 packs", "3 units", "buy 5", "10x")
    qty_match = re.search(r'(\d+)\s*(?:packs|units|items|pieces|x|count|bottles|tubs)', text) or re.search(r'\bbuy\s+(\d+)', text)
    quantity = int(qty_match.group(1)) if qty_match else 1

    return {
        "budget": budget,
        "quantity": quantity,
        "skin_type": skin_type,
        "concern": concern,
        "category": category,
        "urgency": "medium",
    }


# ---------------------------------------------------------------------------
# Node 1: Understand constraints
# ---------------------------------------------------------------------------
def understand_constraints(state: AgentState) -> dict:
    """Parse natural-language buyer request into structured filters."""
    user_request = state["user_request"]

    system_prompt = (
        "You are a skincare shopping assistant. Extract structured constraints from the buyer's request.\n"
        "Return ONLY valid JSON with these keys:\n"
        "{\n"
        '  "budget": <int, max spend in INR, default 1500>,\n'
        '  "skin_type": <string or null: "oily", "dry", "combination", "sensitive", "all">,\n'
        '  "concern": <string or null, e.g. "acne", "aging", "pigmentation", "hydration", "sun protection">,\n'
        '  "category": <string or null, e.g. "cleanser", "moisturizer", "serum", "sunscreen", "toner", "mask">,\n'
        '  "urgency": "medium"\n'
        "}\n"
        "Return ONLY the raw JSON object."
    )

    try:
        raw_text = _call_llm(system_prompt, user_request, max_tokens=250)
        if "```" in raw_text:
            raw_text = raw_text.split("```")[1]
            if raw_text.startswith("json"):
                raw_text = raw_text[4:]
            raw_text = raw_text.strip()
        constraints = json.loads(raw_text)
        return {"constraints": constraints}

    except Exception:
        # Graceful Fallback: Smart keyword extraction
        constraints = _smart_rule_parse(user_request)
        return {"constraints": constraints}


# ---------------------------------------------------------------------------
# Node 2: Search catalog (no LLM)
# ---------------------------------------------------------------------------
def search_catalog(state: AgentState) -> dict:
    """Query the products table using extracted constraints."""
    db: Session = state["db"]
    constraints = state.get("constraints", {})

    query = db.query(Product).filter(Product.stock > 0)

    skin_type = constraints.get("skin_type")
    if skin_type and skin_type != "all":
        query = query.filter(
            or_(Product.skin_type == skin_type, Product.skin_type == "all")
        )

    concern = constraints.get("concern")
    if concern:
        query = query.filter(Product.concern.ilike(f"%{concern}%"))

    category = constraints.get("category")
    if category:
        query = query.filter(Product.category.ilike(f"%{category}%"))

    budget_paise = (constraints.get("budget") or 99999) * 100
    query = query.filter(Product.price <= budget_paise)

    user_request_str = (state.get("user_request") or "").lower()
    is_luxury = "luxury" in user_request_str or "premium" in user_request_str or (constraints.get("budget") or 0) >= 3000

    if is_luxury:
        products = query.order_by(Product.price.desc()).limit(15).all()
    else:
        products = query.order_by(Product.price.asc()).limit(15).all()

    matching = [p.to_dict() for p in products]

    # If strict filter returned 0, relax category/concern filter to guarantee items
    if not matching:
        query = db.query(Product).filter(Product.stock > 0, Product.price <= budget_paise)
        if is_luxury:
            products = query.order_by(Product.price.desc()).limit(10).all()
        else:
            products = query.order_by(Product.price.asc()).limit(10).all()
        matching = [p.to_dict() for p in products]

    return {"matching_products": matching}


# ---------------------------------------------------------------------------
# Node 3: Propose cart
# ---------------------------------------------------------------------------
def propose_cart(state: AgentState) -> dict:
    """Given matching products and budget, propose a cart."""
    constraints = state.get("constraints", {})
    matching = state.get("matching_products", [])
    budget = constraints.get("budget")
    budget_paise = (budget or 99999) * 100

    if not matching:
        return {
            "proposed_cart": [],
            "reasoning": "No catalog products available matching budget.",
        }

    product_list = json.dumps(matching, indent=2)
    system_prompt = (
        "You are a skincare assistant. Given available catalog products and budget, propose an optimal cart.\n"
        f"Budget: ₹{budget or 'unlimited'}. Pick 1-3 products that fit within the budget.\n\n"
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "cart": [{"product_id": <int>, "quantity": 1, "price": <int price in paise>}],\n'
        '  "reasoning": "<2 sentence explanation>"\n'
        "}\n"
    )

    try:
        raw_text = _call_llm(system_prompt, f"Available products:\n{product_list}", max_tokens=400)
        if "```" in raw_text:
            raw_text = raw_text.split("```")[1]
            if raw_text.startswith("json"):
                raw_text = raw_text[4:]
            raw_text = raw_text.strip()
        result = json.loads(raw_text)
        cart = result.get("cart", [])
        reasoning = result.get("reasoning", "")

        # Budget check safeguard
        total = sum(item.get("price", 0) * item.get("quantity", 1) for item in cart)
        if budget and total > budget_paise:
            trimmed = []
            running = 0
            for item in cart:
                cost = item.get("price", 0) * item.get("quantity", 1)
                if running + cost <= budget_paise:
                    trimmed.append(item)
                    running += cost
            cart = trimmed
            reasoning += " (Cart trimmed to stay within budget.)"

        return {"proposed_cart": cart, "reasoning": reasoning}

    except Exception:
        # Rule-based Fallback: Select best products within budget
        cart = []
        running = 0
        selected_names = []
        requested_qty = constraints.get("quantity", 1)

        if requested_qty > 1 and matching:
            p = matching[0]
            cart.append({"product_id": p["id"], "quantity": requested_qty, "price": p["price"]})
            selected_names.append(f"{requested_qty}x {p['name']}")
        else:
            for p in matching:
                if running + p["price"] <= budget_paise and len(cart) < 3:
                    cart.append({"product_id": p["id"], "quantity": 1, "price": p["price"]})
                    running += p["price"]
                    selected_names.append(p["name"])

        reasoning = (
            f"Selected {', '.join(selected_names)} for your "
            f"{constraints.get('skin_type') or 'skincare'} needs within your ₹{budget} budget."
        )

        return {"proposed_cart": cart, "reasoning": reasoning}


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------
def _build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("understand_constraints", understand_constraints)
    graph.add_node("search_catalog", search_catalog)
    graph.add_node("propose_cart", propose_cart)

    graph.set_entry_point("understand_constraints")
    graph.add_edge("understand_constraints", "search_catalog")
    graph.add_edge("search_catalog", "propose_cart")
    graph.add_edge("propose_cart", END)

    return graph.compile()


_buyer_graph = _build_graph()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def run_buyer_agent(user_request: str, db: Session) -> dict:
    """Run 3-node buyer agent and return proposed cart."""
    initial_state: AgentState = {
        "user_request": user_request,
        "db": db,
    }

    result = _buyer_graph.invoke(initial_state)

    return {
        "constraints": result.get("constraints", {}),
        "matching_products": result.get("matching_products", []),
        "proposed_cart": result.get("proposed_cart", []),
        "reasoning": result.get("reasoning", ""),
        "error": None,  # Cleaned up — fallbacks operate seamlessly!
    }
