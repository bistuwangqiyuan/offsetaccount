"""Single entry point. Reads data/, runs every model, writes out/results.json.

`python run_all.py` reproduces every number in both deliverables. Nothing in the
HTML templates is hand-typed; the renderer reads only from out/results.json, so a
figure that this script does not produce cannot appear in the documents.

Optional flags:
  --charts   regenerate out/figures/*.svg from the fresh results
  --render   also render HTML and PDF via src.render (implies --charts)
  --html-only  with --render, skip the Chrome PDF step
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import yaml

from src import charts, guardrails, market_model, monte_carlo, opportunity_scoring
from src.financial_model import FinancialModel, default_growth_inputs
from src.offset_math import evaluate_offset
from src.risk_metrics import Outcome, OutcomeDistribution, kelly_analysis, xirr
from src.unit_economics import (
    UnitEconomics,
    UnitEconomicsInputs,
    default_work_budget,
    validate_work_budget,
    work_budget_dict,
)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "out"


def load_yaml(name: str) -> dict:
    with open(DATA / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def fact_index(sources: dict) -> dict[str, dict]:
    return {f["id"]: f for f in sources["facts"]}


def build() -> dict:
    sources = load_yaml("sources.yaml")
    assumptions = load_yaml("assumptions.yaml")
    errata = load_yaml("errata.yaml")
    facts = fact_index(sources)

    def fact(key: str):
        return facts[key]["value"]

    # ---------------------------------------------------------------
    # 1. ASIC worked example — the model's external correctness anchor
    # ---------------------------------------------------------------
    # ASIC's stated inputs, kept in one place so the report can quote them
    # without a template hard-coding a loan size that could drift from the run.
    asic_inputs = {
        "principal": 750_000,
        "annual_rate": 0.0625,
        "term_months": 360,
        "offset_balance": 50_000,
        "source": "ASIC REP 837, Appendix 1",
    }
    asic = evaluate_offset(
        principal=asic_inputs["principal"],
        annual_rate=asic_inputs["annual_rate"],
        term_months=asic_inputs["term_months"],
        offset_balance=asic_inputs["offset_balance"],
        day_count="monthly",
    )
    asic_block = asic.as_dict()
    asic_block["inputs"] = dict(asic_inputs, term_years=asic_inputs["term_months"] // 12)
    asic_block["asic_published_year1"] = fact("asic_worked_example_year1")
    asic_block["asic_published_lifetime"] = fact("asic_worked_example_lifetime")
    asic_block["asic_published_extra_years"] = fact("asic_worked_example_extra_years")
    asic_block["year1_error_vs_published"] = (
        asic_block["first_year_cost_of_failure"] / fact("asic_worked_example_year1") - 1
    )
    asic_block["lifetime_error_vs_published"] = (
        asic_block["lifetime_interest_saving"] / fact("asic_worked_example_lifetime") - 1
    )

    # Sensitivity of the harm figure to the offset balance, for the report.
    asic_block["harm_by_offset_balance"] = [
        {
            "offset_balance": bal,
            "first_year_cost": evaluate_offset(
                750_000, 0.0625, 360, bal, day_count="monthly"
            ).first_year_interest_cost_of_failure,
            "lifetime_saving": evaluate_offset(
                750_000, 0.0625, 360, bal, day_count="monthly"
            ).lifetime_interest_saving,
        }
        for bal in (10_000, 25_000, 50_000, 100_000, 200_000)
    ]

    compliance = yaml.safe_load(
        (ROOT / "data" / "compliance.yaml").read_text(encoding="utf-8")
    )
    # The compliance chapter claims the perimeter is enforced by a deterministic
    # filter rather than by good intentions. Running the release gate here means
    # the claim is machine-verified every time the report is regenerated.
    compliance["guardrail_gate"] = guardrails.run_adversarial_suite()

    # ---------------------------------------------------------------
    # 2. Opportunity mining
    # ---------------------------------------------------------------
    opportunities = opportunity_scoring.build_results()

    # ---------------------------------------------------------------
    # 3. Market sizing
    # ---------------------------------------------------------------
    price = assumptions["pricing"]["monthly_price_ex_gst"]["base"]
    market = market_model.build_results(
        total_brokers=int(fact("broker_count_total")),
        active_share=assumptions["market"]["active_broker_share"]["value"],
        serviceable_share=assumptions["market"]["serviceable_share_zh"]["value"],
        price_per_seat_month=price,
        penetration_bear=assumptions["market"]["penetration"]["bear"],
        penetration_base=assumptions["market"]["penetration"]["base"],
        penetration_bull=assumptions["market"]["penetration"]["bull"],
        quickli_arr=float(fact("quickli_arr")),
        quickli_brokers=int(fact("quickli_brokers")),
        context_offset_balances=float(fact("offset_balances_total")),
        context_mortgage_market=float(fact("au_home_loan_market_size")),
    )

    # ---------------------------------------------------------------
    # 4. Unit economics and the work budget
    # ---------------------------------------------------------------
    phases = default_work_budget()
    validate_work_budget(phases, assumptions["capacity"]["hours_per_week"]["value"])

    ue_inputs = UnitEconomicsInputs(
        price_per_seat_month=price,
        annual_plan_discount=assumptions["pricing"]["annual_plan_discount"]["value"],
        annual_plan_take_rate=assumptions["pricing"]["annual_plan_take_rate"]["value"],
        payment_fee_pct=assumptions["costs"]["payment_fees_pct"]["base"],
        infra_per_customer_month=assumptions["costs"][
            "infra_per_customer_month_usd"
        ]["base"],
        llm_per_customer_month=assumptions["costs"]["llm_per_customer_month_usd"]["base"],
        monthly_logo_churn=assumptions["retention"]["monthly_logo_churn"]["base"],
        cac=assumptions["acquisition"]["cac_aud"]["base"],
        support_tickets_per_customer_month=assumptions["capacity"][
            "support_tickets_per_customer_month"
        ]["value"],
        support_minutes_per_ticket=assumptions["capacity"][
            "support_minutes_per_ticket"
        ]["value"],
        ai_deflection=assumptions["capacity"]["ai_ticket_deflection"]["value"],
    )
    unit = UnitEconomics(ue_inputs)
    unit_block = unit.as_dict(support_hours_per_week=phases[-1].support)
    unit_block["work_budget"] = work_budget_dict(phases)

    # ---------------------------------------------------------------
    # 5. Deterministic base-case financial model
    # ---------------------------------------------------------------
    growth = default_growth_inputs()
    fixed_by_year = {
        1: assumptions["costs"]["fixed_monthly_aud"]["year1"],
        2: assumptions["costs"]["fixed_monthly_aud"]["year2"],
        3: assumptions["costs"]["fixed_monthly_aud"]["year3"],
        4: assumptions["costs"]["fixed_monthly_aud"]["year4"],
        5: assumptions["costs"]["fixed_monthly_aud"]["year5"],
    }
    fin = FinancialModel(
        unit=unit,
        growth=growth,
        phases=phases,
        fixed_monthly_by_year=fixed_by_year,
        setup_one_off=assumptions["costs"]["setup_one_off_aud"]["value"],
        legal_review=assumptions["costs"]["legal_review_aud"]["value"],
    ).run()
    fin_block = fin.as_dict()
    # Trap guarded against here: a market-size chain that never reconciles to
    # the funnel. Stating SOM and then forecasting revenue that silently implies
    # 100% of SOM in year one is the most common way TAM/SAM/SOM becomes
    # decorative. The implied share is therefore computed for every year and
    # must be defensible on its face.
    serviceable = market["sizing"]["serviceable_brokers"]
    sam_arr = market["sizing"]["sam_arr"]
    fin_block["implied_market_share"] = {
        "serviceable_brokers": serviceable,
        "sam_arr_aud": sam_arr,
        "by_year": [
            {
                "year": row["year"],
                "closing_seats": row["closing_seats"],
                "share_of_serviceable_brokers": (
                    row["closing_seats"] / serviceable if serviceable else None
                ),
                "revenue_share_of_sam": (
                    row["revenue"] / sam_arr if sam_arr else None
                ),
            }
            for row in fin_block["annual"]
        ],
    }
    fin_block["label_zh"] = (
        "点估计运行结果，不是「期望结果」。由 Jensen 不等式，"
        "在中位数输入上运行模型得到的输出，一般不等于模拟输出的中位数；"
        "本表用于展示机制与量级，概率性结论一律以蒙特卡洛分布为准。"
    )
    fin_block["terminal_value"] = fin.terminal_value(
        exit_multiple_of_net_profit=assumptions["exit"]["multiple_of_net_profit"]["base"],
        net_margin=assumptions["exit"]["net_margin_at_exit"]["base"],
        fee=assumptions["exit"]["marketplace_fee"]["value"],
    )

    # XIRR on the actual dated cash flows, including the exit.
    flows: list[tuple[date, float]] = []
    start = date(2026, 9, 1)
    for row in fin.rows:
        month_index = row.month - 1
        year = start.year + (start.month - 1 + month_index) // 12
        month = (start.month - 1 + month_index) % 12 + 1
        flows.append((date(year, month, 28), row.operating_cash))
    last = flows[-1][0]
    flows.append((last, fin_block["terminal_value"]["net_proceeds"]))
    try:
        fin_block["xirr_cash_basis"] = xirr(flows)
    except ValueError as exc:
        fin_block["xirr_cash_basis"] = None
        fin_block["xirr_note"] = str(exc)

    hours_total = (
        assumptions["capacity"]["hours_per_week"]["value"]
        * assumptions["capacity"]["working_weeks_per_year"]["value"]
        * 5
    )
    hourly = assumptions["time_valuation"]["opportunity_cost_per_hour_aud"]["base"]
    # The imputed time cost is spread evenly across the 60 months rather than
    # charged at month one: the hours are actually spent month by month, and
    # front-loading the whole stake would understate the IRR.
    econ_flows = []
    monthly_time_cost = hours_total * hourly / 60.0
    for d, amount in flows[:-1]:
        econ_flows.append((d, amount - monthly_time_cost))
    econ_flows.append(flows[-1])
    try:
        fin_block["xirr_economic_basis"] = xirr(econ_flows)
    except ValueError as exc:
        fin_block["xirr_economic_basis"] = None
        fin_block["xirr_economic_note"] = str(exc)

    fin_block["hours_total_5y"] = hours_total
    fin_block["imputed_time_cost_total"] = hours_total * hourly
    fin_block["hourly_opportunity_cost"] = hourly

    # ---------------------------------------------------------------
    # 6. Monte Carlo and risk metrics
    # ---------------------------------------------------------------
    mc_inputs = monte_carlo.MonteCarloInputs(
        n_paths=20_000,
        seed=assumptions["meta"]["random_seed"],
        horizon_years=assumptions["meta"]["horizon_years"],
        price_bear=assumptions["pricing"]["monthly_price_ex_gst"]["bear"],
        price_base=price,
        price_bull=assumptions["pricing"]["monthly_price_ex_gst"]["bull"],
        annual_discount=assumptions["pricing"]["annual_plan_discount"]["value"],
        annual_take_rate=assumptions["pricing"]["annual_plan_take_rate"]["value"],
        churn_bear=assumptions["retention"]["monthly_logo_churn"]["bear"],
        churn_base=assumptions["retention"]["monthly_logo_churn"]["base"],
        churn_bull=assumptions["retention"]["monthly_logo_churn"]["bull"],
        payment_fee_bear=assumptions["costs"]["payment_fees_pct"]["bear"],
        payment_fee_base=assumptions["costs"]["payment_fees_pct"]["base"],
        payment_fee_bull=assumptions["costs"]["payment_fees_pct"]["bull"],
        infra_bear=assumptions["costs"]["infra_per_customer_month_usd"]["bear"],
        infra_base=assumptions["costs"]["infra_per_customer_month_usd"]["base"],
        infra_bull=assumptions["costs"]["infra_per_customer_month_usd"]["bull"],
        productivity_base=growth.productivity_ramp,
        probability_no_traction=assumptions["execution_risk"][
            "probability_no_traction"
        ]["value"],
        no_traction_multiplier_max=assumptions["execution_risk"][
            "no_traction_productivity_multiplier_max"
        ]["value"],
        productivity_multiplier_bear=assumptions["execution_risk"][
            "traction_productivity_multiplier"
        ]["bear"],
        productivity_multiplier_bull=assumptions["execution_risk"][
            "traction_productivity_multiplier"
        ]["bull"],
        referral_bear=0.005,
        referral_base=growth.referral_rate_month,
        referral_bull=0.035,
        fixed_by_year=fixed_by_year,
        setup_one_off=assumptions["costs"]["setup_one_off_aud"]["value"],
        legal_review=assumptions["costs"]["legal_review_aud"]["value"],
        support_tickets=0.35,
        support_minutes=assumptions["capacity"]["support_minutes_per_ticket"]["value"],
        ai_deflection=assumptions["capacity"]["ai_ticket_deflection"]["value"],
        phases=tuple(phases),
        launch_month=growth.launch_month,
        abandon_check_month=assumptions["execution_risk"]["abandon_check_month"][
            "value"
        ],
        abandon_seat_threshold=assumptions["execution_risk"][
            "abandon_seat_threshold"
        ]["value"],
        second_gate_month=assumptions["execution_risk"]["second_gate_month"]["value"],
        second_gate_seat_threshold=assumptions["execution_risk"][
            "second_gate_seat_threshold"
        ]["value"],
        exit_multiple_bear=assumptions["exit"]["multiple_of_net_profit"]["bear"],
        exit_multiple_base=assumptions["exit"]["multiple_of_net_profit"]["base"],
        exit_multiple_bull=assumptions["exit"]["multiple_of_net_profit"]["bull"],
        net_margin_bear=assumptions["exit"]["net_margin_at_exit"]["bear"],
        net_margin_base=assumptions["exit"]["net_margin_at_exit"]["base"],
        net_margin_bull=assumptions["exit"]["net_margin_at_exit"]["bull"],
        marketplace_fee=assumptions["exit"]["marketplace_fee"]["value"],
        probability_listing_sells=assumptions["exit"]["probability_listing_sells"][
            "value"
        ],
        salvage_multiple=assumptions["exit"]["residual_salvage_multiple"]["value"],
        hourly_opportunity_cost_bear=assumptions["time_valuation"][
            "opportunity_cost_per_hour_aud"
        ]["bear"],
        hourly_opportunity_cost_base=hourly,
        hourly_opportunity_cost_bull=assumptions["time_valuation"][
            "opportunity_cost_per_hour_aud"
        ]["bull"],
        hours_per_week=assumptions["capacity"]["hours_per_week"]["value"],
        working_weeks_per_year=assumptions["capacity"]["working_weeks_per_year"]["value"],
        risk_free_annual=assumptions["time_valuation"]["risk_free_annual"]["value"],
    )
    mc = monte_carlo.run(mc_inputs)
    mc_block = mc.as_dict()

    # Independence is the assumption most likely to flatter the model, so the
    # uncorrelated run is kept alongside the headline as a disclosed contrast.
    mc_indep = monte_carlo.run(replace(mc_inputs, correlate_drivers=False))
    mc_block["correlation_sensitivity"] = {
        "factor_loadings": monte_carlo.FACTOR_LOADINGS,
        "correlated": {
            "abandon_rate": float(mc.abandoned.mean()),
            "arr_final_p10": float(np.percentile(mc.arr_final, 10)),
            "arr_final_p50": float(np.percentile(mc.arr_final, 50)),
            "arr_final_p90": float(np.percentile(mc.arr_final, 90)),
        },
        "independent": {
            "abandon_rate": float(mc_indep.abandoned.mean()),
            "arr_final_p10": float(np.percentile(mc_indep.arr_final, 10)),
            "arr_final_p50": float(np.percentile(mc_indep.arr_final, 50)),
            "arr_final_p90": float(np.percentile(mc_indep.arr_final, 90)),
        },
    }

    # ---------------------------------------------------------------
    # 7. Judgement-based distribution, cross-checked against the simulation
    # ---------------------------------------------------------------
    states = assumptions["outcome_distribution"]["states"]
    judgement_multiples = {
        "abandoned": 0.05,
        "subscale": 0.55,
        "steady": 2.10,
        "good": 4.60,
        "exceptional": 11.00,
    }
    judgement = OutcomeDistribution(
        outcomes=[
            Outcome(
                name=s["name_zh"],
                probability=s["probability"],
                multiple=judgement_multiples[s["id"]],
                description=s["description_zh"],
            )
            for s in states
        ],
        horizon_years=assumptions["meta"]["horizon_years"],
    )
    judgement_block = {
        "outcomes": [
            {
                "name_zh": o.name,
                "probability": o.probability,
                "multiple": o.multiple,
                "description_zh": o.description,
            }
            for o in judgement.outcomes
        ],
        "risk": judgement.summary(
            assumptions["exit"]["residual_salvage_multiple"]["value"]
        ),
        "kelly": kelly_analysis(
            judgement, salvage=assumptions["exit"]["residual_salvage_multiple"]["value"]
        ).as_dict(),
        "note_zh": (
            "此为自有判断的离散分布，倍数按「完全经济成本」口径设定，"
            "用于与蒙特卡洛的经验分布互校。两者若显著背离，说明其中一套的假设有问题，"
            "该背离本身在报告中如实披露，不做事后调参使其吻合。"
        ),
    }
    judgement_block["cross_check_vs_simulation"] = {
        "judgement_win_rate": judgement.win_rate(),
        "simulated_win_rate": mc_block["risk_economic"]["win_rate"],
        "judgement_ruin": judgement.ruin_probability,
        "simulated_ruin": mc_block["risk_economic"]["ruin_probability"],
        "judgement_ev": judgement.expected_multiple,
        "simulated_ev": mc_block["risk_economic"]["expected_multiple_moic"],
    }

    return {
        "generated_on": date.today().isoformat(),
        "sources": sources,
        "assumptions": assumptions,
        "compliance": compliance,
        "errata": errata,
        "asic_anchor": asic_block,
        "opportunities": opportunities,
        "market": market,
        "unit_economics": unit_block,
        "financials": fin_block,
        "monte_carlo": mc_block,
        "judgement_distribution": judgement_block,
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    do_charts = "--charts" in args or "--render" in args
    do_render = "--render" in args
    html_only = "--html-only" in args

    OUT.mkdir(exist_ok=True)
    results = build()
    path = OUT / "results.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2, default=str)
    print(f"wrote {path}")

    a = results["asic_anchor"]
    f = results["financials"]
    m = results["monte_carlo"]
    print(
        "ASIC anchor: year1 "
        f"{a['first_year_cost_of_failure']:.0f} vs published {a['asic_published_year1']}, "
        f"lifetime {a['lifetime_interest_saving']:.0f} vs {a['asic_published_lifetime']}, "
        f"years saved {a['years_saved']:.2f}"
    )
    print(
        f"Base case: final seats {f['final_seats']:.0f}, ARR {f['final_arr']:.0f}, "
        f"cash invested {f['total_cash_invested']:.0f}, "
        f"breakeven month {f['breakeven_month']}"
    )
    print(
        f"Monte Carlo: abandon rate {m['abandon_rate']:.1%}, "
        f"median economic multiple {m['multiple_economic']['p50']:.2f}, "
        f"win rate {m['risk_economic']['win_rate']:.1%}, "
        f"payoff {m['risk_economic']['payoff_ratio']:.2f}, "
        f"risk-adj annualised {m['risk_economic']['risk_adjusted_annualised_return']:.2%}"
    )

    if do_charts:
        figs = charts.build_all(results, OUT / "figures")
        print(f"wrote {len(figs)} figures to {OUT / 'figures'}")

    if do_render:
        from src.render import main as render_main

        render_argv = ["--html-only"] if html_only else []
        return render_main(render_argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
