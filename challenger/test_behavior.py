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
