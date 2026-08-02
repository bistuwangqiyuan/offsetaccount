/**
 * Mortgage offset account interest and amortisation engine (TypeScript port).
 *
 * Validation anchor: ASIC REP 837 Appendix 1 worked example.
 * Source: https://download.asic.gov.au/media/piwpapu5/rep837-published-29-july-2026.pdf
 */

export const MONTHS_PER_YEAR = 12;

function daysInYear(d: Date): number {
  const y = d.getUTCFullYear();
  return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0 ? 366 : 365;
}

function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

function addMonths(d: Date, months: number): Date {
  const total = d.getUTCFullYear() * MONTHS_PER_YEAR + d.getUTCMonth() + months;
  const year = Math.floor(total / MONTHS_PER_YEAR);
  const month = total % MONTHS_PER_YEAR;
  const day = Math.min(d.getUTCDate(), daysInMonth(year, month + 1));
  return new Date(Date.UTC(year, month, day));
}

function addDays(d: Date, days: number): Date {
  const out = new Date(d.getTime());
  out.setUTCDate(out.getUTCDate() + days);
  return out;
}

export function scheduledMonthlyRepayment(
  principal: number,
  annualRate: number,
  termMonths: number,
): number {
  if (principal <= 0) return 0;
  if (termMonths <= 0) throw new Error("termMonths must be positive");
  const monthlyRate = annualRate / MONTHS_PER_YEAR;
  if (monthlyRate === 0) return principal / termMonths;
  const growth = (1 + monthlyRate) ** termMonths;
  return (principal * monthlyRate * growth) / (growth - 1);
}

export type DayCount = "actual" | "monthly";

export interface LoanTerms {
  principal: number;
  annualRate: number;
  termMonths: number;
  offsetBalance?: number;
  offsetShare?: number;
  monthlyFee?: number;
  annualPackageFee?: number;
  startDate?: Date;
  dayCount?: DayCount;
  repaymentOverride?: number | null;
}

export function effectiveOffset(terms: LoanTerms): number {
  return Math.max(0, (terms.offsetBalance ?? 0) * (terms.offsetShare ?? 1));
}

export interface MonthRecord {
  monthIndex: number;
  periodEnd: Date;
  openingBalance: number;
  offsetApplied: number;
  interestCharged: number;
  feesCharged: number;
  repayment: number;
  principalReduction: number;
  closingBalance: number;
  cumulativeInterest: number;
}

export interface LoanResult {
  terms: LoanTerms;
  scheduledRepayment: number;
  schedule: MonthRecord[];
}

export function monthsToRepay(result: LoanResult): number {
  if (!result.schedule.length) return 0;
  const last = result.schedule[result.schedule.length - 1];
  if (last.closingBalance > 1e-6) return result.schedule.length;
  const needed =
    last.openingBalance + last.interestCharged + last.feesCharged;
  if (last.repayment <= 0) return result.schedule.length;
  const fraction = Math.min(1, Math.max(0, needed / last.repayment));
  return result.schedule.length - 1 + fraction;
}

export function yearsToRepay(result: LoanResult): number {
  return monthsToRepay(result) / MONTHS_PER_YEAR;
}

export function totalInterest(result: LoanResult): number {
  return result.schedule.reduce((s, r) => s + r.interestCharged, 0);
}

export function interestInFirstMonths(
  result: LoanResult,
  months: number,
): number {
  return result.schedule
    .slice(0, months)
    .reduce((s, r) => s + r.interestCharged, 0);
}

export function interestInFirstYear(result: LoanResult): number {
  return interestInFirstMonths(result, MONTHS_PER_YEAR);
}

function dailyRate(annualRate: number, day: Date): number {
  return annualRate / daysInYear(day);
}

export function simulateLoan(
  terms: LoanTerms,
  maxMonths?: number,
): LoanResult {
  const repayment =
    terms.repaymentOverride != null
      ? terms.repaymentOverride
      : scheduledMonthlyRepayment(
          terms.principal,
          terms.annualRate,
          terms.termMonths,
        );
  const horizon = maxMonths ?? terms.termMonths;
  let balance = terms.principal;
  const offset = effectiveOffset(terms);
  let cumulativeInterest = 0;
  const schedule: MonthRecord[] = [];
  const startDate = terms.startDate ?? new Date(Date.UTC(2026, 6, 1));
  const dayCount = terms.dayCount ?? "actual";
  let periodStart = startDate;

  for (let i = 0; i < horizon; i++) {
    if (balance <= 1e-6) break;
    const periodEnd = addMonths(startDate, i + 1);
    const opening = balance;

    let interest = 0;
    if (dayCount === "monthly") {
      interest =
        Math.max(0, balance - offset) * (terms.annualRate / MONTHS_PER_YEAR);
    } else {
      let day = periodStart;
      const running = balance;
      while (day < periodEnd) {
        interest +=
          Math.max(0, running - offset) * dailyRate(terms.annualRate, day);
        day = addDays(day, 1);
      }
    }

    let fees = terms.monthlyFee ?? 0;
    if ((i + 1) % MONTHS_PER_YEAR === 0) {
      fees += terms.annualPackageFee ?? 0;
    }

    balance += interest + fees;
    const payment = Math.min(repayment, balance);
    balance -= payment;
    cumulativeInterest += interest;

    schedule.push({
      monthIndex: i + 1,
      periodEnd,
      openingBalance: opening,
      offsetApplied: Math.min(offset, opening),
      interestCharged: interest,
      feesCharged: fees,
      repayment: payment,
      principalReduction: payment - interest - fees,
      closingBalance: balance,
      cumulativeInterest,
    });
    periodStart = periodEnd;
  }

  return { terms, scheduledRepayment: repayment, schedule };
}

export interface OffsetImpact {
  loanWithoutOffset: LoanResult;
  loanWithOffset: LoanResult;
}

export function firstYearInterestCostOfFailure(impact: OffsetImpact): number {
  return (
    interestInFirstYear(impact.loanWithoutOffset) -
    interestInFirstYear(impact.loanWithOffset)
  );
}

export function lifetimeInterestSaving(impact: OffsetImpact): number {
  return (
    totalInterest(impact.loanWithoutOffset) -
    totalInterest(impact.loanWithOffset)
  );
}

export function yearsSaved(impact: OffsetImpact): number {
  return (
    (monthsToRepay(impact.loanWithoutOffset) -
      monthsToRepay(impact.loanWithOffset)) /
    MONTHS_PER_YEAR
  );
}

export function offsetImpactAsDict(impact: OffsetImpact): Record<string, number> {
  return {
    scheduled_repayment: impact.loanWithoutOffset.scheduledRepayment,
    interest_without_offset: totalInterest(impact.loanWithoutOffset),
    interest_with_offset: totalInterest(impact.loanWithOffset),
    first_year_interest_without_offset: interestInFirstYear(
      impact.loanWithoutOffset,
    ),
    first_year_interest_with_offset: interestInFirstYear(impact.loanWithOffset),
    first_year_cost_of_failure: firstYearInterestCostOfFailure(impact),
    lifetime_interest_saving: lifetimeInterestSaving(impact),
    years_to_repay_without_offset: yearsToRepay(impact.loanWithoutOffset),
    years_to_repay_with_offset: yearsToRepay(impact.loanWithOffset),
    years_saved: yearsSaved(impact),
  };
}

export function evaluateOffset(params: {
  principal: number;
  annualRate: number;
  termMonths: number;
  offsetBalance: number;
  offsetShare?: number;
  dayCount?: DayCount;
  monthlyFee?: number;
  annualPackageFee?: number;
  startDate?: Date;
}): OffsetImpact {
  const baselineTerms: LoanTerms = {
    principal: params.principal,
    annualRate: params.annualRate,
    termMonths: params.termMonths,
    offsetBalance: 0,
    dayCount: params.dayCount ?? "actual",
    monthlyFee: params.monthlyFee ?? 0,
    annualPackageFee: params.annualPackageFee ?? 0,
    startDate: params.startDate,
  };
  const baseline = simulateLoan(baselineTerms);

  const offsetTerms: LoanTerms = {
    ...baselineTerms,
    offsetBalance: params.offsetBalance,
    offsetShare: params.offsetShare ?? 1,
    repaymentOverride: baseline.scheduledRepayment,
  };
  const withOffset = simulateLoan(offsetTerms);

  return { loanWithoutOffset: baseline, loanWithOffset: withOffset };
}

export function presentValue(
  nominal: number,
  years: number,
  inflationRate = 0.025,
): number {
  if (years <= 0) return nominal;
  return nominal / (1 + inflationRate) ** years;
}

export function detectInterestDiscrepancy(params: {
  statementInterest: number;
  loanBalance: number;
  offsetBalance: number;
  annualRate: number;
  daysInPeriod: number;
  daysInYear?: number;
  tolerancePct?: number;
}): {
  expected_with_offset: number;
  expected_without_offset: number;
  benefit_at_stake: number;
  statement_interest: number;
  variance_vs_with_offset: number;
  matches_offset_applied: boolean;
  matches_offset_ignored: boolean;
  verdict: string;
} {
  const daysInYear = params.daysInYear ?? 365;
  const tolerancePct = params.tolerancePct ?? 0.02;
  const daily = params.annualRate / daysInYear;
  const expectedWithOffset =
    Math.max(0, params.loanBalance - params.offsetBalance) *
    daily *
    params.daysInPeriod;
  const expectedWithoutOffset =
    params.loanBalance * daily * params.daysInPeriod;
  const benefitAtStake = expectedWithoutOffset - expectedWithOffset;

  const within = (target: number) => {
    if (target === 0) return Math.abs(params.statementInterest) < 0.01;
    return (
      Math.abs(params.statementInterest - target) / target <= tolerancePct
    );
  };

  const matchesOffset = within(expectedWithOffset);
  const matchesNoOffset = within(expectedWithoutOffset);

  let verdict: string;
  if (matchesOffset) verdict = "consistent_with_offset_applied";
  else if (matchesNoOffset) verdict = "consistent_with_offset_ignored";
  else if (params.statementInterest > expectedWithOffset)
    verdict = "unexplained_overcharge";
  else verdict = "unexplained_undercharge";

  return {
    expected_with_offset: expectedWithOffset,
    expected_without_offset: expectedWithoutOffset,
    benefit_at_stake: benefitAtStake,
    statement_interest: params.statementInterest,
    variance_vs_with_offset: params.statementInterest - expectedWithOffset,
    matches_offset_applied: matchesOffset,
    matches_offset_ignored: matchesNoOffset,
    verdict,
  };
}
