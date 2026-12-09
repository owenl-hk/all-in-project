"""Microbenchmarks behind ARCHITECTURE.md §2 (M1, M2, M4). Not part of the bot.

Every timing uses the process CPU clock (time.process_time_ns), which is what the event
server charges, not wall time. Each figure is CPU nanoseconds over a tight loop of calls,
divided by the call count; best and median of several repeats are reported.

Workloads:
  harness-overhead  decode a JSON act request + state_from_json + encode a reply (M1)
  numpy-dispatch    fixed cost of small numpy calls versus array size (M4)
  python-loop       pure-Python dict lookups (reference)
  gc-collect        gc.collect() with numpy loaded, before and after gc.freeze() (M2)

Usage: python -I experiments/spikes/microbench.py KIT_SRC_DIR
Exits nonzero, naming the failed workload, if any workload cannot run.
"""

from __future__ import annotations

import gc
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path


def machine() -> str:
    """CPU model, best effort, for the record."""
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


def cpu_timeit(fn, n: int, repeat: int = 5) -> tuple[float, float]:
    """Best and median CPU microseconds per call, process CPU clock."""
    per_call = []
    for _ in range(repeat):
        t0 = time.process_time_ns()
        for _ in range(n):
            fn()
        per_call.append((time.process_time_ns() - t0) / n / 1000)
    return min(per_call), statistics.median(per_call)


def fail(workload: str, error: BaseException) -> None:
    print(f"FAILED workload {workload}: {type(error).__name__}: {error}", file=sys.stderr)
    sys.exit(1)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -I microbench.py KIT_SRC_DIR", file=sys.stderr)
        return 2
    kit_src = Path(sys.argv[1]).resolve()
    if not (kit_src / "allin" / "protocol.py").is_file():
        print(f"FAILED workload setup: {kit_src} is not the kit's src directory (no allin/protocol.py)", file=sys.stderr)
        return 1
    sys.path.insert(0, str(kit_src))
    try:
        import numpy as np
        from allin.bot import Action, GameState, Move
        from allin.protocol import decode, encode, state_from_json, state_to_json
    except Exception as error:  # noqa: BLE001 - report any import failure as the setup workload
        fail("setup-imports", error)
    import allin.protocol
    if not Path(allin.protocol.__file__).resolve().is_relative_to(kit_src):
        print(f"FAILED workload setup: allin imported from {allin.protocol.__file__}, not from {kit_src}",
              file=sys.stderr)
        return 1

    clock = time.get_clock_info("process_time")
    print(f"python {sys.version.split()[0]} ({sys.executable})")
    print(f"numpy {np.__version__}; platform {platform.platform()}; cpu {machine()}")
    print(f"clock: time.process_time_ns ({clock.implementation}, resolution {clock.resolution:.1e} s)")

    def make_state(moves: int) -> GameState:
        streets = ["preflop"] * 8 + ["flop"] * 6 + ["turn"] * 6 + ["river"] * 6
        hist = tuple(
            Move(streets[i % len(streets)], i % 6, Action.raise_to(100 + i) if i % 3 == 0 else Action.call())
            for i in range(moves)
        )
        return GameState(
            hand_number=120, blind_level=5, seat=3, hole_cards=("As", "Kd"), board=("Kh", "7c", "2d", "9s"),
            street="turn", button=0, small_blind=75, big_blind=150, pot=1234,
            stacks=(2000, 1990, 1860, 1940, 0, 2000), bets=(0, 0, 80, 0, 0, 0),
            in_hand=(False, False, True, True, False, False), to_call=80, min_raise_to=160, max_raise_to=1940,
            history=hist,
        )

    try:
        print("\n[M1 harness-overhead] decode request + state_from_json + encode reply, CPU us per decision")
        for moves in (0, 10, 16, 25, 40):
            line = encode({"type": "act", "id": 7, "state": state_to_json(make_state(moves))})

            def harness_side(line=line):
                request = decode(line, 1 << 20)
                state_from_json(request["state"])
                encode({"id": request["id"], "kind": "call", "amount": 0})

            best, median = cpu_timeit(harness_side, n=2000)
            print(f"  history={moves:>2} moves ({len(line):>4} bytes): best {best:6.1f}  median {median:6.1f}")
    except Exception as error:  # noqa: BLE001
        fail("harness-overhead", error)

    try:
        print("\n[M4 numpy-dispatch] CPU us per call")
        a = np.arange(1000, dtype=np.int32)
        table = np.random.default_rng(0).integers(0, 7462, size=60000, dtype=np.int32)
        idx = np.random.default_rng(1).integers(0, 60000, size=1000)
        cases = [
            ("a + 3 (n=1000)", lambda: a + 3),
            ("fancy index 1000 into 60k table", lambda: table[idx]),
            ("a.sum() (n=1000)", lambda: a.sum()),
            ("np.maximum.reduce (10,1000) axis 0", lambda: np.maximum.reduce(np.broadcast_to(a, (10, 1000)), axis=0)),
        ]
        for n in (10, 100, 1000, 10000):
            x = np.arange(n, dtype=np.int32)
            cases.append((f"x + 1 (n={n})", lambda x=x: x + 1))
        rng = np.random.default_rng(2)
        for n in (200, 1000, 5000):
            cases.append((f"rng.integers(0,52,(n,7)) n={n}", lambda n=n: rng.integers(0, 52, size=(n, 7))))
            cases.append((f"rng.random((n,7)).argsort n={n}", lambda n=n: rng.random((n, 7)).argsort(axis=1)))
        for label, fn in cases:
            best, median = cpu_timeit(fn, n=2000 if "argsort" not in label else 200)
            print(f"  {label:<38} best {best:7.2f}  median {median:7.2f}")
    except Exception as error:  # noqa: BLE001
        fail("numpy-dispatch", error)

    try:
        print("\n[python-loop] CPU us per 1000 dict lookups + adds")
        d = {i: i * 3 for i in range(60000)}
        keys = list(range(0, 60000, 60))[:1000]

        def loop():
            s = 0
            for k in keys:
                s += d[k]
            return s

        best, median = cpu_timeit(loop, n=500)
        print(f"  best {best:6.1f}  median {median:6.1f}")
    except Exception as error:  # noqa: BLE001
        fail("python-loop", error)

    try:
        print("\n[M2 gc-collect] CPU us per full collection")
        tracked = len(gc.get_objects())
        best, median = cpu_timeit(gc.collect, n=20)
        print(f"  before gc.freeze(): best {best:7.1f}  median {median:7.1f}  ({tracked} tracked objects)")
        gc.freeze()
        best, median = cpu_timeit(gc.collect, n=20)
        print(f"  after  gc.freeze(): best {best:7.1f}  median {median:7.1f}  ({gc.get_freeze_count()} frozen)")
    except Exception as error:  # noqa: BLE001
        fail("gc-collect", error)
    return 0


if __name__ == "__main__":
    sys.exit(main())
