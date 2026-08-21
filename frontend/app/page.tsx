"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import s from "./page.module.css";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/* ── Interfaces ──────────────────────────────────────────────────────────── */
interface CartItem {
  product_id: number;
  name?: string;
  brand?: string;
  category?: string;
  quantity: number;
  unit_price?: number;
  line_total?: number;
  unit_price_display?: string;
  line_total_display?: string;
  price?: number;
}

interface AgentResult {
  constraints: Record<string, unknown>;
  matching_products_count: number;
  proposed_cart: CartItem[];
  reasoning: string;
  error?: string | null;
}

interface PolicyResult {
  approved: boolean;
  needs_approval: boolean;
  reason: string;
  order_id: number | null;
  cart_details: CartItem[];
  total_amount: number;
}

interface ShopResponse {
  agent: AgentResult;
  policy: PolicyResult;
}

interface AuditEntry {
  id: number;
  timestamp: string;
  actor: string;
  action: string;
  details: Record<string, unknown> | null;
  order_id: number | null;
}

/* ── Main Component ──────────────────────────────────────────────────────── */
export default function Home() {
  // Mouse Ambient Glow state
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  // Sound Toggle state
  const [soundOn, setSoundOn] = useState(false);

  // Shop state
  const [request, setRequest] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [shopResult, setShopResult] = useState<ShopResponse | null>(null);
  const [approving, setApproving] = useState(false);
  const [paymentLink, setPaymentLink] = useState<string | null>(null);

  const [auditLog, setAuditLog] = useState<AuditEntry[]>([]);

  // ── 3. Web Audio Click Synthesizer ──────────────────────────────────
  const playClickSound = useCallback(() => {
    if (!soundOn) return;
    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "sine";
      osc.frequency.setValueAtTime(800, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(400, ctx.currentTime + 0.04);

      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.04);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(ctx.currentTime + 0.04);
    } catch {
      /* swallow web audio restriction */
    }
  }, [soundOn]);

  // ── 4. Submit NL Shop Request ────────────────────────────────────────
  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!request.trim()) return;

    playClickSound();
    setLoading(true);
    setError(null);
    setShopResult(null);
    setPaymentLink(null);

    try {
      const res = await fetch(`${API}/agent/shop`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request: request.trim() }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Server error ${res.status}`);
      }

      const data: ShopResponse = await res.json();
      setShopResult(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  // ── 5. Approve Order ────────────────────────────────────────────────
  const handleApprove = async (orderId: number) => {
    playClickSound();
    setApproving(true);
    setError(null);

    try {
      const res = await fetch(`${API}/orders/${orderId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Approval failed (${res.status})`);
      }

      const data = await res.json();
      setPaymentLink(data.payment_link || null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setApproving(false);
    }
  };

  // ── 6. Poll Audit Log ───────────────────────────────────────────────
  const fetchAuditLog = useCallback(async () => {
    try {
      const res = await fetch(`${API}/audit-log?limit=30`);
      if (res.ok) {
        const data = await res.json();
        setAuditLog(data.entries || []);
      }
    } catch {
      /* swallow */
    }
  }, []);

  useEffect(() => {
    fetchAuditLog();
    const interval = setInterval(fetchAuditLog, 3000);
    return () => clearInterval(interval);
  }, [fetchAuditLog]);

  // ── Helpers ──────────────────────────────────────────────────────────
  const actorClass = (actor: string) => {
    switch (actor) {
      case "agent": return s.actorAgent;
      case "policy": return s.actorPolicy;
      case "system": return s.actorSystem;
      case "human": return s.actorHuman;
      default: return s.actorSystem;
    }
  };

  const formatTs = (ts: string) => {
    try {
      return new Date(ts).toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        day: "2-digit",
        month: "short",
      });
    } catch {
      return ts;
    }
  };

  const renderBadge = (policy: PolicyResult) => {
    if (!policy.approved && !policy.needs_approval) {
      return <span className={`${s.policyBadge} ${s.badgeRejected}`}>✕ Rejected by Policy</span>;
    }
    if (policy.needs_approval) {
      return <span className={`${s.policyBadge} ${s.badgePending}`}>⏳ Flagged for Approval (&gt; ₹2,000)</span>;
    }
    return <span className={`${s.policyBadge} ${s.badgeApproved}`}>✓ Auto-Approved (&le; ₹2,000)</span>;
  };

  /* ── Render Page ─────────────────────────────────────────────────────── */
  return (
    <div className="bg-grid" style={{ minHeight: "100vh" }}>
      {/* Mouse Tracking Ambient Glow Overlay */}
      <div
        className={s.mouseGlow}
        style={{
          background: `radial-gradient(650px circle at ${mousePos.x}px ${mousePos.y}px, rgba(229, 169, 60, 0.08), transparent 80%)`,
        }}
      />


      <div className={s.container}>
        {/* Navbar */}
        <nav className={s.navbar}>
          <a className={s.brand} href="#" onMouseEnter={playClickSound}>
            Razorpay <span className={s.brandHighlight}>/razorgrowth-agent</span>
          </a>
          <div className={s.navRight}>
            <button
              className={s.soundBtn}
              onClick={() => {
                setSoundOn(!soundOn);
                playClickSound();
              }}
              title="Toggle audio feedback"
            >
              <div className={s.eqWave}>
                <span className={`${s.eqBar} ${soundOn ? s.eqBarPlaying : ""}`} />
                <span className={`${s.eqBar} ${soundOn ? s.eqBarPlaying : ""}`} />
                <span className={`${s.eqBar} ${soundOn ? s.eqBarPlaying : ""}`} />
              </div>
              <span>{soundOn ? "sound on" : "sound off"}</span>
            </button>

            <a
              className={s.applyPill}
              href="#shop-input"
              onClick={playClickSound}
            >
              Test Agent →
            </a>
          </div>
        </nav>

        {/* Hero Banner */}
        <section className={s.hero}>
          <div className={s.heroSmallTag}>Razorpay AI Buildathon Submission — Track 01</div>
          <h1 className={s.heroMainTitle}>
            Every money action <span className={s.heroGold}>explainable</span>,{" "}
            <span className={s.heroGold}>bounded</span> &amp; <span className={s.heroGold}>gated</span>.
          </h1>
          <p className={s.heroSubtitle}>
            An AI buyer-agent discovers synthetic merchant products and proposes a cart under stated constraints. 
            A separate, 100% deterministic policy layer validates every action before any real money moves on Razorpay test-mode APIs.
          </p>

          {/* Proof vs Resume Cards */}
          <div className={s.proofGrid}>
            <div className={s.proofCard}>
              <div className={s.proofLabel}>THE UNBOUNDED AGENT (HIGH RISK)</div>
              <ul className={s.proofList}>
                <li className={s.proofItemOld}>LLM calls Razorpay APIs directly</li>
                <li className={s.proofItemOld}>Price hallucinations drain merchant funds</li>
                <li className={s.proofItemOld}>No idempotency — duplicate retries double charge</li>
                <li className={s.proofItemOld}>Zero explainability or audit trail</li>
              </ul>
            </div>
            <div className={`${s.proofCard} ${s.proofCardGold}`}>
              <div className={`${s.proofLabel} ${s.proofLabelGold}`}>THE RAZORGROWTH GATE (BUILDATHON PROOF)</div>
              <ul className={s.proofList}>
                <li className={s.proofItemNew}>
                  <span className={s.plusSign}>+</span> Architectural split: Agent ONLY proposes carts
                </li>
                <li className={s.proofItemNew}>
                  <span className={s.plusSign}>+</span> Deterministic policy re-checks catalog price &amp; stock
                </li>
                <li className={s.proofItemNew}>
                  <span className={s.plusSign}>+</span> SHA-256 idempotency key prevents duplicate charges
                </li>
                <li className={s.proofItemNew}>
                  <span className={s.plusSign}>+</span> Hard ₹5,000 spend cap + &gt;₹2,000 human approval gate
                </li>
              </ul>
            </div>
          </div>
        </section>

        {/* AGENT SHOPPING INPUT FORM */}
        <section className={s.shopSection}>
          <h2 className={s.sectionTitle}>🛒 Natural Language Agentic Shopping</h2>
          <form className={s.shopForm} onSubmit={handleSubmit}>
            <input
              id="shop-input"
              className={s.shopInput}
              type="text"
              value={request}
              onChange={(e) => setRequest(e.target.value)}
              placeholder="e.g. I have oily skin, budget ₹1500, need something for acne…"
              disabled={loading}
            />
            <button
              id="shop-submit"
              className={s.shopBtn}
              type="submit"
              disabled={loading}
              onMouseEnter={playClickSound}
            >
              {loading ? "Agent Thinking…" : "Run Buyer Agent →"}
            </button>
          </form>
        </section>

        {/* Global Error Banner */}
        {error && <div className={s.error}>⚠ Error: {error}</div>}

        {/* Loading Indicator */}
        {loading && (
          <div className={s.loading}>
            <span className={s.spinner} />
            LangGraph buyer-agent is parsing constraints &amp; catalog...
          </div>
        )}

        {/* SHOP AGENT & POLICY RESULT CARDS */}
        {shopResult && (
          <>
            {/* Agent Parsed Constraints & Reasoning */}
            <div className={s.card}>
              <div className={s.cardTitle}>🤖 LangGraph Agent Output</div>
              <div className={s.tagsGrid}>
                {Object.entries(shopResult.agent.constraints).map(([k, v]) =>
                  v != null ? (
                    <span key={k} className={s.tag}>
                      {k}: {String(v)}
                    </span>
                  ) : null
                )}
              </div>
              <div className={s.reasoning}>&quot;{shopResult.agent.reasoning}&quot;</div>
              {shopResult.agent.error && <div className={s.error}>{shopResult.agent.error}</div>}
            </div>

            {/* Proposed Cart Table */}
            <div className={s.card}>
              <div className={s.cardTitle}>🛍️ Policy Enriched Cart</div>
              {shopResult.policy.cart_details.length > 0 ? (
                <>
                  <table className={s.cartTable}>
                    <thead>
                      <tr>
                        <th>Product</th>
                        <th>Category</th>
                        <th>Qty</th>
                        <th>Unit Price</th>
                        <th>Line Total</th>
                      </tr>
                    </thead>
                    <tbody>
                      {shopResult.policy.cart_details.map((item, i) => (
                        <tr key={i}>
                          <td>
                            <strong>{item.name || `Product #${item.product_id}`}</strong>
                            {item.brand && (
                              <span style={{ color: "var(--text-muted)", marginLeft: 6, fontSize: "0.8rem" }}>
                                ({item.brand})
                              </span>
                            )}
                          </td>
                          <td style={{ color: "var(--text-muted)", textTransform: "capitalize" }}>
                            {item.category || "skincare"}
                          </td>
                          <td>{item.quantity}</td>
                          <td>{item.unit_price_display || `₹${(item.unit_price || 0) / 100}`}</td>
                          <td>{item.line_total_display || `₹${(item.line_total || 0) / 100}`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className={s.cartTotal}>
                    Cart Total: ₹{(shopResult.policy.total_amount / 100).toFixed(2)}
                  </div>
                </>
              ) : (
                <p className={s.empty}>No items in cart</p>
              )}
            </div>

            {/* Policy Decision Card */}
            <div className={s.card}>
              <div className={s.cardTitle}>
                🛡️ Policy Layer Gate {renderBadge(shopResult.policy)}
              </div>
              <p className={s.policyReason}>{shopResult.policy.reason}</p>

              {/* Human Approval Button (> ₹2,000) */}
              {shopResult.policy.needs_approval && shopResult.policy.order_id && !paymentLink && (
                <button
                  id="approve-btn"
                  className={s.approveBtn}
                  onClick={() => handleApprove(shopResult.policy.order_id!)}
                  disabled={approving}
                  onMouseEnter={playClickSound}
                >
                  {approving ? "Generating Payment Link..." : "✓ Human Approval — Generate Razorpay Payment Link"}
                </button>
              )}

              {/* Razorpay Payment Link */}
              {paymentLink && (
                <a
                  id="payment-link"
                  className={s.paymentLink}
                  href={paymentLink}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={playClickSound}
                >
                  💳 Open Razorpay Test Payment Link ({paymentLink}) →
                </a>
              )}
            </div>
          </>
        )}

        {/* LIVE AUDIT LOG SECTION */}
        <section className={s.auditSection}>
          <h2 className={s.sectionTitle}>
            📋 Live Audit Trail
            <span className={s.badgeTag}>Immutable Postgres Log</span>
          </h2>
          <div className={s.auditScroll}>
            {auditLog.length > 0 ? (
              <table className={s.auditTable}>
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Actor</th>
                    <th>Action</th>
                    <th>Order #</th>
                    <th>Details Payload</th>
                  </tr>
                </thead>
                <tbody>
                  {auditLog.map((entry) => (
                    <tr key={entry.id}>
                      <td style={{ whiteSpace: "nowrap" }}>{formatTs(entry.timestamp)}</td>
                      <td>
                        <span className={`${s.actorBadge} ${actorClass(entry.actor)}`}>
                          {entry.actor}
                        </span>
                      </td>
                      <td>{entry.action}</td>
                      <td>{entry.order_id ? `#${entry.order_id}` : "—"}</td>
                      <td>
                        <pre className={s.detailsPre}>
                          {entry.details ? JSON.stringify(entry.details, null, 2) : "—"}
                        </pre>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className={s.empty}>No audit log entries recorded yet. Run a shopping query to generate logs.</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
