"""Verify the exported PDFs against the acceptance criteria.

The checks operate on the PDF itself, not on the HTML that produced it, because
the PDF is what a reader receives. A page that looks right in the browser and
loses its Chinese glyphs on someone else's machine is still a failed document.

Checks:

1. **Page geometry** — every page is A4 within a 0.5 pt tolerance. A single US
   Letter page in an otherwise A4 document means Chrome ignored the CSS page
   size and clipped 17 mm off the bottom.
2. **Font embedding** — every font referenced by every page is embedded. Without
   this the document renders in a substitute font wherever it is opened, which
   for the Chinese text means missing-glyph boxes.
3. **Outline and links** — internal contents links resolve to a page in the same
   document, and the bookmark outline exists. Both are what makes a 30-page PDF
   navigable rather than merely printable.
4. **Rasterisation** — selected pages are rendered to PNG for visual review, and
   fully blank pages are reported. Rendering also proves the page streams are
   well formed, which a metadata-only check cannot.

Run: ``python scripts/verify_pdf.py`` (add ``--render-all`` to rasterise
every page rather than a sample).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
OUT_DIR = ROOT / "out"
PREVIEW_DIR = OUT_DIR / "previews"

A4_POINTS = (595.276, 841.890)  # 210 mm x 297 mm at 72 pt/inch
SIZE_TOLERANCE_PT = 0.5
RENDER_DPI = 120


@dataclass
class DocumentResult:
    name: str
    pages: int = 0
    problems: list[str] = field(default_factory=list)
    fonts: list[str] = field(default_factory=list)
    non_embedded: list[str] = field(default_factory=list)
    blank_pages: list[int] = field(default_factory=list)
    rendered: list[str] = field(default_factory=list)
    page_sizes: dict[str, int] = field(default_factory=dict)
    internal_links: int = 0
    external_links: int = 0
    bookmarks: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "ok": self.ok,
            "pages": self.pages,
            "problems": self.problems,
            "fonts": sorted(self.fonts),
            "non_embedded_fonts": self.non_embedded,
            "blank_pages": self.blank_pages,
            "page_sizes": self.page_sizes,
            "internal_links": self.internal_links,
            "external_links": self.external_links,
            "bookmarks": self.bookmarks,
            "rendered": self.rendered,
        }


def check_geometry(doc: fitz.Document, result: DocumentResult) -> None:
    for index, page in enumerate(doc, start=1):
        rect = page.rect
        key = f"{rect.width:.1f}x{rect.height:.1f}"
        result.page_sizes[key] = result.page_sizes.get(key, 0) + 1
        off_width = abs(rect.width - A4_POINTS[0]) > SIZE_TOLERANCE_PT
        off_height = abs(rect.height - A4_POINTS[1]) > SIZE_TOLERANCE_PT
        if off_width or off_height:
            result.problems.append(
                f"page {index} is {rect.width:.1f}x{rect.height:.1f} pt, expected A4"
            )


def check_fonts(doc: fitz.Document, result: DocumentResult) -> None:
    """Collect font descriptors and flag any that the file does not carry.

    ``page.get_fonts()`` returns the embedded file reference as ``xref``; a zero
    xref means the font is only named, so the reader has to substitute it.
    """
    seen: set[str] = set()
    for index, page in enumerate(doc, start=1):
        for entry in page.get_fonts(full=True):
            # The tuple has grown extra trailing fields across PyMuPDF versions;
            # only the leading four are stable.
            xref, _ext, _type, basefont = entry[:4]
            seen.add(basefont)
            if xref == 0:
                entry = f"{basefont} (page {index})"
                if basefont not in {e.split(" (")[0] for e in result.non_embedded}:
                    result.non_embedded.append(entry)
    result.fonts = sorted(seen)
    if result.non_embedded:
        result.problems.append(
            "fonts not embedded: " + ", ".join(result.non_embedded)
        )


def check_links(doc: fitz.Document, result: DocumentResult) -> None:
    """Internal links must resolve to a page; external links must carry a URI.

    Chrome writes fragment links as *named* destinations (``LINK_NAMED``) rather
    than direct page references (``LINK_GOTO``), so a check that only counts the
    latter reports zero on a document whose contents page works perfectly. Both
    kinds are accepted; what matters is that the resolved page exists.
    """
    for index, page in enumerate(doc, start=1):
        for link in page.get_links():
            kind = link.get("kind")
            if kind == fitz.LINK_URI:
                result.external_links += 1
                continue
            if kind not in (fitz.LINK_GOTO, fitz.LINK_NAMED):
                continue
            result.internal_links += 1
            target = link.get("page", -1)
            if not 0 <= target < doc.page_count:
                name = link.get("nameddest") or "?"
                result.problems.append(
                    f"page {index}: link to '{name}' resolves to page {target + 1}, "
                    f"outside the {doc.page_count}-page document"
                )
    if result.internal_links == 0:
        result.problems.append(
            "no internal links found; the contents entries are not clickable"
        )


def check_outline(doc: fitz.Document, result: DocumentResult) -> None:
    """A long report needs a bookmark sidebar to be navigable.

    Chrome's print path never writes one, so its absence means
    ``src.render.write_outline`` did not run — most likely because the browser
    reported no heading-to-page map.
    """
    toc = doc.get_toc()
    result.bookmarks = len(toc)
    if not toc:
        result.problems.append("no bookmark outline; the PDF has no navigable sidebar")
        return
    off_page = [t for t in toc if not 1 <= t[2] <= doc.page_count]
    if off_page:
        result.problems.append(f"{len(off_page)} bookmarks point outside the document")


def render(doc: fitz.Document, result: DocumentResult, pages: list[int]) -> None:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    zoom = RENDER_DPI / 72
    matrix = fitz.Matrix(zoom, zoom)
    stem = Path(result.name).stem
    for number in pages:
        page = doc[number - 1]
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        target = PREVIEW_DIR / f"{stem}-p{number:02d}.png"
        pixmap.save(target)
        result.rendered.append(target.name)
        # A page whose text layer and drawing list are both empty is blank in the
        # only sense that matters: the reader sees nothing on it.
        if not page.get_text("text").strip() and not page.get_drawings():
            result.blank_pages.append(number)
    if result.blank_pages:
        result.problems.append(f"blank pages: {result.blank_pages}")


def sample_pages(total: int, render_all: bool) -> list[int]:
    if render_all:
        return list(range(1, total + 1))
    # Cover, contents, the first content page, the middle and the last page cover
    # the layouts that differ structurally from one another.
    candidates = {1, 2, 3, max(1, total // 2), total}
    return sorted(p for p in candidates if 1 <= p <= total)


def verify(pdf_path: Path, render_all: bool) -> DocumentResult:
    result = DocumentResult(name=pdf_path.name)
    if not pdf_path.exists():
        result.problems.append("file does not exist")
        return result
    with fitz.open(pdf_path) as doc:
        result.pages = doc.page_count
        if doc.page_count == 0:
            result.problems.append("document has no pages")
            return result
        check_geometry(doc, result)
        check_fonts(doc, result)
        check_links(doc, result)
        check_outline(doc, result)
        render(doc, result, sample_pages(doc.page_count, render_all))
    return result


def cross_check_render_report(results: list[DocumentResult]) -> list[str]:
    """Confirm the PDF page counts match what the browser reported.

    A mismatch means the layout that was measured is not the layout that was
    printed, which would invalidate the overflow check rather than merely
    disagree with it.
    """
    report_path = OUT_DIR / "render_report.json"
    if not report_path.exists():
        return ["out/render_report.json missing; run python -m src.render first"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    by_name = {Path(d.get("pdf", "")).name: d for d in report.get("documents", [])}
    problems: list[str] = []
    for result in results:
        entry = by_name.get(result.name)
        if entry is None:
            problems.append(f"{result.name} is not in the render report")
            continue
        expected = (entry.get("layout") or {}).get("pages")
        if expected is not None and expected != result.pages:
            problems.append(
                f"{result.name}: browser reported {expected} pages, PDF has {result.pages}"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-all", action="store_true", help="rasterise every page")
    parser.add_argument("pdfs", nargs="*", type=Path, help="defaults to docs/*.pdf")
    args = parser.parse_args(argv)

    paths = args.pdfs or sorted(DOCS_DIR.glob("*.pdf"))
    if not paths:
        print("no PDFs found in docs/; run python -m src.render first")
        return 1

    results = [verify(path, args.render_all) for path in paths]
    consistency = cross_check_render_report(results)

    payload = {
        "ok": all(r.ok for r in results) and not consistency,
        "documents": [r.as_dict() for r in results],
        "consistency_problems": consistency,
    }
    (OUT_DIR / "pdf_verification.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    for result in results:
        status = "OK " if result.ok else "FAIL"
        sizes = ", ".join(f"{k}x{v}" for k, v in result.page_sizes.items())
        print(f"[{status}] {result.name}: {result.pages} pages ({sizes})")
        print(f"       fonts: {', '.join(result.fonts) or 'none'}")
        print(
            f"       links: {result.internal_links} internal, "
            f"{result.external_links} external; bookmarks: {result.bookmarks}"
        )
        print(f"       rendered: {', '.join(result.rendered)}")
        for problem in result.problems:
            print(f"       ! {problem}")
    for problem in consistency:
        print(f"[FAIL] consistency: {problem}")

    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
