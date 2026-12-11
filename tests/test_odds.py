"""The odds calculator must agree with PokerKit, the kit and well-known hold'em odds."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np
from pokerkit import OmahaHoldemHand, ShortDeckHoldemHand, StandardHighHand

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "odds"
sys.path.insert(0, str(TOOLS))

import check_kit  # noqa: E402
from lookup import Odds  # noqa: E402
from odds import ORDERS, Evaluator, Game, Hands, build, combo_index, name, number  # noqa: E402


def cards(text):
    return np.array([[number(text[i : i + 2]) for i in range(0, len(text), 2)]])


class OddsTests(unittest.TestCase):
    def test_showdowns_match_pokerkit(self):
        games = [
            (Game(), StandardHighHand),
            (Game(hole=3), StandardHighHand),
            (Game(hole=4, use=(2,)), OmahaHoldemHand),
            (Game(ranks="6789TJQKA", order=ORDERS["short-deck"]), ShortDeckHoldemHand),
        ]
        for game, engine in games:
            with self.subTest(game=game):
                rng, value = np.random.default_rng(1), Evaluator(game)
                for _ in range(400):
                    deal = rng.permutation(game.deck())
                    board, rest = deal[:5], deal[5:]
                    hands = rest[: 2 * game.hole].reshape(2, game.hole)
                    ours = value(hands, board[None]).tolist()
                    text = "".join(name(c) for c in board)
                    a, b = (engine.from_game("".join(name(c) for c in h), text) for h in hands)
                    self.assertEqual((a > b) - (a < b), (ours[0] > ours[1]) - (ours[0] < ours[1]))

    def test_hands_that_need_all_three_hole_cards(self):
        value = Evaluator(Game(hole=3))
        label = lambda hole, board: Game().order.split()[value.category[value(cards(hole), cards(board))[0]]]
        self.assertEqual(label("7c7d7h", "KcKs2d3h9s"), "full-house")
        self.assertEqual(label("9sTsJs", "QsKs2h3d4c"), "straight-flush")

    def test_wild_cards_and_lowest_hand(self):
        value = Evaluator(Game(wild=("2",)))
        order = ["AsAh2c9d9h", "AsKs2cTs4s", "8c8d8h8s9c", "8s9s2cJsQs", "8c8d8h8s2c"]
        scores = [value(cards(h[:4]), cards(h[4:]))[0] for h in order]
        self.assertEqual(scores[2:], sorted(scores[2:]))
        self.assertLess(scores[1], scores[0])  # a flush loses to a full house
        low = Evaluator(Game(lowest=True))
        self.assertGreater(low(cards("7c5d"), cards("4h3s2c"))[0], low(cards("AcAd"), cards("4h3s2c"))[0])

    def test_lowest_hand_with_a_wild_card_may_break_a_flush(self):
        game = Game(wild=("2",), lowest=True)
        value = Evaluator(game)
        wild, plain = (value(cards(h), cards("3s4s5s"))[0] for h in ("As2c", "3c7d"))
        self.assertGreater(wild, plain)  # ace high with an off-suit seven beats a pair of threes

    def test_suits_only_count_as_equal_when_the_deck_says_so(self):
        def same(game):
            hands = Hands(game)
            a, b = (hands.group[combo_index(np.sort(cards(h)))][0] for h in ("AcKc", "AsKs"))
            return a == b
        self.assertTrue(same(Game()))
        self.assertTrue(same(Game(remove=("Qc", "Qs"))))
        self.assertFalse(same(Game(remove=("Qc",))))
        self.assertFalse(same(Game(wild=("Js",))))

    def test_both_jokers_in_view_are_not_dealt_again(self):
        result, _ = build(Game(jokers=2), deals=20_000, workers=2)
        with tempfile.TemporaryDirectory() as folder:
            np.savez_compressed(f"{folder}/odds.npz", **result)
            odds = Odds(f"{folder}/odds.npz")
        # four kings and the board's joker make five of a kind; only another joker could tie it
        self.assertEqual(odds.win_chance(("Ks", "joker-a"), ("Kd", "Kh", "joker-b", "3c", "4d"), 5), 1.0)

    def test_known_holdem_odds_repeat_and_load(self):
        result, _ = build(Game(), deals=40_000, seed=3, workers=2)
        again, _ = build(Game(), deals=40_000, seed=3, workers=1)
        for key in result:
            self.assertTrue(np.array_equal(result[key], again[key]), key)
        with tempfile.TemporaryDirectory() as folder:
            np.savez_compressed(f"{folder}/odds.npz", **result)
            odds = Odds(f"{folder}/odds.npz", samples=2000)
            with self.assertRaisesRegex(RuntimeError, "not the odds file"):
                Odds(f"{folder}/odds.npz", sha256="0" * 64)
        for hole, known in ((("As", "Ah"), 0.852), (("Ks", "As"), 0.670), (("2c", "7d"), 0.346)):
            self.assertAlmostEqual(odds.versus(hole, 1.0), known, delta=0.015)
        self.assertEqual(odds.place(("Ah", "As")), 0)
        self.assertLess(odds.percent(("Ks", "Kd")), 0.02)
        self.assertEqual(odds.win_chance(("As", "Ks"), ("Qs", "Js", "Ts"), 3, 0.3), 1.0)
        self.assertAlmostEqual(odds.win_chance(("2c", "3d"), ("As", "Ks", "Qs", "Js", "Ts"), 2), 1 / 3, delta=0.001)

        # on the river, every hand in the range can be counted exactly
        hole, board, value = ("Jc", "Jd"), ("9s", "8s", "4h", "2d", "Kc"), Evaluator(Game())
        shown = {number(c) for c in hole + board}
        for width in (0.04, 0.13, 0.3):
            top = [h for h in odds.ranked[: int(len(odds.ranked) * width)].tolist() if not shown & set(h)]
            theirs = value(np.array(top), cards("".join(board)))
            mine = value(cards("".join(hole)), cards("".join(board)))[0]
            exact = ((mine > theirs) + 0.5 * (mine == theirs)).mean()
            self.assertAlmostEqual(odds.win_chance(hole, board, 1, width), exact, delta=0.04)

        # a range of only aces must not include kings, and a range that cuts AQs must treat suits alike
        self.assertEqual(odds.win_chance(("9c", "9d"), ("Kc", "9s", "4h", "2d", "6s"), 1, 6 / 1326), 1.0)
        place = odds.place(("As", "Qs"))
        start = int(odds.ends[place - 1])
        drawn = odds.holdings(np.random.default_rng(0).random(200_000), (start + 2) / 1326)
        cut = drawn[(odds.group[combo_index(np.sort(drawn, 1))] == place)]
        share = np.unique(cut[:, 0] & 3, return_counts=True)[1] / len(drawn)
        self.assertEqual(len(share), 4)
        self.assertTrue(np.allclose(share, 2 / (start + 2) / 4, atol=0.003), share)

    def check_kit(self, *rules):
        return subprocess.run([sys.executable, str(TOOLS / "check_kit.py"), "--hands", "100", *rules],
                              capture_output=True, text=True, timeout=120)

    def test_kit_check_accepts_the_right_rules_and_rejects_wrong_ones(self):
        right = self.check_kit()
        self.assertEqual(right.returncode, 0, right.stderr)
        self.assertIn("PASSED", right.stdout)
        swapped = ORDERS["standard"].replace("quads straight-flush", "straight-flush quads")
        for wrong in (["--hole", "3"], ["--remove", "2c"], ["--use", "2"], ["--lowest"], ["--order", swapped]):
            with self.subTest(rules=wrong):
                self.assertEqual(self.check_kit(*wrong).returncode, 1)

    def check_pretend_kit(self, game, *rules, shuffled=None, tip=0, rake=0):
        """Run the check on a stand-in for a released kit that plays ``game``. Returns (exit code, output).

        ``shuffled`` is the game whose deck the kit shuffles, if it drops cards only when dealing. ``tip``
        is what one tied winner takes from another, and ``rake`` is what the house keeps from each pot."""
        value = Evaluator(game)

        def shuffled_deck(seed):
            deck = [name(c) for c in (shuffled or game).deck().tolist()]
            random.Random(seed).shuffle(deck)
            return deck

        def play_hand(bots, stacks, button, blinds, seed):
            deck, kept = check_kit.engine.shuffled_deck(seed), {name(c) for c in game.deck().tolist()}
            deck = [c for c in deck if c in kept]
            hole = [tuple(deck[i :: len(bots)][: game.hole]) for i in range(len(bots))]
            board = tuple(deck[len(bots) * game.hole :][: game.board])
            at = np.array(check_kit.numbers([c for h in hole for c in h] + list(board)))
            values = value(at[: -game.board].reshape(len(bots), game.hole), at[None, -game.board :])
            won = values == values.max()
            share = sum(stacks) // len(stacks) // 100
            pot = share * len(stacks)
            final = [s - share + (pot // int(won.sum()) if w else 0) for s, w in zip(stacks, won)]
            if won.sum() == 2:
                first, second = np.flatnonzero(won)
                final[first], final[second] = final[first] + tip, final[second] - tip
            final[int(np.argmax(won))] -= rake
            return SimpleNamespace(hole_cards=hole, board=board, final_stacks=final)

        out, code = io.StringIO(), 0
        with mock.patch.multiple(check_kit.engine, shuffled_deck=shuffled_deck, play_hand=play_hand), \
                mock.patch.object(sys, "argv", ["check_kit.py", "--hands", "400", *rules]), \
                redirect_stdout(out), redirect_stderr(out):
            try:
                check_kit.main()
            except SystemExit as stop:
                code = stop.code
        return (code, out.getvalue()) if isinstance(code, int) else (1, out.getvalue() + code)

    def test_kit_check_counts_jokers(self):
        for kit, rules, expected in ((2, 2, 0), (2, 1, 1), (1, 2, 1), (1, 1, 0), (1, 0, 1)):
            with self.subTest(kit=kit, rules=rules):
                code, said = self.check_pretend_kit(Game(jokers=kit), "--jokers", str(rules))
                self.assertEqual(code, expected, said)

    def test_kit_check_notices_whether_an_ace_can_be_low(self):
        """The trap in Friday's practice: with an ace always high, A-2-3-4-5 is ace high, not a straight."""
        self.assertEqual(self.check_pretend_kit(Game(ace_high=True), "--ace-high")[0], 0)
        self.assertEqual(self.check_pretend_kit(Game(ace_high=True))[0], 1)
        low = Evaluator(Game(lowest=True, ace_high=True))
        hands = [low(cards("As2c"), cards(b))[0] for b in ("3d4s5h", "3d4s6h")] + [low(cards("7s5c"), cards("4d3s2h"))[0]]
        self.assertEqual(hands[2], low.table.max())
        self.assertGreater(hands[0], hands[1])  # A-5-4-3-2 is the lowest ace-high hand

    def test_kit_check_uses_the_cards_that_are_dealt(self):
        dealt = Game(remove=("2c",))
        self.assertEqual(self.check_pretend_kit(dealt, shuffled=Game())[0], 1)
        code, said = self.check_pretend_kit(dealt, "--remove", "2c", shuffled=Game())
        self.assertEqual(code, 0, said)

    def test_kit_check_notices_uneven_shares_of_a_split_pot(self):
        for tip in (1, 2, 10):
            self.assertEqual(self.check_pretend_kit(Game(), tip=tip)[0], 1)

    def test_kit_check_notices_missing_chips(self):
        self.assertEqual(self.check_pretend_kit(Game(), rake=1)[0], 1)

    def test_kit_check_notices_a_split_pot_decided_by_suit(self):
        """The pinned kit, changed so that tied five-high straights are decided by suit."""
        value, real, changed = Evaluator(Game()), check_kit.engine.play_hand, []
        wheel = value(cards("As2c"), cards("3d4s5h"))[0]

        def play_hand(*args, **kwargs):
            hand = real(*args, **kwargs)
            values = value(cards("".join(c for h in hand.hole_cards for c in h)).reshape(-1, 2),
                           cards("".join(hand.board)))
            won = np.flatnonzero(values == values.max())
            if values.max() != wheel or len(won) < 2 or len(won) == len(values):
                return hand
            changed.append(hand)
            best = max(won, key=lambda i: max(c[1] for c in hand.hole_cards[i]))
            final = [min(hand.final_stacks)] * len(values)
            final[best] += sum(hand.final_stacks) - sum(final)
            return replace(hand, final_stacks=tuple(final))

        out = io.StringIO()
        with mock.patch.object(check_kit.engine, "play_hand", play_hand), redirect_stdout(out), \
                mock.patch.object(sys, "argv", ["check_kit.py"]), self.assertRaisesRegex(SystemExit, "FAILED"):
            check_kit.main()
        self.assertTrue(changed)

    def test_kit_check_does_not_reject_rules_it_cannot_fully_compare(self):
        code, said = self.check_pretend_kit(Game(board=3), "--board", "3")
        self.assertEqual(code, 3, said)  # quads need a pair on the board, which rules out a straight flush
        self.assertIn("straight-flush over quads never met", said)
        unused = "high pair two-pair trips straight flush full-house quads five-kind straight-flush"
        self.assertEqual(self.check_pretend_kit(Game(), "--order", unused)[0], 0)

    def test_kit_check_compares_winning_hands_when_the_lowest_wins(self):
        low = Game(lowest=True, board=3)
        code, said = self.check_pretend_kit(low, "--lowest", "--board", "3")
        self.assertEqual(code, 3, said)
        self.assertNotIn("pair", said.split("NOT PROVEN")[1])
        swapped = ORDERS["standard"].replace("pair two-pair", "two-pair pair")
        self.assertEqual(self.check_pretend_kit(low, "--lowest", "--board", "3", "--order", swapped)[0], 1)


if __name__ == "__main__":
    unittest.main()
