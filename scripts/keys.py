"""Print the key structure of out/results.json, to keep consumers honest.

Charts and templates read this JSON by key, so a quick structural view is the
fastest way to avoid writing a KeyError into a figure.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def walk(node: object, prefix: str = "", depth: int = 0, max_depth: int = 3) -> None:
    if depth > max_depth:
        return
    if isinstance(node, dict):
        for key, value in node.items():
            kind = type(value).__name__
            if isinstance(value, (dict, list)):
                size = len(value)
                print(f"{'  ' * depth}{key}: {kind}[{size}]")
                walk(value, f"{prefix}.{key}", depth + 1, max_depth)
            else:
                print(f"{'  ' * depth}{key}: {kind} = {str(value)[:60]}")
    elif isinstance(node, list) and node:
        print(f"{'  ' * depth}[0] ->")
        walk(node[0], f"{prefix}[0]", depth + 1, max_depth)


def main() -> None:
    data = json.loads((ROOT / "out" / "results.json").read_text(encoding="utf-8"))
    paths = sys.argv[1:] or ["asic_anchor"]
    depth = 3
    for path in paths:
        node: object = data
        for key in path.split("."):
            if isinstance(node, list):
                node = node[int(key)]
            else:
                node = node[key]  # type: ignore[index]
        print(f"=== {path} ===")
        walk(node, path, 0, depth)
        print()


if __name__ == "__main__":
    main()
