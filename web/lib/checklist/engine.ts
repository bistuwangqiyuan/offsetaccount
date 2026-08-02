import {
  evaluateOffset,
  firstYearInterestCostOfFailure,
  lifetimeInterestSaving,
  presentValue,
  yearsSaved,
} from "@/lib/offset-math";
import { guardedText, scan } from "@/lib/guardrails";
import { isRuleStale, rulesFor, type OffsetRule } from "@/lib/rules/seed";

export type TrailLoan = {
  row_index: number;
  lender_code: string;
  product_category: string;
  start_date: string;
  declared_offset: boolean;
  offset_balance_band: "none" | "under_10k" | "10k_50k" | "50k_100k" | "over_100k";
  last_change_date: string | null;
  loan_balance_band?: "under_250k" | "250k_500k" | "500k_750k" | "750k_1m" | "over_1m";
  annual_rate?: number;
};

export type ChecklistItem = {
  loan_ref: string; // Loan #N — never lender name
  priority: number;
  triggered_rule_key: string;
  rule_source_url: string;
  rule_scraped_at: string;
  stale: boolean;
  verification_steps: string[];
  interest_impact: {
    year1_nominal_low: number;
    year1_nominal_high: number;
    lifetime_nominal_mid: number;
    lifetime_pv_mid: number;
    years_saved_mid: number;
    assumptions_note: string;
  } | null;
  status: "verify" | "manual_review_required";
  narrative: string;
};

const BAND_MID: Record<TrailLoan["offset_balance_band"], number> = {
  none: 0,
  under_10k: 5_000,
  "10k_50k": 30_000,
  "50k_100k": 75_000,
  over_100k: 150_000,
};

const LOAN_MID: Record<NonNullable<TrailLoan["loan_balance_band"]>, number> = {
  under_250k: 200_000,
  "250k_500k": 375_000,
  "500k_750k": 625_000,
  "750k_1m": 875_000,
  over_1m: 1_250_000,
};

function impactFor(loan: TrailLoan) {
  const offset = BAND_MID[loan.offset_balance_band];
  if (offset <= 0 || !loan.declared_offset) return null;
  const principal = LOAN_MID[loan.loan_balance_band ?? "500k_750k"];
  const rate = loan.annual_rate ?? 0.0625;
  const impact = evaluateOffset({
    principal,
    annualRate: rate,
    termMonths: 360,
    offsetBalance: offset,
    dayCount: "monthly",
  });
  const year1 = firstYearInterestCostOfFailure(impact);
  const life = lifetimeInterestSaving(impact);
  const ys = yearsSaved(impact);
  return {
    year1_nominal_low: Math.round(year1 * 0.85),
    year1_nominal_high: Math.round(year1 * 1.15),
    lifetime_nominal_mid: Math.round(life),
    lifetime_pv_mid: Math.round(presentValue(life, ys / 2, 0.025)),
    years_saved_mid: Math.round(ys * 100) / 100,
    assumptions_note:
      "Band midpoints, 6.25% default rate unless supplied, 30-year term, monthly day-count; PV at 2.5% inflation over half the years-saved horizon. Figures are ranges conditioned on maintaining the offset balance.",
  };
}

function stepsFor(rule: OffsetRule, loan: TrailLoan): string[] {
  const steps = [
    `For Loan #${loan.row_index}, confirm with the lender's broker portal or statement whether the offset facility is currently linked.`,
    `Compare the statement interest line against the linked vs unlinked expectation for the period covering ${loan.last_change_date ?? loan.start_date}.`,
    `Record the source document date; this rule was last retrieved ${rule.scraped_at} from ${rule.source_url}.`,
  ];
  return steps.map((s) => guardedText(s));
}

function narrativeFor(
  loan: TrailLoan,
  rule: OffsetRule,
  stale: boolean,
): string {
  const base = stale
    ? `Loan #${loan.row_index}: rule "${rule.rule_key}" is past its freshness window — treat as manual review required rather than an automated finding.`
    : `Loan #${loan.row_index}: public rule "${rule.rule_key}" may apply given declared offset status and product category. Output is an item to verify, not a conclusion.`;
  return guardedText(base);
}

export function buildChecklist(loans: TrailLoan[]): {
  items: ChecklistItem[];
  blocked_count: number;
} {
  const items: ChecklistItem[] = [];
  let blocked = 0;

  for (const loan of loans) {
    if (!loan.declared_offset) continue;
    const rules = rulesFor(loan.lender_code, loan.product_category);
    if (rules.length === 0) {
      const text = guardedText(
        `Loan #${loan.row_index}: no seeded public rule matched this product category; schedule a manual review against the lender's current PDS.`,
      );
      items.push({
        loan_ref: `Loan #${loan.row_index}`,
        priority: 50,
        triggered_rule_key: "no_seed_rule",
        rule_source_url: "https://moneysmart.gov.au/home-loans/offset-accounts",
        rule_scraped_at: "2026-07-29",
        stale: false,
        verification_steps: [
          guardedText(
            `Obtain the current product disclosure for Loan #${loan.row_index} and confirm offset link requirements.`,
          ),
        ],
        interest_impact: impactFor(loan),
        status: "manual_review_required",
        narrative: text,
      });
      continue;
    }

    for (const rule of rules) {
      const stale = isRuleStale(rule);
      try {
        const narrative = narrativeFor(loan, rule, stale);
        if (scan(narrative).blocked) {
          blocked++;
          continue;
        }
        items.push({
          loan_ref: `Loan #${loan.row_index}`,
          priority: stale ? 10 : rule.rule_key.includes("link") ? 90 : 70,
          triggered_rule_key: rule.rule_key,
          rule_source_url: rule.source_url,
          rule_scraped_at: rule.scraped_at,
          stale,
          verification_steps: stepsFor(rule, loan),
          interest_impact: impactFor(loan),
          status: stale ? "manual_review_required" : "verify",
          narrative,
        });
      } catch {
        blocked++;
      }
    }
  }

  items.sort((a, b) => b.priority - a.priority);
  return { items, blocked_count: blocked };
}
