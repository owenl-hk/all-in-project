"""Recompute the follow-up counts and timing percentiles from raw evidence."""

from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys


def load(path):
    return json.loads(path.read_text())


def turns(root, mode, corpus):
    run = root / mode
    manifest = load(run / "manifest.json")
    assert manifest["corpus"]["sha256"] == sha256(corpus.read_bytes()).hexdigest()
    streams = defaultdict(list)
    with gzip.open(corpus, "rt") as source:
        for row in map(json.loads, source):
            stream, state = row if mode == "practice" else ("ordered", row[2])
            streams[stream].append(state["street"])
    expected = [(p, stream, i, street) for p in (1, 2, 3) for stream, streets in streams.items()
                for i, street in enumerate(streets, 1)]
    for name, summary in load(run / "summary.json").items():
        above = Counter()
        with gzip.open(run / f"{name}.jsonl.gz", "rt") as source:
            for key, raw in zip(expected, map(json.loads, source), strict=True):
                assert key == tuple(raw[:4]) and raw[4] >= 0 and raw[5]["id"] == key[2]
                if key[3] != "preflop":
                    above["postflop"] += 1
                    above["over_1ms"] += raw[4] > 1_000_000
        assert dict(above, share_over_1ms=above["over_1ms"] / above["postflop"]) == summary
        print(f"{mode} {name}: {len(expected)} actions; {above['over_1ms']}/{above['postflop']} postflop >1 ms")


def odds(root):
    cells = defaultdict(list)
    with gzip.open(root / "win-chance-cpu.csv.gz", "rt") as source:
        for row in csv.DictReader(source):
            assert 0 <= float(row["equity"]) <= 1
            cells[tuple(row[key] for key in ("variant", "opponents", "width"))].append(
                (int(row["request"]), int(row["street"]), int(row["cpu_ns"])))
    reported = [line.split() for line in (root / "win-chance-cpu.txt").read_text().splitlines()
                if " pooled " in line]
    assert len(cells) == len(reported) == 8
    for row in reported:
        records = cells[tuple(row[:3])]
        assert [(r, s) for r, s, _ in records] == [(i, 3 + i % 3) for i in range(6000)]
        times = sorted(ns for _, _, ns in records)
        assert float(row[7]) == median(times) / 1000
        assert float(row[9]) == times[ceil(len(times) * 0.99) - 1] / 1000
    print("win_chance: 8 x 6,000 calls; all pooled p50/p99 match")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    turns(root, "practice", Path(sys.argv[1]))
    turns(root, "standard", Path(sys.argv[2]))
    odds(root)
