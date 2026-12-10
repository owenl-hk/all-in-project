"""Verify the archived arrays, frozen-clock actions and exact upload ZIP."""

import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
from select import select
import subprocess
from tempfile import TemporaryDirectory
from time import clock_gettime_ns
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

from allin.house import HOUSE_BOTS
from allin.table import play_table
from experiments.check_submission import KIT_SOURCE, probe_runtime, stage_submission, target_command

from build_tables import ROOT, load_source, original


def compare():
    baseline, fast = original(), load_source(ROOT / "bot.py", "fast_opus")
    arrays = {}
    for name in ("KEY", "T", "F", "_eq"):
        left, right = getattr(baseline, name), getattr(fast, name)
        assert left.dtype == right.dtype and left.shape == right.shape, name
        assert left.tobytes() == right.tobytes(), name
        arrays[name] = {"dtype": str(left.dtype), "shape": left.shape, "nbytes": left.nbytes,
                        "sha256": sha256(left.tobytes()).hexdigest()}
    print(json.dumps({"arrays": arrays}))

    def frozen_clock():
        return 0

    baseline.process_time_ns = fast.process_time_ns = frozen_clock
    for index in range(200):
        seed = 64123001 + index
        family = "self-play" if index % 2 == 0 else "field-a"
        results = []
        for module in (baseline, fast):
            if family == "self-play":
                opuses = bots = [module.RangeBot() for _ in range(6)]
            else:
                opuses = [module.RangeBot()]
                bots = [*opuses, *(HOUSE_BOTS[name](seed + seat)
                         for seat, name in enumerate(("tag", "tag", "caller", "caller", "random"), 1))]
            result = play_table(bots, seed)
            assert all(bot.width == 24 for bot in opuses), (seed, family)
            assert not any(hand.problems for hand in result.hands), (seed, family)
            actions = [[(move.street, move.seat, move.action.kind, move.action.amount)
                        for move in hand.moves] for hand in result.hands]
            results.append(actions)
        assert results[0] == results[1], (seed, family)
        print(json.dumps({"seed": seed, "field": family, "hands": len(results[0]),
                          "actions": sum(map(len, results[0])),
                          "actions_sha256": sha256(json.dumps(results[0]).encode()).hexdigest()}))
    print(json.dumps({"identical_tables": 200, "clock_ns": 0}))


def build_zip(path):
    with ZipFile(path, "x") as archive:
        for name in ("bot.py", "tables.npz"):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)


def start(executable, runtime, entry):
    command = target_command(executable, "startup", str(KIT_SOURCE), runtime["numpy_parent"], str(entry))
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          cwd=entry.parent) as child:
        clock = ctypes.c_int()
        error = ctypes.CDLL(None).clock_getcpuclockid(child.pid, ctypes.byref(clock))
        if error:
            raise OSError(error, os.strerror(error))
        try:
            child.stdin.write(b'{"type":"start","seed":1}\n')
            child.stdin.flush()
            if not select([child.stdout], [], [], 5)[0]:
                raise TimeoutError("The pinned harness did not reply to start")
            line = child.stdout.readline()
            cpu = clock_gettime_ns(clock.value)
            child.stdin.close()
            status = child.wait(timeout=5)
            return json.loads(line), cpu, status
        finally:
            if child.poll() is None:
                child.kill()


def startup(path, executable):
    runtime = probe_runtime(executable)
    assert runtime and runtime["numpy_parent"] and tuple(runtime["version"][:2]) == (3, 11)
    print(json.dumps({"zip": str(path), "bytes": path.stat().st_size,
                      "sha256": sha256(path.read_bytes()).hexdigest(), "target_python": runtime["version"],
                      "start_load": os.getloadavg()}))
    with TemporaryDirectory() as temporary:
        entry = stage_submission(path, Path(temporary))
        passed = True
        for index in range(6):
            reply, cpu, status = start(executable, runtime, entry)
            print(json.dumps({"launch": index + 1, "cpu_ns": cpu, "reply": reply, "exit": status}))
            passed &= reply == {"type": "ready"} and cpu <= 500_000_000 and status == 0
        data = entry.with_name("tables.npz")
        original_data = data.read_bytes()
        data.unlink()
        for name, expected in (("missing", "cannot read required data file"),
                               ("damaged", "damaged or wrong (SHA-256 mismatch)")):
            if name == "damaged":
                data.write_bytes(bytes([original_data[0] ^ 1]) + original_data[1:])
            reply, _, status = start(executable, runtime, entry)
            assert reply["type"] == "failed" and expected in reply["error"] and status != 0
            print(json.dumps({"case": name, "status": status, "reply": reply}))
        assert passed, "Expected six successful startups at or under 500 ms CPU"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("compare")
    for mode in ("zip", "startup"):
        child = sub.add_parser(mode)
        child.add_argument("zip", type=Path)
        if mode == "startup":
            child.add_argument("--python", required=True)
    args = parser.parse_args()
    if args.mode == "compare":
        compare()
    elif args.mode == "zip":
        build_zip(args.zip)
    else:
        startup(args.zip, args.python)
