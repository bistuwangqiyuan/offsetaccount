"""Render the two deliverables to HTML and then to print-ready PDF.

The design rule that everything here exists to enforce: **the templates may not
contain a typed quantity.** Every number reaches the page either from
``out/results.json`` (a model output) or from ``data/sources.yaml`` (an
externally-sourced fact with a URL and an access date). ``tests/test_consistency``
fails the build if a template violates that rule, which makes an internal
contradiction between two chapters structurally impossible rather than merely
unlikely.

Pipeline:

1. Load the model results, the evidence base, and the assumption register.
2. Build the Jinja environment with formatting filters and a citation registry.
3. Render each report to ``build/*.html``.
4. Paginate and print with Chrome headless. Paged.js runs inside the page to
   provide the CSS Paged Media features Chrome lacks (``@page`` margin boxes for
   page numbers, ``target-counter()`` for contents page references).
5. Ask the browser to measure its own layout for horizontal overflow, which
   catches clipped tables and figures that a page-count check would miss.

Run: ``python -m src.render`` or ``python run_all.py --render``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable

import fitz  # PyMuPDF
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

if __package__ in (None, ""):  # allow `python src/render.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.chrome import Chrome, ChromeError

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "templates"
BUILD_DIR = ROOT / "build"
OUT_DIR = ROOT / "out"
DOCS_DIR = ROOT / "docs"


# ----------------------------------------------------------------------
# Formatting
# ----------------------------------------------------------------------
def money(value: float, decimals: int = 0, currency: str = "") -> str:
    """Thousands-separated currency. Never abbreviated in body text.

    Abbreviating to "0.2M" in prose invites the reader to lose an order of
    magnitude; charts abbreviate because axes are cramped, prose does not.
    """
    if value is None:
        return "—"
    prefix = f"{currency} " if currency else ""
    if value < 0:
        return f"−{prefix}{abs(value):,.{decimals}f}"
    return f"{prefix}{value:,.{decimals}f}"


def aud(value: float, decimals: int = 0) -> str:
    return money(value, decimals, "AUD")


def num(value: float, decimals: int = 0) -> str:
    if value is None:
        return "—"
    if value < 0:
        return f"−{abs(value):,.{decimals}f}"
    return f"{value:,.{decimals}f}"


def pct(value: float, decimals: int = 1) -> str:
    """Percentages carry a sign for changes but not for levels."""
    if value is None:
        return "—"
    if value < 0:
        return f"−{abs(value) * 100:,.{decimals}f}%"
    return f"{value * 100:,.{decimals}f}%"


def mult(value: float, decimals: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:,.{decimals}f}×"


def years(value: float, decimals: int = 1) -> str:
    return f"{value:,.{decimals}f}"


def signed_pct(value: float, decimals: int = 1) -> str:
    if value is None:
        return "—"
    sign = "+" if value >= 0 else "−"
    return f"{sign}{abs(value) * 100:,.{decimals}f}%"


def big_aud(value: float) -> str:
    """Very large sums in the unit a Chinese reader actually parses.

    AUD 349,100,000,000 is unreadable; 3,491 亿澳元 is instantly scaled. The
    conversion is exact, not rounded to a different order of magnitude.
    """
    if value is None:
        return "—"
    yi = value / 100_000_000
    if abs(yi) >= 10_000:
        return f"{yi / 10_000:,.2f} 万亿澳元"
    if abs(yi) >= 1:
        return f"{yi:,.0f} 亿澳元"
    wan = value / 10_000
    return f"{wan:,.1f} 万澳元"


FILTERS = {
    "money": money,
    "aud": aud,
    "num": num,
    "pct": pct,
    "mult": mult,
    "years": years,
    "signed_pct": signed_pct,
    "big_aud": big_aud,
}


# ----------------------------------------------------------------------
# Evidence and citations
# ----------------------------------------------------------------------
@dataclass
class Citations:
    """Assigns citation numbers in order of first appearance in the document.

    Numbering by first use (rather than alphabetically or by source file order)
    is what lets a reader follow the argument: reference [1] is the first thing
    the document leans on. Because Jinja renders top to bottom, the registry is
    complete by the time the appendix renders it.
    """

    facts: dict[str, dict] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def number(self, fact_id: str) -> int:
        if fact_id not in self.facts:
            if fact_id not in self.missing:
                self.missing.append(fact_id)
            raise KeyError(f"cited fact not in sources.yaml: {fact_id}")
        if fact_id not in self.order:
            self.order.append(fact_id)
        return self.order.index(fact_id) + 1

    def marker(self, *fact_ids: str) -> str:
        numbers = [self.number(fid) for fid in fact_ids]
        joined = ",".join(str(n) for n in numbers)
        return f'<sup class="src">[{joined}]</sup>'

    def ordered(self) -> list[dict]:
        return [dict(self.facts[fid], n=i + 1) for i, fid in enumerate(self.order)]

    def uncited(self) -> list[dict]:
        return [f for fid, f in self.facts.items() if fid not in self.order]


def fact_value(fact: dict) -> str:
    """Format a fact by its declared unit, so units cannot drift from values."""
    value = fact.get("value")
    unit = (fact.get("unit") or "").strip()

    if isinstance(value, bool):
        return "是" if value else "否"
    if unit == "ratio":
        return pct(value)
    if unit == "AUD":
        return aud(value) if value < 1_000_000 else big_aud(value)
    if unit == "USD":
        return f"USD {value:,.0f}"
    if unit in {"count", "years", "days", "year"}:
        suffix = {"count": "", "years": " 年", "days": " 天", "year": " 年"}[unit]
        return f"{num(value)}{suffix}"
    if unit and "/" in unit:
        return f"{num(value, 2 if isinstance(value, float) else 0)} {unit}"
    return str(value)


# ----------------------------------------------------------------------
# Context
# ----------------------------------------------------------------------
def load_context() -> dict[str, Any]:
    results = json.loads((OUT_DIR / "results.json").read_text(encoding="utf-8"))
    sources = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))
    assumptions = yaml.safe_load(
        (ROOT / "data" / "assumptions.yaml").read_text(encoding="utf-8")
    )
    redteam = yaml.safe_load((ROOT / "data" / "redteam.yaml").read_text(encoding="utf-8"))

    # The compliance block comes from the model run, not straight from the YAML:
    # run_all.py attaches the live guardrail gate result to it, so reading the
    # file here would silently drop the one part of the chapter that is machine-
    # verified rather than asserted.
    compliance = results["compliance"]

    facts = {f["id"]: f for f in sources["facts"]}
    citations = Citations(facts=facts)

    figures = {
        p.stem: p.name for p in sorted((OUT_DIR / "figures").glob("*.svg"))
    }

    return {
        "r": results,
        "sources": sources,
        "assumptions": assumptions,
        "compliance": compliance,
        "redteam": redteam,
        "facts": facts,
        "cite": citations.marker,
        "citations": citations,
        "fact_value": fact_value,
        "figures": figures,
        "generated_on": results.get("generated_on", date.today().isoformat()),
        # Figure and table numbering is assigned by the renderer so that inserting
        # a figure cannot silently misnumber every reference after it.
        "counters": Counters(),
    }


@dataclass
class Counters:
    """Sequential figure/table numbers, assigned on first reference."""

    figures: dict[str, int] = field(default_factory=dict)
    tables: dict[str, int] = field(default_factory=dict)

    def fig(self, key: str) -> int:
        if key not in self.figures:
            self.figures[key] = len(self.figures) + 1
        return self.figures[key]

    def tbl(self, key: str) -> int:
        if key not in self.tables:
            self.tables[key] = len(self.tables) + 1
        return self.tables[key]


def build_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        undefined=StrictUndefined,  # a typo in a data path must fail the build
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # templates emit deliberate markup; inputs are ours
    )
    env.filters.update(FILTERS)
    return env


# ----------------------------------------------------------------------
# Paginate, measure, print
# ----------------------------------------------------------------------
PAGINATION_FLAG = "document.documentElement.dataset.pagination === 'complete'"
LAYOUT_REPORT_EXPR = (
    "(function(){var n=document.getElementById('layout-report');"
    "return n ? n.textContent : null;})()"
)


def write_outline(pdf: Path, headings: list[dict[str, Any]]) -> int:
    """Add the bookmark outline that Chrome's print path never produces.

    A 30-page report without a bookmark sidebar forces the reader to scroll to
    navigate, so this is not decoration. The page numbers come from the paginated
    DOM (see ``__measure`` in base.html) because only the browser knows where a
    heading finally landed; inferring them from source order would drift the
    moment a chapter changes length.
    """
    if not headings:
        return 0
    with fitz.open(pdf) as doc:
        toc = [
            [int(h["level"]), str(h["title"]), min(int(h["page"]), doc.page_count)]
            for h in headings
        ]
        doc.set_toc(toc)
        doc.saveIncr()
    return len(toc)


def paginate_and_print(
    html: Path,
    pdf: Path,
    pagination_timeout: float = 600.0,
) -> dict[str, Any]:
    """Open, wait for pagination to finish, measure the layout, then print.

    All three steps share one browser session and one layout, so the numbers in
    the layout report describe exactly the pages that end up in the PDF. Running
    them as separate browser invocations — as an earlier version did — meant
    measuring one layout and printing another.
    """
    with Chrome() as browser:
        browser.open(html)
        browser.await_flag(PAGINATION_FLAG, timeout=pagination_timeout)

        raw = browser.evaluate(LAYOUT_REPORT_EXPR)
        if not raw:
            raise ChromeError("pagination reported complete but wrote no layout report")
        layout = json.loads(raw)

        browser.print_pdf(pdf)

    bookmarks = write_outline(pdf, layout.get("headings") or [])
    # The heading list has served its purpose once the outline is written, and it
    # would otherwise dominate the render report.
    layout.pop("headings", None)
    return {"layout": layout, "pdf_bytes": pdf.stat().st_size, "bookmarks": bookmarks}


# ----------------------------------------------------------------------
# Orchestration
# ----------------------------------------------------------------------
REPORTS = (
    ("report1.html", "报告一 商业机会挖掘与分析报告", "opportunity-report"),
    ("report2.html", "报告二 第一名机会商业计划书", "business-plan"),
)


def render_html(env: Environment, template_name: str, context: dict) -> str:
    return env.get_template(template_name).render(**context)


def build(render_pdf: bool = True, only: str | None = None) -> dict[str, Any]:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    env = build_env()
    report: dict[str, Any] = {"documents": []}

    selected = [r for r in REPORTS if only in (None, r[2])]
    if not selected:
        raise ValueError(f"unknown document slug: {only!r}")

    for template_name, title, slug in selected:
        # A fresh context per document: citation numbering must restart at [1]
        # in each deliverable, since each is read on its own.
        context = load_context()
        context["doc_title"] = title
        context["doc_slug"] = slug
        html = render_html(env, template_name, context)

        html_path = BUILD_DIR / f"{slug}.html"
        html_path.write_text(html, encoding="utf-8")

        entry: dict[str, Any] = {
            "slug": slug,
            "title": title,
            "html": str(html_path.relative_to(ROOT)),
            "html_bytes": len(html.encode("utf-8")),
            "citations": len(context["citations"].order),
            "uncited_facts": [f["id"] for f in context["citations"].uncited()],
            "figures": context["counters"].figures,
            "tables": context["counters"].tables,
        }

        if render_pdf:
            pdf_path = DOCS_DIR / f"{slug}.pdf"
            try:
                printed = paginate_and_print(html_path, pdf_path)
            except ChromeError as exc:
                entry["error"] = str(exc)
            else:
                entry["layout"] = printed["layout"]
                entry["pdf"] = str(pdf_path.relative_to(ROOT))
                entry["pdf_bytes"] = printed["pdf_bytes"]
                entry["bookmarks"] = printed["bookmarks"]

        report["documents"].append(entry)

    # A partial build must not overwrite the full report, or a later verification
    # step would silently check only the document that happened to be rebuilt.
    name = "render_report.json" if only is None else f"render_report.{only}.json"
    (OUT_DIR / name).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def main(argv: Iterable[str] = ()) -> int:
    args = list(argv)
    render_pdf = "--html-only" not in args
    only = next((a.split("=", 1)[1] for a in args if a.startswith("--only=")), None)
    report = build(render_pdf=render_pdf, only=only)
    failed = False
    for doc in report["documents"]:
        print(f"{doc['slug']}: html={doc['html_bytes']:,} bytes, citations={doc['citations']}")
        if doc["uncited_facts"]:
            print(f"  uncited facts ({len(doc['uncited_facts'])}): {doc['uncited_facts']}")
        if "error" in doc:
            failed = True
            print(f"  FAILED: {doc['error']}")
        layout = doc.get("layout")
        if layout is not None:
            failed = failed or not layout.get("ok")
            print(f"  layout: {json.dumps(layout, ensure_ascii=False)[:600]}")
        if "pdf_bytes" in doc:
            print(f"  pdf={doc['pdf_bytes']:,} bytes, bookmarks={doc['bookmarks']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
