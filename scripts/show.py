"""Print any dotted path out of out/results.json, for quick inspection.

Usage: python scripts/show.py monte_carlo.correlation_sensitivity
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    data = json.loads((ROOT / "out" / "results.json").read_text(encoding="utf-8"))
    for path in sys.argv[1:]:
        node: object = data
        for key in path.split("."):
            if isinstance(node, list):
                node = node[int(key)]
            else:
                node = node[key]  # type: ignore[index]
        print(f"--- {path} ---")
        print(json.dumps(node, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
