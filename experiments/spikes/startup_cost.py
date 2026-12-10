"""Startup CPU behind ARCHITECTURE.md §2 (M3). Not part of the bot.

Runs each workload in a fresh child interpreter, one at a time, and charges it the child's
process CPU (user + system, all threads) from resource.getrusage(RUSAGE_CHILDREN) deltas.
That is a process CPU clock with microsecond resolution, unlike /usr/bin/time's 10 ms.

Every row is whole-child CPU from launch through exit, interpreter start-up and shutdown
included. The usage is read only after the child has exited, so no row marks an interval
inside the child.

Workloads, each started with -I -B like the harness:
  bare             the interpreter alone
  harness-imports  the modules the harness imports before loading a bot
  +numpy           the same, plus import numpy
  harness-start    the kit's harness given one start request and then end of input: load BOT,
                   run the spare copy's three warm-up turns, build the real bot, reply ready,
                   read end of input, exit. Work after ready is counted too, so this row is
                   NOT the start-to-ready interval the kit charges (runner.py:409,458-459). A
                   control that replies ready at once and then burns 120 ms of CPU adds about
                   120 ms here. Start-to-ready claims need a boundary measurement.

The kit's src directory and the bot path are passed to the child as arguments, never pasted
into program text. Any workload that exits nonzero, or a harness that does not reply ready,
stops the script with exit status 1 and names the workload, its command and its stderr.

A wall-clock watchdog does the same to any child still running after --watchdog-s seconds, so a
bot that never replies ready, or replies and never exits, can't hang the script. It only stops a
hang: it is not a startup budget, and a child it kills is never reported as a timing.

Usage: python experiments/spikes/startup_cost.py --python PY --kit-src DIR [--bot FILE] [--repeats N]
                                                 [--watchdog-s SECONDS]
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import NoReturn

WATCHDOG_S = 30.0  # wall seconds per child; a healthy one takes well under 1

# Each child puts the kit's src first on sys.path and then checks that allin really came from
# there, so an installed copy of the kit elsewhere can't stand in for the one being measured.
_FROM_KIT = (
    "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import allin; "
    "here = pathlib.Path(allin.__file__).resolve(); kit = pathlib.Path(sys.argv[1]).resolve(); "
    "sys.exit(f'allin imported from {here}, not from {kit}') if not here.is_relative_to(kit) else None; "
)
HARNESS_IMPORTS = _FROM_KIT + "import json, gc, math, os, random, traceback; import allin.bot, allin.protocol, allin.loading"
WITH_NUMPY = HARNESS_IMPORTS + "; import numpy"
HARNESS_START = _FROM_KIT + "from allin.harness import main; sys.exit(main([sys.argv[2]]))"


def machine() -> str:
    if sys.platform == "darwin":
        try:
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                  check=True, timeout=WATCHDOG_S).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or platform.machine()


def child_cpu_us() -> int:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((usage.ru_utime + usage.ru_stime) * 1_000_000)


def fail(name: str, problem: str, command: list[str] | None = None, stderr: bytes = b"") -> NoReturn:
    sys.stdout.flush()  # keep the rows measured so far above the failure
    print(f"FAILED workload {name}: {problem}", file=sys.stderr)
    if command:
        print(f"  command: {command}", file=sys.stderr)
    for line in stderr.decode(errors="replace").strip().splitlines()[-15:]:
        print(f"  stderr: {line}", file=sys.stderr)
    sys.exit(1)


def first_reply(stdout: bytes) -> tuple[str, bool]:
    """The child's first non-blank output line, and whether it is the harness's ready reply."""
    first = next((line for line in stdout.decode(errors="replace").splitlines() if line.strip()), "")
    try:
        return first, json.loads(first).get("type") == "ready"
    except (ValueError, AttributeError):
        return first, False


def launch(name: str, command: list[str], watchdog_s: float,
           stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    """Run one child to its exit. Exit 1 naming the workload if it can't start or outlives the watchdog."""
    try:
        return subprocess.run(command, input=stdin, capture_output=True, check=False, timeout=watchdog_s)
    except OSError as error:
        fail(name, f"could not start {command[0]}: {error}")
    except subprocess.TimeoutExpired as error:  # run() has already killed and reaped the child
        ready = first_reply(error.stdout or b"")[1]
        fail(name, f"killed by the watchdog, still running after {watchdog_s:g} s of wall time "
                   f"({'it had replied ready' if ready else 'no ready reply'})", command, error.stderr or b"")


def run(name: str, command: list[str], stdin: bytes | None, expect_ready: bool,
        watchdog_s: float = WATCHDOG_S) -> tuple[int, int]:
    """Run one workload; return (child CPU us, wall us). Exit 1 naming the workload on failure."""
    before_cpu, before_wall = child_cpu_us(), time.perf_counter_ns()
    result = launch(name, command, watchdog_s, stdin)
    cpu = child_cpu_us() - before_cpu
    wall = (time.perf_counter_ns() - before_wall) // 1000
    if result.returncode != 0:
        fail(name, f"exited with status {result.returncode}", command, result.stderr)
    if expect_ready:
        first, ready = first_reply(result.stdout)
        if not ready:
            fail(name, f"did not reply ready (first reply: {first[:200]!r})", command, result.stderr)
    return cpu, wall


def describe_interpreter(python: str, watchdog_s: float) -> str:
    probe = "import sys, platform; print(sys.version.split()[0], sys.executable, platform.platform())"
    result = launch("interpreter-probe", [python, "-I", "-c", probe], watchdog_s)
    if result.returncode != 0:
        fail("interpreter-probe", f"{python} exited with status {result.returncode}", stderr=result.stderr)
    return result.stdout.decode(errors="replace").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--python", required=True, help="interpreter to measure")
    parser.add_argument("--kit-src", required=True, type=Path, help="the kit's src directory")
    parser.add_argument("--bot", type=Path, default=None, help="bot file for harness-start (default: kit starter)")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--watchdog-s", type=float, default=WATCHDOG_S,
                        help="wall seconds before a child is killed and its workload fails (default: %(default)g)")
    args = parser.parse_args()
    kit_src = args.kit_src.resolve()
    bot = (args.bot or kit_src.parent / "examples" / "starter_bot.py").resolve()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if not 0 < args.watchdog_s < float("inf"):
        parser.error("--watchdog-s must be a positive number of seconds")
    if not (kit_src / "allin" / "harness.py").is_file():
        print(f"FAILED workload setup: {kit_src} is not the kit's src directory (no allin/harness.py)", file=sys.stderr)
        return 1
    if not bot.is_file():
        print(f"FAILED workload setup: bot file {bot} does not exist", file=sys.stderr)
        return 1

    print(f"target python: {describe_interpreter(args.python, args.watchdog_s)}")
    print(f"machine: {machine()}; measured by {sys.version.split()[0]} via getrusage(RUSAGE_CHILDREN)")
    print(f"kit src: {kit_src}; bot: {bot}; repeats: {args.repeats}; "
          f"watchdog: {args.watchdog_s:g} s of wall time per child, not a timing")
    numpy_probe = launch("numpy-probe", [args.python, "-I", "-c", "import numpy; print(numpy.__version__)"],
                         args.watchdog_s)
    print(f"numpy: {numpy_probe.stdout.decode(errors='replace').strip() or 'not importable'}")

    start_request = json.dumps({"type": "start", "seed": 1}).encode() + b"\n"
    workloads = [
        ("bare", [args.python, "-I", "-B", "-c", "pass"], None, False),
        ("harness-imports", [args.python, "-I", "-B", "-c", HARNESS_IMPORTS, str(kit_src)], None, False),
        ("+numpy", [args.python, "-I", "-B", "-c", WITH_NUMPY, str(kit_src)], None, False),
        ("harness-start", [args.python, "-I", "-B", "-c", HARNESS_START, str(kit_src), str(bot)], start_request, True),
    ]
    print(f"\n{'workload':<16}{'CPU ms min':>11}{'median':>9}{'max':>9}{'wall ms median':>16}")
    for name, command, stdin, expect_ready in workloads:
        cpus, walls = [], []
        for _ in range(args.repeats):
            cpu, wall = run(name, command, stdin, expect_ready, args.watchdog_s)
            cpus.append(cpu / 1000)
            walls.append(wall / 1000)
        print(f"{name:<16}{min(cpus):>11.1f}{statistics.median(cpus):>9.1f}{max(cpus):>9.1f}"
              f"{statistics.median(walls):>16.1f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
