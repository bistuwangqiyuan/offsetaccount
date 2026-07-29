"""Tests for the risk / return / position-sizing metrics.

These tests are deliberately written as *identity* checks against textbook
results, because the errors this module exists to prevent were arithmetic
inconsistencies rather than crashes.
"""

from __future__ import annotations

import math
from datetime import date

import pytest

from src.risk_metrics import (
    DEFAULT_SALVAGE_MULTIPLE,
    DistributionError,
    Outcome,
    OutcomeDistribution,
    kelly_analysis,
    kelly_multi_outcome,
    kelly_two_outcome,
    payback_period_months,
    xirr,
)


def make_dist(pairs: list[tuple[float, float]], years: float = 5.0):
    return OutcomeDistribution(
        outcomes=[
            Outcome(name=f"o{i}", probability=p, multiple=m)
            for i, (p, m) in enumerate(pairs)
        ],
        horizon_years=years,
    )


# ----------------------------------------------------------------------
# Guard rails
# ----------------------------------------------------------------------
class TestValidation:
    def test_probabilities_must_sum_to_one(self):
        with pytest.raises(DistributionError, match="sum to"):
            make_dist([(0.5, 0.0), (0.3, 2.0)])

    def test_negative_multiple_is_rejected(self):
        with pytest.raises(DistributionError, match="negative multiple"):
            Outcome(name="bad", probability=1.0, multiple=-0.5)

    def test_probability_out_of_range_is_rejected(self):
        with pytest.raises(DistributionError):
            Outcome(name="bad", probability=1.5, multiple=1.0)

    def test_empty_distribution_is_rejected(self):
        with pytest.raises(DistributionError):
            OutcomeDistribution(outcomes=[])


# ----------------------------------------------------------------------
# The specific errors found in need.txt
# ----------------------------------------------------------------------
class TestNeedTxtCorrections:
    """Reproduce, and then correct, the arithmetic in the source document."""

    def test_book_annualised_from_600_percent_roi_is_47_58_percent(self):
        """need.txt claimed 40% annualised from a 5-year book ROI of 600%.

        A 600% ROI is a terminal multiple of 7.0, so the annualised figure is
        7^(1/5) - 1 = 47.577%, not 40%.
        """
        dist = make_dist([(1.0, 7.0)], years=5.0)
        assert dist.book_annualised_return() == pytest.approx(0.47577, abs=1e-4)

    def test_multiple_is_not_double_counted(self):
        """need.txt used (1 + EV)^(1/5) - 1 where EV was already a multiple.

        With EV = 1.4x the erroneous formula gives 19.14%; the correct answer is
        6.96%. The gap is the size of the methodological error.
        """
        dist = make_dist([(1.0, 1.4)], years=5.0)
        correct = dist.book_annualised_return()
        erroneous = (1.0 + 1.4) ** (1 / 5) - 1
        assert correct == pytest.approx(0.06961, abs=1e-4)
        assert erroneous == pytest.approx(0.19136, abs=1e-4)
        assert erroneous > correct * 2

    def test_vc_base_rates_reproduce_need_txt_ev(self):
        """Sanity-check that need.txt's own stated inputs give its stated EV.

        need.txt asserted win rate 8-12% and payoff 6:1, and an EV of about
        1.4x. With p = 0.10 and a winner paying 6x invested capital while losers
        return nothing, EV = 0.10 * 6 = 0.6x, not 1.4x. Its own numbers do not
        reconcile, which is why they are replaced rather than adjusted.
        """
        dist = make_dist([(0.10, 6.0), (0.90, 0.0)])
        assert dist.expected_multiple == pytest.approx(0.6)
        assert dist.expected_multiple < 1.4


# ----------------------------------------------------------------------
# Identities
# ----------------------------------------------------------------------
class TestIdentities:
    dist = make_dist([(0.35, 0.0), (0.25, 1.0), (0.25, 2.5), (0.15, 8.0)])

    def test_expectancy_equals_expected_return(self):
        """p*avgWin - q*avgLoss must equal E[M] - 1 exactly at threshold 1."""
        assert self.dist.expectancy() == pytest.approx(self.dist.expected_return)

    def test_breakeven_win_rate_is_one_over_one_plus_payoff(self):
        payoff = self.dist.payoff_ratio()
        assert self.dist.breakeven_win_rate() == pytest.approx(1.0 / (1.0 + payoff))

    def test_win_and_loss_rates_sum_to_one(self):
        assert self.dist.win_rate() + self.dist.loss_rate() == pytest.approx(1.0)

    def test_geometric_mean_never_exceeds_arithmetic_mean(self):
        """AM-GM inequality. A violation would indicate a log/exp error."""
        assert self.dist.geometric_multiple() <= self.dist.expected_multiple + 1e-12

    def test_risk_adjusted_return_below_book_return(self):
        assert (
            self.dist.risk_adjusted_annualised_return()
            < self.dist.book_annualised_return()
        )

    def test_ruin_probability_counts_outcomes_at_or_below_money_back(self):
        # 0.0x and 1.0x both fail to make money.
        assert self.dist.ruin_probability == pytest.approx(0.60)

    def test_certainty_equivalent_at_gamma_one_is_geometric_mean(self):
        assert self.dist.certainty_equivalent_multiple(1.0) == pytest.approx(
            self.dist.geometric_multiple()
        )

    def test_certainty_equivalent_falls_as_risk_aversion_rises(self):
        ce = [self.dist.certainty_equivalent_multiple(g) for g in (0.5, 1.0, 2.0, 4.0)]
        assert ce == sorted(ce, reverse=True)

    def test_summary_exposes_every_headline_metric(self):
        keys = self.dist.summary().keys()
        for required in (
            "win_rate",
            "payoff_ratio",
            "expected_multiple_moic",
            "risk_adjusted_annualised_return",
            "survival_conditional_annualised_return",
            "ruin_probability",
            "breakeven_win_rate",
        ):
            assert required in keys


class TestSalvageHandling:
    def test_zero_multiple_would_send_log_mean_to_negative_infinity(self):
        """Without a salvage floor the geometric mean collapses to zero."""
        dist = make_dist([(0.5, 0.0), (0.5, 4.0)])
        with pytest.raises(ValueError, match="salvage must be positive"):
            dist.geometric_multiple(salvage=0.0)

    def test_salvage_floor_keeps_geometric_mean_finite(self):
        dist = make_dist([(0.5, 0.0), (0.5, 4.0)])
        g = dist.geometric_multiple(salvage=DEFAULT_SALVAGE_MULTIPLE)
        assert math.isfinite(g)
        assert g == pytest.approx(math.sqrt(DEFAULT_SALVAGE_MULTIPLE * 4.0))

    def test_survival_conditional_return_ignores_the_ruin_states(self):
        dist = make_dist([(0.7, 0.0), (0.3, 4.0)], years=5.0)
        assert dist.survival_conditional_annualised_return() == pytest.approx(
            4.0 ** (1 / 5) - 1
        )


# ----------------------------------------------------------------------
# Kelly
# ----------------------------------------------------------------------
class TestKelly:
    def test_classic_even_money_example(self):
        """p = 0.6 on an even-money bet gives f* = 0.2, the textbook result."""
        assert kelly_two_outcome(0.6, payoff=1.0) == pytest.approx(0.2)

    def test_negative_edge_gives_negative_closed_form(self):
        assert kelly_two_outcome(0.4, payoff=1.0) < 0

    def test_numeric_solution_matches_closed_form(self):
        """Ternary search on E[ln] must agree with (bp - q)/b."""
        dist = make_dist([(0.6, 2.0), (0.4, 0.0)])
        numeric = kelly_multi_outcome(dist, salvage=1e-9)
        closed = kelly_two_outcome(0.6, payoff=1.0, loss_fraction=1.0)
        assert numeric == pytest.approx(closed, abs=1e-3)

    def test_cross_check_flag_is_set_for_two_outcome_distributions(self):
        dist = make_dist([(0.6, 2.0), (0.4, 0.0)])
        result = kelly_analysis(dist, salvage=1e-9)
        assert result.numeric_matches_closed_form is True

    def test_no_edge_means_no_stake(self):
        """A distribution with E[M] <= 1 must return a zero Kelly fraction."""
        dist = make_dist([(0.5, 0.0), (0.5, 2.0)])
        assert kelly_multi_outcome(dist, salvage=1e-9) == pytest.approx(0.0, abs=1e-6)

    def test_kelly_never_recommends_more_than_all_capital(self):
        dist = make_dist([(0.95, 20.0), (0.05, 0.0)])
        assert 0.0 <= kelly_multi_outcome(dist) < 1.0

    def test_fractional_kelly_is_proportional(self):
        dist = make_dist([(0.35, 0.05), (0.25, 1.0), (0.25, 2.5), (0.15, 8.0)])
        result = kelly_analysis(dist)
        assert result.half_kelly == pytest.approx(result.full_kelly / 2)
        assert result.quarter_kelly == pytest.approx(result.full_kelly / 4)

    def test_full_kelly_maximises_expected_log_growth(self):
        """Perturbing f in either direction must not improve log growth."""
        dist = make_dist([(0.35, 0.05), (0.25, 1.0), (0.25, 2.5), (0.15, 8.0)])
        f = kelly_multi_outcome(dist)
        returns = [(o.probability, max(o.multiple, 0.05) - 1.0) for o in dist.outcomes]

        def growth(x: float) -> float:
            return sum(p * math.log(1 + x * r) for p, r in returns)

        assert growth(f) >= growth(max(0.0, f - 0.05)) - 1e-9
        assert growth(f) >= growth(min(0.99, f + 0.05)) - 1e-9

    def test_caveats_are_always_attached(self):
        """Kelly must never be reported as a bare number in this project."""
        result = kelly_analysis(make_dist([(0.4, 0.05), (0.6, 3.0)]))
        assert len(result.caveats) >= 5
        assert any("one-shot" in c or "non-ergodic" in c for c in result.caveats)


# ----------------------------------------------------------------------
# Cash-flow return
# ----------------------------------------------------------------------
class TestXirr:
    def test_simple_doubling_over_one_year(self):
        flows = [(date(2026, 1, 1), -1000.0), (date(2027, 1, 1), 2000.0)]
        assert xirr(flows) == pytest.approx(1.0, abs=1e-4)

    def test_flat_return_is_zero(self):
        flows = [(date(2026, 1, 1), -1000.0), (date(2027, 1, 1), 1000.0)]
        assert xirr(flows) == pytest.approx(0.0, abs=1e-4)

    def test_staged_injections_are_handled(self):
        flows = [
            (date(2026, 1, 1), -5000.0),
            (date(2026, 7, 1), -3000.0),
            (date(2029, 1, 1), 20000.0),
        ]
        rate = xirr(flows)
        assert 0.2 < rate < 0.6

    def test_requires_a_sign_change(self):
        with pytest.raises(ValueError, match="change sign"):
            xirr([(date(2026, 1, 1), -100.0), (date(2027, 1, 1), -100.0)])


class TestPayback:
    def test_finds_the_crossing_month(self):
        """Cumulative flow is -100, -150, -50, +50, so payback is mid-month-4."""
        flows = [-100.0, -50.0, 100.0, 100.0]
        result = payback_period_months(flows)
        assert result == pytest.approx(3.5)

    def test_returns_none_when_never_repaid(self):
        assert payback_period_months([-100.0, -100.0, 10.0]) is None
