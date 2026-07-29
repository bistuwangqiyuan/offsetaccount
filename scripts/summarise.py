"""Print the headline figures from out/results.json for inspection."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    with open(ROOT / "out" / "results.json", encoding="utf-8") as fh:
        r = json.load(fh)

    a = r["asic_anchor"]
    print("=== ASIC REP 837 anchor ===")
    print(
        f"  year-1 cost of failure : {a['first_year_cost_of_failure']:>12,.0f}"
        f"   (ASIC published: over {a['asic_published_year1']:,})"
    )
    print(
        f"  lifetime saving lost   : {a['lifetime_interest_saving']:>12,.0f}"
        f"   (ASIC published: nearly {a['asic_published_lifetime']:,})"
    )
    print(
        f"  extra years to repay   : {a['years_saved']:>12.2f}"
        f"   (ASIC published: {a['asic_published_extra_years']})"
    )
    print(f"  relative error, lifetime: {a['lifetime_error_vs_published']:.2%}")

    o = r["opportunities"]
    print("\n=== Opportunity ranking (declared weights) ===")
    for row in o["table"]:
        print(f"  {row['rank']}. {row['weighted_score']:>5.2f}  {row['name_zh']}")
    print(f"  winner: {o['selected_name_zh']}  gap to runner-up: {o['score_gap']:.2f}")
    print(f"  weight-perturbation win share (tight): {o['stability']['win_share'][o['selected']]:.4f}")
    print(f"  weight-perturbation win share (loose): {o['stability_loose']['win_share'][o['selected']]:.4f}")
    print(f"  unanimous across adversarial weightings: {o['adversarial']['unanimous']}")

    m = r["market"]["sizing"]
    rc = r["market"]["reality_check"]
    print("\n=== Market sizing (bottom-up) ===")
    print(f"  active brokers        : {m['active_brokers']:>12,}")
    print(f"  serviceable brokers   : {m['serviceable_brokers']:>12,}")
    print(f"  TAM ARR               : {m['tam_arr']:>12,.0f}")
    print(f"  SAM ARR               : {m['sam_arr']:>12,.0f}")
    for k in ("bear", "base", "bull"):
        s = m["som"][k]
        print(
            f"  SOM {k:<4}             : {s['arr']:>12,.0f}"
            f"   ({s['seats']} seats at {s['penetration']:.1%} penetration)"
        )
    print(f"  category leader revenue realisation vs list price: {rc['revenue_realisation_ratio']:.1%}")
    print(f"  leader's own ARR as share of TAM: {rc['leader_share_of_tam']:.1%}")

    u = r["unit_economics"]
    print("\n=== Unit economics ===")
    print(f"  blended ARPU / seat / month : {u['blended_arpu_month']:>10,.2f}")
    print(f"  gross margin                : {u['gross_margin']:>10.1%}")
    print(f"  monthly churn               : {u['monthly_logo_churn']:>10.1%}")
    print(f"  annual retention            : {u['annual_retention']:>10.1%}")
    print(f"  expected lifetime (months)  : {u['expected_lifetime_months']:>10.1f}")
    print(f"  LTV (discounted)            : {u['ltv_discounted']:>10,.0f}")
    print(f"  LTV (undiscounted textbook) : {u['ltv_simple']:>10,.0f}"
          f"   overstates by {u['ltv_overstatement_of_simple_formula']:.1%}")
    print(f"  CAC                         : {u['cac']:>10,.0f}")
    print(f"  LTV / CAC                   : {u['ltv_to_cac']:>10.2f}")
    print(f"  payback (months)            : {u['payback_months']:>10.1f}")
    print(f"  support ceiling (customers) : {u['support_ceiling_customers']:>10,}")
    print(f"  support ceiling ARR         : {u['support_ceiling_arr']:>10,.0f}")

    f = r["financials"]
    print("\n=== Base-case financials (deterministic) ===")
    print(f"  {'yr':>3} {'revenue':>10} {'op cash':>10} {'cum cash':>10} {'seats':>7} {'ARR':>10}")
    for row in f["annual"]:
        print(
            f"  {row['year']:>3} {row['revenue']:>10,.0f} {row['operating_cash']:>10,.0f} "
            f"{row['cumulative_cash']:>10,.0f} {row['closing_seats']:>7.0f} {row['closing_arr']:>10,.0f}"
        )
    print(f"  equilibrium seats, phase 3 / phase 4 : "
          f"{f['equilibrium_seats_phase3']:.0f} / {f['equilibrium_seats_phase4']:.0f}")
    print(f"  peak cash deficit      : {f['peak_cash_deficit']:>12,.0f}")
    print(f"  total cash invested    : {f['total_cash_invested']:>12,.0f}")
    print(f"  breakeven month        : {f['breakeven_month']}")
    print(f"  cash payback month     : {f['cash_payback_month']}")
    print(f"  ever capped by support : {f['ever_capped_by_support']}")
    tv = f["terminal_value"]
    print(f"  terminal ARR           : {tv['terminal_arr']:>12,.0f}")
    print(f"  exit net proceeds      : {tv['net_proceeds']:>12,.0f}"
          f"   ({tv['exit_multiple']}x net profit = {tv['implied_multiple_of_arr']:.2f}x ARR)")
    print(f"  XIRR, cash basis       : {f['xirr_cash_basis']:.2%}")
    print(f"  XIRR, economic basis   : {f['xirr_economic_basis']:.2%}")
    print(f"  imputed time cost 5y   : {f['imputed_time_cost_total']:>12,.0f}"
          f"   ({f['hours_total_5y']:,.0f} hours at {f['hourly_opportunity_cost']}/hr)")

    mc = r["monte_carlo"]
    print(f"\n=== Monte Carlo ({mc['n_paths']:,} paths, seed {mc['seed']}) ===")
    print(f"  assumed P(no traction) : {mc['probability_no_traction_assumed']:.0%}")
    print(f"  simulated abandon rate : {mc['abandon_rate']:.1%}")
    print(f"  final ARR, all paths   p10/p50/p90 : {mc['arr_final']['p10']:,.0f} / "
          f"{mc['arr_final']['p50']:,.0f} / {mc['arr_final']['p90']:,.0f}")
    s = mc["arr_final_survivors"]
    print(f"  final ARR, survivors   p10/p50/p90 : {s['p10']:,.0f} / "
          f"{s['p50']:,.0f} / {s['p90']:,.0f}   (n={mc['survivor_count']:,})")
    print("\n  --- Cash accounting basis (ignores founder time) ---")
    rcash = mc["risk_cash"]
    print(f"    win rate {rcash['win_rate']:.1%}   payoff {rcash['payoff_ratio']:.2f}   "
          f"EV {rcash['expected_multiple_moic']:.1f}x   "
          f"risk-adj annualised {rcash['risk_adjusted_annualised_return']:.1%}")
    print(f"    full Kelly {mc['kelly_cash']['full_kelly_fraction']:.1%}  "
          f"half Kelly {mc['kelly_cash']['half_kelly_fraction']:.1%}")
    print("\n  --- Full economic basis (founder time at opportunity cost) ---")
    recon = mc["risk_economic"]
    print(f"    win rate {recon['win_rate']:.1%}   payoff {recon['payoff_ratio']:.2f}   "
          f"breakeven win rate {recon['breakeven_win_rate']:.1%}")
    print(f"    EV {recon['expected_multiple_moic']:.2f}x   "
          f"expectancy {recon['expectancy']:+.2f}   "
          f"risk-adj annualised {recon['risk_adjusted_annualised_return']:.1%}")
    print(f"    survival-conditional annualised {recon['survival_conditional_annualised_return']:.1%}   "
          f"ruin probability {recon['ruin_probability']:.1%}")
    print(f"    full Kelly {mc['kelly_economic']['full_kelly_fraction']:.1%}  "
          f"half Kelly {mc['kelly_economic']['half_kelly_fraction']:.1%}")

    print("\n  --- The decisive threshold ---")
    print(f"    break-even value of founder time, risk-neutral : "
          f"AUD {mc['breakeven_hourly_rate_arithmetic']:,.2f}/hour")
    print(f"    break-even value of founder time, ergodic      : "
          f"AUD {mc['breakeven_hourly_rate_geometric']:,.2f}/hour")
    print(f"\n    {'rate':>5} {'meanM':>7} {'medM':>7} {'win%':>7} {'payoff':>7} "
          f"{'be-win%':>8} {'r-adj%':>8} {'kelly%':>8} {'kelly@rf=0':>11}")
    for row in mc["hourly_rate_sensitivity"]:
        print(
            f"    {row['hourly_rate']:>5.0f} {row['mean_multiple']:>7.2f} "
            f"{row['median_multiple']:>7.2f} {row['win_rate'] * 100:>7.1f} "
            f"{row['payoff_ratio']:>7.2f} {row['breakeven_win_rate'] * 100:>8.1f} "
            f"{row['risk_adjusted_annualised'] * 100:>8.1f} "
            f"{row['full_kelly'] * 100:>8.1f} "
            f"{row['full_kelly_if_risk_free_ignored'] * 100:>11.1f}"
        )

    cs = mc["correlation_sensitivity"]
    print("\n  --- Driver correlation: does independence flatter the model? ---")
    print(f"    loadings on the latent fit factor : {cs['factor_loadings']}")
    for name in ("correlated", "independent"):
        b = cs[name]
        print(f"    {name:>12}: abandon {b['abandon_rate']:.1%}   "
              f"ARR p10/p50/p90 {b['arr_final_p10']:,.0f} / "
              f"{b['arr_final_p50']:,.0f} / {b['arr_final_p90']:,.0f}")

    ims = r["financials"]["implied_market_share"]
    print("\n=== Implied market share (funnel reconciled to SAM) ===")
    print(f"  serviceable brokers: {ims['serviceable_brokers']:,}   "
          f"SAM ARR: {ims['sam_arr_aud']:,.0f}")
    for row in ims["by_year"]:
        print(f"    year {row['year']}: {row['closing_seats']:>6.0f} seats = "
              f"{row['share_of_serviceable_brokers']:.2%} of serviceable brokers, "
              f"{row['revenue_share_of_sam']:.2%} of SAM")

    j = r["judgement_distribution"]["cross_check_vs_simulation"]
    print("\n=== Judgement distribution vs simulation (cross-check) ===")
    print(f"  win rate : judgement {j['judgement_win_rate']:.1%}  vs  simulated {j['simulated_win_rate']:.1%}")
    print(f"  ruin     : judgement {j['judgement_ruin']:.1%}  vs  simulated {j['simulated_ruin']:.1%}")
    print(f"  EV       : judgement {j['judgement_ev']:.2f}x  vs  simulated {j['simulated_ev']:.2f}x")


if __name__ == "__main__":
    main()
