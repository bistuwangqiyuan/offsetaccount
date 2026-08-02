"use client";

import { useState } from "react";
import { SAMPLE_CSV } from "@/lib/checklist/csv";
import type { ChecklistItem } from "@/lib/checklist/engine";

type Billing = {
  enabled: boolean;
  price_monthly_ex_gst_aud: number;
  note: string;
};

export function BrokerWorkbench({ billing }: { billing: Billing }) {
  const [csv, setCsv] = useState(SAMPLE_CSV);
  const [items, setItems] = useState<ChecklistItem[] | null>(null);
  const [summary, setSummary] = useState<Record<string, number> | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [audit, setAudit] = useState<unknown[] | null>(null);

  async function runVerify() {
    setLoading(true);
    setError("");
    const res = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ csv, label: "Workbench run" }),
    });
    const data = await res.json();
    setLoading(false);
    if (!res.ok) {
      setError(
        data.errors?.join("; ") ?? data.error ?? "Verification failed",
      );
      return;
    }
    setItems(data.items);
    setSummary(data.summary);
  }

  async function loadAudit() {
    const res = await fetch("/api/audit");
    const data = await res.json();
    if (res.ok) setAudit(data.rows);
  }

  async function tryCheckout() {
    const email = prompt("Work email for Stripe Checkout (will fail while billing disabled)");
    if (!email) return;
    const res = await fetch("/api/billing/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    const data = await res.json();
    if (data.url) window.location.href = data.url;
    else alert(data.error ?? data.note ?? "Billing disabled");
  }

  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <h2 className="font-serif text-2xl">1. Trail book CSV</h2>
        <p className="text-sm text-stone-600">
          Columns: lender_code, product_category, start_date, declared_offset,
          offset_balance_band, last_change_date [, loan_balance_band, annual_rate].
          Use seeded codes MAJOR_BANK_A, MUTUAL_B, NONBANK_C. Lender codes stay
          internal — checklist output uses Loan #N only.
        </p>
        <textarea
          className="w-full min-h-[180px] rounded-sm border border-stone-300 bg-white p-3 font-mono text-xs"
          value={csv}
          onChange={(e) => setCsv(e.target.value)}
        />
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={runVerify}
            disabled={loading}
            className="rounded-sm bg-teal-800 px-4 py-2 text-sm text-white disabled:opacity-60"
          >
            {loading ? "Running…" : "Generate verification checklist"}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-sm border border-stone-300 px-4 py-2 text-sm no-print"
          >
            Export PDF (print)
          </button>
          <button
            type="button"
            onClick={loadAudit}
            className="rounded-sm border border-stone-300 px-4 py-2 text-sm no-print"
          >
            Load audit log
          </button>
          <button
            type="button"
            onClick={tryCheckout}
            className="rounded-sm border border-stone-300 px-4 py-2 text-sm no-print"
          >
            Checkout (AUD {billing.price_monthly_ex_gst_aud}/mo)
          </button>
        </div>
        <p className="text-xs text-stone-500">{billing.note}</p>
        {error && <p className="text-sm text-red-700">{error}</p>}
      </section>

      {summary && (
        <p className="text-sm text-stone-600">
          Loans: {summary.loan_count} · Checklist items: {summary.item_count} ·
          Guardrail drops: {summary.blocked_count}
        </p>
      )}

      {items && (
        <section className="space-y-4">
          <h2 className="font-serif text-2xl">2. Items to verify</h2>
          {items.map((item, i) => (
            <article
              key={`${item.loan_ref}-${item.triggered_rule_key}-${i}`}
              className="rounded-sm border border-stone-200 bg-white/80 p-4 space-y-2"
            >
              <div className="flex flex-wrap justify-between gap-2">
                <h3 className="font-medium">
                  {item.loan_ref} · {item.triggered_rule_key}
                </h3>
                <span className="text-xs uppercase tracking-wide text-stone-500">
                  {item.status} · priority {item.priority}
                </span>
              </div>
              <p className="text-sm text-stone-700">{item.narrative}</p>
              <p className="text-xs text-stone-500">
                Source retrieved {item.rule_scraped_at}:{" "}
                <a
                  href={item.rule_source_url}
                  className="underline"
                  target="_blank"
                  rel="noreferrer"
                >
                  evidence link
                </a>
                {item.stale ? " · STALE — manual review required" : ""}
              </p>
              <ol className="list-decimal pl-5 text-sm text-stone-600 space-y-1">
                {item.verification_steps.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
              {item.interest_impact && (
                <p className="text-sm text-stone-600 border-t border-stone-100 pt-2">
                  Indicative interest impact if link failure confirmed (band
                  midpoints): year-1{" "}
                  {item.interest_impact.year1_nominal_low.toLocaleString()}–
                  {item.interest_impact.year1_nominal_high.toLocaleString()} AUD
                  nominal; lifetime mid{" "}
                  {item.interest_impact.lifetime_nominal_mid.toLocaleString()} AUD
                  (PV{" "}
                  {item.interest_impact.lifetime_pv_mid.toLocaleString()} AUD).{" "}
                  {item.interest_impact.assumptions_note}
                </p>
              )}
            </article>
          ))}
        </section>
      )}

      {audit && (
        <section className="no-print space-y-2">
          <h2 className="font-serif text-2xl">Audit log</h2>
          <pre className="overflow-auto rounded-sm border border-stone-200 bg-stone-50 p-3 text-xs">
            {JSON.stringify(audit, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}
