"""Extract the final report text from each research subagent transcript."""

from __future__ import annotations

import json
import re
from pathlib import Path

BASE = Path(
    r"C:\Users\Administrator\.cursor\projects"
    r"\c-Users-Administrator-Desktop-bp-offsetaccount\agent-transcripts"
    r"\cc0a7dfd-6f82-47af-984b-8e63aee66617\subagents"
)
OUT = Path(__file__).resolve().parent.parent / "out"


def texts(path: Path) -> list[str]:
    blocks: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = (obj.get("message") or {}).get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    blocks.append(block["text"])
    return blocks


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for path in sorted(BASE.glob("*.jsonl")):
        raw = path.read_text(encoding="utf-8")
        done = "turn_ended" in raw
        blocks = texts(path)
        if not blocks:
            print(f"{path.stem[:8]} {'DONE' if done else 'RUNNING'} no text yet")
            continue
        final = max(blocks, key=len)
        # Guess a topic label from the prompt so files are self-describing.
        prompt = blocks[0][:4000]
        label = "unknown"
        for key, needle in (
            ("regulatory", "PERG"),
            ("regulatory", "licensing"),
            ("market_sizing", "APRA"),
            ("design_pdf", "Paged.js"),
            ("design_pdf", "Human Interface"),
            ("competitive", "SERP"),
            ("unit_economics", "churn"),
        ):
            if needle.lower() in prompt.lower():
                label = key
                break
        target = OUT / f"agent_{path.stem[:8]}_{label}.md"
        target.write_text(final, encoding="utf-8")
        print(
            f"{path.stem[:8]} {'DONE' if done else 'RUNNING'} "
            f"label={label} chars={len(final):,} -> {target.name}"
        )


if __name__ == "__main__":
    main()
