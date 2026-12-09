"""Reproduce the recorded local runner death without changing either bot."""

import argparse
import ctypes
import gzip
import json
import os
import platform
import sys
import threading
import traceback
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import clock_gettime_ns, perf_counter_ns
from unittest.mock import patch
from zipfile import ZipFile

from allin import runner
from allin.local import parse_lineup, play_match
from allin.table import EVENT_STRUCTURE

from challenger.validation.profile import quantiles
from experiments.benchmark import ROOT, bot_identity, provenance, table_record, timestamp


FROZEN = ROOT / "challenger/evidence/stuck-investigation"
ORIGINAL = ROOT / "challenger/evidence/follow-up/challenger-8-development-official-local"
SEED, TABLES, HAND = 20261212, 6, 89
OPPONENTS = "tag,tag,caller,caller,random"
ARMS = {
    "candidate": ROOT / "challenger/entry/bot.py",
    "baseline": ROOT / "vendor/all-in-kit/examples/starter_bot.py",
}
ORIG_INIT = runner.BotProcess.__init__
ORIG_SEND = runner.BotProcess.send
ORIG_READ = runner.BotProcess._read_messages
ORIG_RECEIVE = runner.BotProcess.receive
ORIG_PARSE = runner._parse
ORIG_KILL = runner.BotProcess.kill
ORIG_STUCK = runner.SandboxedBot._stuck


def load_original():
    manifest = json.loads((ORIGINAL / "manifest.json").read_text())
    rows = list(map(json.loads, (ORIGINAL / "tables.jsonl").read_text().splitlines()))
    targets = {
        row["arm"]: row for row in rows if row["match_seed"] == SEED and row["table"] == TABLES
    }
    return manifest, targets


def artifact_environment(archive):
    (manifest, _) = load_original()
    env = provenance()
    assert env["kit_git_sha"] == manifest["kit_git_sha"]
    assert env["benchmark"] == manifest["benchmark"]
    assert env["python"] == manifest["python"]
    assert OPPONENTS.split(",") == manifest["opponents"] and SEED in manifest["seeds"]
    assert asdict(runner.EVENT_LIMITS) == manifest["runner_limits"]
    assert json.loads(json.dumps(asdict(EVENT_STRUCTURE))) == manifest["event_structure"]
    bundles = {arm: bot_identity(path) for arm, path in ARMS.items()}
    assert bundles == manifest["bots"], (bundles, manifest["bots"])
    with ZipFile(archive) as preflight:
        assert sorted(preflight.namelist()) == sorted(bundles["candidate"]["files"])
        members = {
            file.filename: {"bytes": file.file_size, "sha256": sha256(preflight.read(file)).hexdigest()}
            for file in preflight.infolist()
        }
    assert {name: data["sha256"] for name, data in members.items()} == bundles["candidate"]["files"]
    return {
        **env,
        "original_platform": manifest["platform"],
        "python_path": str(Path(sys.executable).resolve()),
        "python_executable_sha256": sha256(Path(sys.executable).read_bytes()).hexdigest(),
        "dependencies": {name: version(name) for name in ("allin", "numpy", "pokerkit")},
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "clock_ticks_per_second": os.sysconf("SC_CLK_TCK"),
        "kernel": platform.release(),
        "launcher": [sys.executable, "-I", "-B", "-m", "allin.harness", "<bot.py>"],
        "runner_limits": manifest["runner_limits"],
        "seed": SEED,
        "tables": TABLES,
        "opponents": manifest["opponents"],
        "bundles": bundles,
        "zip": {"name": archive.name, "sha256": sha256(archive.read_bytes()).hexdigest(), "members": members},
        "protocol_sha256": sha256((FROZEN / "protocol.md").read_bytes()).hexdigest(),
    }


def process_status(proc):
    try:
        stat = Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")", 1)[1].split()
    except FileNotFoundError:
        return {"state": None, "returncode": proc.poll()}
    return {
        "state": stat[0], "user_ticks": int(stat[11]), "system_ticks": int(stat[12]),
        "returncode": proc.poll(),
    }


class Trace:
    def __init__(self):
        self.table = 1
        self.events = []
        self.reader = threading.local()
        self.get_clock = ctypes.CDLL(None).clock_getcpuclockid

    def record(self, proc, event, **fields):
        self.events.append({"event": event, "wall_ns": perf_counter_ns(), "table": self.table,
                            "pid": proc._popen.pid, **fields})

    @staticmethod
    def cpu_ns(proc):
        if proc.trace_clock is not None:
            try:
                return clock_gettime_ns(proc.trace_clock)
            except OSError:
                return None
        return None

    def instrumentation(self):
        trace = self

        def init(proc, popen, limits):
            clock = ctypes.c_int()
            proc.trace_clock = clock.value if trace.get_clock(popen.pid, ctypes.byref(clock)) == 0 else None
            ORIG_INIT(proc, popen, limits)
            trace.record(proc, "process_started", cpu_ns=trace.cpu_ns(proc), status=process_status(popen))

        def send(proc, message):
            state = message.get("state")
            trace.record(proc, "send", id=message.get("id"), kind=message["type"],
                         hand=state["hand_number"] if state else None,
                         street=state["street"] if state else None, cpu_ns=trace.cpu_ns(proc))
            try:
                ORIG_SEND(proc, message)
            except Exception as error:
                trace.record(proc, "send_exception", id=message.get("id"), error=type(error).__name__)
                raise

        def read(proc, pipe, limit, most_unread):
            trace.reader.proc = proc
            ORIG_READ(proc, pipe, limit, most_unread)

        def parse(line, limit):
            message = ORIG_PARSE(line, limit)
            proc = trace.reader.proc
            fields = message if isinstance(message, dict) else {}
            trace.record(proc, "reply_parsed", id=fields.get("id"),
                         kind=fields.get("type", fields.get("kind")),
                         error=fields.get("error") or (str(message) if not fields else None),
                         cpu_ns=trace.cpu_ns(proc))
            return message

        def receive(proc, timeout_us):
            try:
                message = ORIG_RECEIVE(proc, timeout_us)
            except Exception as error:
                trace.record(proc, "receive_exception", error=type(error).__name__)
                raise
            if message is not None or timeout_us > 0:
                fields = message if isinstance(message, dict) else {}
                trace.record(proc, "receive", id=fields.get("id"), timeout_us=timeout_us,
                             got_reply=message is not None)
            return message

        def kill(proc):
            trace.record(proc, "before_kill", status=process_status(proc._popen), cpu_ns=trace.cpu_ns(proc))
            try:
                return ORIG_KILL(proc)
            finally:
                trace.record(proc, "after_kill", returncode=proc._popen.returncode)

        def stuck(bot, proc):
            result = ORIG_STUCK(bot, proc)
            if result:
                now = proc.usage_us()
                trace.record(proc, "stuck", pending_wall_us={
                    req: now - start for req, start in bot._pending.items()
                }, status=process_status(proc._popen), cpu_ns=trace.cpu_ns(proc))
            return result

        return (
            patch.multiple(runner.BotProcess, __init__=init, send=send, _read_messages=read,
                           receive=receive, kill=kill),
            patch.object(runner, "_parse", parse),
            patch.object(runner.SandboxedBot, "_stuck", stuck),
        )


def attempt(output, pair, arm, lineup, original):
    traced = pair != 1
    trace = Trace() if traced else None
    start = previous = perf_counter_ns()
    durations = []
    start_load = os.getloadavg()

    def progress(done, total):
        nonlocal previous
        now = perf_counter_ns()
        durations.append(now - previous)
        previous = now
        if trace:
            trace.table = done + 1

    results = []
    failure = None
    try:
        if trace:
            process, parse, stuck = trace.instrumentation()
            with process, parse, stuck:
                match = play_match(lineup, TABLES, SEED, progress=progress)
        else:
            match = play_match(lineup, TABLES, SEED, progress=progress)
        results = [
            table_record(table, lineup, arm, SEED, i, elapsed)
            for i, (table, elapsed) in enumerate(zip(match.tables, durations, strict=True), 1)
        ]
        assert results[-1]["table_seed"] == original["table_seed"]
        assert [s["entrant"] for s in results[-1]["seats"]] == [s["entrant"] for s in original["seats"]]
    except Exception:
        failure = traceback.format_exc()
    run_ms = (perf_counter_ns() - start) / 1_000_000
    prefix = f"{pair}-{arm}"
    (output / f"{prefix}-tables.jsonl").write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in results)
    )
    if trace:
        raw = "".join(json.dumps(event, separators=(",", ":")) + "\n" for event in trace.events)
        (output / f"{prefix}-trace.jsonl.gz").write_bytes(gzip.compress(raw.encode(), mtime=0))
    seats = [next(s for s in row["seats"] if s["entrant"] == 0) for row in results]
    times = [value for seat in seats for value in seat["decision_wall_us"]]
    counts = Counter({k: 0 for k in ("error", "invalid", "adjusted", "timeout", "died")})
    for seat in seats:
        counts.update(seat["problem_counts"])
    return {
        "pair": pair, "arm": arm, "traced": traced, "start_load": start_load,
        "run_ms": run_ms, "tables": len(results), "completed_callbacks": len(durations),
        "target_table_seed": results[-1]["table_seed"] if results else None,
        "target_seat": seats[-1]["seat"] if seats else None,
        "target_table_hands": results[-1]["hands"] if results else None,
        "faults": dict(counts), "wall": quantiles(times) if times else None,
        "deaths": [{"table": i, **p} for i, seat in enumerate(seats, 1)
                   for p in seat["problems"] if p["kind"] == "died"],
        "target_hand_problems": [p for p in seats[-1]["problems"] if p["hand"] == HAND] if seats else [],
        "error": failure,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for this fixed repeat")
    args = parser.parse_args()
    env = artifact_environment(FROZEN / "72d70a1-preflight.zip")
    _, targets = load_original()
    args.output.mkdir()
    (args.output / "environment.json").write_text(json.dumps(env, indent=2) + "\n")
    lineups = {arm: parse_lineup(path, OPPONENTS) for arm, path in ARMS.items()}
    attempts = []
    with (args.output / "attempts.jsonl").open("x") as log:
        for pair in (1, 2, 3):
            for arm, lineup in lineups.items():
                result = attempt(args.output, pair, arm, lineup, targets[arm])
                log.write(json.dumps({"ended_at_utc": timestamp(), **result}) + "\n")
                log.flush()
                attempts.append(result)
    print(json.dumps(attempts, indent=2))
    return int(any(record["error"] for record in attempts))


if __name__ == "__main__":
    raise SystemExit(main())
