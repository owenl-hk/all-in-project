"""Isolate the ordered-corpus seat switch and verify fixed-seat controls."""

import argparse
import gzip
from itertools import islice
import json
from pathlib import Path

from allin.loading import load_bot_class
from allin.protocol import state_from_json


CASES = {
    "seat-switch-on-cached-flop": ((99, 100), (100,)),
    "same-seat-history-skips-other-actors": ((94, 100), ()),
    "restart-into-flop": ((100,), ()),
    "seat-switch-before-flop-cached": ((98, 100), ()),
    "same-seat-new-hand": ((99, 100, 101), (100,)),
}


def snapshot(bot):
    return {"hand": bot.hand, "seen": getattr(bot, "seen", None),
            "board": sorted(getattr(bot, "board", {})),
            "in_hand": sorted(getattr(bot, "in_hand", ())),
            "weight": sorted(getattr(bot, "weight", {}))}


def observe(cls, raw, sequence):
    bot = cls()
    events = []

    def observe_look(state):
        events.append({"look_before": snapshot(bot), "for_seat": state.seat})
        look(state)
        events.append({"look_after": snapshot(bot)})

    def observe_postflop(state):
        events.append({"postflop": snapshot(bot), "foes": [
            seat for seat in bot.alive if seat != state.seat and state.in_hand[seat]]})
        return postflop(state)

    def observe_decide(state):
        try:
            return decide(state)
        except Exception as error:
            events.append({"exception": type(error).__name__, "args": list(error.args)})
            raise

    look, postflop, decide = bot.look, bot.postflop, bot.decide
    bot.look, bot.postflop, bot.decide = observe_look, observe_postflop, observe_decide
    results = []
    for request in sequence:
        events.clear()
        state = state_from_json(raw[request])
        before = snapshot(bot)
        action = bot.act(state)
        results.append({"request": request, "seat": state.seat, "hand": state.hand_number,
                        "street": state.street, "history": len(state.history), "before": before,
                        "events": list(events), "reply": [action.kind, action.amount],
                        "after": snapshot(bot)})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("part_a", type=Path)
    parser.add_argument("fallback", type=Path)
    args = parser.parse_args()
    requests = {i for sequence, _ in CASES.values() for i in sequence}
    with gzip.open(args.corpus, "rt") as source:
        raw = {i: row[2] for i, row in enumerate(map(json.loads, islice(source, max(requests))), 1)
               if i in requests}
    print(json.dumps({"reproduction_states": raw}))
    for version, path in (("part-a", args.part_a), ("fallback", args.fallback)):
        cls = load_bot_class(path.resolve())
        for name, (sequence, expected) in CASES.items():
            results = observe(cls, raw, sequence)
            actual = tuple(r["request"] for r in results for event in r["events"]
                           if "exception" in event)
            for r in results:
                assert all(e["exception"] == "KeyError" and e["args"] == [2]
                           for e in r["events"] if "exception" in e), r
            assert actual == expected, results
            print(json.dumps({"version": version, "case": name, "exceptions": actual, "trace": results}))


if __name__ == "__main__":
    main()
