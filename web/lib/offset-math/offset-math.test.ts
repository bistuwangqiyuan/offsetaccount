import { describe, expect, it } from "vitest";
import {
  detectInterestDiscrepancy,
  evaluateOffset,
  firstYearInterestCostOfFailure,
  lifetimeInterestSaving,
  scheduledMonthlyRepayment,
  simulateLoan,
  yearsSaved,
} from "./index";

const ASIC_PRINCIPAL = 750_000;
const ASIC_RATE = 0.0625;
const ASIC_TERM_MONTHS = 360;
const ASIC_OFFSET = 50_000;

function asicCase() {
  return evaluateOffset({
    principal: ASIC_PRINCIPAL,
    annualRate: ASIC_RATE,
    termMonths: ASIC_TERM_MONTHS,
    offsetBalance: ASIC_OFFSET,
    dayCount: "monthly",
  });
}

describe("ASIC REP 837 Appendix 1", () => {
  it("repayment matches standard amortisation (~$4,617/month)", () => {
    const repayment = scheduledMonthlyRepayment(
      ASIC_PRINCIPAL,
      ASIC_RATE,
      ASIC_TERM_MONTHS,
    );
    expect(repayment).toBeCloseTo(4617.88, 0);
  });

  it('first-year extra interest is "over $3,000"', () => {
    const cost = firstYearInterestCostOfFailure(asicCase());
    expect(cost).toBeGreaterThan(3000);
    expect(cost).toBeLessThan(3300);
  });

  it("first-year benefit is close to offset × rate", () => {
    const cost = firstYearInterestCostOfFailure(asicCase());
    const simpleAnchor = ASIC_OFFSET * ASIC_RATE;
    expect(cost / simpleAnchor).toBeGreaterThan(0.95);
    expect(cost / simpleAnchor).toBeLessThan(1.05);
  });

  it("lifetime saving is nearly $230,000", () => {
    const saving = lifetimeInterestSaving(asicCase());
    expect(saving / 230_000).toBeGreaterThan(0.98);
    expect(saving / 230_000).toBeLessThan(1.02);
  });

  it("term extension is about four years", () => {
    const years = yearsSaved(asicCase());
    expect(years).toBeGreaterThan(3.75);
    expect(years).toBeLessThan(4.25);
  });

  it("offset does not change the repayment", () => {
    const impact = asicCase();
    expect(impact.loanWithOffset.scheduledRepayment).toBeCloseTo(
      impact.loanWithoutOffset.scheduledRepayment,
    );
  });
});

describe("engine properties", () => {
  it("zero offset is a no-op", () => {
    const impact = evaluateOffset({
      principal: 500_000,
      annualRate: 0.06,
      termMonths: 360,
      offsetBalance: 0,
    });
    expect(lifetimeInterestSaving(impact)).toBeCloseTo(0, 5);
    expect(yearsSaved(impact)).toBeCloseTo(0, 8);
  });

  it("partial offset delivers partial benefit", () => {
    const full = evaluateOffset({
      principal: 750_000,
      annualRate: 0.0625,
      termMonths: 360,
      offsetBalance: 50_000,
      offsetShare: 1,
    });
    const half = evaluateOffset({
      principal: 750_000,
      annualRate: 0.0625,
      termMonths: 360,
      offsetBalance: 50_000,
      offsetShare: 0.5,
    });
    const ratio =
      lifetimeInterestSaving(half) / lifetimeInterestSaving(full);
    expect(ratio).toBeGreaterThan(0.45);
    expect(ratio).toBeLessThan(0.55);
  });

  it("offset larger than loan stops interest", () => {
    const result = simulateLoan({
      principal: 100_000,
      annualRate: 0.06,
      termMonths: 360,
      offsetBalance: 150_000,
      dayCount: "monthly",
    });
    const interest = result.schedule.reduce(
      (s, r) => s + r.interestCharged,
      0,
    );
    expect(interest).toBeCloseTo(0, 5);
  });

  it("loan fully amortises over its term without offset", () => {
    const result = simulateLoan({
      principal: 750_000,
      annualRate: 0.0625,
      termMonths: 360,
      dayCount: "monthly",
    });
    expect(result.schedule.length).toBe(360);
    expect(result.schedule[result.schedule.length - 1].closingBalance).toBeCloseTo(
      0,
      0,
    );
  });
});

describe("discrepancy detection", () => {
  const params = {
    loanBalance: 600_000,
    offsetBalance: 40_000,
    annualRate: 0.061,
    daysInPeriod: 31,
  };

  function expected(offset: number) {
    return (
      ((params.loanBalance - offset) * params.annualRate) / 365 * params.daysInPeriod
    );
  }

  it("detects offset correctly applied", () => {
    const out = detectInterestDiscrepancy({
      statementInterest: expected(params.offsetBalance),
      ...params,
    });
    expect(out.verdict).toBe("consistent_with_offset_applied");
  });

  it("detects offset silently ignored", () => {
    const out = detectInterestDiscrepancy({
      statementInterest: expected(0),
      ...params,
    });
    expect(out.verdict).toBe("consistent_with_offset_ignored");
    expect(out.benefit_at_stake).toBeGreaterThan(0);
  });

  it("flags unexplained overcharge", () => {
    const out = detectInterestDiscrepancy({
      statementInterest: expected(0) * 1.5,
      ...params,
    });
    expect(out.verdict).toBe("unexplained_overcharge");
  });
});
