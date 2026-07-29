"""Chart generation in the same visual language as the document.

Charts are emitted as SVG so they stay vector-sharp in the PDF and inherit no
raster artefacts at print resolution. Two rules govern every figure here:

**No chart may invent a number.** Every series comes from ``out/results.json``,
so a figure cannot disagree with the surrounding prose.

**No chart may flatter the result.** The distribution charts show the ruin mass
at full height rather than clipping the axis, because a truncated axis is the
most common way a fan chart lies about downside.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "assets" / "fonts"
STATIC_FONT_DIR = FONT_DIR / "static"

# Apple system colors, matching templates/styles.css exactly. Divergence between
# the CSS palette and the chart palette is the sort of thing a reader notices
# without being able to say why the document feels amateur.
BLUE = "#007aff"
GREEN = "#34c759"
ORANGE = "#ff9500"
RED = "#ff3b30"
PURPLE = "#af52de"
TEAL = "#30b0c7"
GRAY = "#8e8e93"
GRAY3 = "#c7c7cc"
GRAY5 = "#e5e5ea"
LABEL = "#000000"
LABEL_2 = "#5c5c66"
LABEL_3 = "#8a8a92"


def _register_fonts() -> list[str]:
    """Register the bundled OFL fonts and return the family fallback chain.

    Two font problems have to be solved at once here.

    Fallback: Inter carries no CJK glyphs, so a single-family setting renders
    every Chinese label as a missing-glyph box. Matplotlib resolves a list of
    families per character, which keeps Latin numerals in Inter while Chinese
    falls through to Noto Sans SC.

    Weight: matplotlib cannot drive a variable font's ``wght`` axis and silently
    resolves such a family to its Thin instance, producing hairline charts that
    do not match the document text. ``scripts/make_static_fonts.py`` pins static
    Regular and SemiBold instances, so the static directory is preferred when
    present and the variable files are used only as a fallback.
    """
    discovered: dict[str, str] = {}
    search_dirs = [STATIC_FONT_DIR, FONT_DIR] if STATIC_FONT_DIR.is_dir() else [FONT_DIR]
    for directory in search_dirs:
        for path in sorted(directory.glob("*.ttf")):
            try:
                fm.fontManager.addfont(str(path))
                name = fm.FontProperties(fname=str(path)).get_name()
            except Exception:
                continue
            # First directory wins, so static instances shadow the variable file
            # of the same family name.
            discovered.setdefault(name, path.name)

    chain: list[str] = []
    for preferred in ("Inter", "Inter Variable", "Inter 28pt"):
        if preferred in discovered:
            chain.append(preferred)
            break
    for cjk in ("Noto Sans SC", "Noto Sans CJK SC", "Noto Sans SC VF"):
        if cjk in discovered:
            chain.append(cjk)
            break
    chain.append("DejaVu Sans")
    return chain


FAMILY_CHAIN = _register_fonts()
FAMILY = FAMILY_CHAIN[0]


def apply_style() -> None:
    """Set the rcParams once, so every figure is consistent by construction."""
    plt.rcParams.update(
        {
            "font.family": FAMILY_CHAIN,
            "font.size": 8.0,
            "axes.titlesize": 9.0,
            "axes.labelsize": 8.0,
            "axes.titleweight": "semibold",
            "axes.labelcolor": LABEL_2,
            "axes.edgecolor": GRAY3,
            "axes.linewidth": 0.6,
            "axes.facecolor": "white",
            "axes.grid": True,
            "axes.axisbelow": True,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "grid.color": GRAY5,
            "grid.linewidth": 0.5,
            "xtick.color": LABEL_3,
            "ytick.color": LABEL_3,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "xtick.major.pad": 4,
            "ytick.major.pad": 4,
            "legend.frameon": False,
            "legend.fontsize": 7.5,
            "figure.facecolor": "white",
            "figure.dpi": 200,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.02,
            "svg.fonttype": "path",
        }
    )


def _money(x: float, _pos: int = 0) -> str:
    if abs(x) >= 1_000_000:
        return f"{x / 1_000_000:.1f}M"
    if abs(x) >= 1_000:
        return f"{x / 1_000:.0f}k"
    return f"{x:.0f}"


MONEY = FuncFormatter(_money)
PCT = FuncFormatter(lambda x, _p: f"{x * 100:.0f}%")


def _annotate(ax, text: str, xy, xytext, color: str = LABEL_2) -> None:
    ax.annotate(
        text,
        xy=xy,
        xytext=xytext,
        fontsize=7.0,
        color=color,
        ha="left",
        va="center",
        arrowprops={"arrowstyle": "-", "color": GRAY3, "linewidth": 0.5},
    )


# ----------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------
def fig_asic_anchor(anchor: dict, out: Path) -> Path:
    """Model output against ASIC's published worked example.

    This is the credibility figure: it shows the model reproducing a regulator's
    own numbers, which is stronger evidence of correctness than any internal
    check could be.
    """
    apply_style()
    fig, ax = plt.subplots(figsize=(5.6, 2.0))

    labels = ["一年多付利息", "全期损失的利息节省"]
    published = [anchor["asic_published_year1"], anchor["asic_published_lifetime"]]
    modelled = [
        anchor["first_year_cost_of_failure"],
        anchor["lifetime_interest_saving"],
    ]

    y = np.arange(len(labels))
    height = 0.34
    ax.barh(y + height / 2, published, height, label="ASIC 公布值", color=GRAY3)
    ax.barh(y - height / 2, modelled, height, label="本模型复算值", color=BLUE)

    for i, (p, m) in enumerate(zip(published, modelled)):
        ax.text(m, i - height / 2, f"  {m:,.0f}", va="center", fontsize=7, color=BLUE)
        ax.text(p, i + height / 2, f"  {p:,.0f}", va="center", fontsize=7, color=LABEL_3)

    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xscale("log")
    ax.set_xlabel("澳元（对数刻度，因两项相差约七十倍）")
    ax.xaxis.set_major_formatter(MONEY)
    ax.legend(loc="lower right")
    ax.grid(axis="y", visible=False)

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_opportunity_scores(opportunities: dict, out: Path) -> Path:
    """Weighted scores for the candidate set, winner highlighted."""
    apply_style()
    ranked = sorted(opportunities["table"], key=lambda r: r["rank"])
    names = [r["name_zh"] for r in ranked][::-1]
    scores = [r["weighted_score"] for r in ranked][::-1]
    colors = [BLUE if i == len(names) - 1 else GRAY3 for i in range(len(names))]

    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    y = np.arange(len(names))
    ax.barh(y, scores, 0.62, color=colors)
    for i, s in enumerate(scores):
        ax.text(s + 0.06, i, f"{s:.2f}", va="center", fontsize=7, color=LABEL_2)

    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=7.5)
    ax.set_xlabel("加权得分（0–10，权重公开于评分矩阵）")
    ax.set_xlim(0, max(scores) * 1.16)
    ax.grid(axis="y", visible=False)

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_market_funnel(market: dict, financials: dict, out: Path) -> Path:
    """Market size next to what the funnel actually claims.

    Plotted on one axis on purpose. A TAM/SAM/SOM chart that omits the forecast
    lets the reader imagine the forecast is a large share of the market; showing
    them together makes the real claim visible, which here is deliberately tiny.
    """
    apply_style()
    sizing = market["sizing"]
    fig, ax = plt.subplots(figsize=(5.6, 2.2))

    stages = ["TAM\n全体活跃经纪人", "SAM\n可服务经纪人", "SOM\n基准渗透", "五年模型\n实际预测"]
    values = [
        sizing["tam_arr"],
        sizing["sam_arr"],
        market["sizing"]["som"]["base"]["arr"],
        financials["annual"][-1]["revenue"],
    ]
    colors = [GRAY5, GRAY3, TEAL, BLUE]

    x = np.arange(len(stages))
    ax.bar(x, values, 0.56, color=colors)
    for i, v in enumerate(values):
        ax.text(i, v, f"\n{v:,.0f}", ha="center", va="bottom", fontsize=7, color=LABEL_2)

    ax.set_xticks(x)
    ax.set_xticklabels(stages, fontsize=7)
    ax.set_ylabel("年度经常性收入（澳元）")
    ax.yaxis.set_major_formatter(MONEY)
    ax.set_yscale("log")
    ax.grid(axis="x", visible=False)

    share = financials["implied_market_share"]["by_year"][-1]["revenue_share_of_sam"]
    ax.set_title(
        f"第五年预测收入仅占 SAM 的 {share:.2%}——市场规模不是约束，创始人工时才是",
        fontsize=8,
        color=LABEL_2,
        loc="left",
        pad=8,
    )

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_cash_and_seats(financials: dict, out: Path) -> Path:
    """Monthly cash position and seat count for the point-estimate run."""
    apply_style()
    rows = financials["monthly"]
    months = [r["month"] for r in rows]
    cum = [r["cumulative_cash"] for r in rows]
    seats = [r["seats"] for r in rows]

    fig, ax = plt.subplots(figsize=(5.6, 2.3))
    ax.axhline(0, color=GRAY3, linewidth=0.6)
    ax.plot(months, cum, color=BLUE, linewidth=1.5, label="累计现金（澳元）")
    ax.fill_between(
        months,
        cum,
        0,
        where=[c < 0 for c in cum],
        color=RED,
        alpha=0.13,
        linewidth=0,
    )
    ax.set_xlabel("月份")
    ax.set_ylabel("累计现金（澳元）", color=BLUE)
    ax.yaxis.set_major_formatter(MONEY)
    ax.set_xlim(1, max(months))

    ax2 = ax.twinx()
    ax2.plot(months, seats, color=ORANGE, linewidth=1.3, linestyle="--", label="付费席位数")
    ax2.set_ylabel("付费席位数", color=ORANGE)
    ax2.grid(False)
    ax2.spines["top"].set_visible(False)

    trough = min(cum)
    trough_month = months[cum.index(trough)]
    _annotate(
        ax,
        f"现金最低点 {trough:,.0f}（第 {trough_month} 月）",
        (trough_month, trough),
        (trough_month + 6, trough * 1.05 - 2000),
        RED,
    )

    lines = ax.get_lines() + ax2.get_lines()
    ax.legend(lines[1:], [line.get_label() for line in lines[1:]], loc="lower right")

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_outcome_distribution(mc: dict, out: Path) -> Path:
    """Terminal outcome distribution on both accounting bases.

    The two bases are the whole argument of the risk chapter: on cash the
    venture looks good, and on full economic cost including founder time it does
    not. Putting them on one axis makes the gap impossible to skim past.
    """
    apply_style()
    fig, ax = plt.subplots(figsize=(5.6, 2.4))

    econ = mc["distribution_economic"]
    labels = [o["name_zh"] for o in econ]
    probs = [o["probability"] for o in econ]
    colors = [RED, ORANGE, GRAY, TEAL, GREEN][: len(labels)]

    x = np.arange(len(labels))
    ax.bar(x, probs, 0.58, color=colors)
    for i, p in enumerate(probs):
        ax.text(i, p, f"\n{p:.1%}", ha="center", va="bottom", fontsize=7.5, color=LABEL_2)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylabel("概率")
    ax.yaxis.set_major_formatter(PCT)
    ax.set_ylim(0, max(probs) * 1.24)
    ax.grid(axis="x", visible=False)
    ax.set_title(
        "完全经济成本口径（创始人时间按机会成本计价）"
        f"，{mc['n_paths']:,} 条路径，随机种子 {mc['seed']}",
        fontsize=8,
        color=LABEL_2,
        loc="left",
        pad=8,
    )

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_hourly_threshold(mc: dict, out: Path) -> Path:
    """The decisive chart: everything as a function of the value of an hour.

    This is the figure the whole report exists to produce. The venture is not
    "good" or "bad" in the abstract; it is good below a break-even valuation of
    the founder's time and bad above it, and that threshold is computable.
    """
    apply_style()
    rows = mc["hourly_rate_sensitivity"]
    rates = [r["hourly_rate"] for r in rows]
    win = [r["win_rate"] for r in rows]
    breakeven = [r["breakeven_win_rate"] for r in rows]
    kelly = [r["full_kelly"] for r in rows]

    fig, ax = plt.subplots(figsize=(5.6, 2.4))
    ax.plot(rates, win, color=BLUE, linewidth=1.6, marker="o", markersize=3, label="实际胜率")
    ax.plot(
        rates,
        breakeven,
        color=RED,
        linewidth=1.4,
        linestyle="--",
        marker="o",
        markersize=3,
        label="盈亏平衡胜率 = 1/(1+盈亏比)",
    )
    ax.plot(
        rates,
        kelly,
        color=PURPLE,
        linewidth=1.2,
        linestyle=":",
        label="全 Kelly 最优投入比例",
    )

    crossing = mc["breakeven_hourly_rate_arithmetic"]
    ax.axvline(crossing, color=GRAY, linewidth=0.6, linestyle="-.")
    ax.annotate(
        f"临界点 {crossing:,.2f} 澳元/小时\n（实际胜率 = 盈亏平衡胜率）",
        xy=(crossing, 0.42),
        xytext=(crossing + 6, 0.62),
        fontsize=7,
        color=LABEL_2,
        arrowprops={"arrowstyle": "-", "color": GRAY3, "linewidth": 0.5},
    )

    ax.set_xlabel("创始人时间的机会成本（澳元/小时）")
    ax.set_ylabel("概率 / 比例")
    ax.yaxis.set_major_formatter(PCT)
    ax.set_xlim(0, max(rates))
    ax.set_ylim(0, 0.78)
    ax.legend(loc="upper right")

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_arr_fan(mc: dict, out: Path) -> Path:
    """Terminal ARR percentiles, unconditional and survival-conditional."""
    apply_style()
    fig, ax = plt.subplots(figsize=(5.6, 2.2))

    uncond = mc["arr_final"]
    surv = mc["arr_final_survivors"]
    qs = ["p5", "p10", "p25", "p50", "p75", "p90", "p95"]
    xs = [5, 10, 25, 50, 75, 90, 95]

    ax.plot(
        xs,
        [uncond[q] for q in qs],
        color=GRAY,
        linewidth=1.4,
        marker="o",
        markersize=3,
        label="全部路径（含放弃路径）",
    )
    ax.plot(
        xs,
        [surv[q] for q in qs],
        color=BLUE,
        linewidth=1.6,
        marker="o",
        markersize=3,
        label="仅存活路径",
    )

    ax.set_xlabel("百分位")
    ax.set_ylabel("第五年 ARR（澳元）")
    ax.yaxis.set_major_formatter(MONEY)
    ax.set_xticks(xs)
    ax.legend(loc="upper left")
    ax.set_title(
        f"放弃概率 {mc['abandon_rate']:.1%}——因此「全部路径」的中低分位被放弃路径主导",
        fontsize=8,
        color=LABEL_2,
        loc="left",
        pad=8,
    )

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_work_budget(unit: dict, out: Path) -> Path:
    """The 20 hours a week, allocated. The binding constraint, drawn."""
    apply_style()
    phases = unit["work_budget"]
    labels = [p["name_zh"].replace(" — ", "\n") for p in phases]
    keys = [
        ("build", "产品开发", BLUE),
        ("lender_research", "银行规则调研", TEAL),
        ("marketing_sales", "获客与销售", ORANGE),
        ("support", "客户支持", PURPLE),
        ("admin_compliance", "行政与合规", GRAY3),
    ]

    fig, ax = plt.subplots(figsize=(5.6, 2.3))
    x = np.arange(len(labels))
    bottom = np.zeros(len(labels))
    for key, label, color in keys:
        vals = np.array([p[key] for p in phases], dtype=float)
        ax.bar(x, vals, 0.56, bottom=bottom, label=label, color=color)
        bottom += vals

    total = max(p["total"] for p in phases)
    ax.axhline(total, color=RED, linewidth=0.8, linestyle="--")
    ax.text(
        len(labels) - 0.4,
        total + 0.3,
        f"上限 {total:.0f} 小时/周",
        fontsize=7,
        color=RED,
        ha="right",
    )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6.5)
    ax.set_ylabel("小时 / 周")
    ax.set_ylim(0, total * 1.16)
    ax.legend(loc="upper center", ncol=5, bbox_to_anchor=(0.5, -0.2), fontsize=6.5)
    ax.grid(axis="x", visible=False)

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def fig_correlation_contrast(mc: dict, out: Path) -> Path:
    """Correlated versus independent drivers, side by side.

    Included because independence is the assumption most likely to flatter a
    Monte Carlo, and showing what it does to the distribution is more honest
    than asserting that the correlated run is the right one.
    """
    apply_style()
    cs = mc["correlation_sensitivity"]
    fig, ax = plt.subplots(figsize=(5.6, 2.0))

    groups = [("correlated", "相关抽样（本报告采用）", BLUE), ("independent", "独立抽样", GRAY3)]
    qs = ["arr_final_p10", "arr_final_p50", "arr_final_p90"]
    labels = ["P10", "P50（中位数）", "P90"]

    x = np.arange(len(qs))
    width = 0.34
    for i, (key, label, color) in enumerate(groups):
        vals = [cs[key][q] for q in qs]
        offset = (i - 0.5) * width
        ax.bar(x + offset, vals, width, label=label, color=color)
        for j, v in enumerate(vals):
            ax.text(
                j + offset,
                v,
                f"\n{v:,.0f}",
                ha="center",
                va="bottom",
                fontsize=6.5,
                color=LABEL_2,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=7.5)
    ax.set_ylabel("第五年 ARR（澳元）")
    ax.yaxis.set_major_formatter(MONEY)
    ax.legend(loc="upper left")
    ax.grid(axis="x", visible=False)
    ax.set_title(
        f"放弃率：相关 {cs['correlated']['abandon_rate']:.1%}"
        f" vs 独立 {cs['independent']['abandon_rate']:.1%}",
        fontsize=8,
        color=LABEL_2,
        loc="left",
        pad=8,
    )

    fig.savefig(out, format="svg")
    plt.close(fig)
    return out


def build_all(results: dict, out_dir: Path) -> dict[str, str]:
    """Generate every figure and return a name to relative-path map."""
    out_dir.mkdir(parents=True, exist_ok=True)
    figures = {
        "asic_anchor": fig_asic_anchor(results["asic_anchor"], out_dir / "asic_anchor.svg"),
        "opportunity_scores": fig_opportunity_scores(
            results["opportunities"], out_dir / "opportunity_scores.svg"
        ),
        "market_funnel": fig_market_funnel(
            results["market"], results["financials"], out_dir / "market_funnel.svg"
        ),
        "cash_and_seats": fig_cash_and_seats(
            results["financials"], out_dir / "cash_and_seats.svg"
        ),
        "outcome_distribution": fig_outcome_distribution(
            results["monte_carlo"], out_dir / "outcome_distribution.svg"
        ),
        "hourly_threshold": fig_hourly_threshold(
            results["monte_carlo"], out_dir / "hourly_threshold.svg"
        ),
        "arr_fan": fig_arr_fan(results["monte_carlo"], out_dir / "arr_fan.svg"),
        "work_budget": fig_work_budget(
            results["unit_economics"], out_dir / "work_budget.svg"
        ),
        "correlation_contrast": fig_correlation_contrast(
            results["monte_carlo"], out_dir / "correlation_contrast.svg"
        ),
    }
    return {name: path.name for name, path in figures.items()}
