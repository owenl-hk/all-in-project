from dataclasses import replace
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from allin.bot import Action
from allin.hand import ADJUSTED, INVALID, legalise
from allin.harness import warm_up_states
from allin.loading import load_bot_class
from allin.protocol import (
    BotRaised,
    MAX_REPLY_BYTES,
    NotAnAction,
    ProtocolError,
    decode,
    encode,
    parse_decision,
    state_from_json,
    state_to_json,
)

STARTER = Path(__file__).resolve().parents[1] / "vendor/all-in-kit/examples/starter_bot.py"
PREFLOP, FLOP, RIVER = warm_up_states()


class StarterActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bot_class = load_bot_class(STARTER)

    def test_starter_actions_are_accepted(self):
        cases = (
            ("minimum raise", replace(PREFLOP, hole_cards=("As", "Ad")), Action.raise_to(40)),
            ("no raising", replace(PREFLOP, hole_cards=("As", "Ad"),
                                  min_raise_to=None, max_raise_to=None), Action.call()),
            ("short all-in", replace(PREFLOP, hole_cards=("As", "Ad"), min_raise_to=30,
                                    max_raise_to=30, stacks=(2000, 1990, 1980, 30, 2000, 2000)),
             Action.raise_to(30)),
            ("weak hand facing a bet", replace(PREFLOP, hole_cards=("7d", "2c")), Action.fold()),
            ("flop bet exceeds calling threshold", FLOP, Action.fold()),
            ("free check", replace(RIVER, hole_cards=("3c", "8h")), Action.check()),
            ("free call normalises to check", RIVER, Action.check()),
        )
        for label, state, expected in cases:
            with self.subTest(case=label):
                self.assertEqual(legalise(self.bot_class().act(state), state), (expected, None))


class LegalActionTests(unittest.TestCase):
    def test_action_and_adjustment(self):
        cannot_raise = replace(PREFLOP, min_raise_to=None, max_raise_to=None)
        cases = (
            (PREFLOP, Action.call(), Action.call(), None),
            (PREFLOP, Action.fold(), Action.fold(), None),
            (PREFLOP, Action.check(), Action.fold(), INVALID),
            (RIVER, Action.check(), Action.check(), None),
            (RIVER, Action.call(), Action.check(), None),
            (RIVER, Action.fold(), Action.check(), ADJUSTED),
            (PREFLOP, Action.raise_to(39), Action.raise_to(40), ADJUSTED),
            (PREFLOP, Action.raise_to(40), Action.raise_to(40), None),
            (PREFLOP, Action.raise_to(80.9), Action.raise_to(80), ADJUSTED),
            (PREFLOP, Action.raise_to(2000), Action.raise_to(2000), None),
            (PREFLOP, Action.raise_to(2001), Action.raise_to(2000), ADJUSTED),
            (cannot_raise, Action.raise_to(40), Action.call(), ADJUSTED),
            (replace(cannot_raise, to_call=0), Action.raise_to(40), Action.check(), ADJUSTED),
        )
        for state, reply, expected, kind in cases:
            with self.subTest(reply=reply, to_call=state.to_call, minimum=state.min_raise_to):
                action, problem = legalise(reply, state)
                self.assertEqual(action, expected)
                self.assertEqual(problem[0] if problem else None, kind)

    def test_malformed_actions_give_up(self):
        for reply in (None, {"kind": "check"}, "fold", Action("unknown"),
                      Action.raise_to("40"), Action.raise_to(float("nan")),
                      Action.raise_to(float("inf"))):
            for state, expected in ((PREFLOP, Action.fold()), (RIVER, Action.check())):
                with self.subTest(reply=reply, to_call=state.to_call):
                    action, problem = legalise(reply, state)
                    self.assertEqual(action, expected)
                    self.assertIsNotNone(problem)
                    self.assertEqual(problem[0], INVALID)


class HarnessProtocolTests(unittest.TestCase):
    def test_game_state_wire_round_trip(self):
        for state in (PREFLOP, FLOP, RIVER):
            with self.subTest(street=state.street):
                self.assertEqual(state_from_json(decode(encode(state_to_json(state)), 4096)), state)

    def test_bad_json_is_rejected(self):
        for line in (b"not JSON\n", b"[]\n", b'{"amount":NaN}\n', b"\xff\n",
                     b" " * MAX_REPLY_BYTES + b"\n"):
            with self.subTest(line=line[:40]), self.assertRaises(ProtocolError):
                decode(line)

    def test_bad_reply_shapes(self):
        for message in ({"id": 1}, {"kind": "raise", "amount": True},
                        {"kind": "raise", "amount": [40]}, {"kind": "x" * 21, "amount": 0}):
            with self.subTest(message=message):
                self.assertIsInstance(parse_decision(message), NotAnAction)

    def test_process_keeps_prints_out_of_protocol_and_reports_bad_returns(self):
        source = """\
from allin.bot import Action, Bot

class FixtureBot(Bot):
    def act(self, state):
        print("bot log")
        if state.street == "preflop":
            return Action.raise_to(40)
        if state.street == "flop":
            return {"kind": "call", "amount": 0}
        raise ValueError("decision failed")
"""
        states = (PREFLOP, FLOP, RIVER)
        requests = [{"type": "start", "seed": 1}] + [
            {"type": "act", "id": i, "state": state_to_json(state)}
            for i, state in enumerate(states, start=1)
        ]
        with TemporaryDirectory() as tmp:
            bot_file = Path(tmp) / "fixture.py"
            bot_file.write_text(source, encoding="utf-8")
            child = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "allin.harness", str(bot_file)],
                input=b"".join(map(encode, requests)),
                capture_output=True,
                timeout=10,
            )
        self.assertEqual(child.returncode, 0, child.stderr.decode())
        ready, *replies = map(decode, child.stdout.splitlines(keepends=True))
        self.assertEqual(ready, {"type": "ready"})
        self.assertEqual([reply["id"] for reply in replies], [1, 2, 3])
        good, bad, error = map(parse_decision, replies)
        self.assertEqual(good, Action.raise_to(40))
        self.assertIsInstance(bad, NotAnAction)
        self.assertEqual(legalise(bad, FLOP)[0], Action.fold())
        self.assertIsInstance(error, BotRaised)
        self.assertIn("ValueError: decision failed", error.traceback)
        self.assertIn(b"bot log", child.stderr)
