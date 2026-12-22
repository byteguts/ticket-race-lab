"""Summarize the output of test.py."""

import json
from pathlib import Path

batch = json.loads(Path("results.json").read_text(encoding="utf-8"))
for count, mode in [(1, "local"), (2, "local"), (2, "unique")]:
    rows = [
        x
        for x in batch
        if not x["before"] and x["count"] == count and x["mode"] == mode
    ]
    bad = sum(len(x["tickets"]) > 1 for x in rows)
    print(f"{count} x {mode:7} | runs: {len(rows):2} | double sales: {bad:2}")
