import type { Metadata } from "next";

export const metadata: Metadata = { title: "Legal opinion pack" };

const ITEMS = [
  {
    item: "B2B perimeter — software sold only to licensed brokers producing verification checklists is outside NCCP credit assistance by definition, not by exemption.",
    reason: "Core go-to-market legality; required before charging.",
  },
  {
    item: "Service terms allocating responsibility for broker-client communications and systemic model error across the book; PI insurance sizing.",
    reason: "Primary B2B residual risk form.",
  },
  {
    item: "Subscription fee for calculator/verification tool vs referral-fee wall under NCCP reg 25(5)(f).",
    reason: "Phase 1 revenue is subscription-only; boundary must be clean.",
  },
  {
    item: "SPA disclosure routing vs RG 167.76 'directly connected to' when marketing site and broker app share a domain.",
    reason: "Instrument 2026/41 calculator and B2B app coexistence.",
  },
  {
    item: "No UK launch; confirm AU-only marketing does not trigger FSMA s21.",
    reason: "Sequencing decision already taken; confirm copy.",
  },
];

export default function OpinionPackPage() {
  return (
    <div className="space-y-6 max-w-3xl">
      <header className="space-y-2">
        <h1 className="font-serif text-4xl">Legal opinion pack</h1>
        <p className="text-stone-600">
          Questions for an Australian-qualified lawyer before{" "}
          <code className="text-sm bg-stone-100 px-1">BILLING_ENABLED=true</code>.
          Derived from the project compliance architecture (
          <code className="text-sm">data/compliance.yaml</code>{" "}
          <code className="text-sm">legal_opinion_required</code>).
        </p>
      </header>
      <ol className="space-y-4 list-decimal pl-5">
        {ITEMS.map((it) => (
          <li key={it.item} className="text-stone-700">
            <p className="font-medium text-stone-900">{it.item}</p>
            <p className="text-sm text-stone-500 mt-1">{it.reason}</p>
          </li>
        ))}
      </ol>
      <p className="text-sm text-stone-500">
        This page is an internal briefing aid, not legal advice.
      </p>
    </div>
  );
}
