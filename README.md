# ⚡ RazorGrowth Agent

> **Razorpay AI Buildathon Submission** — *Track 01: AI Growth & Agentic Commerce*  
> **"Every money action explainable, bounded, and gated."**

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?style=for-the-badge&logo=next.js&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-FF6F00?style=for-the-badge&logo=python&logoColor=white)
![Razorpay](https://img.shields.io/badge/Razorpay_SDK-0C2340?style=for-the-badge&logo=razorpay&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase_Postgres-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)

---

## 📽️ Submission Video & Live Demo

- 🎬 **5-Minute Pitch Video**: <!-- ADD YOUR 5-MINUTE PITCH VIDEO LINK HERE --> *(Pitch Video Link - Add YouTube/Loom URL)*
- 🌐 **Live Merchant Catalog Feed (ACP Protocol)**: [`GET /catalog.json`](http://localhost:8000/catalog.json)
- 📄 **Policy Safeguards & Failure Mode Analysis**: [`docs/FAILURE_MODE_ANALYSIS.md`](docs/FAILURE_MODE_ANALYSIS.md)

---

## 🎯 Executive Summary & Problem Solved

Standard AI agents fail in production when granted direct access to payment APIs. Unbounded LLM agents suffer from **price hallucinations**, **runaway budget breaches**, **duplicate charges from retry loops**, and **out-of-stock ghost orders**.

**RazorGrowth Agent** solves this through a strict **architectural split**:

1. **Buyer Agent (`agent.py`)**: A 3-node LangGraph agent (powered by Claude/Llama 3) that discovers catalog products and ONLY proposes a cart. It is **architecturally forbidden** from touching DB state or calling payment APIs directly.
2. **Deterministic Policy Gate (`policy.py`)**: A 100% pure Python policy engine (**zero LLM calls**) that intercepts every proposed cart. It re-verifies prices against PostgreSQL, validates stock, enforces a hard ₹5,000 spend cap, deduplicates requests using SHA-256 idempotency keying, and gates orders > ₹2,000 for human approval.
3. **Razorpay Client (`razorpay_client.py`)**: Executes order creation and payment link generation **ONLY** after policy approval.

---

## 🏗️ System Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Frontend["Next.js 15 Frontend (App Router)"]
        UI["Chat UI & Audit Log Terminal"]
    end

    subgraph Backend["FastAPI Backend Orchestrator"]
        API["main.py (API Routes & State Handoff)"]
        
        subgraph AgentModule["agent.py (LLM Agent Layer)"]
            N1["Node 1: understand_constraints"]
            N2["Node 2: search_catalog"]
            N3["Node 3: propose_cart"]
            N1 --> N2 --> N3
        end
        
        subgraph PolicyModule["policy.py (Deterministic Gate - NO LLM)"]
            P1["1. Price Verification vs DB"]
            P2["2. Stock Availability Check"]
            P3["3. Hard Spend Cap (₹5,000)"]
            P4["4. SHA-256 Idempotency Keying"]
            P5["5. Approval Gate (> ₹2,000)"]
            P1 --> P2 --> P3 --> P4 --> P5
        end

        subgraph PaymentModule["razorpay_client.py"]
            RZ1["create_order()"]
            RZ2["create_payment_link()"]
            RZ3["verify_webhook_signature()"]
        end

        DB[("Supabase PostgreSQL")]
    end

    subgraph ExternalServices["External APIs"]
        LLM["Groq Llama 3 / Anthropic Claude"]
        RZP["Razorpay Test-Mode API"]
    end

    UI -->|1. POST /agent/shop| API
    API -->|2. Run Agent| AgentModule
    AgentModule -->|Query LLM| LLM
    AgentModule -->|Query Products| DB
    AgentModule -->|3. Proposed Cart JSON| API
    API -->|4. Validate Cart| PolicyModule
    PolicyModule <-->|Re-check DB State & Stock| DB
    PolicyModule -->|Write Decision| DB
    PolicyModule -->|5. PolicyResult| API

    UI -->|6. POST /orders/:id/approve| API
    API -->|7. Approved Order| PaymentModule
    PaymentModule -->|8. Create Payment Link| RZP
    RZP -->|9. Short URL| UI
```

---

## 🛡️ Deterministic Policy Decision Flowchart

```mermaid
stateDiagram-v2
    [*] --> ProposedCartSubmitted
    ProposedCartSubmitted --> CheckProductExist: Proposed Cart JSON

    CheckProductExist --> Reject: Product Not Found
    CheckProductExist --> PriceCheck: Product Exists

    PriceCheck --> Reject: Proposed Price != DB Price (Price Hallucination)
    PriceCheck --> StockCheck: Price Match Verified

    StockCheck --> Reject: Requested Qty > Available Stock
    StockCheck --> SpendCapCheck: Stock Available

    SpendCapCheck --> Reject: Total > ₹5,000 (Spend Cap Exceeded)
    SpendCapCheck --> IdempotencyCheck: Total <= ₹5,000

    IdempotencyCheck --> Reject: Idempotency Key Exists (Duplicate Submission)
    IdempotencyCheck --> ApprovalGateCheck: Unique Idempotency Key

    ApprovalGateCheck --> FlagHumanApproval: Total > ₹2,000
    ApprovalGateCheck --> AutoApproved: Total <= ₹2,000

    FlagHumanApproval --> WriteAuditLog: Status = pending_approval
    AutoApproved --> DeductStock: Status = approved
    DeductStock --> WriteAuditLog

    WriteAuditLog --> [*]: Return PolicyResult
    Reject --> WriteAuditLog
```

---

## 🎨 Interface Screenshots

### 1. Hero & Architectural Proof Comparison
Styled directly after the Razorpay Buildathon landing page aesthetic (dark obsidian `#0B0B0E`, warm gold accents `#E5A93C`, and Satoshi typography):

![Hero & Architectural Proof](docs/images/hero.png)

### 2. LangGraph Agent Output, Policy Cart & Auto-Approved Gate
Showing parsed natural language constraints (`budget: 1500`, `skin_type: oily`, `concern: acne`), policy-enriched cart, and `✓ AUTO-APPROVED (≤ ₹2,000)` decision badge:

![Agent Output & Policy Gate](docs/images/cart_policy.png)

### 3. Live Real-Time Audit Log Terminal
Stream of immutable audit trail entries logged directly into PostgreSQL:

![Live Audit Trail Terminal](docs/images/audit_log.png)

---

## 🚀 Key Features

- **🤖 3-Node LangGraph Buyer Agent (`agent.py`)**:
  - `understand_constraints`: Extracts structured shopping constraints from natural language requests.
  - `search_catalog`: Queries PostgreSQL catalog using structured filters.
  - `propose_cart`: Selects optimal items within budget constraints.
- **🛡️ Pure Python Deterministic Policy Engine (`policy.py`)**:
  - **Zero LLM Calls**: 100% predictable, testable, and deterministic execution.
  - **Price Hallucination Safeguard**: Re-queries DB price for every item. Rejects tampered carts.
  - **Stock Validation**: Prevents out-of-stock purchases.
  - **Hard Spend Limit**: Rejects carts over ₹5,000.
  - **Human Approval Gate**: Orders > ₹2,000 require explicit human sign-off before Razorpay payment links are generated.
  - **SHA-256 Idempotency Keying**: Hash of sorted `(product_id, quantity)` pairs prevents duplicate charges.
- **💳 Official Razorpay Python SDK Integration (`razorpay_client.py`)**:
  - Encapsulated calls for `create_order`, `create_payment_link`, and `verify_webhook_signature`.
  - Full exception handling ensuring API failures never crash the backend.
- **🌐 ACP / UAP Agent-Readable Catalog Feed (`/catalog.json`)**:
  - Exposes catalog in schema.org DataFeed format for external AI buyer-agents.
- **📋 Immutable Audit Trail (`/audit-log`)**:
  - Comprehensive logging of every `system`, `agent`, `policy`, and `human` action in PostgreSQL.

---

## 🛠️ Tech Stack

- **Backend Framework**: FastAPI 0.141.1 (Python 3.13)
- **Database**: PostgreSQL (Supabase) + SQLAlchemy 2.0 ORM
- **Agent Framework**: LangGraph 1.2 + LangChain Core
- **LLM Engine**: Groq (Llama 3.3 70B / Llama 3 8B) & Anthropic (Claude 3.5 Sonnet) with smart rule-based fallback
- **Payments**: Official `razorpay` Python SDK 2.0.1 (Test Mode)
- **Frontend**: Next.js 15 (App Router, TypeScript) + Vanilla CSS Modules (Buildathon Theme)

---

## ⚡ Quick Start Guide

### Prerequisites
- Python 3.11+
- Node.js 18+
- Supabase PostgreSQL Database (or local Postgres)
- Razorpay Test-Mode Keys (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`)

### 1. Clone the Repository
```bash
git clone https://github.com/TechySan031/RazorGrowth-Agent.git
cd RazorGrowth-Agent
```

### 2. Configure Environment Variables
Copy `.env.example` to `backend/.env`:
```bash
cp .env.example backend/.env
```
Fill in your credentials in `backend/.env`:
```env
DATABASE_URL=postgresql://postgres:password@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres
RAZORPAY_KEY_ID=rzp_test_XXXXXXXXXXXXXX
RAZORPAY_KEY_SECRET=XXXXXXXXXXXXXXXXXXXXXXXX
RAZORPAY_WEBHOOK_SECRET=razorgrowth_dev_secret_2026

# Free LLM Provider (Get 100% free key from console.groq.com)
GROQ_API_KEY=gsk_your_free_groq_key_here
```

### 3. Backend Setup
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate      # On Windows (or 'source venv/bin/activate' on Linux/Mac)
pip install -r requirements.txt

# Seed 25 synthetic skincare products into PostgreSQL
python seed.py

# Start FastAPI server on port 8000
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Frontend Setup
Open a new terminal window:
```bash
cd frontend
npm install
npm run dev
```
Open **[http://localhost:3000](http://localhost:3000)** (or `http://localhost:3001`) in your browser.

---

## 📡 API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health status & ACP protocol version |
| `GET` | `/catalog.json` | Agent-Readable Storefront Feed (ACP / UAP standard) |
| `GET` | `/products` | List & filter catalog products |
| `POST` | `/agent/shop` | Run buyer-agent $\rightarrow$ Validate through Policy Engine $\rightarrow$ Return `PolicyResult` |
| `POST` | `/orders/{id}/approve` | Approve a `pending_approval` order and generate Razorpay payment link |
| `POST` | `/webhooks/razorpay` | Verify Razorpay webhook signature & mark order as `paid` |
| `GET` | `/audit-log` | Return recent audit trail entries (newest first) |
| `GET` | `/orders/{id}` | Return order details + full audit history |
| `POST` | `/simulate-attack` | Adversarial Attack & Failure Mode Simulator |

---

## 📄 License & Hackathon Attribution

Built for the **Razorpay AI Buildathon 2026** (*Track 01: AI Growth & Agentic Commerce*).  
Open-source under the MIT License.
