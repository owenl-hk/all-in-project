"""Observe decide exceptions without changing the pinned bots or engine."""

import argparse
from collections import Counter
from dataclasses import asdict, replace
import gzip
from hashlib import sha256
import json
from multiprocessing import Pool
import os
from pathlib import Path
import subprocess
import traceback

import allin
from allin.bot import Bot
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.protocol import state_to_json
from allin.table import EVENT_STRUCTURE, play_table


PIN = "5b2b58fe4558e87c3bc6c4835041a9321900a8db"
BOT_SHAS = (
    "bf6272492b0005db438a06272131b04eb1bc403a4dc6e4db0c2332ea7175989f",
    "e7861ef03b7ece77991886c2d37bd0eb1b90a91e45f04fcd9dbc89f62be75ba8",
)
TABLE_SHA = "d6635949ecab6ab8108acc7ab6312ddcbf538872c3e7ebc1fe2761473300adc6"
FIELD = ("tag", "tag", "caller", "caller", "random")
CLASSES = {}


class Observed(Bot):
    def __init__(self, cls, seat):
        self.bot = cls()
        self.seat = seat
        self.previous = None
        self.turns = Counter()
        self.exceptions = []
        original = self.bot.decide

        def decide(state):
            try:
                return original(state)
            except Exception as error:
                self.exceptions.append({"type": type(error).__name__, "message": str(error),
                                        "trace": traceback.format_exc(), "state": state_to_json(state),
                                        "weight": sorted(getattr(self.bot, "weight", ())),
                                        "last_state": self.previous})
                raise

        self.bot.decide = decide

    def act(self, state):
        assert self.seat == state.seat
        if self.previous:
            assert state.hand_number >= self.previous["hand"]
            if state.hand_number == self.previous["hand"]:
                assert len(state.history) > self.previous["moves"]
        active = sum(state.in_hand)
        self.turns[f"{state.street}/{active}"] += 1
        try:
            return self.bot.act(state)
        finally:
            self.previous = {"hand": state.hand_number, "street": state.street, "moves": len(state.history)}


def table(job):
    index, mode, seed, version, path = job
    if version not in CLASSES:
        CLASSES[version] = load_bot_class(path)
    cls = CLASSES[version]
    if mode == "field-a":
        seat = index % 6
        bots = [HOUSE_BOTS[name](seed + i + 1) for i, name in enumerate(FIELD)]
        bots.insert(seat, Observed(cls, seat))
    else:
        seats = {"self-play": 6, "shallow": 6, "three": 3, "heads-up": 2}[mode]
        bots = [Observed(cls, seat) for seat in range(seats)]
    structure = EVENT_STRUCTURE if mode != "shallow" else replace(EVENT_STRUCTURE, starting_stack=160)
    result = play_table(bots, seed, structure)
    starts = Counter(sum(chips > 0 for chips in h.starting_stacks) for h in result.hands)
    return {"mode": mode, "seed": seed, "version": version, "initial_seats": len(bots),
            "out_on": result.out_on, "final_stacks": result.final_stacks, "hand_starts": dict(starts),
            "problems": [{"hand": h.hand_number, **asdict(p)} for h in result.hands for p in h.problems],
            "bots": [{"seat": b.seat, "turns": dict(b.turns), "exceptions": b.exceptions}
                     for b in bots if isinstance(b, Observed)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("part_a", type=Path)
    parser.add_argument("fallback", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    kit = Path(allin.__file__).resolve().parents[2]
    assert subprocess.check_output(["git", "-C", str(kit), "rev-parse", "HEAD"], text=True).strip() == PIN
    assert not subprocess.check_output(["git", "-C", str(kit), "status", "--porcelain"])
    assert os.environ.get("OPENBLAS_NUM_THREADS") == "1"
    entries = {"part-a": args.part_a.resolve(), "fallback": args.fallback.resolve()}
    for path, digest in zip(entries.values(), BOT_SHAS, strict=True):
        assert sha256(path.read_bytes()).hexdigest() == digest
        assert sha256(path.with_name("tables.npz").read_bytes()).hexdigest() == TABLE_SHA
    schedule = (("field-a", 20261800, 200), ("self-play", 20262000, 200),
                ("shallow", 20262200, 12), ("three", 20262220, 12), ("heads-up", 20262240, 12))
    jobs = [(i, mode, start + i, version, path) for mode, start, count in schedule
            for i in range(count) for version, path in entries.items()]
    count = 0
    with gzip.open(args.output, "xt") as raw, Pool(args.workers) as pool:
        print(json.dumps({"kit": PIN, "bot_sha256s": dict(zip(entries, BOT_SHAS)), "tables_sha256": TABLE_SHA,
                          "schedule": schedule, "field_a": FIELD, "structure": asdict(EVENT_STRUCTURE),
                          "shallow_starting_stack": 160, "workers": args.workers,
                          "harness_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}), file=raw)
        for count, row in enumerate(pool.imap(table, jobs), 1):
            print(json.dumps(row, separators=(",", ":")), file=raw)
            if count % 20 == 0 or count == len(jobs):
                raw.flush()
                print(f"Completed {count}/{len(jobs)} tables", flush=True)
    assert count == len(jobs)


if __name__ == "__main__":
    main()
