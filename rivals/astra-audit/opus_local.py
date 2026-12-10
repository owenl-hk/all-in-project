"""Run a three-seat Opus/Astra/starter official-local match with death tracing."""

import argparse
from collections import Counter
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
from random import Random
from statistics import fmean
from time import perf_counter_ns

from allin.local import parse_lineup, play_match
from allin.runner import EVENT_LIMITS
from allin.scoring import POINTS
from allin.table import EVENT_STRUCTURE

from opus_cpu import OPUS_SHA
from timing import CANDIDATE, STARTER, benchmark, trace_deaths


def run(output, opus):
    lineup = parse_lineup(opus, f"{CANDIDATE},{STARTER}")
    lineup = [replace(entrant, name=name) for entrant, name in
              zip(lineup, ("opus", "astra", "starter"), strict=True)]
    seed, tables = 358421716, 400
    rng = Random(seed)
    output.mkdir()
    manifest = {
        **benchmark.provenance(), "mode": "official-local", "status": "incomplete",
        "seed": seed, "tables": tables, "seed_scheme": "one kit match per Random(seed).getrandbits(64)",
        "event_structure": asdict(EVENT_STRUCTURE),
        "points": POINTS[:len(lineup)], "runner_limits": asdict(EVENT_LIMITS),
        "bots": {entry.name: benchmark.bot_identity(entry.path) for entry in lineup},
        "start_load": os.getloadavg(), "affinity": sorted(os.sched_getaffinity(0)),
        "started_at_utc": benchmark.timestamp(),
    }
    benchmark.write_json(output / "manifest.json", manifest)
    context = {}
    with trace_deaths(output / "deaths.jsonl", context), (
        output / "tables.jsonl"
    ).open("x", encoding="utf-8") as raw:
        points = {entry.name: [] for entry in lineup}
        faults = {entry.name: Counter() for entry in lineup}
        for number in range(1, tables + 1):
            match_seed = rng.getrandbits(64)
            context.update(match_seed=match_seed, table=number)
            before = perf_counter_ns()
            played = play_match(lineup, 1, match_seed, limits=EVENT_LIMITS)
            row = benchmark.table_record(played.tables[0], lineup, "three-way", match_seed,
                                         number, perf_counter_ns() - before)
            for seat in row["seats"]:
                points[seat["bot"]].append(seat["points"])
                faults[seat["bot"]].update(seat["problem_counts"])
            raw.write(json.dumps(row, separators=(",", ":")) + "\n")
            raw.flush()
            if number % 25 == 0:
                print(f"Official-local: {number}/{tables}", flush=True)

    summary = {bot: {"points_per_table": fmean(scores), "total_points": sum(scores),
                     **faults[bot]} for bot, scores in points.items()}
    benchmark.write_json(output / "summary.json", summary)
    manifest.update(status="complete", end_load=os.getloadavg(), finished_at_utc=benchmark.timestamp())
    benchmark.write_json(output / "manifest.json", manifest)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--opus", required=True, type=Path)
    args = parser.parse_args()
    if benchmark.file_identity(args.opus)["sha256"] != OPUS_SHA:
        parser.error("Opus SHA-256 does not match the pinned source")
    run(args.output, args.opus)
