"""Run a three-seat Opus Fast/Astra/starter official-local match with death tracing."""

import argparse
from collections import Counter
import ctypes
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
from random import Random
from statistics import fmean
from time import clock_gettime_ns, perf_counter_ns
from unittest.mock import patch

from allin import runner
from allin.local import parse_lineup, play_match
from allin.runner import EVENT_LIMITS
from allin.scoring import POINTS
from allin.table import EVENT_STRUCTURE

from experiments import benchmark


ASTRA = benchmark.ROOT / "rivals/chatgpt-astra/bot.py"
STARTER = benchmark.KIT / "examples/starter_bot.py"


def play_with_trace(output, lineup, seed, tables):
    context = {}
    traces = {}
    original_send = runner.BotProcess.send
    original_discard = runner.SandboxedBot._discard_process
    original_died = runner.SandboxedBot._died

    def send(process, message):
        if message["type"] == "start":
            clock = ctypes.c_int()
            error = ctypes.CDLL(None).clock_getcpuclockid(process._popen.pid, ctypes.byref(clock))
            process.audit_clock = None if error else clock.value
            process.audit_requests = {}
        else:
            requests = process.audit_requests
            if len(requests) >= 2 * EVENT_LIMITS.stuck_behind:
                del requests[min(requests)]
            requests[message["id"]] = child_cpu(process)
        return original_send(process, message)

    def child_cpu(process):
        clock = getattr(process, "audit_clock", None)
        try:
            return None if clock is None else clock_gettime_ns(clock)
        except OSError:
            return None

    def snapshot(bot):
        process = bot._process
        now = process.usage_us()
        cpu = child_cpu(process)
        requests = getattr(process, "audit_requests", {})
        return {
            "pid": process._popen.pid,
            "usage_us": now,
            "measures_cpu": process.measures_cpu,
            "child_cpu_ns": cpu,
            "pending": [
                {"id": request, "age_us": now - started, "child_cpu_at_send_ns": before,
                 "child_cpu_since_send_ns": cpu - before if cpu is not None and before is not None else None}
                for request, started in bot._pending.items()
                for before in [requests.get(request)]
            ],
        }

    def discard(bot):
        if bot._process is not None and not bot._last_id:
            traces[id(bot)] = snapshot(bot)
        return original_discard(bot)

    with (output / "deaths.jsonl").open("x", encoding="utf-8") as deaths:
        def died(bot, hand, reason):
            trace = snapshot(bot) if bot._process is not None else traces.get(id(bot))
            print(json.dumps({**context, "bot": str(bot.bot), "hand": hand,
                              "reason": reason, "trace": trace}), file=deaths, flush=True)
            return original_died(bot, hand, reason)

        with patch.object(runner.BotProcess, "send", send), patch.multiple(
            runner.SandboxedBot, _discard_process=discard, _died=died,
        ):
            rng = Random(seed)
            for number in range(1, tables + 1):
                traces.clear()
                match_seed = rng.getrandbits(64)
                context.update(match_seed=match_seed, table=number)
                before = perf_counter_ns()
                played = play_match(lineup, 1, match_seed, limits=EVENT_LIMITS)
                yield benchmark.table_record(played.tables[0], lineup, "three-way", match_seed,
                                             number, perf_counter_ns() - before)


def run(output, opus):
    lineup = parse_lineup(opus, f"{ASTRA},{STARTER}")
    lineup = [replace(entrant, name=name) for entrant, name in
              zip(lineup, ("opus-fast", "astra", "starter"), strict=True)]
    seed, tables = 358421716, 400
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
    with (output / "tables.jsonl").open("x", encoding="utf-8") as raw:
        points = {entry.name: [] for entry in lineup}
        faults = {entry.name: Counter() for entry in lineup}
        for number, row in enumerate(play_with_trace(output, lineup, seed, tables), start=1):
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
    part_a = Path(__file__).parent
    if any((args.opus.parent / name).read_bytes() != (part_a / name).read_bytes()
           for name in ("bot.py", "tables.npz")):
        parser.error("Opus bundle does not match Part A")
    run(args.output, args.opus)
