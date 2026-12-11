import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from allin.bot import Action
from allin.cards import category
from allin.hand import legalise
from allin.harness import warm_up_states
from allin.house import CallingStation, RandomBot, TightAggressive
from allin.loading import load_bot_class
from allin.table import EVENT_STRUCTURE, play_table

from challenger.entry import bot


ROOT = Path(__file__).resolve().parents[1]
STARTER = load_bot_class(ROOT / "vendor/all-in-kit/examples/starter_bot.py")


class ChallengerTests(unittest.TestCase):
    def setUp(self):
        self.bot = bot.ChallengerBot()
        self.preflop, self.flop, self.river = warm_up_states()

    def test_config_matches_event_structure(self):
        structure = EVENT_STRUCTURE
        self.assertEqual(
            self.bot._profile,
            ("table_points", structure.max_hands, structure.starting_stack, structure.blind_levels),
        )

    def test_preflop_raise_is_a_legal_street_total(self):
        action = self.bot.act(self.preflop)
        self.assertEqual(action, Action.raise_to(3 * self.preflop.big_blind))
        self.assertEqual(legalise(action, self.preflop), (action, None))
        short = replace(self.preflop, max_raise_to=45)
        self.assertEqual(self.bot.act(short), Action.raise_to(45))

    def test_postflop_values_top_pair_but_not_board_only_pair(self):
        action = self.bot.act(self.river)
        self.assertEqual(action, Action.raise_to(self.river.pot // 3))
        self.assertEqual(legalise(action, self.river), (action, None))
        board_pair = replace(self.flop, board=("7c", "7h", "2d"))
        self.assertEqual(self.bot.act(board_pair), Action.fold())
        self.assertEqual(self.bot.act(replace(self.river, min_raise_to=None, max_raise_to=None)), Action.check())

    def test_fast_category_matches_pinned_kit_edges(self):
        for cards in (
            "As 2s 3s 4s 5s Kd Kc", "As Ks Qs Js Ts Th Td",
            "As 2d 3c 4s 5h Qd Tc", "As Ks Qs Js 8s Tc 9d",
            "As Ac Ad Ah Kc Kd Kh", "As Ac Ad Kc Kd Kh 2s",
            "As Ac Ad Kc Kd 2s", "As Ac Kc Kd 2s 2h", "Ac 6d Kh",
        ):
            hand = tuple(cards.split())
            with self.subTest(hand=hand):
                self.assertEqual(bot._category(hand), category(hand))

    def test_strategy_exception_uses_starter_rule_on_each_street(self):
        with patch.object(self.bot, "_decide", side_effect=RuntimeError("fault")):
            for state in (self.preflop, self.flop, self.river):
                with self.subTest(street=state.street):
                    self.assertEqual(self.bot.act(state), STARTER().act(state))

    def test_invalid_action_uses_starter_rule(self):
        for invalid in (Action.check(), Action.raise_to(self.preflop.max_raise_to + 1), None):
            with self.subTest(action=invalid), patch.object(self.bot, "_decide", return_value=invalid):
                self.assertEqual(self.bot.act(self.preflop), STARTER().act(self.preflop))

    def test_unavailable_profile_and_unsupported_state_use_starter_rule(self):
        with patch.object(bot, "_load_profile", side_effect=OSError):
            self.assertEqual(bot.ChallengerBot().act(self.preflop), STARTER().act(self.preflop))
        beyond_cap = replace(self.preflop, hand_number=EVENT_STRUCTURE.max_hands + 1)
        self.assertEqual(self.bot.act(beyond_cap), STARTER().act(beyond_cap))

    def test_starter_failure_still_returns_check_or_fold(self):
        with patch.object(self.bot, "_decide", side_effect=RuntimeError), patch.object(
            bot, "_starter", side_effect=RuntimeError
        ):
            self.assertEqual(self.bot.act(self.preflop), Action.fold())
            self.assertEqual(self.bot.act(self.river), Action.check())

    def test_real_table_uses_primary_path_without_invalid_actions(self):
        with patch.object(bot, "_starter", wraps=bot._starter) as fallback:
            table = play_table(
                [self.bot, TightAggressive(), TightAggressive(),
                 CallingStation(), CallingStation(), RandomBot(20261211)],
                seed=20261211,
            )
        fallback.assert_not_called()
        for hand in table.hands:
            self.assertFalse(any(problem.seat == 0 for problem in hand.problems))
