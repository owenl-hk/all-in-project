"""Compare Opus, Astra and the starter with interleaved Linux child CPU clocks."""

import argparse
from collections import Counter
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import sys

from allin.bot import Action
from allin.protocol import parse_decision
from allin.runner import EVENT_LIMITS, LocalLauncher

from collect import collect
from timing import CANDIDATE, PASSES, STARTER, benchmark, child_clock, child_cpu, quantiles, request


OPUS_SHA = "a85543e269f6053b909b19314217e1a4e95cfe78987fc311d823b8a5b0b9a68f"
OPUS_COMMIT = "b9e6bed633c5c7ecf009fa46d9e0e24af03bd54f"
ORIGINAL_SHA = "4b7d0baa2e9c87366babaae8615a848c7e774640f9f78aac7e933bc187e010ab"


def measure(output, corpus, count, bots):
    output.mkdir()
    with gzip.open(corpus, "rt", encoding="utf-8") as source:
        states = [json.loads(line)[2] for line in source]
    if len(states) != count:
        raise ValueError(f"expected {count} states, got {len(states)}")
    benchmark.write_json(output / "manifest.json", {
        **benchmark.provenance(), "corpus": benchmark.file_identity(corpus),
        "bots": {name: benchmark.bot_identity(path) for name, path in bots.items()},
        "opus_source_commit": OPUS_COMMIT, "states": count, "passes": PASSES,
        "affinity": sorted(os.sched_getaffinity(0)), "start_load": os.getloadavg(),
        "started_at_utc": benchmark.timestamp(), "startup_limit_us": EVENT_LIMITS.startup_us,
        "interleave": "per state, rotate first bot each request triplet and each pass",
    })
    names = tuple(bots)
    startup = {name: [] for name in names}
    durations = {name: [[] for _ in range(PASSES)] for name in names}
    launcher = LocalLauncher()
    with ExitStack() as logs:
        raw = {name: logs.enter_context(gzip.open(output / f"{name}-requests.jsonl.gz",
                                                  "xt", encoding="utf-8")) for name in names}
        for repeat in range(PASSES):
            with ExitStack() as children:
                processes = {}
                for offset in range(len(names)):
                    name = names[(repeat + offset) % len(names)]
                    process = launcher.launch(bots[name], EVENT_LIMITS)
                    children.callback(process.kill)
                    clock = child_clock(process)
                    ready = request(process, {"type": "start", "seed": 0})
                    cpu = child_cpu(clock)
                    if ready != {"type": "ready"} or cpu is None:
                        raise ValueError(f"{name} startup: {ready!r}, child CPU {cpu!r}")
                    startup[name].append(cpu)
                    processes[name] = (process, clock)
                benchmark.write_json(output / "startup-ns.json", startup)
                for index, state in enumerate(states):
                    message = {"type": "act", "id": index + 1, "state": state}
                    for offset in range(len(names)):
                        name = names[(repeat + index + offset) % len(names)]
                        process, clock = processes[name]
                        before = child_cpu(clock)
                        reply = request(process, message)
                        after = child_cpu(clock)
                        if before is None or after is None or after < before:
                            raise ValueError(f"bad child clock: {name}/{repeat + 1}/{index + 1}")
                        if reply.get("id") != index + 1 or not isinstance(parse_decision(reply), Action):
                            raise ValueError(f"unexpected reply: {name}/{repeat + 1}/{index + 1}: {reply!r}")
                        cpu = after - before
                        durations[name][repeat].append(cpu)
                        raw[name].write(json.dumps({
                            "pass": repeat + 1, "id": index + 1, "street": state["street"],
                            "cpu_ns": cpu, "reply": reply,
                        }, separators=(",", ":")) + "\n")
                for stream in raw.values():
                    stream.flush()
                print(f"{output.name}: completed pass {repeat + 1} ({len(states)} states per bot)", flush=True)

    results = {}
    for name, passes in durations.items():
        slow = Counter(i + 1 for elapsed in passes for i, cpu in enumerate(elapsed)
                       if cpu > 1_000_000)
        repeated = [i for i, hits in sorted(slow.items()) if hits >= 2]

        def summarize(indices):
            samples = [elapsed[i] / 1000 for elapsed in passes for i in indices]
            return {**quantiles(samples), "over_1ms": sum(v > 1000 for v in samples),
                    "states_over_1ms_at_least_twice": sum(slow[i + 1] >= 2 for i in indices)}

        pooled = summarize(range(len(states)))
        results[name] = {
            "pooled": pooled,
            "streets": {label: summarize([i for i, state in enumerate(states)
                                         if (state["street"] == "preflop") == preflop])
                        for label, preflop in (("preflop", True), ("postflop", False))},
            "state_ids_over_1ms_at_least_twice": repeated,
            "startup_us": [cpu / 1000 for cpu in startup[name]],
            "startup_pass": max(startup[name]) <= EVENT_LIMITS.startup_us * 1000,
            "decision_pass": not repeated and pooled["p99_us"] <= 500,
        }
        print(f"{output.name} {name}: {json.dumps(results[name] | {'state_ids_over_1ms_at_least_twice': len(repeated)})}",
              flush=True)
    benchmark.write_json(output / "summary.json", results)
    benchmark.write_json(output / "finish.json", {
        "finished_at_utc": benchmark.timestamp(), "end_load": os.getloadavg(),
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--opus", required=True, type=Path)
    parser.add_argument("--original", required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Linux child CPU clocks are required")
    if benchmark.file_identity(args.opus)["sha256"] != OPUS_SHA:
        parser.error("Opus SHA-256 does not match the pinned source")
    if benchmark.file_identity(args.original)["sha256"] != ORIGINAL_SHA:
        parser.error("original corpus SHA-256 does not match Job 1")

    bots = {"opus": args.opus, "astra": CANDIDATE, "starter": STARTER}
    args.output.mkdir()
    measure(args.output / "job1", args.original, 28_507, bots)
    corpus = args.output / "opus-states.jsonl.gz"
    counts = collect(corpus, args.opus, first_seed=20261601, tables=32)
    benchmark.write_json(args.output / "collection.json", {
        "counts": dict(counts), "first_seed": 20261601, "last_seed": 20261632,
    })
    measure(args.output / "own-games", corpus, counts["field-a"] + counts["self-play"], bots)


if __name__ == "__main__":
    main()
