"""Validate the offset engine against ASIC's own published worked example.

Source of truth
---------------
ASIC, REP 837 "Offsets, out of mind: Banks fall short on mortgage offset
account promises", July 2026, Appendix 1, worked example:

    "When purchasing their home for $1 million, James and Mia borrowed $750,000
    with a 30-year repayment period. They requested an offset account from their
    bank during loan settlement and deposited funds into the offset account,
    maintaining an average balance of $50,000. After one year, they noticed
    higher than expected interest charges... With an interest rate of 6.25% per
    year, James and Mia inadvertently paid over $3,000 in additional interest
    over the year. If the error had not been detected for the life of the loan,
    they would have foregone nearly $230,000 of interest savings, and it would
    have taken them an additional four years to repay their loan."

    https://download.asic.gov.au/media/piwpapu5/rep837-published-29-july-2026.pdf

If these assertions pass, the engine reproduces a regulator's published
arithmetic, which is the strongest external check available to this project.
"""

from __future__ import annotations

import math

import pytest

from src.offset_math import (
    LoanTerms,
    detect_interest_discrepancy,
    evaluate_offset,
    scheduled_monthly_repayment,
    simulate_loan,
)

# ASIC REP 837 Appendix 1 parameters.
ASIC_PRINCIPAL = 750_000.0
ASIC_RATE = 0.0625
ASIC_TERM_MONTHS = 360
ASIC_OFFSET = 50_000.0


@pytest.fixture(scope="module")
def asic_case():
    return evaluate_offset(
        principal=ASIC_PRINCIPAL,
        annual_rate=ASIC_RATE,
        term_months=ASIC_TERM_MONTHS,
        offset_balance=ASIC_OFFSET,
        day_count="monthly",
    )


def test_repayment_matches_standard_amortisation():
    """A $750k 30-year loan at 6.25% repays at about $4,617/month."""
    repayment = scheduled_monthly_repayment(
        ASIC_PRINCIPAL, ASIC_RATE, ASIC_TERM_MONTHS
    )
    assert repayment == pytest.approx(4617.88, abs=0.5)


def test_asic_first_year_extra_interest_is_over_3000(asic_case):
    """ASIC: "paid over $3,000 in additional interest over the year"."""
    cost = asic_case.first_year_interest_cost_of_failure
    assert cost > 3_000.0, f"expected over $3,000, got {cost:,.2f}"
    # "over $3,000" must not be absurdly over; the theoretical anchor is
    # 50,000 x 6.25% = $3,125 plus a small compounding effect.
    assert cost < 3_300.0, f"expected just over $3,000, got {cost:,.2f}"


def test_asic_first_year_matches_simple_interest_anchor(asic_case):
    """Sanity anchor: year-one benefit is close to offset x rate."""
    simple_anchor = ASIC_OFFSET * ASIC_RATE  # $3,125
    assert asic_case.first_year_interest_cost_of_failure == pytest.approx(
        simple_anchor, rel=0.05
    )


def test_asic_lifetime_saving_is_nearly_230000(asic_case):
    """ASIC: "would have foregone nearly $230,000 of interest savings"."""
    saving = asic_case.lifetime_interest_saving
    assert saving == pytest.approx(230_000.0, rel=0.02), (
        f"expected ~$230,000, got {saving:,.2f}"
    )


def test_asic_term_extension_is_about_four_years(asic_case):
    """ASIC: "would have taken them an additional four years to repay"."""
    years = asic_case.years_saved
    assert years == pytest.approx(4.0, abs=0.25), (
        f"expected ~4 years, got {years:.2f}"
    )


def test_offset_does_not_change_the_repayment(asic_case):
    """The defining property of an offset: the repayment is unchanged.

    This is why an offset failure is invisible to the borrower, which is the
    central harm mechanism ASIC describes.
    """
    assert asic_case.loan_with_offset.scheduled_repayment == pytest.approx(
        asic_case.loan_without_offset.scheduled_repayment
    )


def test_daily_accrual_is_close_to_monthly_convention():
    """Actual-days accrual should track the nominal monthly convention closely.

    Daily accrual on a 365-day year yields slightly more interest than
    nominal-rate/12 because 365/12 > 30. A few tenths of a percent is expected;
    a large divergence would indicate a bug.
    """
    monthly = evaluate_offset(
        ASIC_PRINCIPAL, ASIC_RATE, ASIC_TERM_MONTHS, ASIC_OFFSET, day_count="monthly"
    )
    daily = evaluate_offset(
        ASIC_PRINCIPAL, ASIC_RATE, ASIC_TERM_MONTHS, ASIC_OFFSET, day_count="actual"
    )
    assert daily.lifetime_interest_saving == pytest.approx(
        monthly.lifetime_interest_saving, rel=0.05
    )


def test_zero_offset_is_a_no_op():
    impact = evaluate_offset(500_000, 0.06, 360, 0.0)
    assert impact.lifetime_interest_saving == pytest.approx(0.0, abs=1e-6)
    assert impact.years_saved == pytest.approx(0.0, abs=1e-9)


def test_partial_offset_delivers_partial_benefit():
    """A 50% offset product should deliver roughly half the benefit."""
    full = evaluate_offset(750_000, 0.0625, 360, 50_000, offset_share=1.0)
    half = evaluate_offset(750_000, 0.0625, 360, 50_000, offset_share=0.5)
    ratio = half.lifetime_interest_saving / full.lifetime_interest_saving
    assert 0.45 < ratio < 0.55


def test_benefit_is_monotonic_in_offset_balance():
    savings = [
        evaluate_offset(750_000, 0.0625, 360, bal).lifetime_interest_saving
        for bal in (0, 10_000, 25_000, 50_000, 100_000)
    ]
    assert savings == sorted(savings)
    assert all(math.isfinite(s) for s in savings)


def test_offset_larger_than_loan_stops_interest():
    """If the offset exceeds the balance, no interest can accrue."""
    terms = LoanTerms(
        principal=100_000,
        annual_rate=0.06,
        term_months=360,
        offset_balance=150_000,
        day_count="monthly",
    )
    result = simulate_loan(terms)
    assert result.total_interest == pytest.approx(0.0, abs=1e-6)


def test_loan_fully_amortises_over_its_term():
    """Without an offset the loan should close out at almost exactly term end."""
    result = simulate_loan(
        LoanTerms(
            principal=750_000,
            annual_rate=0.0625,
            term_months=360,
            day_count="monthly",
        )
    )
    assert len(result.schedule) == 360
    assert result.schedule[-1].closing_balance == pytest.approx(0.0, abs=1.0)


class TestDiscrepancyDetection:
    """The verification primitive that powers the product itself."""

    params = dict(
        loan_balance=600_000.0,
        offset_balance=40_000.0,
        annual_rate=0.0610,
        days_in_period=31,
    )

    def _expected(self, offset: float) -> float:
        return (
            (self.params["loan_balance"] - offset)
            * self.params["annual_rate"]
            / 365
            * self.params["days_in_period"]
        )

    def test_detects_offset_correctly_applied(self):
        charged = self._expected(self.params["offset_balance"])
        out = detect_interest_discrepancy(statement_interest=charged, **self.params)
        assert out["verdict"] == "consistent_with_offset_applied"
        assert out["matches_offset_applied"] is True

    def test_detects_offset_silently_ignored(self):
        charged = self._expected(0.0)
        out = detect_interest_discrepancy(statement_interest=charged, **self.params)
        assert out["verdict"] == "consistent_with_offset_ignored"
        assert out["benefit_at_stake"] > 0

    def test_flags_unexplained_overcharge(self):
        charged = self._expected(0.0) * 1.5
        out = detect_interest_discrepancy(statement_interest=charged, **self.params)
        assert out["verdict"] == "unexplained_overcharge"

    def test_benefit_at_stake_equals_offset_interest(self):
        out = detect_interest_discrepancy(statement_interest=0.0, **self.params)
        expected = (
            self.params["offset_balance"]
            * self.params["annual_rate"]
            / 365
            * self.params["days_in_period"]
        )
        assert out["benefit_at_stake"] == pytest.approx(expected)
