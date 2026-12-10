"""Check rules given to `odds.py` against showdowns played by the installed kit.

Every player calls to the river with equal chips, so whoever gains chips won. Use the same flags as
the build. Besides ordinary deals, it arranges the deck so that rare hands, such as quads and straight
flushes, meet each other. A mismatch means the rules are wrong and the odds must not be used. A pass
means the kit agreed on every deal tried.

    python tools/odds/check_kit.py --hole 3
"""

from __future__ import annotations

import argparse
import sys

import allin
import allin.hand as engine
import numpy as np
from allin.bot import Action, Bot

from odds import JOKER, NORMAL, Evaluator, add_rules, name, numbers, rules

PLAYERS, CHIPS = 6, 10_000


class Caller(Bot):
    def act(self, state):
        return Action.call()


def play(seed, deck=None):
    """One hand called down by everyone, from ``deck`` if given."""
    original = engine.shuffled_deck
    if deck is not None:
        engine.shuffled_deck = lambda _: list(deck)
    try:
        return engine.play_hand([Caller() for _ in range(PLAYERS)], [CHIPS] * PLAYERS, 0, (10, 20), seed=seed)
    finally:
        engine.shuffled_deck = original


def label(card):
    """How the kit writes a card, however the engine stores it."""
    return repr(card) if not isinstance(card, str) else card


def rare(value, game, count):
    """Decks that bring rare hands together: every neighbouring pair of hand types that can meet,
    then deals from a few ranks."""
    normal = engine.shuffled_deck(0)
    labels = [label(c) for c in normal]
    first = play(0, normal)
    spots = [labels.index(c) for c in [*(c for h in first.hole_cards for c in h), *first.board]]
    code = np.array(numbers(labels))
    rank = np.where(code >= JOKER, -1, code >> 2)
    ranks = np.unique(rank[rank >= 0])
    rng = np.random.default_rng(1)
    tries = 60_000
    few = len(spots) // 4 + rng.integers(1, 4, tries)
    start = rng.integers(0, len(ranks), tries)
    place = np.searchsorted(ranks, np.maximum(rank, 0))
    far = (place - start[:, None]) % len(ranks) >= few[:, None]
    far &= rank >= 0
    dealt = rng.permuted((far + rng.random((tries, len(normal)))).argsort(1)[:, : len(spots)], axis=1)
    cards = code[dealt]
    hole = cards[:, : -game.board].reshape(tries, PLAYERS, game.hole)
    kinds = value.category[value(hole, cards[:, None, -game.board :])]
    best = kinds.max(1)
    second = np.where(kinds < best[:, None], kinds, -1).max(1)
    chosen = [np.flatnonzero((best == b) & (second == b - 1))[:25] for b in range(1, 10)]
    picked = np.unique(np.concatenate([*chosen, np.arange(count)]))
    for row in dealt[picked]:
        deck, rest = [None] * len(normal), [normal[i] for i in sorted(set(range(len(normal))) - set(row.tolist()))]
        for spot, card in zip(spots, row.tolist()):
            deck[spot] = normal[card]
        yield [c if c is not None else rest.pop() for c in deck]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_rules(parser)
    parser.add_argument("--hands", type=int, default=1000)
    args = parser.parse_args()
    game = rules(args)
    value = Evaluator(game)
    order = game.order.split()
    print("Kit:", allin.__file__)
    first = play(0)
    dealt = sorted({len(h) for h in first.hole_cards})
    if dealt != [game.hole] or len(first.board) != game.board:
        sys.exit(f"STOP: the kit dealt {dealt} hole cards and {len(first.board)} board cards, "
                 f"but the rules say {game.hole} and {game.board}.")

    problems = []
    hands = [play(seed) for seed in range(args.hands)]
    try:
        hands += [play(0, deck) for deck in rare(value, game, args.hands // 4)]
    except Exception as error:  # the released kit may deal differently
        problems.append(f"rare hands were NOT tested, because the kit's deck couldn't be arranged ({error!r})")
    wrong, seen, met, made = [], set(), set(), set()
    for hand in hands:
        cards = [c for h in hand.hole_cards for c in h] + list(hand.board)
        seen.update(c if c in NORMAL else "**" for c in cards)
        at = np.array(numbers(cards))
        values = value(at[: -game.board].reshape(PLAYERS, game.hole), at[None, -game.board :])
        gains = np.array(hand.final_stacks) - CHIPS
        # a split pot can leave a few odd chips, so compare against the losers' equal loss
        won = gains > gains.min() + 5 if gains.max() - gains.min() > 5 else np.ones(PLAYERS, bool)
        if not np.array_equal(won, values == values.max()):
            wrong.append((hand.hole_cards, hand.board, hand.final_stacks, values.tolist()))
        kinds = {int(c) for c in value.category[values]}
        made |= kinds
        met.update((low, max(kinds)) for low in kinds if low < max(kinds))
    print(f"Winners agree on {len(hands) - len(wrong)} of {len(hands)} showdowns.")
    for hole, board, stacks, values in wrong[:3]:
        print("  board", *board)
        for h, c, v in zip(hole, stacks, values):
            print("   ", *h, " ended with", c, f" we say {order[value.category[v]]} ({v})")

    deck = {name(c) for c in game.deck().tolist()}
    if wrong:
        problems.append("the kit paid different winners")
    if seen != deck:
        problems.append(f"the deck differs: only in the kit {sorted(seen - deck)}, only in the rules {sorted(deck - seen)}")
    ranked = sorted(made)
    untested = [f"{order[b]} over {order[a]}" for a, b in zip(ranked, ranked[1:]) if (a, b) not in met and (b, a) not in met]
    if untested:
        problems.append("these never met, so check them by hand: " + ", ".join(untested))
    never = [c for i, c in enumerate(order) if i not in made and (c != "five-kind" or game.wild or game.jokers)]
    if never:
        problems.append("never dealt, so check them by hand: " + ", ".join(never))
    if problems:
        sys.exit("FAILED: do not use odds built with these rules yet.\n  - " + "\n  - ".join(problems))
    print("PASSED: the kit agreed on every deal, including each neighbouring pair of hand types.")


if __name__ == "__main__":
    main()
