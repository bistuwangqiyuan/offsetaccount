"""One-off: rewrite font-variation-settings into static font-weight declarations.

Kept in the repository rather than run ad hoc so the stylesheet's weight ladder
has a recorded provenance: the intermediate weights (620, 650, 660) that the
variable font allowed had to collapse onto the four static instances that
scripts/make_static_fonts.py produces.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "templates" / "styles.css"

# variable-axis value -> nearest static instance on the four-step ladder
LADDER = {
    "400": "400",
    "500": "500",
    "600": "600",
    "620": "600",
    "650": "600",
    "660": "600",
    "700": "700",
}

PATTERN = re.compile(r'font-variation-settings: "wght" (\d+);')


def main() -> int:
    text = CSS.read_text(encoding="utf-8")
    unknown = sorted(set(PATTERN.findall(text)) - set(LADDER))
    if unknown:
        print(f"FAIL unmapped weights: {unknown}")
        return 1
    before = len(PATTERN.findall(text))
    text = PATTERN.sub(lambda m: f"font-weight: {LADDER[m.group(1)]};", text)
    CSS.write_text(text, encoding="utf-8")
    print(f"OK rewrote {before} declarations; remaining: {len(PATTERN.findall(text))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
