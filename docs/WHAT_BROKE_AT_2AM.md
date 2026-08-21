# What Broke at 2 AM & How We Got Out
**RazorGrowth Agent — Razorpay AI Buildathon (Track 01: AI Growth & Agentic Commerce)**

---

## 💥 What Broke at 2 AM: The Unbounded Agent Nightmare

When building autonomous AI commerce agents, standard agent implementations break down in production due to 4 fatal failure modes:

### Failure 1: The LLM Price Hallucination Attack (or Prompt Injection)
* **What Happened:** The buyer LLM parsed a natural language request, matched a luxury product priced at ₹3,490.00 (349,000 paise), but hallucinated the unit price in its JSON proposal as `price: 349` (₹3.49). 
* **The Disaster:** In an unbounded architecture where the LLM calls the payment gateway directly, Razorpay creates an order for ₹3.49 for a ₹3,490 product, bankrupting the merchant.

### Failure 2: The Runaway Budget Breach
* **What Happened:** A user asked for "a complete 5-step skincare routine". The LLM added 5 premium items totaling ₹8,500 into the cart despite the customer setting a budget constraint of ₹2,000.
* **The Disaster:** The agent executed the purchase without budget validation, causing customer chargebacks and complaints.

### Failure 3: The Infinite Loop / Duplicate Cart Replay
* **What Happened:** Under high network latency or API retries, the agent retried submitting the proposed cart 4 times in 2 seconds.
* **The Disaster:** Without deterministic idempotency, 4 distinct Razorpay Orders were generated, double-charging the customer's wallet.

### Failure 4: Out-of-Stock Ghost Orders
* **What Happened:** The LLM proposed a cart containing 10 units of a viral sunscreen that only had 2 items remaining in database stock.
* **The Disaster:** Payment link was generated and paid, but the merchant had no inventory to fulfill the order.

---

## 🛡️ How We Got Out: The Architectural Split & Policy Gate

We solved all 4 midnight failures by enforcing a **strict, non-negotiable architectural boundary**:

> **Rule 1:** The LLM Agent (`agent.py`) is ONLY allowed to *propose* a cart. It NEVER touches the database state, NEVER imports `policy.py`, and NEVER calls `razorpay_client.py`.
>
> **Rule 2:** A 100% deterministic Python Policy Engine (`policy.py`) intercepts every proposed cart before any payment API is touched.

```
┌────────────────────────────────┐
│   Agent (LangGraph + Claude)   │
│   • Parses NL Buyer Request    │
│   • Proposes Cart (JSON only)  │
└───────────────┬────────────────┘
                │ Proposed Cart
                ▼
┌────────────────────────────────┐
│   Deterministic Policy Engine  │ ◄── Pure Python (NO LLM)
│   • Price Check vs DB          │
│   • Stock Check                │
│   • ₹5,000 Spend Cap           │
│   • SHA-256 Idempotency Key    │
│   • >₹2,000 Human Approval Gate│
└───────────────┬────────────────┘
                │ Approved / Gated
                ▼
┌────────────────────────────────┐
│   Razorpay Test-Mode Client    │
│   • Order Creation             │
│   • Payment Link Generation    │
│   • Webhook Signature Verifier │
└────────────────────────────────┘
```

### The 4 Safeguards Implemented:

1. **Deterministic Price Verification:** `policy.py` re-queries the current PostgreSQL `products` table for every item's `product_id`. If `proposed_price != db_price`, the cart is **hard-rejected** instantly and logged to `AuditLog`.
2. **SHA-256 Idempotency Keying:** Generates a canonical hash of sorted `(product_id, quantity)` pairs. Replayed carts match existing orders and return the original order state without creating new payment links.
3. **Bounded Spend Cap & Approval Threshold:** 
   - Hard Reject: Cart total > ₹5,000.
   - Human Approval Required: Cart total > ₹2,000 $\rightarrow$ Status set to `pending_approval` until human approves via `/orders/{id}/approve`.
4. **Immutable Postgres Audit Logging:** Every decision (approved, rejected, pending_approval) writes an immutable `AuditLog` entry with structured JSON details.

---

## 🎬 5-Minute Video Script for Buildathon Submission

1. **[0:00 - 0:45] Intro & Problem Statement:** Show the Razorpay Buildathon prompt: "Build an agent that makes a merchant transactable by AI buyers end to end." Explain why blind agent execution fails (price hallucinations, stock outages).
2. **[0:45 - 2:00] Live Demo — Auto-Approval Flow ($\le$ ₹2,000):** Enter "I have oily skin, budget ₹1500, need something for acne". Show LangGraph parsing constraints $\rightarrow$ Policy auto-approving $\rightarrow$ Audit trail updated.
3. **[2:00 - 3:15] Live Demo — Human Approval Gate (> ₹2,000):** Enter "I need a complete luxury routine for dry skin, budget ₹4000". Show Policy flagging as `⏳ Needs Approval` $\rightarrow$ Click "Approve Order" $\rightarrow$ Razorpay Payment Link generated!
4. **[3:15 - 4:30] Live Demo — 2 AM Midnight Failure Simulator:** Click the 4 attack simulator buttons in the UI (*LLM Price Hallucination*, *Spend Cap Breach*, *Duplicate Replay*, *Stock Outage*). Show how the policy layer catches every single attack with zero LLM guesswork.
5. **[4:30 - 5:00] Conclusion & Architecture:** Highlight `catalog.json` ACP agent-readable feed and audit logging compliance.
