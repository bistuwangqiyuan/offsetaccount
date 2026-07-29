"""Unit economics, and the founder's time as a hard capacity constraint.

The important structural choice here is that founder hours are modelled as a
*capacity ceiling*, not as a cost line. A solo operator at 20 hours a week
cannot buy more hours, so the business stops growing when support work consumes
the hours that were being spent on acquisition. That ceiling, not the market
size, is what determines how large this business can get, and `support_ceiling`
computes it explicitly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

WEEKS_PER_MONTH = 52 / 12


@dataclass(frozen=True)
class UnitEconomicsInputs:
    price_per_seat_month: float
    annual_plan_discount: float
    annual_plan_take_rate: float
    payment_fee_pct: float
    infra_per_customer_month: float
    llm_per_customer_month: float
    monthly_logo_churn: float
    cac: float
    support_tickets_per_customer_month: float
    support_minutes_per_ticket: float
    ai_deflection: float
    discount_rate_annual: float = 0.12


@dataclass
class UnitEconomics:
    i: UnitEconomicsInputs

    # ---------------- revenue ----------------
    @property
    def blended_arpu_month(self) -> float:
        """Average revenue per seat per month, blending monthly and annual plans."""
        monthly = self.i.price_per_seat_month
        annual_equivalent = monthly * (1.0 - self.i.annual_plan_discount)
        take = self.i.annual_plan_take_rate
        return monthly * (1.0 - take) + annual_equivalent * take

    @property
    def variable_cost_per_customer_month(self) -> float:
        return (
            self.blended_arpu_month * self.i.payment_fee_pct
            + self.i.infra_per_customer_month
            + self.i.llm_per_customer_month
        )

    @property
    def gross_profit_per_customer_month(self) -> float:
        return self.blended_arpu_month - self.variable_cost_per_customer_month

    @property
    def gross_margin(self) -> float:
        if self.blended_arpu_month == 0:
            return 0.0
        return self.gross_profit_per_customer_month / self.blended_arpu_month

    # ---------------- retention ----------------
    @property
    def expected_lifetime_months(self) -> float:
        """1 / monthly churn. Valid only for a constant hazard rate."""
        if self.i.monthly_logo_churn <= 0:
            return math.inf
        return 1.0 / self.i.monthly_logo_churn

    @property
    def annual_retention(self) -> float:
        return (1.0 - self.i.monthly_logo_churn) ** 12

    # ---------------- LTV ----------------
    @property
    def ltv_simple(self) -> float:
        """The textbook formula. Overstates LTV because it ignores discounting."""
        return self.gross_profit_per_customer_month * self.expected_lifetime_months

    @property
    def ltv_discounted(self) -> float:
        """Present value of the gross-profit stream, discounted monthly.

        LTV = m * (1 - c) / (1 - (1 - c) / (1 + r)) with survival and discounting
        both applied. This is the figure used in every conclusion; the simple
        version is reported alongside only to show the size of the overstatement.
        """
        c = self.i.monthly_logo_churn
        r = (1.0 + self.i.discount_rate_annual) ** (1 / 12) - 1.0
        survival_discount = (1.0 - c) / (1.0 + r)
        if survival_discount >= 1.0:
            return math.inf
        return self.gross_profit_per_customer_month * (
            survival_discount / (1.0 - survival_discount)
        )

    @property
    def ltv_overstatement(self) -> float:
        if self.ltv_discounted == 0:
            return 0.0
        return self.ltv_simple / self.ltv_discounted - 1.0

    # ---------------- CAC ----------------
    @property
    def ltv_to_cac(self) -> float:
        if self.i.cac == 0:
            return math.inf
        return self.ltv_discounted / self.i.cac

    @property
    def payback_months(self) -> float:
        if self.gross_profit_per_customer_month <= 0:
            return math.inf
        return self.i.cac / self.gross_profit_per_customer_month

    @property
    def cac_recovered_within_lifetime(self) -> bool:
        return self.payback_months < self.expected_lifetime_months

    # ---------------- founder capacity ----------------
    def support_hours_per_customer_month(self) -> float:
        effective_tickets = self.i.support_tickets_per_customer_month * (
            1.0 - self.i.ai_deflection
        )
        return effective_tickets * self.i.support_minutes_per_ticket / 60.0

    def support_ceiling(self, support_hours_per_week: float) -> int:
        """Maximum customers servable within a given weekly support allowance."""
        per_customer = self.support_hours_per_customer_month()
        if per_customer <= 0:
            return 10**9
        monthly_hours = support_hours_per_week * WEEKS_PER_MONTH
        return int(monthly_hours / per_customer)

    def as_dict(self, support_hours_per_week: float) -> dict[str, object]:
        return {
            "blended_arpu_month": self.blended_arpu_month,
            "variable_cost_per_customer_month": self.variable_cost_per_customer_month,
            "gross_profit_per_customer_month": self.gross_profit_per_customer_month,
            "gross_margin": self.gross_margin,
            "monthly_logo_churn": self.i.monthly_logo_churn,
            "annual_retention": self.annual_retention,
            "expected_lifetime_months": self.expected_lifetime_months,
            "ltv_simple": self.ltv_simple,
            "ltv_discounted": self.ltv_discounted,
            "ltv_overstatement_of_simple_formula": self.ltv_overstatement,
            "cac": self.i.cac,
            "ltv_to_cac": self.ltv_to_cac,
            "payback_months": self.payback_months,
            "cac_recovered_within_lifetime": self.cac_recovered_within_lifetime,
            "support_hours_per_customer_month": self.support_hours_per_customer_month(),
            "support_ceiling_customers": self.support_ceiling(support_hours_per_week),
            "support_ceiling_arr": (
                self.support_ceiling(support_hours_per_week)
                * self.blended_arpu_month
                * 12
            ),
            "note_zh": (
                "LTV 采用贴现口径。教科书公式（毛利 ÷ 月流失率）不做贴现，"
                "在本参数下高估幅度已一并列出。"
                "客服工时上限是本业务的真实规模约束：它先于市场规模生效。"
            ),
        }


@dataclass(frozen=True)
class WorkBudgetPhase:
    """A weekly allocation of the founder's 20 hours. Must sum to the budget."""

    name_zh: str
    months: tuple[int, int]
    build: float
    lender_research: float
    marketing_sales: float
    support: float
    admin_compliance: float

    @property
    def total(self) -> float:
        return (
            self.build
            + self.lender_research
            + self.marketing_sales
            + self.support
            + self.admin_compliance
        )


def default_work_budget() -> list[WorkBudgetPhase]:
    """Four phases, each summing to exactly 20 hours per week.

    `validate_work_budget` asserts the sum, so the plan cannot silently
    over-commit the founder. This is the "工时预算表必须算得平" requirement.
    """
    return [
        WorkBudgetPhase("第一阶段 · 构建（第 1-4 月）", (1, 4), 13.0, 4.0, 1.5, 0.0, 1.5),
        WorkBudgetPhase("第二阶段 · 上市（第 5-12 月）", (5, 12), 8.0, 3.0, 6.0, 1.5, 1.5),
        WorkBudgetPhase("第三阶段 · 增长（第 13-30 月）", (13, 30), 6.0, 2.0, 7.0, 3.5, 1.5),
        WorkBudgetPhase("第四阶段 · 稳态（第 31-60 月）", (31, 60), 4.0, 2.0, 5.0, 7.0, 2.0),
    ]


def validate_work_budget(
    phases: list[WorkBudgetPhase], budget_hours: float = 20.0
) -> None:
    for p in phases:
        if abs(p.total - budget_hours) > 1e-9:
            raise ValueError(
                f"work budget phase '{p.name_zh}' totals {p.total}h, "
                f"not the available {budget_hours}h"
            )


def work_budget_dict(phases: list[WorkBudgetPhase]) -> list[dict[str, object]]:
    return [
        {
            "name_zh": p.name_zh,
            "month_from": p.months[0],
            "month_to": p.months[1],
            "build": p.build,
            "lender_research": p.lender_research,
            "marketing_sales": p.marketing_sales,
            "support": p.support,
            "admin_compliance": p.admin_compliance,
            "total": p.total,
        }
        for p in phases
    ]


def support_hours_for_month(phases: list[WorkBudgetPhase], month: int) -> float:
    for p in phases:
        if p.months[0] <= month <= p.months[1]:
            return p.support
    return phases[-1].support


def marketing_hours_for_month(phases: list[WorkBudgetPhase], month: int) -> float:
    for p in phases:
        if p.months[0] <= month <= p.months[1]:
            return p.marketing_sales
    return phases[-1].marketing_sales
