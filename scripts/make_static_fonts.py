"""Instance the bundled variable fonts into static weights.

Both consumers of these fonts need static instances, for different reasons:

**Chrome's PDF export.** Chrome renders variable fonts correctly on screen but
cannot subset a variable instance when printing. It falls back to emitting one
Type3 font per glyph, which made this document's PDF 5.9 MB for 27 pages with
text that could not be selected, searched or copied. Given static faces it
embeds ordinary subset TrueType fonts instead.

**Matplotlib.** It resolves a family to a single face and, given a variable
font, silently picks the Thin instance, which renders charts in a hairline
weight that looks nothing like the document text.

Instancing locally with fonttools keeps this reproducible and offline, rather
than depending on a static-font download URL that may move.

Run: python scripts/make_static_fonts.py
"""

from __future__ import annotations

from pathlib import Path

from fontTools import ttLib
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "assets" / "fonts"
STATIC_DIR = FONT_DIR / "static"

WEIGHT_VALUES = {"Regular": 400, "Medium": 500, "SemiBold": 600, "Bold": 700}

# file stem -> (source variable font, family name, weights to instance)
#
# Latin text uses the full four-step ladder because Inter's intermediate weights
# carry most of the typographic hierarchy. Chinese gets Regular and Bold only:
# each Noto Sans SC instance is 10.6 MB, and Chinese print typography
# conventionally works with two weights, so browsers rounding 500 down to
# Regular and 600 up to Bold produces the intended result at a fifth of the size.
SOURCES = {
    "Inter": ("Inter-Regular.ttf", "Inter", ("Regular", "Medium", "SemiBold", "Bold")),
    "NotoSansSC": ("NotoSansSC.ttf", "Noto Sans SC", ("Regular", "Bold")),
}


def _rename(font: ttLib.TTFont, family: str, style: str, weight: int) -> None:
    """Give the instance an unambiguous identity for matplotlib.

    fonttools' own ``updateFontNames`` derives names from the STAT table and
    raises when the requested weight has no STAT axis value (Noto Sans SC has no
    STAT entry at 600). Writing the names directly avoids that dependency, and
    matching ``usWeightClass`` to the pinned weight is what actually lets
    matplotlib's font matcher distinguish Regular from SemiBold: it scores
    candidates on OS/2 weight, not on the file name.
    """
    font["OS/2"].usWeightClass = weight
    full = f"{family} {style}"
    postscript = f"{family.replace(' ', '')}-{style.replace(' ', '')}"
    # Keep the family name shared across weights so that a single CSS/matplotlib
    # family resolves to both faces; only the subfamily differs.
    records = {1: family, 2: style, 4: full, 6: postscript, 16: family, 17: style}
    name = font["name"]
    for name_id, value in records.items():
        name.setName(value, name_id, 3, 1, 0x409)  # Windows / Unicode BMP / en-US
        name.setName(value, name_id, 1, 0, 0)  # Macintosh / Roman / English


def instance_one(src: Path, dest: Path, family: str, style: str, weight: int) -> tuple[bool, str]:
    font = ttLib.TTFont(str(src))
    if "fvar" not in font:
        return False, "not a variable font"
    axes = {a.axisTag: (a.minValue, a.maxValue) for a in font["fvar"].axes}
    if "wght" not in axes:
        return False, f"no wght axis (axes: {sorted(axes)})"

    lo, hi = axes["wght"]
    location = {"wght": max(lo, min(hi, weight))}
    # Optical size, where present, should track the text size rather than stay at
    # its default, so pin it to a value suited to 8pt chart labels.
    if "opsz" in axes:
        olo, ohi = axes["opsz"]
        location["opsz"] = max(olo, min(ohi, 14.0))

    instancer.instantiateVariableFont(font, location, inplace=True, updateFontNames=False)
    _rename(font, family, style, int(location["wght"]))
    dest.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(dest))
    font.close()
    return True, f"wght={location['wght']:.0f}"


def main() -> int:
    failures = 0
    for stem, (filename, family, labels) in SOURCES.items():
        src = FONT_DIR / filename
        if not src.exists():
            print(f"FAIL {stem}: {src.name} not found")
            failures += 1
            continue
        for label in labels:
            dest = STATIC_DIR / f"{stem}-{label}.ttf"
            ok, detail = instance_one(src, dest, family, label, WEIGHT_VALUES[label])
            failures += 0 if ok else 1
            status = "OK  " if ok else "FAIL"
            size = f"{dest.stat().st_size:,}" if ok else "-"
            print(f"{status} {dest.name:28} {detail:24} {size}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
