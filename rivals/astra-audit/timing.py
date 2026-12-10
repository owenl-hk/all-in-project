"""Measure official harness child CPU and trace official-local deaths on Linux."""

import argparse
import ctypes
import gzip
import json
import os
import sys
from collections import Counter
from contextlib import contextmanager
from math import ceil
from pathlib import Path
from statistics import median
from time import clock_gettime_ns
from unittest.mock import patch

from allin import runner
from allin.bot import Action
from allin.protocol import parse_decision

from experiments import benchmark


STARTER = benchmark.ROOT / "vendor/all-in-kit/examples/starter_bot.py"
CANDIDATE = benchmark.ROOT / "rivals/chatgpt-astra/bot.py"
SEEDS = [20261301, 20261302, 20261303, 20261304]
TABLES = 100
PASSES = 3


def quantiles(values):
    samples = sorted(values)
    return {
        "n": len(samples), "p50_us": median(samples),
        "p95_us": samples[ceil(0.95 * len(samples)) - 1],
        "p99_us": samples[ceil(0.99 * len(samples)) - 1], "max_us": samples[-1],
    }


def child_clock(process):
    # Same POSIX process CPU clock as the #8 stuck investigation (a43fa0d).
    get_clock = ctypes.CDLL(None).clock_getcpuclockid
    clock = ctypes.c_int()
    error = get_clock(process._popen.pid, ctypes.byref(clock))
    if error:
        raise OSError(error, os.strerror(error))
    return clock.value


def child_cpu(clock):
    try:
        return clock_gettime_ns(clock)
    except OSError:
        return None


def request(process, message):
    process.send(message)
    reply = process.receive(5_000_000)
    if not isinstance(reply, dict):
        raise ValueError(f"no valid reply for {message['type']} {message.get('id')}: {reply!r}")
    return reply


def cpu_measure(output, corpus, count):
    output.mkdir(exist_ok=False)
    with gzip.open(corpus, "rt", encoding="utf-8") as source:
        states = [row[2] for row in map(json.loads, source)]
    if len(states) != count:
        raise ValueError(f"expected {count} corpus states, got {len(states)}")
    arms = {"baseline": STARTER, "candidate": CANDIDATE}
    benchmark.write_json(output / "manifest.json", {
        **benchmark.provenance(), "corpus": benchmark.file_identity(corpus),
        "bots": {arm: benchmark.bot_identity(path) for arm, path in arms.items()},
        "states": len(states), "passes": PASSES, "measurement": "child process CPU, before send to after reply",
        "started_at_utc": benchmark.timestamp(), "cpu_affinity": sorted(os.sched_getaffinity(0)),
    })
    results = {}
    launcher = runner.LocalLauncher()
    for arm, path in arms.items():
        slow = Counter()
        passes = []
        with gzip.open(output / f"{arm}-requests.jsonl.gz", "xt", encoding="utf-8") as raw:
            for pass_number in range(1, PASSES + 1):
                process = launcher.launch(path, runner.EVENT_LIMITS)
                try:
                    clock = child_clock(process)
                    ready = request(process, {"type": "start", "seed": 0})
                    if ready != {"type": "ready"}:
                        raise ValueError(f"{arm} did not start: {ready!r}")
                    elapsed = []
                    for index, state in enumerate(states, 1):
                        before = child_cpu(clock)
                        reply = request(process, {"type": "act", "id": index, "state": state})
                        after = child_cpu(clock)
                        if before is None or after is None or after < before:
                            raise ValueError(f"unavailable child clock: {arm}/{pass_number}/{index}")
                        if reply.get("id") != index or not isinstance(parse_decision(reply), Action):
                            raise ValueError(f"unexpected reply: {arm}/{pass_number}/{index}: {reply!r}")
                        used = (after - before) / 1000
                        elapsed.append(used)
                        if used > 1000:
                            slow[index] += 1
                        raw.write(json.dumps({
                            "pass": pass_number, "id": index, "street": state["street"],
                            "cpu_ns": after - before, "reply": reply,
                        }, separators=(",", ":")) + "\n")
                    passes.append(elapsed)
                    raw.flush()
                finally:
                    process.kill()
        results[arm] = {
            "per_pass": [quantiles(elapsed) for elapsed in passes],
            "pooled": quantiles([us for elapsed in passes for us in elapsed]),
            "over_1ms_by_pass": [sum(us > 1000 for us in elapsed) for elapsed in passes],
            "state_ids_over_1ms_at_least_twice": [index for index, n in slow.items() if n >= 2],
            "streets": {
                label: {
                    **quantiles([elapsed[i] for elapsed in passes for i in indices]),
                    "over_1ms": sum(elapsed[i] > 1000 for elapsed in passes for i in indices),
                    "states_over_1ms_at_least_twice": sum(slow[i + 1] >= 2 for i in indices),
                }
                for label, preflop in (("preflop", True), ("postflop", False))
                for indices in [[i for i, state in enumerate(states) if (state["street"] == "preflop") == preflop]]
            },
        }
        print(f"{arm}: {results[arm]['pooled']}; {results[arm]['streets']}; repeated: "
              f"{len(results[arm]['state_ids_over_1ms_at_least_twice'])}", flush=True)
    candidate = results["candidate"]
    results["pass"] = (
        not candidate["state_ids_over_1ms_at_least_twice"] and candidate["pooled"]["p99_us"] <= 500
    )
    benchmark.write_json(output / "summary.json", results)


@contextmanager
def trace_deaths(deaths_path, context):
    original_send = runner.BotProcess.send
    original_died = runner.SandboxedBot._died
    original_launch = runner.SandboxedBot._launch

    def launch(bot, seed):
        bot.friday_startup_snapshot = None
        return original_launch(bot, seed)

    original_discard = runner.SandboxedBot._discard_process

    def discard(bot):
        process = bot._process
        if process is not None and not bot._last_id:
            bot.friday_startup_snapshot = snapshot(bot, process)
        return original_discard(bot)

    def send(process, message):
        if message["type"] == "start":
            try:
                process.friday_clock = child_clock(process)
            except OSError:
                process.friday_clock = None
            process.friday_requests = {}
        else:
            if len(process.friday_requests) > 2 * runner.EVENT_LIMITS.stuck_behind:
                del process.friday_requests[min(process.friday_requests)]
            clock = process.friday_clock
            process.friday_requests[message["id"]] = child_cpu(clock) if clock is not None else None
        return original_send(process, message)

    def snapshot(bot, process):
        clock = getattr(process, "friday_clock", None)
        cpu = child_cpu(clock) if clock is not None else None
        now = process.usage_us()
        return {
            "pid": process._popen.pid, "child_cpu_ns": cpu,
            "pending": [
                {"id": request_id, "age_us": now - started,
                 "child_cpu_since_send_ns": cpu - before if cpu is not None and before is not None else None,
                 "child_cpu_at_send_ns": before}
                for request_id, started in bot._pending.items()
                for before in [getattr(process, "friday_requests", {}).get(request_id)]
            ],
        }

    with deaths_path.open("x", encoding="utf-8") as raw:
        def died(bot, hand_number, reason):
            process = bot._process
            detail = snapshot(bot, process) if process is not None else bot.friday_startup_snapshot
            raw.write(json.dumps({**context, "bot": str(bot.bot), "hand": hand_number,
                                  "reason": reason, "trace": detail}) + "\n")
            raw.flush()
            return original_died(bot, hand_number, reason)

        with (
            patch.object(runner.BotProcess, "send", send),
            patch.multiple(runner.SandboxedBot, _died=died, _launch=launch, _discard_process=discard),
        ):
            yield


def local_deaths(output):
    original_match = benchmark.play_match
    context = {}
    deaths_path = output.with_name(output.name + "-deaths.jsonl")
    load_path = output.with_name(output.name + "-host.json")
    host = {"start_load": os.getloadavg(), "affinity": sorted(os.sched_getaffinity(0)),
            "started_at_utc": benchmark.timestamp()}

    def play_match(lineup, tables, seed, *, progress, limits, structure):
        arm = "candidate" if lineup[0].path == CANDIDATE else "baseline"
        context.update(match_seed=seed, arm=arm, table=1)

        def record_progress(done, total):
            progress(done, total)
            context["table"] = done + 1

        return original_match(lineup, tables, seed, progress=record_progress, limits=limits, structure=structure)

    try:
        with trace_deaths(deaths_path, context), patch.object(benchmark, "play_match", play_match):
            return benchmark.main([
                "--baseline", str(STARTER), "--candidate", str(CANDIDATE),
                "--against", "tag,tag,caller,caller,random",
                *(arg for seed in SEEDS for arg in ("--seed", str(seed))),
                "--tables", str(TABLES), "--mode", "official-local", "--output", str(output),
            ])
    finally:
        host.update(end_load=os.getloadavg(), finished_at_utc=benchmark.timestamp())
        benchmark.write_json(load_path, host)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cpu", "official-local"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--count", type=int, default=28_507)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Linux child CPU clocks are required")
    if args.mode == "cpu":
        if args.corpus is None:
            parser.error("cpu mode requires --corpus")
        return cpu_measure(args.output, args.corpus, args.count)
    return local_deaths(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
