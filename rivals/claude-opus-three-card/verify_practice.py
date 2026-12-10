"""Build and qualify the exact three-card bundle on the disposable practice kit."""

import argparse
from collections import Counter
from contextlib import ExitStack
import ctypes
import gzip
from hashlib import sha256
from itertools import combinations_with_replacement
import json
import math
import os
from pathlib import Path
import statistics
import sys
from time import clock_gettime_ns
import traceback
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
from pokerkit import StandardHighHand

from allin.bot import Bot
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.protocol import state_to_json
from allin.runner import EVENT_LIMITS
from allin.table import play_table
from experiments import benchmark, check_submission

from three_card_eval import board_values, masks, rank_index, value


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "claude-opus-three-card-pair"))
from practice_benchmark import KIT, PracticeLauncher, provenance

sys.path.insert(0, str(ROOT.parent / "claude-opus-fast"))
import verify


def rank_key_check(bundle):
    with np.load(ROOT.parent / "claude-opus-fast/tables.npz", allow_pickle=False) as source:
        key = source["KEY"]
    legal = np.array([ranks for ranks in combinations_with_replacement(range(13), 8)
                      if all(ranks[i] != ranks[i + 4] for i in range(4))])
    sums = key[legal].sum(axis=1)
    old_unique = len(np.unique(sums))
    assert old_unique < len(legal)
    print(f"Eight-card rank multisets: {len(legal)}; distinct old KEY sums: {old_unique}; "
          f"duplicate sums beyond first: {len(legal) - old_unique}")

    deck = [rank + suit for rank in "23456789TJQKA" for suit in "cdhs"]
    hero, board = "7c 7d 7h".split(), "Kc Ks 2d 3h 9s".split()
    holdings = np.array([[deck.index(card) for card in hole + board]
                         for hole in (hero, "7c 7d Jh".split())])
    with np.load(bundle / "three-card.npz", allow_pickle=False) as tables:
        full, two_pair = value(holdings, tables["ranks"], tables["flushes"])
    expected = [StandardHighHand.from_game("".join(deck[card] for card in row)) for row in holdings]
    assert [hand.entry.label.name for hand in expected] == ["FULL_HOUSE", "TWO_PAIR"]
    assert full > two_pair and expected[0] > expected[1]
    print(f"HQ witness: 7c 7d 7h / Kc Ks 2d 3h 9s = full house; "
          f"7c 7d Jh = two pair; version 3 scores {full} > {two_pair}")


def build_zip(path):
    with ZipFile(path, "x") as archive:
        for name in ("bot.py", "three_card_eval.py", "three-card.npz", "board-ranks.npz"):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)


def ranks_check(bundle):
    rng = np.random.default_rng(60172841)
    deals = np.array([rng.choice(52, 11, replace=False) for _ in range(4096)])
    deck = np.array([rank + suit for rank in "23456789TJQKA" for suit in "cdhs"])
    targets = (deals[:, :8], deals[:, 3:])
    with (np.load(bundle / "three-card.npz", allow_pickle=False) as tables,
          np.load(bundle / "board-ranks.npz", allow_pickle=False) as post):
        table, flushes = post["ranks"], tables["flushes"]
        scores = [[board_values(board[None, :], rank_index(np.sort(hole >> 2, axis=-1)),
                                masks(hole), table, flushes)[0, 0]
                   for hole, board in zip(cards[:, :3], cards[:, 3:], strict=True)] for cards in targets]
        combos = tables["triples"]
        lookup = tables["triple_class"][tuple(combos.T)]
        np.testing.assert_array_equal(np.bincount(lookup), tables["sizes"])
        assert tables["equities"].shape == (9, 1755)
        assert np.all(np.diff(tables["random_equity"]) <= 0)
    expected = [[StandardHighHand.from_game("".join(cards)) for cards in deck[target]]
                for target in targets]
    for a, b, x, y in zip(*scores, *expected, strict=True):
        assert (a > b, a == b) == (x > y, x == y), (a, b, x, y)
    print("Evaluator: all 4096 best-five-of-eight outcomes matched PokerKit; 22100 triples, 1755 classes", flush=True)


def collect(entry, output):
    cls = load_bot_class(entry)
    exceptions, faults = [], []
    counts = Counter()

    class Probe(Bot):
        def __init__(self, stream_id):
            self.bot = cls()
            self.stream_id = stream_id

        def act(self, state):
            assert len(state.hole_cards) == 3
            raw = state_to_json(state)
            states[self.stream_id].append(raw)
            print(json.dumps([self.stream_id, raw], separators=(",", ":")), file=stream)
            original = self.bot.decide

            def observed(view):
                counts[view.street] += 1
                try:
                    return original(view)
                except Exception:
                    exceptions.append({"state": raw, "traceback": traceback.format_exc()})
                    raise

            self.bot.decide = observed
            try:
                return self.bot.act(state)
            finally:
                del self.bot.decide

    states = {}
    with gzip.open(output / "states.jsonl.gz", "xt", encoding="utf-8") as stream:
        for index in range(40):
            seed = 20261751 + index
            probes = []
            for seat in range(6 if index % 2 else 1):
                stream_id = f"{seed}/{seat}"
                states[stream_id] = []
                probes.append(Probe(stream_id))
            bots = probes if index % 2 else [
                *probes, *(HOUSE_BOTS[style](seed + seat) for seat, style in
                           enumerate(("tag", "tag", "caller", "caller", "random"), 1))]
            result = play_table(bots, seed)
            faults.extend({"seed": seed, "hand": hand.hand_number, "fault": repr(fault)}
                          for hand in result.hands for fault in hand.problems)
    count = sum(counts.values())
    report = {"tables": 40, "seeds": [20261751, 20261790], "decisions": count,
              "streams": len(states),
              "streets": dict(counts), "decide_exceptions": exceptions, "engine_faults": faults}
    benchmark.write_json(output / "collection.json", report)
    print(f"Collection: {count} decisions, {len(exceptions)} decide exceptions, {len(faults)} engine faults", flush=True)
    assert not exceptions and not faults
    return states


def measure(entry, states, output, startup):
    names = ("version-3", "starter")
    paths = (entry, KIT / "examples/starter_bot.py")
    samples = {name: [] for name in names}
    launcher = PracticeLauncher()
    get_clock = ctypes.CDLL(None).clock_getcpuclockid
    with ExitStack() as logs:
        raw = {name: logs.enter_context(gzip.open(output / f"{name}-cpu.jsonl.gz", "xt",
                                                  encoding="utf-8")) for name in names}
        for repeat in range(3):
            count = 0
            for stream_id, views in states.items():
                if not views:
                    continue
                count += len(views)
                with ExitStack() as stack:
                    time_stream(names, paths, samples, launcher, get_clock, raw,
                                repeat, stream_id, views, stack)
            print(f"CPU pass {repeat + 1}: {count} requests per bot, alternating send order", flush=True)
    report = {}
    for name, values in samples.items():
        ordered = sorted(values)
        report[name] = {"requests": len(values), "p50_us": statistics.median(values),
                        "p99_us": ordered[math.ceil(0.99 * len(values)) - 1],
                        "maximum_us": max(values), "over_1ms": sum(v > 1000 for v in values)}
    report["version-3"]["startup_us"] = startup
    report["version-3"]["passed"] = max(startup) <= 500_000 and report["version-3"]["p99_us"] <= 500
    benchmark.write_json(output / "cpu-summary.json", report)
    print(json.dumps(report), flush=True)
    return report["version-3"]["passed"]


def time_stream(names, paths, samples, launcher, get_clock, raw, repeat, stream_id, views, stack):
    processes = {}
    for name, path in zip(names, paths, strict=True):
        process = launcher.launch(path, EVENT_LIMITS)
        stack.callback(process.kill)
        clock = ctypes.c_int()
        error = get_clock(process._popen.pid, ctypes.byref(clock))
        if error:
            raise OSError(error, os.strerror(error))
        process.send({"type": "start", "seed": 0})
        assert process.receive(5_000_000) == {"type": "ready"}, name
        processes[name] = process, clock.value
    for index, state in enumerate(views):
        order = names if (repeat + index) % 2 == 0 else names[::-1]
        for name in order:
            process, clock = processes[name]
            start = clock_gettime_ns(clock)
            process.send({"type": "act", "id": index + 1, "state": state})
            reply = process.receive(5_000_000)
            elapsed = clock_gettime_ns(clock) - start
            assert isinstance(reply, dict) and reply.get("id") == index + 1, reply
            assert reply.get("kind") in ("fold", "check", "call", "raise"), reply
            samples[name].append(elapsed / 1000)
            print(json.dumps([repeat + 1, stream_id, index + 1, state["street"], elapsed, reply],
                             separators=(",", ":")), file=raw[name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    assert sys.platform == "linux"
    args.output.mkdir()
    args.bundle.mkdir()
    archive = args.output / "opus-three-card.zip"
    build_zip(archive)
    meta = {**provenance(), "sha256": sha256(archive.read_bytes()).hexdigest(),
            "bytes": archive.stat().st_size, "start_load": os.getloadavg(),
            "started_at_utc": benchmark.timestamp()}
    benchmark.write_json(args.output / "manifest.json", meta)
    print(json.dumps(meta), flush=True)
    kit_source = KIT / "src"
    check_submission.KIT_SOURCE = verify.KIT_SOURCE = kit_source
    runtime = check_submission.probe_runtime(args.python)
    assert runtime and tuple(runtime["version"][:2]) == (3, 11)
    sys.argv = ["check_submission", str(archive), "--startup", "--python", args.python]
    code = check_submission.main()
    print(f"check_submission exit: {code}", flush=True)
    assert code == 0
    entry = check_submission.stage_submission(archive, args.bundle)
    startup = []
    for index in range(6):
        reply, cpu, status = verify.start(args.python, runtime, entry)
        print(json.dumps({"launch": index + 1, "reply": reply, "cpu_ns": cpu, "exit": status}), flush=True)
        assert reply == {"type": "ready"} and status == 0
        startup.append(cpu / 1000)
    ranks_check(entry.parent)
    rank_key_check(entry.parent)
    states = collect(entry, args.output)
    passed = measure(entry, states, args.output, startup)
    benchmark.write_json(args.output / "finished.json", {"finished_at_utc": benchmark.timestamp(), "passed": passed})
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
