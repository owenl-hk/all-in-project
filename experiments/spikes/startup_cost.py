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

Usage: python experiments/spikes/startup_cost.py --python PY --kit-src DIR [--bot FILE] [--repeats N]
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
                                  check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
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


def run(name: str, command: list[str], stdin: bytes | None, expect_ready: bool) -> tuple[int, int]:
    """Run one workload; return (child CPU us, wall us). Exit 1 naming the workload on failure."""
    before_cpu, before_wall = child_cpu_us(), time.perf_counter_ns()
    try:
        result = subprocess.run(command, input=stdin, capture_output=True, check=False)
    except OSError as error:
        sys.stdout.flush()
        print(f"FAILED workload {name}: could not start {command[0]}: {error}", file=sys.stderr)
        sys.exit(1)
    cpu = child_cpu_us() - before_cpu
    wall = (time.perf_counter_ns() - before_wall) // 1000
    problem = None
    if result.returncode != 0:
        problem = f"exited with status {result.returncode}"
    elif expect_ready:
        replies = [line for line in result.stdout.decode(errors="replace").splitlines() if line.strip()]
        first = replies[0] if replies else ""
        try:
            ready = json.loads(first).get("type") == "ready"
        except ValueError:
            ready = False
        if not ready:
            problem = f"did not reply ready (first reply: {first[:200]!r})"
    if problem:
        sys.stdout.flush()  # keep the rows measured so far above the failure
        print(f"FAILED workload {name}: {problem}", file=sys.stderr)
        print(f"  command: {command}", file=sys.stderr)
        tail = result.stderr.decode(errors="replace").strip().splitlines()[-15:]
        for line in tail:
            print(f"  stderr: {line}", file=sys.stderr)
        sys.exit(1)
    return cpu, wall


def describe_interpreter(python: str) -> str:
    probe = "import sys, platform; print(sys.version.split()[0], sys.executable, platform.platform())"
    try:
        result = subprocess.run([python, "-I", "-c", probe], capture_output=True, text=True, check=False)
    except OSError as error:
        print(f"FAILED workload interpreter-probe: could not start {python}: {error}", file=sys.stderr)
        sys.exit(1)
    if result.returncode != 0:
        print(f"FAILED workload interpreter-probe: {python} exited with status {result.returncode}", file=sys.stderr)
        print(f"  stderr: {result.stderr.strip()[-500:]}", file=sys.stderr)
        sys.exit(1)
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--python", required=True, help="interpreter to measure")
    parser.add_argument("--kit-src", required=True, type=Path, help="the kit's src directory")
    parser.add_argument("--bot", type=Path, default=None, help="bot file for harness-start (default: kit starter)")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    kit_src = args.kit_src.resolve()
    bot = (args.bot or kit_src.parent / "examples" / "starter_bot.py").resolve()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if not (kit_src / "allin" / "harness.py").is_file():
        print(f"FAILED workload setup: {kit_src} is not the kit's src directory (no allin/harness.py)", file=sys.stderr)
        return 1
    if not bot.is_file():
        print(f"FAILED workload setup: bot file {bot} does not exist", file=sys.stderr)
        return 1

    print(f"target python: {describe_interpreter(args.python)}")
    print(f"machine: {machine()}; measured by {sys.version.split()[0]} via getrusage(RUSAGE_CHILDREN)")
    print(f"kit src: {kit_src}; bot: {bot}; repeats: {args.repeats}")
    numpy_probe = subprocess.run([args.python, "-I", "-c", "import numpy; print(numpy.__version__)"],
                                 capture_output=True, text=True, check=False)
    print(f"numpy: {numpy_probe.stdout.strip() or 'not importable'}")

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
            cpu, wall = run(name, command, stdin, expect_ready)
            cpus.append(cpu / 1000)
            walls.append(wall / 1000)
        print(f"{name:<16}{min(cpus):>11.1f}{statistics.median(cpus):>9.1f}{max(cpus):>9.1f}"
              f"{statistics.median(walls):>16.1f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
