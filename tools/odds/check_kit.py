"""Check rules given to `odds.py` against showdowns played by the installed kit.

Every player calls to the river with equal chips, so whoever gains chips won. Use the same flags as
the build. Any mismatch means the rules are wrong and the odds must not be used.

    python tools/odds/check_kit.py --hole 3
"""

from __future__ import annotations

import argparse
import sys

import numpy as np
from allin.bot import Action, Bot
from allin.hand import play_hand
import allin

from odds import Evaluator, add_rules, name, number, rules


class Caller(Bot):
    def act(self, state):
        return Action.call()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_rules(parser)
    parser.add_argument("--hands", type=int, default=2000)
    args = parser.parse_args()
    game = rules(args)
    value, deck = Evaluator(game), {name(c) for c in game.deck().tolist()}
    print("Kit:", allin.__file__)
    wrong, seen = [], set()
    for seed in range(args.hands):
        hand = play_hand([Caller() for _ in range(6)], [10_000] * 6, seed % 6, (10, 20), seed=seed)
        dealt = {len(h) for h in hand.hole_cards}
        if dealt != {game.hole} or len(hand.board) != game.board:
            sys.exit(f"STOP: the kit dealt {sorted(dealt)} hole cards and {len(hand.board)} board cards, "
                     f"but the rules say {game.hole} and {game.board}.")
        seen.update(hand.board, *hand.hole_cards)
        cards = np.array([[number(c) for c in h] for h in hand.hole_cards])
        values = value(cards, np.array([[number(c) for c in hand.board]]))
        gains = np.array(hand.final_stacks) - 10_000
        # a split pot can leave a few odd chips, so compare against the losers' equal loss
        won = gains > gains.min() + 5 if gains.max() - gains.min() > 5 else np.ones(6, bool)
        if not np.array_equal(won, values == values.max()):
            wrong.append((hand.hole_cards, hand.board, hand.final_stacks, values.tolist()))
    print(f"Winners agree on {args.hands - len(wrong)} of {args.hands} showdowns.")
    if seen != deck:
        print("STOP: deck differs. Only in the kit:", sorted(seen - deck), "Only in the rules:", sorted(deck - seen))
    for hole, board, stacks, values in wrong[:3]:
        print("  board", *board)
        for h, c, v in zip(hole, stacks, values):
            print("   ", *h, " ended with", c, " our value", v)
    if wrong or seen != deck:
        sys.exit("FAILED: do not use odds built with these rules.")
    print("PASSED")


if __name__ == "__main__":
    main()
