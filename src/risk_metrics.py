"""Risk, return and position-sizing metrics for a single illiquid venture.

Why this module exists
----------------------
The source document being rebuilt (`need.txt`) contained three methodological
errors that this module is written to make impossible to repeat:

1. It reported "annualised 40%" while its own fifth-year book ROI of 600%
   implies (1 + 6.00)^(1/5) - 1 = 47.58%. Here the annualised figure is always
   *derived* from the multiple, never asserted alongside it.

2. It computed "risk-adjusted annualised = (1 + EV/MOIC)^(1/5) - 1". EV/MOIC is
   already a terminal *multiple*, so adding 1 double-counts the principal. Here
   a multiple ``M`` is always terminal-value / invested-capital, and the
   annualisation is unambiguously ``M**(1/T) - 1``.

3. It applied venture-capital base rates (8-12% win rate, 6:1 payoff) to a
   self-funded cash-flow business. Base rates belong in ``data/assumptions.yaml``
   with a cited source; this module only does arithmetic on whatever
   distribution it is given.

Conventions used throughout
---------------------------
``M``  terminal multiple = (terminal value + cash distributions) / invested cash.
       ``M = 0`` is total loss of invested cash. ``M = 1`` is getting exactly the
       money back. ``M`` is *not* a rate of return.
``R``  simple return per unit staked = ``M - 1``, so ``R >= -1`` always.
``T``  holding period in years.

References
----------
Kelly, J. L. (1956), "A New Interpretation of Information Rate", Bell System
    Technical Journal 35(4), 917-926.
Thorp, E. O. (2006), "The Kelly Criterion in Blackjack, Sports Betting, and the
    Stock Market", in Handbook of Asset and Liability Management, Vol. 1.
MacLean, L. C., Thorp, E. O. & Ziemba, W. T. (2011), "The Kelly Capital Growth
    Investment Criterion: Theory and Practice", World Scientific.
Samuelson, P. A. (1979), "Why we should not make mean log of wealth big though
    years to act are long", Journal of Banking & Finance 3(4), 305-307.
Peters, O. (2019), "The ergodicity problem in economics", Nature Physics 15,
    1216-1221.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

# Below this multiple the venture is treated as a capital loss event ("ruin"):
# the founder does not recover the cash they put in.
RUIN_MULTIPLE = 1.0

# A failed micro-SaaS is not literally worth zero: the domain, the codebase and
# any residual subscriber list have a small resale value on marketplaces such as
# Acquire.com or Flippa. Modelling ruin as exactly 0 sends the log-mean to
# negative infinity, which destroys every geometric statistic. The floor must
# therefore be a small *positive* number, and it must be justified, not chosen
# for convenience. See data/assumptions.yaml key `residual_salvage_multiple`.
DEFAULT_SALVAGE_MULTIPLE = 0.05


class DistributionError(ValueError):
    """Raised when an outcome distribution is not a valid probability measure."""


@dataclass(frozen=True)
class Outcome:
    """One discrete terminal state of the venture."""

    name: str
    probability: float
    multiple: float
    description: str = ""

    def __post_init__(self) -> None:
        if not 0.0 <= self.probability <= 1.0:
            raise DistributionError(
                f"outcome '{self.name}' has probability {self.probability}"
            )
        if self.multiple < 0.0:
            raise DistributionError(
                f"outcome '{self.name}' has negative multiple {self.multiple}; "
                "a multiple is terminal value / invested capital and cannot be "
                "below zero because liability is limited to capital invested"
            )

    @property
    def simple_return(self) -> float:
        return self.multiple - 1.0


@dataclass
class OutcomeDistribution:
    """A discrete probability distribution over terminal multiples."""

    outcomes: list[Outcome]
    horizon_years: float = 5.0
    tolerance: float = 1e-9

    def __post_init__(self) -> None:
        if not self.outcomes:
            raise DistributionError("distribution must contain at least one outcome")
        total = sum(o.probability for o in self.outcomes)
        if abs(total - 1.0) > 1e-6:
            raise DistributionError(
                f"probabilities sum to {total:.6f}, not 1.0; "
                "an incomplete distribution silently biases every statistic"
            )
        if self.horizon_years <= 0:
            raise DistributionError("horizon_years must be positive")

    # ------------------------------------------------------------------
    # First moments
    # ------------------------------------------------------------------
    @property
    def expected_multiple(self) -> float:
        """E[M]. This is the MOIC / expected value, an *arithmetic* mean."""
        return sum(o.probability * o.multiple for o in self.outcomes)

    @property
    def expected_return(self) -> float:
        """E[R] = E[M] - 1."""
        return self.expected_multiple - 1.0

    @property
    def variance_of_multiple(self) -> float:
        mean = self.expected_multiple
        return sum(o.probability * (o.multiple - mean) ** 2 for o in self.outcomes)

    @property
    def stdev_of_multiple(self) -> float:
        return math.sqrt(self.variance_of_multiple)

    # ------------------------------------------------------------------
    # Win rate and payoff ratio
    # ------------------------------------------------------------------
    def win_rate(self, threshold: float = RUIN_MULTIPLE) -> float:
        """Probability of ending above ``threshold`` (default: money back).

        Stated plainly: the probability that the founder ends up with more cash
        than they put in. This is a far more honest definition for a bootstrapped
        business than the venture-capital convention of "returned the fund".
        """
        return sum(o.probability for o in self.outcomes if o.multiple > threshold)

    def loss_rate(self, threshold: float = RUIN_MULTIPLE) -> float:
        return 1.0 - self.win_rate(threshold)

    def average_win(self, threshold: float = RUIN_MULTIPLE) -> float:
        """Probability-weighted mean gain per unit staked, across winners only."""
        wins = [o for o in self.outcomes if o.multiple > threshold]
        weight = sum(o.probability for o in wins)
        if weight == 0:
            return 0.0
        return sum(o.probability * (o.multiple - threshold) for o in wins) / weight

    def average_loss(self, threshold: float = RUIN_MULTIPLE) -> float:
        """Probability-weighted mean loss per unit staked, across losers only.

        Returned as a positive number.
        """
        losses = [o for o in self.outcomes if o.multiple <= threshold]
        weight = sum(o.probability for o in losses)
        if weight == 0:
            return 0.0
        return sum(o.probability * (threshold - o.multiple) for o in losses) / weight

    def payoff_ratio(self, threshold: float = RUIN_MULTIPLE) -> float:
        """Average win divided by average loss.

        Returns ``inf`` when no outcome loses money, which must be surfaced in
        the document rather than silently rendered as a large number.
        """
        avg_loss = self.average_loss(threshold)
        if avg_loss == 0:
            return math.inf
        return self.average_win(threshold) / avg_loss

    def expectancy(self, threshold: float = RUIN_MULTIPLE) -> float:
        """E[R] restated in trading terms: p*avgWin - (1-p)*avgLoss.

        Identically equal to ``expected_return`` when ``threshold == 1``. The
        test suite asserts that identity, which catches sign errors.
        """
        p = self.win_rate(threshold)
        return p * self.average_win(threshold) - (1.0 - p) * self.average_loss(
            threshold
        )

    def breakeven_win_rate(self, threshold: float = RUIN_MULTIPLE) -> float:
        """Win rate at which expectancy is exactly zero: 1 / (1 + payoff).

        The gap between this and the actual win rate is the margin of safety.
        """
        payoff = self.payoff_ratio(threshold)
        if payoff == math.inf:
            return 0.0
        return 1.0 / (1.0 + payoff)

    # ------------------------------------------------------------------
    # Annualisation: book vs geometric (ergodic)
    # ------------------------------------------------------------------
    def book_annualised_return(self, multiple: float | None = None) -> float:
        """Annualised return implied by a single terminal multiple.

        ``M ** (1/T) - 1``. Nothing is added to ``M`` because ``M`` is already a
        terminal multiple. This is the calculation `need.txt` got wrong.
        """
        m = self.expected_multiple if multiple is None else multiple
        if m <= 0:
            return -1.0
        return m ** (1.0 / self.horizon_years) - 1.0

    @property
    def ruin_probability(self) -> float:
        """Probability of not recovering the cash invested."""
        return sum(
            o.probability for o in self.outcomes if o.multiple <= RUIN_MULTIPLE
        )

    @property
    def total_loss_probability(self) -> float:
        """Probability of a near-total capital loss (multiple below 10%)."""
        return sum(o.probability for o in self.outcomes if o.multiple < 0.10)

    def geometric_multiple(self, salvage: float = DEFAULT_SALVAGE_MULTIPLE) -> float:
        """exp(E[ln M]), the time-average (ergodic) growth multiple.

        For a single agent making one non-repeatable bet, the time-average growth
        rate rather than the ensemble average is the decision-relevant quantity
        (Peters 2019). Outcomes at or below ``salvage`` are floored at
        ``salvage`` so the logarithm stays finite; ``salvage`` must be a
        documented assumption, not a fudge factor.
        """
        if salvage <= 0:
            raise ValueError("salvage must be positive to keep log finite")
        log_sum = sum(
            o.probability * math.log(max(o.multiple, salvage)) for o in self.outcomes
        )
        return math.exp(log_sum)

    def risk_adjusted_annualised_return(
        self, salvage: float = DEFAULT_SALVAGE_MULTIPLE
    ) -> float:
        """Geometric (risk-adjusted) annualised return: G^(1/T) - 1.

        This is the correct replacement for `need.txt`'s
        "(1 + EV/MOIC)^(1/5) - 1".
        """
        g = self.geometric_multiple(salvage)
        return g ** (1.0 / self.horizon_years) - 1.0

    def survival_conditional_annualised_return(self) -> float:
        """Geometric annualised return conditional on not losing money.

        Reported *alongside* the ruin probability rather than blended into a
        single number, so that a reader can see both halves of the trade-off
        instead of an average that describes no achievable state.
        """
        survivors = [o for o in self.outcomes if o.multiple > RUIN_MULTIPLE]
        weight = sum(o.probability for o in survivors)
        if weight == 0:
            return -1.0
        log_sum = sum(
            (o.probability / weight) * math.log(o.multiple) for o in survivors
        )
        return math.exp(log_sum) ** (1.0 / self.horizon_years) - 1.0

    # ------------------------------------------------------------------
    # Utility-based certainty equivalents
    # ------------------------------------------------------------------
    def certainty_equivalent_multiple(
        self, risk_aversion: float = 1.0, salvage: float = DEFAULT_SALVAGE_MULTIPLE
    ) -> float:
        """CRRA certainty equivalent of the terminal multiple.

        ``risk_aversion`` is the coefficient of relative risk aversion gamma.
        gamma = 0 is risk neutral (returns E[M]); gamma = 1 is log utility
        (returns the geometric mean); gamma > 1 is more risk averse than Kelly,
        which is where most real founders sit.
        """
        floored = [(o.probability, max(o.multiple, salvage)) for o in self.outcomes]
        if abs(risk_aversion - 1.0) < 1e-12:
            return math.exp(sum(p * math.log(m) for p, m in floored))
        expo = 1.0 - risk_aversion
        expected_utility = sum(p * (m**expo) for p, m in floored)
        return expected_utility ** (1.0 / expo)

    # ------------------------------------------------------------------
    def summary(self, salvage: float = DEFAULT_SALVAGE_MULTIPLE) -> dict[str, float]:
        payoff = self.payoff_ratio()
        return {
            "horizon_years": self.horizon_years,
            "expected_multiple_moic": self.expected_multiple,
            "expected_return": self.expected_return,
            "stdev_of_multiple": self.stdev_of_multiple,
            "win_rate": self.win_rate(),
            "loss_rate": self.loss_rate(),
            "average_win": self.average_win(),
            "average_loss": self.average_loss(),
            "payoff_ratio": payoff,
            "expectancy": self.expectancy(),
            "breakeven_win_rate": self.breakeven_win_rate(),
            "margin_of_safety": self.win_rate() - self.breakeven_win_rate(),
            "book_annualised_return_on_ev": self.book_annualised_return(),
            "geometric_multiple": self.geometric_multiple(salvage),
            "risk_adjusted_annualised_return": self.risk_adjusted_annualised_return(
                salvage
            ),
            "survival_conditional_annualised_return": (
                self.survival_conditional_annualised_return()
            ),
            "ruin_probability": self.ruin_probability,
            "total_loss_probability": self.total_loss_probability,
            "certainty_equivalent_log_utility": self.certainty_equivalent_multiple(1.0),
            "certainty_equivalent_gamma2": self.certainty_equivalent_multiple(2.0),
            "salvage_multiple_used": salvage,
        }


# ----------------------------------------------------------------------
# Kelly position sizing
# ----------------------------------------------------------------------
def kelly_two_outcome(win_prob: float, payoff: float, loss_fraction: float = 1.0) -> float:
    """Closed-form Kelly fraction for a two-outcome bet.

    ``f* = p / a - q / b`` where ``b`` is the gain per unit staked on a win,
    ``a`` is the fraction of the stake lost on a loss, ``p`` is the win
    probability and ``q = 1 - p`` (Thorp 2006). With ``a = 1`` this reduces to
    the familiar ``(b*p - q) / b``.

    A negative result means the bet has negative edge and should not be taken at
    any size; it is returned unclipped so the caller can see the sign.
    """
    if not 0.0 <= win_prob <= 1.0:
        raise ValueError("win_prob must be in [0, 1]")
    if payoff <= 0:
        raise ValueError("payoff must be positive")
    if not 0.0 < loss_fraction <= 1.0:
        raise ValueError("loss_fraction must be in (0, 1]")
    return win_prob / loss_fraction - (1.0 - win_prob) / payoff


def kelly_multi_outcome(
    dist: OutcomeDistribution,
    salvage: float = DEFAULT_SALVAGE_MULTIPLE,
    upper_bound: float = 0.999,
    iterations: int = 200,
    risk_free_annual: float = 0.0,
) -> float:
    """Kelly fraction for an arbitrary discrete distribution.

    Maximises the expected log growth rate over ``f`` in ``[0, upper_bound]`` by
    ternary search, which is valid because the objective is strictly concave in
    ``f`` on that interval.

    The capital *not* committed to the venture earns ``risk_free_annual``, so the
    objective is

        sum_i p_i * ln(1 + f * R_i + (1 - f) * rf_total)

    where ``rf_total`` is the risk-free return compounded over the horizon.
    Setting the risk-free rate to zero is a common error that inflates the
    recommended fraction substantially, because it treats holding cash as
    costless when in fact the venture must beat a real alternative.

    ``f`` is the fraction of *total investable net worth* committed to the
    venture, not a fraction of a budget already earmarked for it.
    """
    returns = [
        (o.probability, max(o.multiple, salvage) - 1.0) for o in dist.outcomes
    ]
    rf_total = (1.0 + risk_free_annual) ** dist.horizon_years - 1.0

    def growth(f: float) -> float:
        total = 0.0
        for p, r in returns:
            arg = 1.0 + f * r + (1.0 - f) * rf_total
            if arg <= 0:
                return -math.inf
            total += p * math.log(arg)
        return total

    # No positive edge over the risk-free alternative means no stake at all.
    marginal = sum(p * (r - rf_total) / (1.0 + rf_total) for p, r in returns)
    if marginal <= 0:
        return 0.0

    lo, hi = 0.0, upper_bound
    for _ in range(iterations):
        m1 = lo + (hi - lo) / 3.0
        m2 = hi - (hi - lo) / 3.0
        if growth(m1) < growth(m2):
            lo = m1
        else:
            hi = m2
    best = (lo + hi) / 2.0
    return 0.0 if growth(best) <= 0.0 else best


@dataclass
class KellyResult:
    """Kelly sizing together with the caveats required to use it responsibly."""

    full_kelly: float
    half_kelly: float
    quarter_kelly: float
    expected_log_growth_at_full: float
    risk_free_annual: float = 0.0
    full_kelly_ignoring_risk_free: float = 0.0
    numeric_matches_closed_form: bool | None = None
    caveats: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "full_kelly_fraction": self.full_kelly,
            "half_kelly_fraction": self.half_kelly,
            "quarter_kelly_fraction": self.quarter_kelly,
            "expected_log_growth_at_full_kelly": self.expected_log_growth_at_full,
            "risk_free_annual_used": self.risk_free_annual,
            "full_kelly_if_risk_free_ignored": self.full_kelly_ignoring_risk_free,
            "inflation_from_ignoring_risk_free": (
                self.full_kelly_ignoring_risk_free / self.full_kelly - 1.0
                if self.full_kelly > 0
                else None
            ),
            "numeric_matches_closed_form": self.numeric_matches_closed_form,
            "caveats": self.caveats,
        }


KELLY_CAVEATS: list[str] = [
    "Kelly assumes a repeatable bet whose edge can be re-staked. A single "
    "venture is a one-shot, non-ergodic commitment, so the growth-optimality "
    "argument does not strictly apply (Samuelson 1979).",
    "Kelly assumes the position can be sized freely and rebalanced. A software "
    "business is illiquid and lumpy: you cannot hold 37% of a product.",
    "Kelly is acutely sensitive to estimation error in p. Overstating the win "
    "rate overstates f* super-linearly, which is why practitioners use "
    "half-Kelly or less (MacLean, Thorp & Ziemba 2011).",
    "The dominant input here is the founder's time, not cash. Human capital "
    "cannot be diversified or partially staked, so the cash-based fraction "
    "understates the true concentration of the bet.",
    "Kelly maximises long-run growth, not survival of a specific individual "
    "within a finite career. A founder with non-replaceable living expenses "
    "should size below Kelly regardless of what the formula returns.",
    "The fraction is of total investable net worth, not of a budget already "
    "set aside for the venture. Applying it to the latter is a category error.",
]


def kelly_analysis(
    dist: OutcomeDistribution,
    salvage: float = DEFAULT_SALVAGE_MULTIPLE,
    risk_free_annual: float = 0.0,
) -> KellyResult:
    """Full Kelly analysis with a closed-form cross-check where available."""
    f_star = kelly_multi_outcome(
        dist, salvage=salvage, risk_free_annual=risk_free_annual
    )
    f_no_rf = kelly_multi_outcome(dist, salvage=salvage, risk_free_annual=0.0)

    returns = [(o.probability, max(o.multiple, salvage) - 1.0) for o in dist.outcomes]
    rf_total = (1.0 + risk_free_annual) ** dist.horizon_years - 1.0
    growth_at_full = sum(
        p * math.log(1.0 + f_star * r + (1.0 - f_star) * rf_total)
        for p, r in returns
        if 1.0 + f_star * r + (1.0 - f_star) * rf_total > 0
    )

    # The closed form f* = (bp - q) / b assumes the un-staked reserve earns
    # nothing, so it is only comparable to the numeric solution when the
    # risk-free rate is zero.
    cross_check: bool | None = None
    if len(dist.outcomes) == 2:
        winner = max(dist.outcomes, key=lambda o: o.multiple)
        loser = min(dist.outcomes, key=lambda o: o.multiple)
        b = winner.multiple - 1.0
        a = 1.0 - max(loser.multiple, salvage)
        if b > 0 and a > 0:
            closed = kelly_two_outcome(winner.probability, b, a)
            cross_check = math.isclose(
                max(0.0, min(closed, 0.999)), f_no_rf, rel_tol=1e-3, abs_tol=1e-4
            )

    return KellyResult(
        full_kelly=f_star,
        half_kelly=f_star / 2.0,
        quarter_kelly=f_star / 4.0,
        expected_log_growth_at_full=growth_at_full,
        risk_free_annual=risk_free_annual,
        full_kelly_ignoring_risk_free=f_no_rf,
        numeric_matches_closed_form=cross_check,
        caveats=list(KELLY_CAVEATS),
    )


# ----------------------------------------------------------------------
# Cash-flow based return
# ----------------------------------------------------------------------
def xirr(
    cashflows: list[tuple[date, float]],
    guess: float = 0.1,
    tolerance: float = 1e-9,
    max_iterations: int = 200,
) -> float:
    """Internal rate of return on an irregular, dated cash-flow vector.

    A bootstrapped business injects capital in stages and takes cash out in
    stages, so a single-period power formula (``M**(1/T) - 1``) misstates the
    return. IRR on the actual dated flows is the honest measure.

    Solved by bisection on a bracketed interval, which cannot diverge the way
    Newton's method does on sign-alternating venture cash flows.
    """
    if len(cashflows) < 2:
        raise ValueError("need at least two cash flows")
    flows = sorted(cashflows, key=lambda cf: cf[0])
    if all(amount >= 0 for _, amount in flows) or all(
        amount <= 0 for _, amount in flows
    ):
        raise ValueError("cash flows must change sign for an IRR to exist")

    t0 = flows[0][0]
    years = [(d - t0).days / 365.0 for d, _ in flows]
    amounts = [a for _, a in flows]

    def npv(rate: float) -> float:
        if rate <= -1.0:
            return math.inf
        return sum(a / (1.0 + rate) ** t for a, t in zip(amounts, years))

    lo, hi = -0.9999, 10.0
    npv_lo, npv_hi = npv(lo), npv(hi)
    if npv_lo * npv_hi > 0:
        # Widen once; if still no bracket the IRR is not defined on a sane range.
        hi = 100.0
        npv_hi = npv(hi)
        if npv_lo * npv_hi > 0:
            raise ValueError("could not bracket an IRR between -99.99% and 10000%")

    for _ in range(max_iterations):
        mid = (lo + hi) / 2.0
        value = npv(mid)
        if abs(value) < tolerance:
            return mid
        if npv_lo * value < 0:
            hi = mid
            npv_hi = value
        else:
            lo = mid
            npv_lo = value
    return (lo + hi) / 2.0


def payback_period_months(monthly_net_cashflow: list[float]) -> float | None:
    """First month at which cumulative net cash flow turns and stays positive.

    Returns ``None`` when cumulative cash never turns positive, which must be
    reported as "no payback within the modelled horizon" rather than as a large
    number.
    """
    cumulative = 0.0
    for i, cf in enumerate(monthly_net_cashflow, start=1):
        previous = cumulative
        cumulative += cf
        if previous < 0 <= cumulative and cf != 0:
            fraction = -previous / cf
            return i - 1 + fraction
        if cumulative >= 0 and previous >= 0 and i == 1:
            return 0.0
    return None
