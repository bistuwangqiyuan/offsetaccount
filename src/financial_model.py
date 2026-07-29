"""Sixty-month financial model driven by the founder's hours, not by wishes.

Growth mechanic
---------------
Seats are added from two sources and lost to churn:

    adds = marketing_hours_this_month * productivity + seats * referral_rate
    losses = seats * monthly_churn

`productivity` (paying customers won per hour of marketing and sales work) ramps
upward over time because accumulated content and reputation reduce the effort per
customer. `referral_rate` captures word of mouth, which is the mechanism that
drove the category leader Quickli to majority market share with, by its own
account, no proactive marketing or sales.

The equilibrium seat count implied by these three parameters is

    seats* = productivity * hours / (churn - referral_rate)

which is what actually determines the size of this business. It binds long before
market size does, and usually before the support-hours ceiling does. The model
reports the equilibrium explicitly so the reader can check the arithmetic rather
than trusting a curve.

There is no external funding, no salary line, and no paid acquisition. The
founder's time cost is deliberately excluded from the P&L and handled separately
in `risk_metrics`, because mixing an imputed cost into a cash statement makes the
cash statement useless.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.unit_economics import (
    WEEKS_PER_MONTH,
    UnitEconomics,
    WorkBudgetPhase,
    marketing_hours_for_month,
    support_hours_for_month,
)

HORIZON_MONTHS = 60


@dataclass(frozen=True)
class GrowthInputs:
    productivity_ramp: dict[tuple[int, int], float]
    """Paying customers won per hour of marketing/sales work, by month range."""
    referral_rate_month: float
    """New customers per existing customer per month, from word of mouth."""
    launch_month: int = 5
    """No revenue before this month; the product does not exist yet."""


def default_growth_inputs() -> GrowthInputs:
    return GrowthInputs(
        productivity_ramp={
            (1, 12): 0.06,
            (13, 24): 0.12,
            (25, 36): 0.18,
            (37, 60): 0.22,
        },
        referral_rate_month=0.020,
        launch_month=5,
    )


def productivity_for_month(g: GrowthInputs, month: int) -> float:
    for (lo, hi), value in g.productivity_ramp.items():
        if lo <= month <= hi:
            return value
    return max(g.productivity_ramp.values())


@dataclass
class MonthRow:
    month: int
    year: int
    seats_opening: float
    gross_adds: float
    referral_adds: float
    churned: float
    seats_closing: float
    capped_by_support: bool
    mrr: float
    revenue: float
    variable_costs: float
    fixed_costs: float
    one_off_costs: float
    operating_cash: float
    cumulative_cash: float
    support_hours_used: float
    support_hours_available: float


@dataclass
class FinancialModel:
    unit: UnitEconomics
    growth: GrowthInputs
    phases: list[WorkBudgetPhase]
    fixed_monthly_by_year: dict[int, float]
    setup_one_off: float
    legal_review: float
    rows: list[MonthRow] = field(default_factory=list)

    def run(self) -> FinancialModel:
        self.rows = []
        seats = 0.0
        cumulative = 0.0
        arpu = self.unit.blended_arpu_month
        per_customer_support = self.unit.support_hours_per_customer_month()

        for month in range(1, HORIZON_MONTHS + 1):
            year = (month - 1) // 12 + 1
            opening = seats

            support_hours_available = (
                support_hours_for_month(self.phases, month) * WEEKS_PER_MONTH
            )
            ceiling = (
                support_hours_available / per_customer_support
                if per_customer_support > 0
                else float("inf")
            )

            if month < self.growth.launch_month:
                gross_adds = referral_adds = churned = 0.0
            else:
                marketing_hours = (
                    marketing_hours_for_month(self.phases, month) * WEEKS_PER_MONTH
                )
                gross_adds = marketing_hours * productivity_for_month(
                    self.growth, month
                )
                referral_adds = opening * self.growth.referral_rate_month
                churned = opening * self.unit.i.monthly_logo_churn

            closing = opening + gross_adds + referral_adds - churned
            capped = closing > ceiling
            if capped:
                closing = ceiling

            seats = max(0.0, closing)

            average_seats = (opening + seats) / 2.0
            mrr = seats * arpu
            revenue = average_seats * arpu
            variable = average_seats * self.unit.variable_cost_per_customer_month
            fixed = self.fixed_monthly_by_year.get(year, 0.0)
            one_off = 0.0
            if month == 1:
                one_off += self.setup_one_off
            if month == 3:
                one_off += self.legal_review

            cash = revenue - variable - fixed - one_off
            cumulative += cash

            self.rows.append(
                MonthRow(
                    month=month,
                    year=year,
                    seats_opening=opening,
                    gross_adds=gross_adds,
                    referral_adds=referral_adds,
                    churned=churned,
                    seats_closing=seats,
                    capped_by_support=capped,
                    mrr=mrr,
                    revenue=revenue,
                    variable_costs=variable,
                    fixed_costs=fixed,
                    one_off_costs=one_off,
                    operating_cash=cash,
                    cumulative_cash=cumulative,
                    support_hours_used=average_seats * per_customer_support,
                    support_hours_available=support_hours_available,
                )
            )
        return self

    # ---------------- derived reporting ----------------
    def equilibrium_seats(self, month: int = 48) -> float:
        """Analytic steady state, so the simulation can be checked by hand."""
        churn = self.unit.i.monthly_logo_churn
        net_decay = churn - self.growth.referral_rate_month
        if net_decay <= 0:
            return float("inf")
        hours = marketing_hours_for_month(self.phases, month) * WEEKS_PER_MONTH
        return hours * productivity_for_month(self.growth, month) / net_decay

    def annual_summary(self) -> list[dict[str, float | int]]:
        out = []
        for year in range(1, HORIZON_MONTHS // 12 + 1):
            rows = [r for r in self.rows if r.year == year]
            out.append(
                {
                    "year": year,
                    "revenue": sum(r.revenue for r in rows),
                    "variable_costs": sum(r.variable_costs for r in rows),
                    "fixed_costs": sum(r.fixed_costs for r in rows),
                    "one_off_costs": sum(r.one_off_costs for r in rows),
                    "operating_cash": sum(r.operating_cash for r in rows),
                    "cumulative_cash": rows[-1].cumulative_cash,
                    "closing_seats": rows[-1].seats_closing,
                    "closing_mrr": rows[-1].mrr,
                    "closing_arr": rows[-1].mrr * 12,
                    "support_hours_used_month": rows[-1].support_hours_used,
                    "support_hours_available_month": rows[-1].support_hours_available,
                }
            )
        return out

    @property
    def peak_cash_deficit(self) -> float:
        """The most cash ever at risk. This is the true self-funded requirement."""
        return min(r.cumulative_cash for r in self.rows)

    @property
    def breakeven_month(self) -> int | None:
        """First month where operating cash is positive and stays positive."""
        for i, row in enumerate(self.rows):
            if row.operating_cash > 0 and all(
                r.operating_cash > 0 for r in self.rows[i:]
            ):
                return row.month
        return None

    @property
    def cash_payback_month(self) -> int | None:
        """First month where cumulative cash turns positive for good."""
        for i, row in enumerate(self.rows):
            if row.cumulative_cash > 0 and all(
                r.cumulative_cash > 0 for r in self.rows[i:]
            ):
                return row.month
        return None

    @property
    def total_cash_invested(self) -> float:
        """Sum of negative monthly cash flows: the founder's actual outlay."""
        return -sum(r.operating_cash for r in self.rows if r.operating_cash < 0)

    def terminal_value(
        self, exit_multiple_of_net_profit: float, net_margin: float, fee: float
    ) -> dict[str, float]:
        final_year = [r for r in self.rows if r.year == 5]
        arr = final_year[-1].mrr * 12
        net_profit = arr * net_margin
        gross = net_profit * exit_multiple_of_net_profit
        return {
            "terminal_arr": arr,
            "assumed_net_margin": net_margin,
            "implied_net_profit": net_profit,
            "exit_multiple": exit_multiple_of_net_profit,
            "gross_proceeds": gross,
            "marketplace_fee": gross * fee,
            "net_proceeds": gross * (1.0 - fee),
            "implied_multiple_of_arr": gross / arr if arr else 0.0,
        }

    def monthly_cashflow_vector(self) -> list[float]:
        return [r.operating_cash for r in self.rows]

    def as_dict(self) -> dict[str, object]:
        return {
            "horizon_months": HORIZON_MONTHS,
            "annual": self.annual_summary(),
            "equilibrium_seats_phase3": self.equilibrium_seats(24),
            "equilibrium_seats_phase4": self.equilibrium_seats(48),
            "peak_cash_deficit": self.peak_cash_deficit,
            "total_cash_invested": self.total_cash_invested,
            "breakeven_month": self.breakeven_month,
            "cash_payback_month": self.cash_payback_month,
            "final_seats": self.rows[-1].seats_closing,
            "final_mrr": self.rows[-1].mrr,
            "final_arr": self.rows[-1].mrr * 12,
            "ever_capped_by_support": any(r.capped_by_support for r in self.rows),
            "monthly": [
                {
                    "month": r.month,
                    "seats": round(r.seats_closing, 2),
                    "mrr": round(r.mrr, 2),
                    "operating_cash": round(r.operating_cash, 2),
                    "cumulative_cash": round(r.cumulative_cash, 2),
                }
                for r in self.rows
            ],
        }
