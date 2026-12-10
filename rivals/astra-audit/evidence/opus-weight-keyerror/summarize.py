"""Check paired coverage and independently count observed exceptions."""

from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def summarize():
    with gzip.open(ROOT / "weight-tables.jsonl.gz", "rt") as source:
        manifest, *rows = map(json.loads, source)
    assert manifest["harness_sha256"] == sha256((ROOT.parent.parent / "weight_probe.py").read_bytes()).hexdigest()
    keys = Counter((r["mode"], r["version"], r["seed"]) for r in rows)
    expected = Counter((mode, version, seed) for mode, start, n in manifest["schedule"]
                       for version in manifest["bot_sha256s"] for seed in range(start, start + n))
    assert keys == expected
    summary = defaultdict(Counter)
    for row in rows:
        mode, version = row["mode"], row["version"]
        group = summary[mode, version]
        group["tables"] += 1
        group["eliminations"] += sum(hand is not None for hand in row["out_on"])
        group["heads_up_hand_starts"] += row["hand_starts"].get("2", 0)
        group["engine_problems"] += len(row["problems"])
        assert len(row["bots"]) == (1 if mode == "field-a" else row["initial_seats"])
        assert len({b["seat"] for b in row["bots"]}) == len(row["bots"])
        for bot in row["bots"]:
            group["decisions"] += sum(bot["turns"].values())
            group["postflop"] += sum(n for k, n in bot["turns"].items() if not k.startswith("preflop/"))
            group["exceptions"] += len(bot["exceptions"])
            group["KeyError"] += sum(e["type"] == "KeyError" for e in bot["exceptions"])
    print(json.dumps({f"{mode}/{version}": counts for (mode, version), counts in summary.items()}, indent=2))
    for version in manifest["bot_sha256s"]:
        counts = sum((c for (m, v), c in summary.items() if v == version), Counter())
        print(f"{version}: {counts['tables']} tables, {counts['decisions']} decisions, "
              f"{counts['postflop']} postflop, {counts['exceptions']} exceptions, "
              f"{counts['engine_problems']} engine problems")


if __name__ == "__main__":
    summarize()
