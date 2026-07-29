"""Two rules that keep the documents from contradicting the model.

**No hand-typed quantities in the templates.** Every number a reader sees must
arrive from ``out/results.json``, ``data/*.yaml`` or a model call. The failure
mode this prevents is specific and was the third error found in the source
document being corrected here: a figure gets revised in the model, the prose
that quotes it does not, and the report now asserts two different values for the
same quantity. A reader who spots it has no way to tell which one the model
actually produced.

**Cross-module agreement.** Numbers derived in more than one place must agree.
``financial_model`` and ``monte_carlo`` both compute an economic stake;
``unit_economics`` and ``risk_metrics`` both divide by a payoff ratio. If those
drift apart, every downstream conclusion is quietly wrong while each module's
own tests still pass.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "templates"
RESULTS = ROOT / "out" / "results.json"

# Spans that are exempt from the digit scan, because the digits in them are not
# quantities: statute text quoted verbatim, formulas, and code identifiers.
EXEMPT_SPANS = (
    re.compile(r"\{%.*?%\}", re.DOTALL),  # Jinja statements (incl. the nav data)
    re.compile(r"\{\{.*?\}\}", re.DOTALL),  # Jinja expressions
    re.compile(r"\{#.*?#\}", re.DOTALL),  # Jinja comments
    re.compile(r"<script\b.*?</script>", re.DOTALL | re.IGNORECASE),
    re.compile(r"<style\b.*?</style>", re.DOTALL | re.IGNORECASE),
    re.compile(r'<span class="mono">.*?</span>', re.DOTALL),
    re.compile(r'<p class="verbatim">.*?</p>', re.DOTALL),
    re.compile(r"<[^>]+>", re.DOTALL),  # tags: attributes are not prose
)

# Digit runs that are allowed to be typed by hand, each for a stated reason.
ALLOWED = (
    # Statutory and regulatory identifiers. These are names, not measurements;
    # writing s8(1)(e) as a data lookup would obscure rather than protect it.
    re.compile(r"s\d+[A-Z]*(\(\d+\))*(\([a-z]\))*"),
    re.compile(r"REP \d+"),
    re.compile(r"RG \d+(\.\d+)?"),
    re.compile(r"PERG \d+"),
    re.compile(r"SOC\d"),
    re.compile(r"Instrument \d{4}/\d+"),
    re.compile(r"\d{4}/\d+"),  # instrument numbers standing alone
    re.compile(r"(Corporations|Credit) Act \d{4}"),
    re.compile(r"NCCP Act \d{4}"),
    re.compile(r"第 \d+ 条"),  # regulation clause references
    re.compile(r"附录 \d+"),
    re.compile(r"条件 \d+(\(\d+\))*(\([a-z]\))*"),
    # Named categories and model parameters that happen to contain a digit.
    re.compile(r"B2[BC]"),  # business-model shorthand, not a quantity
    re.compile(r"γ=\d"),  # the relative-risk-aversion coefficient names the curve
    # A ratio written against a denominator of one is notation, not data; the
    # numerator itself still has to be injected.
    re.compile(r":\s?1\b"),
    # Internal cross-references. Chapter and section numbers come from the nav
    # structure, which the template defines rather than computes.
    re.compile(r"第 \d+ 章"),
    re.compile(r"\d+\.\d+ 节"),
    # Red-team challenge identifiers (L1..L5, S1..S5, I1..I5).
    re.compile(r"[LSI]\d\b"),
    # Distribution percentile labels.
    re.compile(r"P\d{1,2}\b"),
)


def prose_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for pattern in EXEMPT_SPANS:
        text = pattern.sub(" ", text)
    return text


def bare_numbers(text: str) -> list[str]:
    """Every offending digit run, quoted with enough prose to find it by eye.

    Reporting the context rather than the bare digits is the difference between a
    failure a maintainer can act on and one they have to go hunting for: "types
    34 numbers, first is '20'" says nothing about where.
    """
    for pattern in ALLOWED:
        text = pattern.sub(lambda m: " " * len(m.group()), text)
    found = []
    for match in re.finditer(r"\d[\d,.]*%?", text):
        window = text[max(0, match.start() - 40) : match.end() + 25]
        found.append(" ".join(window.split()))
    return found


# The navigation structure is declared as a Jinja literal, so the blanket
# ``{% … %}`` exemption would hide it — yet its titles and standfirsts are
# displayed text, and the contents page reproduces them. Scan the string values
# inside it. Chapter numbers (``"num": 3``) stay exempt: those are the document's
# own structure, not a measurement.
NAV_BLOCK = re.compile(r"\{%\s*set nav\s*=.*?%\}", re.DOTALL)
NAV_STRING = re.compile(r'"(?:title|standfirst)":\s*"([^"]*)"')


def nav_prose(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return " ".join(
        " ".join(NAV_STRING.findall(block)) for block in NAV_BLOCK.findall(text)
    )


@pytest.mark.parametrize("template", sorted(TEMPLATE_DIR.glob("*.html")))
def test_templates_contain_no_hand_typed_numbers(template: Path) -> None:
    found = bare_numbers(prose_of(template)) + bare_numbers(nav_prose(template))
    detail = "\n".join(f"  - …{f}…" for f in found)
    assert not found, (
        f"{template.name} types {len(found)} number(s) by hand:\n{detail}\n"
        "Inject them from results.json / the YAML data instead, or write them in "
        "Chinese numerals if they are rhetorical rather than measured."
    )


@pytest.fixture(scope="module")
def results() -> dict:
    if not RESULTS.exists():
        pytest.skip("run python run_all.py first")
    return json.loads(RESULTS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def assumptions() -> dict:
    return yaml.safe_load((ROOT / "data" / "assumptions.yaml").read_text(encoding="utf-8"))


def test_imputed_time_cost_is_hours_times_rate(results: dict) -> None:
    fin = results["financials"]
    assert fin["imputed_time_cost_total"] == pytest.approx(
        fin["hours_total_5y"] * fin["hourly_opportunity_cost"]
    )


def test_founder_hours_follow_from_the_capacity_assumptions(
    results: dict, assumptions: dict
) -> None:
    cap = assumptions["capacity"]
    expected = (
        cap["hours_per_week"]["value"]
        * cap["working_weeks_per_year"]["value"]
        * assumptions["meta"]["horizon_years"]
    )
    assert results["financials"]["hours_total_5y"] == expected


def test_work_budget_phases_all_balance(results: dict, assumptions: dict) -> None:
    """A plan whose weekly hours do not sum is assuming the founder finds more."""
    budget = assumptions["capacity"]["hours_per_week"]["value"]
    for phase in results["unit_economics"]["work_budget"]:
        parts = sum(
            phase[k]
            for k in ("build", "lender_research", "marketing_sales", "support", "admin_compliance")
        )
        assert phase["total"] == pytest.approx(budget), phase["name_zh"]
        assert parts == pytest.approx(budget), phase["name_zh"]


def test_peak_deficit_equals_total_cash_invested(results: dict) -> None:
    fin = results["financials"]
    assert fin["total_cash_invested"] == pytest.approx(-fin["peak_cash_deficit"])


def test_annual_rollup_matches_monthly_series(results: dict) -> None:
    """The annual table and the monthly series must describe the same cash flows.

    Tolerance is one cent per month rather than exact: the monthly series is
    rounded to cents on serialisation (it is 60 rows carried only for charting),
    while the annual figures are summed at full precision.
    """
    fin = results["financials"]
    monthly = fin["monthly"]
    assert len(monthly) == fin["horizon_months"]
    for row in fin["annual"]:
        window = monthly[(row["year"] - 1) * 12 : row["year"] * 12]
        assert row["operating_cash"] == pytest.approx(
            sum(m["operating_cash"] for m in window), abs=0.12
        ), f"year {row['year']}"
    assert fin["annual"][-1]["cumulative_cash"] == pytest.approx(
        monthly[-1]["cumulative_cash"], abs=0.6
    )


def test_payback_is_cac_over_gross_profit(results: dict) -> None:
    ue = results["unit_economics"]
    assert ue["payback_months"] == pytest.approx(
        ue["cac"] / ue["gross_profit_per_customer_month"]
    )
    assert ue["cac_recovered_within_lifetime"] == (
        ue["payback_months"] < ue["expected_lifetime_months"]
    )


def test_support_ceiling_is_the_binding_capacity_constraint(
    results: dict, assumptions: dict
) -> None:
    """The ceiling must follow from the same hours the work budget allocates."""
    ue = results["unit_economics"]
    support_hours_month = (
        assumptions["capacity"]["support_tickets_per_customer_month"]["value"]
        * assumptions["capacity"]["support_minutes_per_ticket"]["value"]
        / 60
        * (1 - assumptions["capacity"]["ai_ticket_deflection"]["value"])
    )
    assert ue["support_hours_per_customer_month"] == pytest.approx(support_hours_month)
    assert ue["support_ceiling_arr"] == pytest.approx(
        ue["support_ceiling_customers"] * ue["blended_arpu_month"] * 12
    )


@pytest.mark.parametrize("basis", ["risk_cash", "risk_economic"])
def test_risk_metric_identities_hold(results: dict, basis: str) -> None:
    r = results["monte_carlo"][basis]
    assert r["payoff_ratio"] == pytest.approx(r["average_win"] / r["average_loss"])
    assert r["breakeven_win_rate"] == pytest.approx(1 / (1 + r["payoff_ratio"]))
    assert r["margin_of_safety"] == pytest.approx(r["win_rate"] - r["breakeven_win_rate"])
    assert r["loss_rate"] == pytest.approx(1 - r["win_rate"])
    assert r["expected_return"] == pytest.approx(r["expected_multiple_moic"] - 1)
    # Ruin is the complement of a win, and a near-total loss is a subset of ruin.
    assert r["ruin_probability"] == pytest.approx(r["loss_rate"])
    assert r["total_loss_probability"] <= r["ruin_probability"] + 1e-12


@pytest.mark.parametrize("basis", ["risk_cash", "risk_economic"])
def test_survival_conditional_growth_excludes_the_wipeouts(results: dict, basis: str) -> None:
    """The two ergodic numbers must not be silently averaged into one."""
    r = results["monte_carlo"][basis]
    assert r["survival_conditional_annualised_return"] > r["risk_adjusted_annualised_return"]
    assert r["certainty_equivalent_log_utility"] == pytest.approx(r["geometric_multiple"])


def test_abandon_rate_matches_the_survivor_count(results: dict) -> None:
    mc = results["monte_carlo"]
    assert mc["survivor_count"] == pytest.approx(
        round(mc["n_paths"] * (1 - mc["abandon_rate"])), abs=1
    )
    assert mc["correlation_sensitivity"]["correlated"]["abandon_rate"] == pytest.approx(
        mc["abandon_rate"]
    )


def test_outcome_distributions_are_proper(results: dict) -> None:
    mc = results["monte_carlo"]
    for key in ("distribution_cash", "distribution_economic"):
        total = sum(d["probability"] for d in mc[key])
        assert total == pytest.approx(1.0), key
    judgement = results["judgement_distribution"]["outcomes"]
    assert sum(o["probability"] for o in judgement) == pytest.approx(1.0)


def test_negative_expected_log_growth_yields_a_zero_kelly_stake(results: dict) -> None:
    """A negative-edge bet has an optimal size of zero, not a small positive one."""
    mc = results["monte_carlo"]
    for basis, kelly in (("risk_cash", "kelly_cash"), ("risk_economic", "kelly_economic")):
        edge = mc[basis]["expected_return"]
        fraction = mc[kelly]["full_kelly_fraction"]
        assert (fraction == 0) == (edge <= 0), basis
        assert mc[kelly]["half_kelly_fraction"] == pytest.approx(fraction / 2)
        assert mc[kelly]["quarter_kelly_fraction"] == pytest.approx(fraction / 4)


def test_the_baseline_hourly_rate_sits_above_both_thresholds(results: dict) -> None:
    """The executive summary's verdict depends on this ordering, so assert it.

    Both thresholds fall below the baseline opportunity cost, which is why the
    report's answer at its own baseline is "don't": the project fails even the
    risk-neutral test, not merely the log-utility one. An earlier draft claimed
    it cleared the risk-neutral bar; this assertion is what caught that. If a
    parameter change ever moves the baseline below a threshold, the three-band
    table in chapter 1 has to be re-read rather than silently left standing.
    """
    mc = results["monte_carlo"]
    rate = results["financials"]["hourly_opportunity_cost"]
    assert mc["breakeven_hourly_rate_geometric"] < mc["breakeven_hourly_rate_arithmetic"] < rate
    # The same fact stated on the metric the chapter actually prints.
    assert results["monte_carlo"]["risk_economic"]["expected_multiple_moic"] < 1
    assert results["monte_carlo"]["risk_cash"]["expected_multiple_moic"] > 1


def test_hourly_sensitivity_is_monotone_in_the_founders_rate(results: dict) -> None:
    rows = results["monte_carlo"]["hourly_rate_sensitivity"]
    rates = [r["hourly_rate"] for r in rows]
    assert rates == sorted(rates)
    means = [r["mean_multiple"] for r in rows]
    assert means == sorted(means, reverse=True)


def test_implied_market_share_stays_far_below_saturation(results: dict) -> None:
    """A plan implying it captures its market is a plan with an arithmetic error."""
    share = results["financials"]["implied_market_share"]
    for row in share["by_year"]:
        assert 0 <= row["share_of_serviceable_brokers"] < 0.05, row["year"]
        assert row["closing_seats"] < share["serviceable_brokers"]


def test_terminal_value_nets_off_the_marketplace_fee(results: dict) -> None:
    tv = results["financials"]["terminal_value"]
    assert tv["implied_net_profit"] == pytest.approx(
        tv["terminal_arr"] * tv["assumed_net_margin"]
    )
    assert tv["gross_proceeds"] == pytest.approx(tv["implied_net_profit"] * tv["exit_multiple"])
    assert tv["net_proceeds"] == pytest.approx(tv["gross_proceeds"] - tv["marketplace_fee"])
    assert tv["implied_multiple_of_arr"] == pytest.approx(
        tv["assumed_net_margin"] * tv["exit_multiple"]
    )


def test_errata_records_the_arithmetic_it_accuses(results: dict) -> None:
    """The inconsistency charge must be reproducible from the numbers quoted."""
    items = {e["id"]: e for e in results["errata"]["items"]}
    claim = items["annualised_return_inconsistency"]
    implied = (1 + claim["claimed_roi_year5"]) ** (1 / 5) - 1
    assert abs(implied - claim["claimed_annualised"]) > 0.05


def test_asic_anchor_stays_inside_the_published_rounding(results: dict) -> None:
    """ASIC wrote "over $3,000" and "nearly $230,000"; the model must land there."""
    a = results["asic_anchor"]
    assert 0 < a["year1_error_vs_published"] < 0.10
    assert -0.05 < a["lifetime_error_vs_published"] < 0
    assert a["first_year_cost_of_failure"] > a["asic_published_year1"]
    assert a["lifetime_interest_saving"] < a["asic_published_lifetime"]
    assert a["years_saved"] == pytest.approx(a["asic_published_extra_years"], abs=0.25)


def test_guardrail_gate_passed_in_the_recorded_run(results: dict) -> None:
    gate = results["compliance"]["guardrail_gate"]
    assert gate["passed"], gate
    assert not gate["false_negatives"]
    assert not gate["false_positives"]
    assert gate["must_block_count"] > 0 and gate["must_pass_count"] > 0
