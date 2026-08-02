"use client";

import { useMemo, useState } from "react";
import { DisclosurePanel } from "@/components/DisclosurePanel";
import {
  evaluateOffset,
  firstYearInterestCostOfFailure,
  lifetimeInterestSaving,
  presentValue,
  yearsSaved,
} from "@/lib/offset-math";

function money(n: number) {
  return new Intl.NumberFormat("en-AU", {
    style: "currency",
    currency: "AUD",
    maximumFractionDigits: 0,
  }).format(n);
}

export function CalculatorClient() {
  const [principal, setPrincipal] = useState(750_000);
  const [ratePct, setRatePct] = useState(6.25);
  const [termYears, setTermYears] = useState(30);
  const [offset, setOffset] = useState(50_000);
  const [inflationPct, setInflationPct] = useState(2.5);
  const [dayCount, setDayCount] = useState<"monthly" | "actual">("monthly");

  const result = useMemo(() => {
    const impact = evaluateOffset({
      principal,
      annualRate: ratePct / 100,
      termMonths: Math.round(termYears * 12),
      offsetBalance: offset,
      dayCount,
    });
    const year1 = firstYearInterestCostOfFailure(impact);
    const life = lifetimeInterestSaving(impact);
    const ys = yearsSaved(impact);
    const pv = presentValue(life, Math.max(ys / 2, 0), inflationPct / 100);
    return { year1, life, ys, pv, repayment: impact.loanWithoutOffset.scheduledRepayment };
  }, [principal, ratePct, termYears, offset, inflationPct, dayCount]);

  return (
    <div className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
      <form
        className="space-y-4 rounded-sm border border-stone-200 bg-white/70 p-5"
        onSubmit={(e) => e.preventDefault()}
      >
        <h2 className="font-serif text-xl">Assumptions (all editable)</h2>
        <Field label="Loan principal (AUD)" value={principal} onChange={setPrincipal} />
        <Field label="Annual interest rate (%)" value={ratePct} onChange={setRatePct} step={0.01} />
        <Field label="Term (years)" value={termYears} onChange={setTermYears} step={1} />
        <Field label="Average offset balance (AUD)" value={offset} onChange={setOffset} />
        <Field
          label="Inflation for present value (%)"
          value={inflationPct}
          onChange={setInflationPct}
          step={0.1}
        />
        <label className="block text-sm">
          <span className="text-stone-600">Day-count convention</span>
          <select
            className="mt-1 w-full rounded-sm border border-stone-300 bg-white px-3 py-2"
            value={dayCount}
            onChange={(e) => setDayCount(e.target.value as "monthly" | "actual")}
          >
            <option value="monthly">Monthly (nominal / 12) — ASIC appendix convention</option>
            <option value="actual">Actual days (365/366)</option>
          </select>
        </label>
        <p className="text-xs text-stone-500">
          Defaults mirror ASIC REP 837 Appendix 1 (AUD 750k / 6.25% / 30y / AUD 50k
          offset). Product category only — no lender or product names.
        </p>
      </form>

      <div className="space-y-4">
        <div className="rounded-sm border border-stone-200 bg-white/80 p-5 space-y-3">
          <h2 className="font-serif text-xl">Estimate</h2>
          <Row
            label="Scheduled monthly repayment (unchanged with offset)"
            value={money(result.repayment)}
          />
          <Row
            label="Year-1 interest difference if offset not linked"
            value={`${money(result.year1)} (range depends on balance path)`}
          />
          <Row
            label="Lifetime interest difference (nominal)"
            value={money(result.life)}
          />
          <Row
            label="Lifetime difference in today's dollars"
            value={money(result.pv)}
          />
          <Row label="Approximate years difference" value={result.ys.toFixed(2)} />
          <p className="text-sm text-stone-600 pt-2">
            Based on the assumptions entered, the estimated interest saved over
            the remaining term is {money(result.life)}, which is {money(result.pv)}{" "}
            in today&apos;s dollars at {inflationPct}% inflation. This estimate
            assumes the offset balance is maintained for the whole period. If the
            balance falls, the interest saved falls proportionately.
          </p>
          <button
            type="button"
            onClick={() => window.print()}
            className="no-print mt-2 rounded-sm border border-stone-300 px-4 py-2 text-sm hover:border-teal-700"
          >
            Print / save as PDF
          </button>
        </div>
        <DisclosurePanel />
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  step = 1,
}: {
  label: string;
  value: number;
  onChange: (n: number) => void;
  step?: number;
}) {
  return (
    <label className="block text-sm">
      <span className="text-stone-600">{label}</span>
      <input
        type="number"
        step={step}
        className="mt-1 w-full rounded-sm border border-stone-300 bg-white px-3 py-2"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5 border-b border-stone-100 pb-2">
      <span className="text-xs uppercase tracking-wide text-stone-500">{label}</span>
      <span className="font-medium text-stone-900">{value}</span>
    </div>
  );
}
