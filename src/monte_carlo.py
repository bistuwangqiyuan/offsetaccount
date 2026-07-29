"""Vectorised Monte Carlo over the 60-month model, with two accounting bases.

The decisive design choice
-------------------------
Every outcome is reported on two bases, and the difference between them is the
most important result in this project.

*Cash basis.* Only money actually paid out counts as invested capital. For a
bootstrapped software business that outlay is tiny (roughly ten thousand
Australian dollars over five years), so almost any surviving outcome produces a
spectacular multiple. This basis answers "could I lose money?" and the answer is
"barely any". It is also close to meaningless as a decision input, because it
values five thousand hours of the founder's life at zero.

*Full economic basis.* Invested capital is cash plus the founder's hours priced
at their opportunity cost. This basis answers the question that actually matters:
"is this the best use of twenty hours a week for five years?" It produces
multiples an order of magnitude smaller and a much lower win rate.

Reporting only the cash basis would be the most effective way to make this
business look better than it is. Reporting both is the point.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from src.risk_metrics import (
    Outcome,
    OutcomeDistribution,
    kelly_analysis,
)
from src.unit_economics import WEEKS_PER_MONTH, WorkBudgetPhase

HORIZON_MONTHS = 60


def _triangular(rng, bear: float, base: float, bull: float, size: int) -> np.ndarray:
    """Triangular draw that tolerates bear > bull (i.e. lower is better)."""
    lo, hi = min(bear, bull), max(bear, bull)
    mode = min(max(base, lo), hi)
    if hi - lo < 1e-12:
        return np.full(size, base, dtype=float)
    return rng.triangular(lo, mode, hi, size)


_ERF = np.vectorize(math.erf, otypes=[float])


def _normal_cdf(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + _ERF(z / math.sqrt(2.0)))


def _triangular_from_uniform(
    u: np.ndarray, bear: float, base: float, bull: float
) -> np.ndarray:
    """Inverse triangular CDF, so that a correlated uniform drives the draw.

    Sampling every driver independently is the single most common way a
    Monte Carlo model understates its own tails: pricing power, churn, referral
    rate and exit multiple all move with the same underlying thing, namely
    whether the product actually fits the market. Independence lets a path draw
    excellent retention alongside terrible acquisition, which cancels out and
    produces a spuriously narrow P10-P90 band.
    """
    lo, hi = min(bear, bull), max(bear, bull)
    mode = min(max(base, lo), hi)
    if hi - lo < 1e-12:
        return np.full(u.shape, base, dtype=float)
    split = (mode - lo) / (hi - lo)
    lower = lo + np.sqrt(np.clip(u, 0.0, 1.0) * (hi - lo) * (mode - lo))
    upper = hi - np.sqrt(np.clip(1.0 - u, 0.0, 1.0) * (hi - lo) * (hi - mode))
    return np.where(u < split, lower, upper)


# Loadings of each driver on the single latent "product-market fit" factor.
# Sign convention: the factor increases with business quality, so drivers where
# a lower value is better (churn) carry a negative loading. Magnitudes are a
# judgement call, disclosed as such, and tested for sensitivity by re-running
# the simulation with the factor switched off.
FACTOR_LOADINGS: dict[str, float] = {
    "price": 0.50,
    "churn": -0.70,
    "productivity": 0.60,
    "referral": 0.60,
    "exit_multiple": 0.40,
    "net_margin": 0.30,
}


def _correlated_uniforms(
    rng, quality: np.ndarray, keys: list[str], enabled: bool
) -> dict[str, np.ndarray]:
    """Map a latent quality factor to one correlated uniform per driver."""
    n = quality.shape[0]
    out: dict[str, np.ndarray] = {}
    for key in keys:
        idiosyncratic = rng.standard_normal(n)
        if not enabled:
            out[key] = _normal_cdf(idiosyncratic)
            continue
        rho = FACTOR_LOADINGS.get(key, 0.0)
        combined = rho * quality + math.sqrt(max(0.0, 1.0 - rho * rho)) * idiosyncratic
        out[key] = _normal_cdf(combined)
    return out


@dataclass(frozen=True)
class MonteCarloInputs:
    n_paths: int
    seed: int
    horizon_years: float

    price_bear: float
    price_base: float
    price_bull: float
    annual_discount: float
    annual_take_rate: float

    churn_bear: float
    churn_base: float
    churn_bull: float

    payment_fee_bear: float
    payment_fee_base: float
    payment_fee_bull: float
    infra_bear: float
    infra_base: float
    infra_bull: float

    productivity_base: dict[tuple[int, int], float]
    probability_no_traction: float
    no_traction_multiplier_max: float
    productivity_multiplier_bear: float
    productivity_multiplier_bull: float
    referral_bear: float
    referral_base: float
    referral_bull: float

    fixed_by_year: dict[int, float]
    setup_one_off: float
    legal_review: float

    support_tickets: float
    support_minutes: float
    ai_deflection: float
    phases: tuple[WorkBudgetPhase, ...]

    launch_month: int
    abandon_check_month: int
    abandon_seat_threshold: float
    second_gate_month: int
    second_gate_seat_threshold: float

    exit_multiple_bear: float
    exit_multiple_base: float
    exit_multiple_bull: float
    net_margin_bear: float
    net_margin_base: float
    net_margin_bull: float
    marketplace_fee: float
    probability_listing_sells: float
    salvage_multiple: float

    hourly_opportunity_cost_bear: float
    hourly_opportunity_cost_base: float
    hourly_opportunity_cost_bull: float
    hours_per_week: float
    working_weeks_per_year: float

    risk_free_annual: float = 0.0
    correlate_drivers: bool = True


@dataclass
class MonteCarloResults:
    inputs: MonteCarloInputs
    seats_final: np.ndarray
    arr_final: np.ndarray
    cash_invested: np.ndarray
    cash_returned: np.ndarray
    exit_net: np.ndarray
    abandoned: np.ndarray
    hours_spent: np.ndarray
    economic_stake: np.ndarray

    @property
    def multiple_cash(self) -> np.ndarray:
        return np.where(
            self.cash_invested > 0,
            (self.cash_returned + self.exit_net) / np.maximum(self.cash_invested, 1e-9),
            0.0,
        )

    @property
    def multiple_economic(self) -> np.ndarray:
        return (self.cash_returned + self.exit_net) / np.maximum(
            self.economic_stake, 1e-9
        )

    # ------------------------------------------------------------------
    # The decision-relevant number
    # ------------------------------------------------------------------
    def multiple_at_hourly_rate(self, hourly: float) -> np.ndarray:
        """Recompute the economic multiple at an arbitrary hourly time value."""
        stake = self.cash_invested + self.hours_spent * hourly
        return (self.cash_returned + self.exit_net) / np.maximum(stake, 1e-9)

    def breakeven_hourly_rate(self, criterion: str = "arithmetic") -> float:
        """Hourly value of the founder's time at which the venture breaks even.

        Below this rate the venture is worth doing; above it, the same hours are
        better sold. Two criteria are offered:

        ``arithmetic`` — the rate at which the mean multiple equals 1.0. This is
        the risk-neutral threshold.

        ``geometric`` — the rate at which the ergodic (time-average) growth
        multiple equals 1.0. This is the risk-aware threshold and is always the
        lower, i.e. stricter, of the two.

        Solved by bisection on a monotonically decreasing function of the rate.
        """
        salvage = self.inputs.salvage_multiple

        def objective(hourly: float) -> float:
            m = self.multiple_at_hourly_rate(hourly)
            if criterion == "geometric":
                return float(np.exp(np.mean(np.log(np.maximum(m, salvage))))) - 1.0
            return float(m.mean()) - 1.0

        lo, hi = 0.0, 2000.0
        if objective(lo) <= 0:
            # Even valuing time at zero the venture does not return its cash.
            return 0.0
        if objective(hi) > 0:
            return hi
        for _ in range(200):
            mid = (lo + hi) / 2.0
            if objective(mid) > 0:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0

    def hourly_rate_sensitivity(
        self, rates: tuple[float, ...] = (0.0, 15.0, 30.0, 45.0, 60.0, 90.0, 120.0)
    ) -> list[dict[str, float]]:
        """How every headline metric moves with the value placed on founder time."""
        out = []
        for rate in rates:
            m = self.multiple_at_hourly_rate(rate)
            wins = m > 1.0
            win_rate = float(wins.mean())
            avg_win = float((m[wins] - 1.0).mean()) if wins.any() else 0.0
            avg_loss = float((1.0 - m[~wins]).mean()) if (~wins).any() else 0.0
            payoff = avg_win / avg_loss if avg_loss > 0 else float("inf")
            geo = float(
                np.exp(np.mean(np.log(np.maximum(m, self.inputs.salvage_multiple))))
            )
            dist = self._distribution_from_multiples(m)
            kelly = kelly_analysis(
                dist,
                salvage=self.inputs.salvage_multiple,
                risk_free_annual=self.inputs.risk_free_annual,
            )
            kelly_no_rf = kelly_analysis(dist, salvage=self.inputs.salvage_multiple)
            out.append(
                {
                    "hourly_rate": rate,
                    "mean_multiple": float(m.mean()),
                    "median_multiple": float(np.median(m)),
                    "win_rate": win_rate,
                    "payoff_ratio": payoff,
                    "breakeven_win_rate": (
                        1.0 / (1.0 + payoff) if payoff != float("inf") else 0.0
                    ),
                    "expectancy": float(m.mean() - 1.0),
                    "geometric_multiple": geo,
                    "risk_adjusted_annualised": geo ** (1.0 / self.inputs.horizon_years)
                    - 1.0,
                    "full_kelly": kelly.full_kelly,
                    "half_kelly": kelly.half_kelly,
                    "full_kelly_if_risk_free_ignored": kelly_no_rf.full_kelly,
                }
            )
        return out

    def percentiles(self, arr: np.ndarray) -> dict[str, float]:
        qs = [5, 10, 25, 50, 75, 90, 95]
        return {f"p{q}": float(np.percentile(arr, q)) for q in qs}

    def to_outcome_distribution(
        self, basis: str = "economic", bins: int = 5
    ) -> OutcomeDistribution:
        """Collapse the simulated multiples into a discrete distribution."""
        m = self.multiple_economic if basis == "economic" else self.multiple_cash
        return self._distribution_from_multiples(m)

    def _distribution_from_multiples(self, m: np.ndarray) -> OutcomeDistribution:
        """Bin terminal multiples into named, economically meaningful states.

        Bins are chosen at economically meaningful boundaries rather than equal
        quantiles, so the categories mean something a reader can argue with:
        total loss, partial loss, money back, a good result, an exceptional one.
        """
        edges = [0.0, 0.25, 1.0, 2.0, 4.0, np.inf]
        names = [
            ("wipeout", "几近归零（回收低于投入的 25%）"),
            ("partial_loss", "部分亏损（回收 25%-100%）"),
            ("money_back_plus", "小成（1-2 倍）"),
            ("good", "良好（2-4 倍）"),
            ("exceptional", "上限情形（4 倍以上）"),
        ]
        outcomes = []
        for i, (key, label) in enumerate(names):
            mask = (m >= edges[i]) & (m < edges[i + 1])
            p = float(mask.mean())
            if p <= 0:
                continue
            outcomes.append(
                Outcome(
                    name=label,
                    probability=p,
                    multiple=float(m[mask].mean()),
                    description=key,
                )
            )
        # Renormalise against floating-point drift in the mask probabilities.
        total = sum(o.probability for o in outcomes)
        outcomes = [
            Outcome(o.name, o.probability / total, o.multiple, o.description)
            for o in outcomes
        ]
        return OutcomeDistribution(
            outcomes=outcomes, horizon_years=self.inputs.horizon_years
        )

    def as_dict(self) -> dict[str, object]:
        dist_econ = self.to_outcome_distribution("economic")
        dist_cash = self.to_outcome_distribution("cash")
        kelly_econ = kelly_analysis(
            dist_econ,
            salvage=self.inputs.salvage_multiple,
            risk_free_annual=self.inputs.risk_free_annual,
        )
        kelly_cash = kelly_analysis(
            dist_cash,
            salvage=self.inputs.salvage_multiple,
            risk_free_annual=self.inputs.risk_free_annual,
        )
        return {
            "n_paths": self.inputs.n_paths,
            "seed": self.inputs.seed,
            "abandon_rate": float(self.abandoned.mean()),
            "probability_no_traction_assumed": self.inputs.probability_no_traction,
            "seats_final": self.percentiles(self.seats_final),
            "arr_final": self.percentiles(self.arr_final),
            # Unconditional percentiles are dominated by the abandoned paths, so
            # the median can be zero while the surviving business is healthy.
            # Both views are reported; neither alone is honest.
            "arr_final_survivors": self.percentiles(self.arr_final[~self.abandoned]),
            "seats_final_survivors": self.percentiles(
                self.seats_final[~self.abandoned]
            ),
            "survivor_count": int((~self.abandoned).sum()),
            "cash_invested": self.percentiles(self.cash_invested),
            "economic_stake": self.percentiles(self.economic_stake),
            "multiple_cash": self.percentiles(self.multiple_cash),
            "multiple_economic": self.percentiles(self.multiple_economic),
            "mean_multiple_cash": float(self.multiple_cash.mean()),
            "mean_multiple_economic": float(self.multiple_economic.mean()),
            "distribution_economic": [
                {
                    "name_zh": o.name,
                    "key": o.description,
                    "probability": o.probability,
                    "mean_multiple": o.multiple,
                }
                for o in dist_econ.outcomes
            ],
            "distribution_cash": [
                {
                    "name_zh": o.name,
                    "key": o.description,
                    "probability": o.probability,
                    "mean_multiple": o.multiple,
                }
                for o in dist_cash.outcomes
            ],
            "risk_economic": dist_econ.summary(self.inputs.salvage_multiple),
            "risk_cash": dist_cash.summary(self.inputs.salvage_multiple),
            "kelly_economic": kelly_econ.as_dict(),
            "kelly_cash": kelly_cash.as_dict(),
            "breakeven_hourly_rate_arithmetic": self.breakeven_hourly_rate(
                "arithmetic"
            ),
            "breakeven_hourly_rate_geometric": self.breakeven_hourly_rate("geometric"),
            "hourly_rate_sensitivity": self.hourly_rate_sensitivity(),
            "decision_rule_zh": (
                "本项目的核心决策规则可以还原为一个单一的、可复算的门槛："
                "创始人这 20 小时/周的真实替代用途，每小时值多少钱。"
                "低于「风险中性门槛」时项目在期望值上值得做；"
                "低于更严格的「遍历口径门槛」时，即使按时间平均增长率衡量也值得做；"
                "高于风险中性门槛时，同样的时间卖出去更划算。"
                "这个门槛不是修辞，它由模拟结果二分求解得出，任何人都可以复算。"
            ),
        }


def _hours_lookup(phases: tuple[WorkBudgetPhase, ...], month: int, which: str) -> float:
    for p in phases:
        if p.months[0] <= month <= p.months[1]:
            return getattr(p, which)
    return getattr(phases[-1], which)


def run(inputs: MonteCarloInputs) -> MonteCarloResults:
    rng = np.random.default_rng(inputs.seed)
    n = inputs.n_paths

    # A single latent factor stands for "does this product actually fit the
    # broker market". The no-traction regime is its lower tail rather than an
    # independent coin flip, because failing to find fit is the same event as
    # drawing badly on fit.
    quality = rng.standard_normal(n)
    quality_quantile = _normal_cdf(quality)
    u = _correlated_uniforms(
        rng,
        quality,
        ["price", "churn", "productivity", "referral", "exit_multiple", "net_margin"],
        enabled=inputs.correlate_drivers,
    )

    price = _triangular_from_uniform(
        u["price"], inputs.price_bear, inputs.price_base, inputs.price_bull
    )
    arpu = price * (
        (1.0 - inputs.annual_take_rate)
        + inputs.annual_take_rate * (1.0 - inputs.annual_discount)
    )
    churn = _triangular_from_uniform(
        u["churn"], inputs.churn_bear, inputs.churn_base, inputs.churn_bull
    )
    fee = _triangular(
        rng, inputs.payment_fee_bear, inputs.payment_fee_base, inputs.payment_fee_bull, n
    )
    infra = _triangular(
        rng, inputs.infra_bear, inputs.infra_base, inputs.infra_bull, n
    )
    # Execution risk as an explicit two-regime mixture. A continuous
    # distribution over acquisition productivity cannot represent "brokers do
    # not buy this from an unknown outsider", because that is a discrete state
    # of the world rather than an unlucky draw.
    if inputs.correlate_drivers:
        no_traction = quality_quantile < inputs.probability_no_traction
    else:
        no_traction = rng.random(n) < inputs.probability_no_traction
    prod_traction = _triangular_from_uniform(
        u["productivity"],
        inputs.productivity_multiplier_bear,
        1.0,
        inputs.productivity_multiplier_bull,
    )
    prod_failed = rng.uniform(0.0, inputs.no_traction_multiplier_max, n)
    prod_mult = np.where(no_traction, prod_failed, prod_traction)
    referral = _triangular_from_uniform(
        u["referral"], inputs.referral_bear, inputs.referral_base, inputs.referral_bull
    )
    exit_mult = _triangular_from_uniform(
        u["exit_multiple"],
        inputs.exit_multiple_bear,
        inputs.exit_multiple_base,
        inputs.exit_multiple_bull,
    )
    net_margin = _triangular_from_uniform(
        u["net_margin"],
        inputs.net_margin_bear,
        inputs.net_margin_base,
        inputs.net_margin_bull,
    )
    hourly = _triangular(
        rng,
        inputs.hourly_opportunity_cost_bear,
        inputs.hourly_opportunity_cost_base,
        inputs.hourly_opportunity_cost_bull,
        n,
    )

    variable_per_customer = arpu * fee + infra
    support_hours_per_customer = (
        inputs.support_tickets * (1.0 - inputs.ai_deflection) * inputs.support_minutes / 60.0
    )

    seats = np.zeros(n)
    cash_in = np.zeros(n)   # money the founder had to put in
    cash_out = np.zeros(n)  # money the business returned
    alive = np.ones(n, dtype=bool)
    months_worked = np.zeros(n)
    seats_at_check = np.zeros(n)

    for month in range(1, HORIZON_MONTHS + 1):
        year = (month - 1) // 12 + 1
        marketing_hours = _hours_lookup(inputs.phases, month, "marketing_sales") * WEEKS_PER_MONTH
        support_hours = _hours_lookup(inputs.phases, month, "support") * WEEKS_PER_MONTH
        ceiling = (
            support_hours / support_hours_per_customer
            if support_hours_per_customer > 0
            else np.inf
        )

        base_productivity = 0.0
        for (lo, hi), value in inputs.productivity_base.items():
            if lo <= month <= hi:
                base_productivity = value
                break
        productivity = base_productivity * prod_mult

        opening = seats.copy()
        if month >= inputs.launch_month:
            adds = marketing_hours * productivity + opening * referral
            losses = opening * churn
        else:
            adds = np.zeros(n)
            losses = np.zeros(n)

        closing = np.clip(opening + adds - losses, 0.0, ceiling)
        seats = np.where(alive, closing, 0.0)

        average = np.where(alive, (opening + seats) / 2.0, 0.0)
        revenue = average * arpu
        variable = average * variable_per_customer
        fixed = np.where(alive, inputs.fixed_by_year.get(year, 0.0), 0.0)
        one_off = np.zeros(n)
        if month == 1:
            one_off += inputs.setup_one_off
        if month == 3:
            one_off += inputs.legal_review

        net = revenue - variable - fixed - one_off
        cash_in += np.where(net < 0, -net, 0.0)
        cash_out += np.where(net > 0, net, 0.0)
        months_worked += alive.astype(float)

        # Two published kill gates. The founder stops rather than grinding on,
        # which is what caps the downside of the time investment.
        if month == inputs.abandon_check_month:
            seats_at_check = seats.copy()
            alive = alive & ~(seats < inputs.abandon_seat_threshold)
            seats = np.where(alive, seats, 0.0)
        if month == inputs.second_gate_month:
            alive = alive & ~(seats < inputs.second_gate_seat_threshold)
            seats = np.where(alive, seats, 0.0)

    abandoned = ~alive
    arr_final = seats * arpu * 12.0

    sells = rng.random(n) < inputs.probability_listing_sells
    gross_exit = arr_final * net_margin * exit_mult
    exit_net = np.where(sells, gross_exit * (1.0 - inputs.marketplace_fee), 0.0)
    # An abandoned or unsold project still has residual salvage value.
    salvage = inputs.salvage_multiple * cash_in
    exit_net = np.where(exit_net > 0, exit_net, salvage)

    hours = months_worked * (inputs.hours_per_week * inputs.working_weeks_per_year / 12.0)
    economic_stake = cash_in + hours * hourly

    return MonteCarloResults(
        inputs=inputs,
        seats_final=seats,
        arr_final=arr_final,
        cash_invested=cash_in,
        cash_returned=cash_out,
        exit_net=exit_net,
        abandoned=abandoned,
        hours_spent=hours,
        economic_stake=economic_stake,
    )
