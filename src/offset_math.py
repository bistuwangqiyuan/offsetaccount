"""Mortgage offset account interest and amortisation engine.

The engine models an Australian principal-and-interest home loan on which
interest accrues daily on the loan balance net of a linked offset account
balance, and is capitalised (charged) monthly. This mirrors the mechanism
described by ASIC MoneySmart and ASIC REP 837 (July 2026).

Validation anchor
-----------------
`tests/test_offset_math.py` asserts that this engine reproduces the worked
example ASIC published in REP 837, Appendix 1 ("What you stand to lose from
offset account failures"): a $750,000 loan over 30 years at 6.25% p.a. with a
$50,000 average offset balance, where a failure to link the offset costs the
borrower "over $3,000" of extra interest in year one, "nearly $230,000" of
foregone interest savings over the life of the loan, and four additional years
of repayments.

Reproducing a regulator's own published figures is the strongest available
external evidence that the engine is correct.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta

MONTHS_PER_YEAR = 12


def _days_in_year(d: date) -> int:
    return 366 if calendar.isleap(d.year) else 365


def _add_months(d: date, months: int) -> date:
    """Add calendar months, clamping the day to the end of the target month."""
    total = (d.year * MONTHS_PER_YEAR) + (d.month - 1) + months
    year, month = divmod(total, MONTHS_PER_YEAR)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def scheduled_monthly_repayment(
    principal: float, annual_rate: float, term_months: int
) -> float:
    """Standard amortising repayment using the nominal monthly rate.

    Australian lenders set the contractual minimum repayment from the nominal
    annual rate divided by 12, even though interest itself accrues daily. The
    repayment is therefore computed on that convention and then held constant,
    which is exactly the behaviour that makes an offset account shorten the
    loan term rather than reduce the monthly payment.
    """
    if principal <= 0:
        return 0.0
    if term_months <= 0:
        raise ValueError("term_months must be positive")
    monthly_rate = annual_rate / MONTHS_PER_YEAR
    if monthly_rate == 0:
        return principal / term_months
    growth = (1.0 + monthly_rate) ** term_months
    return principal * monthly_rate * growth / (growth - 1.0)


@dataclass(frozen=True)
class LoanTerms:
    """Inputs describing a home loan and the offset arrangement applied to it."""

    principal: float
    annual_rate: float
    term_months: int
    offset_balance: float = 0.0
    offset_share: float = 1.0
    """Fraction of the offset balance that offsets the loan. 1.0 = full offset,
    0.5 = a partial (50%) offset product."""
    monthly_fee: float = 0.0
    annual_package_fee: float = 0.0
    start_date: date = date(2026, 7, 1)
    day_count: str = "actual"
    """'actual' uses actual days in the calendar year (365/366), which is the
    Australian market convention. 'monthly' uses the nominal rate / 12 and is
    provided only so results can be reconciled against simple calculators."""
    repayment_override: float | None = None
    """Hold the repayment at the level of another scenario. This is what makes
    an offset shorten the term: the borrower keeps paying the same amount."""

    @property
    def effective_offset(self) -> float:
        return max(0.0, self.offset_balance * self.offset_share)


@dataclass
class MonthRecord:
    month_index: int
    period_end: date
    opening_balance: float
    offset_applied: float
    interest_charged: float
    fees_charged: float
    repayment: float
    principal_reduction: float
    closing_balance: float
    cumulative_interest: float


@dataclass
class LoanResult:
    """Outcome of running one loan scenario to payoff or term expiry."""

    terms: LoanTerms
    scheduled_repayment: float
    schedule: list[MonthRecord] = field(default_factory=list)

    @property
    def months_to_repay(self) -> float:
        """Payoff time in months, interpolated within the final month.

        Interpolation avoids a spurious one-month quantisation when comparing
        two scenarios, and lets the "years saved" figure be stated to a
        meaningful precision.
        """
        if not self.schedule:
            return 0.0
        last = self.schedule[-1]
        if last.closing_balance > 1e-6:
            return float(len(self.schedule))
        # Fraction of the final month actually needed to clear the balance.
        needed = last.opening_balance + last.interest_charged + last.fees_charged
        if last.repayment <= 0:
            return float(len(self.schedule))
        fraction = min(1.0, max(0.0, needed / last.repayment))
        return len(self.schedule) - 1 + fraction

    @property
    def years_to_repay(self) -> float:
        return self.months_to_repay / MONTHS_PER_YEAR

    @property
    def total_interest(self) -> float:
        return sum(r.interest_charged for r in self.schedule)

    @property
    def total_fees(self) -> float:
        return sum(r.fees_charged for r in self.schedule)

    @property
    def total_cost(self) -> float:
        return self.total_interest + self.total_fees

    def interest_in_first_months(self, months: int) -> float:
        return sum(r.interest_charged for r in self.schedule[:months])

    def interest_in_first_year(self) -> float:
        return self.interest_in_first_months(MONTHS_PER_YEAR)


def _daily_rate(annual_rate: float, day: date, day_count: str) -> float:
    if day_count == "monthly":
        raise RuntimeError("monthly day count is handled separately")
    return annual_rate / _days_in_year(day)


def simulate_loan(terms: LoanTerms, max_months: int | None = None) -> LoanResult:
    """Run a loan to payoff (or to the end of its term), month by month.

    Interest accrues daily on ``max(balance - effective_offset, 0)`` and is
    charged at the end of each month. The repayment is constant, so a larger
    offset balance shifts more of each repayment onto principal and the loan
    terminates early.
    """
    repayment = (
        terms.repayment_override
        if terms.repayment_override is not None
        else scheduled_monthly_repayment(
            terms.principal, terms.annual_rate, terms.term_months
        )
    )
    horizon = max_months if max_months is not None else terms.term_months
    balance = terms.principal
    offset = terms.effective_offset
    cumulative_interest = 0.0
    schedule: list[MonthRecord] = []

    period_start = terms.start_date
    for i in range(horizon):
        if balance <= 1e-6:
            break
        period_end = _add_months(terms.start_date, i + 1)
        opening = balance

        if terms.day_count == "monthly":
            interest = max(0.0, balance - offset) * (
                terms.annual_rate / MONTHS_PER_YEAR
            )
        else:
            interest = 0.0
            day = period_start
            running = balance
            while day < period_end:
                interest += max(0.0, running - offset) * _daily_rate(
                    terms.annual_rate, day, terms.day_count
                )
                day += timedelta(days=1)

        fees = terms.monthly_fee
        if (i + 1) % MONTHS_PER_YEAR == 0:
            fees += terms.annual_package_fee

        balance += interest + fees
        payment = min(repayment, balance)
        balance -= payment
        cumulative_interest += interest

        schedule.append(
            MonthRecord(
                month_index=i + 1,
                period_end=period_end,
                opening_balance=opening,
                offset_applied=min(offset, opening),
                interest_charged=interest,
                fees_charged=fees,
                repayment=payment,
                principal_reduction=payment - interest - fees,
                closing_balance=balance,
                cumulative_interest=cumulative_interest,
            )
        )
        period_start = period_end

    return LoanResult(terms=terms, scheduled_repayment=repayment, schedule=schedule)


@dataclass
class OffsetImpact:
    """The measurable consequence of an offset working versus not working."""

    loan_without_offset: LoanResult
    loan_with_offset: LoanResult

    @property
    def first_year_interest_cost_of_failure(self) -> float:
        """Extra interest paid in year one when the offset is not linked."""
        return (
            self.loan_without_offset.interest_in_first_year()
            - self.loan_with_offset.interest_in_first_year()
        )

    @property
    def lifetime_interest_saving(self) -> float:
        """Interest saved over the life of the loan when the offset works."""
        return (
            self.loan_without_offset.total_interest
            - self.loan_with_offset.total_interest
        )

    @property
    def months_saved(self) -> float:
        return (
            self.loan_without_offset.months_to_repay
            - self.loan_with_offset.months_to_repay
        )

    @property
    def years_saved(self) -> float:
        return self.months_saved / MONTHS_PER_YEAR

    def as_dict(self) -> dict[str, float]:
        return {
            "scheduled_repayment": self.loan_without_offset.scheduled_repayment,
            "interest_without_offset": self.loan_without_offset.total_interest,
            "interest_with_offset": self.loan_with_offset.total_interest,
            "first_year_interest_without_offset": (
                self.loan_without_offset.interest_in_first_year()
            ),
            "first_year_interest_with_offset": (
                self.loan_with_offset.interest_in_first_year()
            ),
            "first_year_cost_of_failure": self.first_year_interest_cost_of_failure,
            "lifetime_interest_saving": self.lifetime_interest_saving,
            "years_to_repay_without_offset": self.loan_without_offset.years_to_repay,
            "years_to_repay_with_offset": self.loan_with_offset.years_to_repay,
            "years_saved": self.years_saved,
        }


def evaluate_offset(
    principal: float,
    annual_rate: float,
    term_months: int,
    offset_balance: float,
    offset_share: float = 1.0,
    day_count: str = "actual",
    monthly_fee: float = 0.0,
    annual_package_fee: float = 0.0,
    start_date: date = date(2026, 7, 1),
) -> OffsetImpact:
    """Compare an identical loan with and without a working offset account.

    Both scenarios use the same contractual repayment, which is the essential
    feature of an offset account: the repayment does not fall, so the benefit
    appears as a shorter term and less total interest. This is precisely why an
    offset failure is invisible to the borrower, as ASIC REP 837 emphasises.
    """
    baseline_terms = LoanTerms(
        principal=principal,
        annual_rate=annual_rate,
        term_months=term_months,
        offset_balance=0.0,
        day_count=day_count,
        monthly_fee=monthly_fee,
        annual_package_fee=annual_package_fee,
        start_date=start_date,
    )
    baseline = simulate_loan(baseline_terms)

    offset_terms = LoanTerms(
        principal=principal,
        annual_rate=annual_rate,
        term_months=term_months,
        offset_balance=offset_balance,
        offset_share=offset_share,
        day_count=day_count,
        monthly_fee=monthly_fee,
        annual_package_fee=annual_package_fee,
        start_date=start_date,
        repayment_override=baseline.scheduled_repayment,
    )
    with_offset = simulate_loan(offset_terms)

    return OffsetImpact(loan_without_offset=baseline, loan_with_offset=with_offset)


def detect_interest_discrepancy(
    statement_interest: float,
    loan_balance: float,
    offset_balance: float,
    annual_rate: float,
    days_in_period: int,
    days_in_year: int = 365,
    tolerance_pct: float = 0.02,
) -> dict[str, float | bool | str]:
    """Compare interest actually charged against interest that should be charged.

    This is the core verification primitive of the product: given figures the
    borrower can read off a statement, decide whether the charged interest is
    consistent with the offset having been applied, with it having been ignored,
    or with neither.

    ASIC REP 837 explicitly states its review "did not assess how banks
    calculated interest", so this comparison addresses a gap the regulator left
    open.
    """
    daily = annual_rate / days_in_year
    expected_with_offset = max(0.0, loan_balance - offset_balance) * daily * days_in_period
    expected_without_offset = loan_balance * daily * days_in_period
    benefit_at_stake = expected_without_offset - expected_with_offset

    def _within(target: float) -> bool:
        if target == 0:
            return abs(statement_interest) < 0.01
        return abs(statement_interest - target) / target <= tolerance_pct

    matches_offset = _within(expected_with_offset)
    matches_no_offset = _within(expected_without_offset)

    if matches_offset:
        verdict = "consistent_with_offset_applied"
    elif matches_no_offset:
        verdict = "consistent_with_offset_ignored"
    elif statement_interest > expected_with_offset:
        verdict = "unexplained_overcharge"
    else:
        verdict = "unexplained_undercharge"

    return {
        "expected_with_offset": expected_with_offset,
        "expected_without_offset": expected_without_offset,
        "benefit_at_stake": benefit_at_stake,
        "statement_interest": statement_interest,
        "variance_vs_with_offset": statement_interest - expected_with_offset,
        "matches_offset_applied": matches_offset,
        "matches_offset_ignored": matches_no_offset,
        "verdict": verdict,
    }
