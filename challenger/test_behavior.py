import unittest
from dataclasses import replace
from unittest.mock import patch

from allin.bot import Action
from allin.hand import play_hand
from pokerkit import Card, Deck

from challenger.entry import bot


def scripted_hand(stacks, holes, board, policies, button=0):
    class Player:
        def __init__(self, policy):
            self.policy = policy

        def act(self, state):
            return self.policy(state)

    order = [(button + i) % len(stacks) for i in range(1, len(stacks) + 1)]
    cards = [card for round_ in zip(*(holes[i].split() for i in order), strict=True)
             for card in round_]
    flop1, flop2, flop3, turn, river = board.split()
    fixed = list(Card.parse(*cards, flop1, flop2, flop3, turn, river))
    rest = [card for card in Deck.STANDARD if card not in fixed]
    deck = fixed[:-5] + [rest[0], *fixed[-5:-2], rest[1], fixed[-2], rest[2], fixed[-1], *rest[3:]]
    with patch("allin.hand.shuffled_deck", return_value=deck):
        return play_hand([Player(p) for p in policies], stacks, button, (200, 400), 0, blind_level=8)


class CoveredCallTests(unittest.TestCase):
    def test_heads_up_cover_returns_overhang_and_crosses_pair_cutoff(self):
        seen = []

        def hero(state):
            if state.street == "flop":
                seen.append(state)
            return Action.call()

        def opponent(state):
            return Action.raise_to(1600) if state.street == "flop" else Action.call()

        hand = scripted_hand((600, 3400), ("As 2d", "Kc Jc"), "2c 9h Qd 4s 6h", (hero, opponent))
        self.assertEqual(hand.problems, ())
        self.assertEqual(hand.final_stacks, (1200, 2800))
        state, = seen
        self.assertEqual((state.pot, state.to_call), (2400, 200))
        self.assertEqual(bot._covered_call_pot(state, [1]), hand.final_stacks[0])
        self.assertEqual(bot.ChallengerBot().act(state), Action.fold())

    def test_multiway_collected_layers_and_dead_blind_are_eligible_not_new_side_pot(self):
        seen = []

        def hero(state):
            if state.street == "flop":
                seen.append(state)
                return bot.ChallengerBot().act(state)
            return Action.call()

        def bettor(state):
            if state.street == "flop" and not state.to_call:
                return Action.raise_to(400)
            return Action.call()

        def raiser(state):
            return Action.raise_to(1000) if state.street == "flop" else Action.call()

        hand = scripted_hand(
            (600, 3390, 3760, 250, 2000), ("As 2d", "5c 3c", "Kc Jc", "Ac Td", "8d 7d"),
            "2c 9h Qd 4s 6h", (hero, lambda _: Action.fold(), bettor, lambda _: Action.call(), raiser),
        )
        self.assertEqual(hand.problems, ())
        self.assertEqual(hand.final_stacks, (2250, 3190, 3960, 0, 600))
        state, = seen
        self.assertEqual((state.pot, state.to_call, state.in_hand), (3050, 200, (True, False, True, True, True)))
        self.assertEqual(bot._covered_call_pot(state, [2, 3, 4]), hand.final_stacks[0])

    def test_inconsistent_covered_call_does_not_use_untrusted_price(self):
        seen = []

        def hero(state):
            if state.street == "flop":
                seen.append(state)
            return Action.call()

        scripted_hand(
            (600, 3400), ("As 2d", "Kc Jc"), "2c 9h Qd 4s 6h",
            (hero, lambda s: Action.raise_to(1600) if s.street == "flop" else Action.call()),
        )
        state, = seen
        unsupported = replace(state, pot=1200, stacks=(200, 2600))
        self.assertIsNone(bot._covered_call_pot(unsupported, [1]))
        self.assertEqual(bot.ChallengerBot().act(unsupported), Action.fold())


class RiverStraightTests(unittest.TestCase):
    def assert_river_action(self, board, hero_hole, opponent_hole, action, showdown_stacks):
        seen = []

        def hero(state):
            if state.street == "river":
                seen.append(state)
            return Action.call()

        hand = scripted_hand(
            (2000, 2000), (hero_hole, opponent_hole), board,
            (hero, lambda s: Action.raise_to(1600) if s.street == "river" else Action.call()),
        )
        self.assertEqual(hand.problems, ())
        self.assertEqual(hand.final_stacks, showdown_stacks)
        state, = seen
        self.assertEqual((state.hole_cards, state.board, state.to_call),
                         (tuple(hero_hole.split()), tuple(board.split()), 1600))
        self.assertEqual(bot.ChallengerBot().act(state), action)

    def test_ace_improves_king_high_board_to_unbeatable_straight(self):
        self.assert_river_action("9c Th Js Qd Kc", "As 2d", "Ts 7d", Action.call(), (4000, 0))

    def test_board_only_tie_is_not_confused_with_an_improvement(self):
        self.assert_river_action("9c Th Js Qd Kc", "8s 2d", "7s 3d", Action.fold(), (2000, 2000))

    def test_improved_straight_that_can_lose_to_higher_straight_or_flush(self):
        for board, hero, opponent in (
            ("8c 9h Ts Jd Qc", "Ks 2d", "As Kh"),
            ("9c Tc Jc Qd Kh", "As 2d", "3c 7c"),
        ):
            with self.subTest(board=board):
                self.assert_river_action(board, hero, opponent, Action.fold(), (0, 4000))


class PostedBlindTests(unittest.TestCase):
    def test_effective_depth_counts_big_blind_and_limp_once_each(self):
        for limper, hero, target in ((3600, 3600, 800), (3600, 3200, 3200), (3200, 3600, 3200)):
            with self.subTest(limper=limper, hero=hero):
                seen = []

                def big_blind(state):
                    if state.street == "preflop" and not seen:
                        seen.append(state)
                        return bot.ChallengerBot().act(state)
                    return Action.call()

                hand = scripted_hand(
                    (limper, 7600 - limper - hero, hero, 400),
                    ("Jc Td", "5c 3c", "As Kh", "8d 7d"), "2c 9h Qd 4s 6h",
                    (lambda _: Action.call(), lambda _: Action.fold(),
                     big_blind, lambda _: Action.fold()),
                )
                self.assertEqual(hand.problems, ())
                state, = seen
                self.assertEqual((state.bets[0], state.bets[2], state.stacks[0], state.stacks[2]),
                                 (400, 400, limper - 400, hero - 400))
                self.assertEqual(next(move.action for move in hand.moves if move.seat == 2),
                                 Action.raise_to(target))
