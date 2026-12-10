"""Exercise direct decisions and actual engine states, including a new harness mid-hand."""

import argparse
from collections import Counter
from dataclasses import asdict, replace
import inspect
import json
import traceback

import allin
from allin.bot import Action, Bot
from allin.hand import legalise, play_hand
from allin.harness import warm_up_states
from allin.loading import load_bot_class
from allin.protocol import parse_decision, state_to_json
from allin.runner import EVENT_LIMITS, LocalLauncher
from allin.table import play_table

from timing import CANDIDATE, request


class Caller(Bot):
    def act(self, state):
        return Action.call() if state.to_call else Action.check()


class Jam(Caller):
    def act(self, state):
        if state.max_raise_to is not None:
            return Action.raise_to(state.max_raise_to)
        return super().act(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ante", type=int, default=0)
    args = parser.parse_args()
    if args.ante and "ante" not in inspect.signature(play_hand).parameters:
        parser.error("ante tests require the disposable practice kit")
    astra = load_bot_class(CANDIDATE)
    counts = Counter()
    faults = []
    witnesses = {}
    continuous_restart = None
    restart = None

    def first_process_action(state):
        process = LocalLauncher().launch(CANDIDATE, EVENT_LIMITS)
        try:
            ready = request(process, {"type": "start", "seed": 0})
            assert ready == {"type": "ready"}
            reply = request(process, {"type": "act", "id": 1, "state": state_to_json(state)})
            action = parse_decision(reply)
            _, problem = legalise(action, state)
            assert not problem, reply
            return action, reply
        finally:
            process.kill()

    def assess(bot, state, case):
        try:
            action = bot.act(state)
            _, issue = legalise(action, state)
            if issue:
                faults.append({"case": case, "state": state_to_json(state),
                               "action": asdict(action) if isinstance(action, Action) else repr(action),
                               "issue": issue})
            return action
        except Exception:
            faults.append({"case": case, "state": state_to_json(state), "traceback": traceback.format_exc()})
            return Action.fold() if state.to_call else Action.check()

    class Probe(Bot):
        def __init__(self, label):
            self.bot = astra()
            self.label = label

        def act(self, state):
            nonlocal continuous_restart, restart
            counts[self.label] += 1
            action = assess(self.bot, state, self.label)
            tags = [self.label]
            if state.min_raise_to is None:
                tags.append("call-only" if state.to_call else "check-only")
            if sum(live and chips == 0 for live, chips in zip(state.in_hand, state.stacks)) >= 2:
                tags.append("multiple-live-all-ins")
            if 0 < state.stacks[state.seat] + state.bets[state.seat] < state.big_blind:
                tags.append("hero-below-bb")
            if state.hand_number == 200:
                tags.append("cap-hand")
            for tag in tags:
                witnesses.setdefault(tag, state)
            if state.hand_number > 1 and state.history and state.board and "restart" not in witnesses:
                witnesses["restart"] = state
                continuous_restart = action
                if not args.ante:
                    action, restart = first_process_action(state)
                    self.bot = astra()
                    assert assess(self.bot, state, "fresh-direct-restart") == action, restart
            return action

    options = {"ante": args.ante} if args.ante else {}
    engines = {}
    for seats in range(2, 6):
        probe = Probe(f"engine-{seats}-seats")
        result = play_table([probe] + [Caller() for _ in range(seats - 1)], 20261540 + seats)
        engines[probe.label] = {"hands": len(result.hands), "problems": [
            asdict(p) for hand in result.hands for p in hand.problems
        ]}
    fixtures = (
        ("below-blind-or-ante", (7, 5, 3, 2000, 2000), 4, 1, 1),
        ("side-pots", (2000, 5, 13, 27), 2, 1, 1),
        ("short-hero", (7, 2000, 2000, 2000), 0, 1, 1),
        ("short-blind", (7, 2000, 2000, 2000), 3, 1, 1),
        ("cap", (2000, 2000, 2000, 2000), 3, 200, 8),
    )
    for fixture, stacks, button, hand, level in fixtures:
        probes = [Probe(fixture) for _ in stacks] if fixture in (
            "short-hero", "short-blind", "below-blind-or-ante",
        ) else [
            Probe(fixture), *[(Jam() if fixture == "side-pots" else Caller()) for _ in stacks[1:]]
        ]
        result = play_hand(probes, stacks, button, (200, 400) if hand == 200 else (10, 20),
                           seed=20261550, hand_number=hand, blind_level=level, **options)
        engines[fixture] = {"starting_stacks": stacks, "final_stacks": result.final_stacks,
                            "moves": [asdict(move) for move in result.moves],
                            "problems": [asdict(p) for p in result.problems]}

    _, flop, river = warm_up_states()
    direct = {
        "constructed-call-only": replace(flop, min_raise_to=None, max_raise_to=None),
        "constructed-check-only": replace(river, min_raise_to=None, max_raise_to=None),
        "constructed-cap": replace(river, hand_number=200),
        **witnesses,
    }
    direct_actions = {label: asdict(assess(astra(), state, label)) for label, state in direct.items()}
    if not args.ante:
        required = {"call-only", "check-only", "multiple-live-all-ins", "hero-below-bb", "cap-hand"}
        assert required <= witnesses.keys(), required - witnesses.keys()
        assert restart is not None

    print(json.dumps({
        "kit": allin.__file__, "ante": args.ante,
        "engine_decisions": counts, "engine_results": engines,
        "direct_actions": direct_actions, "restart_harness_reply": restart,
        "continuous_restart_action": asdict(continuous_restart),
        "states": {label: state_to_json(state) for label, state in direct.items()},
        "faults": faults,
    }, indent=2))
    return int(bool(faults or any(result["problems"] for result in engines.values())))


if __name__ == "__main__":
    raise SystemExit(main())
