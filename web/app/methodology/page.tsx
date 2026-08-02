import type { Metadata } from "next";
import {
  evaluateOffset,
  firstYearInterestCostOfFailure,
  lifetimeInterestSaving,
  yearsSaved,
} from "@/lib/offset-math";
import { ASIC_FACTS } from "@/lib/config";
import { runAdversarialSuite } from "@/lib/guardrails";

export const metadata: Metadata = {
  title: "Methodology",
};

export default function MethodologyPage() {
  const impact = evaluateOffset({
    principal: ASIC_FACTS.appendix1.principal,
    annualRate: ASIC_FACTS.appendix1.rate,
    termMonths: ASIC_FACTS.appendix1.termMonths,
    offsetBalance: ASIC_FACTS.appendix1.offset,
    dayCount: "monthly",
  });
  const year1 = firstYearInterestCostOfFailure(impact);
  const life = lifetimeInterestSaving(impact);
  const ys = yearsSaved(impact);
  const year1Err =
    (year1 - ASIC_FACTS.appendix1.publishedYear1Extra) /
    ASIC_FACTS.appendix1.publishedYear1Extra;
  const gate = runAdversarialSuite();

  return (
    <div className="space-y-8 max-w-3xl">
      <header className="space-y-2">
        <h1 className="font-serif text-4xl">Methodology & ASIC anchor</h1>
        <p className="text-stone-600">
          Why the defaults are reasonable (Instrument 2026/41 condition 8(1)(d)),
          and how the engine compares to the regulator&apos;s published worked
          example.
        </p>
      </header>

      <section className="space-y-3">
        <h2 className="font-serif text-2xl">Engine</h2>
        <p className="text-stone-600 leading-relaxed">
          Interest accrues on max(loan balance − effective offset, 0). The
          contractual repayment is held constant across linked and unlinked
          scenarios — the defining property of an Australian offset account, and
          the reason failures are invisible to borrowers (ASIC REP 837).
        </p>
        <p className="text-stone-600 leading-relaxed">
          Source of truth for validation:{" "}
          <a className="underline" href={ASIC_FACTS.pdfUrl} target="_blank" rel="noreferrer">
            {ASIC_FACTS.report}, Appendix 1
          </a>
          .
        </p>
      </section>

      <section className="rounded-sm border border-stone-200 bg-white/70 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-stone-100 text-left">
            <tr>
              <th className="p-3">Metric</th>
              <th className="p-3">ASIC published</th>
              <th className="p-3">This engine</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-t border-stone-100">
              <td className="p-3">Year-1 extra interest if unlinked</td>
              <td className="p-3">&quot;over $3,000&quot;</td>
              <td className="p-3">
                ${year1.toLocaleString("en-AU", { maximumFractionDigits: 0 })} (
                {(year1Err * 100).toFixed(1)}% vs $3,000 floor wording)
              </td>
            </tr>
            <tr className="border-t border-stone-100">
              <td className="p-3">Lifetime interest foregone</td>
              <td className="p-3">&quot;nearly $230,000&quot;</td>
              <td className="p-3">
                ${life.toLocaleString("en-AU", { maximumFractionDigits: 0 })}
              </td>
            </tr>
            <tr className="border-t border-stone-100">
              <td className="p-3">Additional years to repay</td>
              <td className="p-3">&quot;additional four years&quot;</td>
              <td className="p-3">{ys.toFixed(2)} years</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section className="space-y-3">
        <h2 className="font-serif text-2xl">Default assumptions</h2>
        <ul className="list-disc pl-5 text-stone-600 space-y-1">
          <li>6.25% p.a. — rate used in ASIC&apos;s Appendix 1 example.</li>
          <li>2.5% inflation for present value — RBA-style mid-band convention for disclosure.</li>
          <li>Monthly day-count option for direct appendix comparison; actual/365|366 also available.</li>
          <li>Constant offset balance — behavioural precondition disclosed on the calculator.</li>
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="font-serif text-2xl">Compliance guardrails</h2>
        <p className="text-stone-600">
          Every outbound string is scanned by a deterministic denylist (lenders,
          advice language, superannuation, absolute claims). Release gate:{" "}
          {gate.must_block_count} must-block / {gate.must_pass_count} must-pass.
          Current suite:{" "}
          <strong className={gate.passed ? "text-teal-800" : "text-red-700"}>
            {gate.passed ? "PASSED" : "FAILED"}
          </strong>
          .
        </p>
      </section>
    </div>
  );
}
