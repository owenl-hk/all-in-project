"""Check rules given to `odds.py` against showdowns played by the installed kit.

Every player calls to the river with equal chips, so whoever gains chips won. Use the same flags as
the build. Besides ordinary deals, it arranges the deck so that rare hands, such as quads and straight
flushes, meet each other and split pots. A pass means the kit agreed on every deal tried, not that every
possible rule was tried.

    python tools/odds/check_kit.py --hole 3

Exit 0 is PASSED. Exit 1 is FAILED: the rules are wrong, so don't use the odds. Exit 3 is NOT PROVEN: the
kit agreed, but some hand types were never compared, usually because they can't meet in that game.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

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


def plain(card):
    """A card's label, with anything that isn't a normal card counted as a joker."""
    return label(card) if label(card) in NORMAL else "**"


def strength(value, game, values):
    """The hand type of each value, numbered so that the type that wins has the higher number."""
    kinds = value.category[values].astype(int)
    return len(game.order.split()) - 1 - kinds if game.lowest else kinds


def spread(deals, by, count=20):
    """Up to ``count`` of these deals, covering as many different values of ``by`` as possible."""
    first = np.unique(by[deals], return_index=True)[1]
    return deals[first[np.linspace(0, len(first) - 1, min(count, len(first))).astype(int)]]


def rare(value, game, count):
    """Decks that bring rare hands together: every neighbouring pair of hand types that can meet, split
    pots and close calls within each type, then deals from a few ranks."""
    normal = engine.shuffled_deck(0)
    labels = [label(c) for c in normal]
    first = play(0, normal)
    spots = []
    for card in [*(c for h in first.hole_cards for c in h), *first.board]:
        spots.append(next(i for i, c in enumerate(labels) if c == card and i not in spots))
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
    values = value(hole, cards[:, None, -game.board :])
    kinds = strength(value, game, values)
    best, top = kinds.max(1), values.max(1)
    second = np.where(kinds < best[:, None], kinds, -1).max(1)
    loser = np.where((values < top[:, None]) & (kinds == best[:, None]), values, -1).max(1)
    split = ((values == top[:, None]).sum(1) > 1) & (values < top[:, None]).any(1)
    ladder = np.unique(kinds)  # the hand types this game can make, weakest first
    chosen = [np.flatnonzero((best == b) & (second == a))[:25] for a, b in zip(ladder, ladder[1:])]
    for kind in ladder:
        chosen += [np.flatnonzero((kinds == kind).any(1))[:5],
                   spread(np.flatnonzero(split & (best == kind)), top),
                   spread(np.flatnonzero((loser >= 0) & (best == kind)), loser)]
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
    order = game.order.split()[:: -1 if game.lowest else 1]  # weakest at showdown first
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
    wrong, seen, met, made, shared = [], set(), set(), set(), set()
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
        kinds = strength(value, game, values).tolist()
        made.update(kinds)
        met.update((low, max(kinds)) for low in kinds if low < max(kinds))
        if 1 < (values == values.max()).sum() < PLAYERS:
            shared.add(max(kinds))
    print(f"Winners agree on {len(hands) - len(wrong)} of {len(hands)} showdowns.")
    for hole, board, stacks, values in wrong[:3]:
        print("  board", *board)
        for h, c, v in zip(hole, stacks, values):
            print("   ", *h, " ended with", c, f" we say {order[strength(value, game, v)]} ({v})")
    print("Split pots compared for:", ", ".join(order[k] for k in sorted(shared)) or "none")

    if wrong:
        problems.append("the kit paid different winners")
    ours = Counter(name(c) for c in game.deck().tolist())
    try:
        kit = Counter(plain(c) for c in engine.shuffled_deck(0))  # counts copies, such as a second joker
    except Exception:  # already reported above
        kit, ours = Counter(seen), Counter(set(ours))
    if kit != ours or seen - set(ours):
        more, fewer = sorted((kit - ours).elements()), sorted((ours - kit).elements())
        problems.append(f"the deck differs: only in the kit {more or sorted(seen - set(ours))}, only in the rules {fewer}")
    if problems:
        sys.exit("FAILED: do not use odds built with these rules yet.\n  - " + "\n  - ".join(problems))

    ladder = sorted(made)
    gaps = [f"{order[b]} over {order[a]} never met" for a, b in zip(ladder, ladder[1:]) if (a, b) not in met]
    gaps += [f"{c} was never dealt" for i, c in enumerate(order)
             if i not in made and (c != "five-kind" or game.wild or game.jokers)]
    if gaps:
        print("NOT PROVEN: the kit agreed on every deal, but check these against the announced rule by hand:\n  - "
              + "\n  - ".join(gaps), file=sys.stderr)
        sys.exit(3)
    print("PASSED: the kit agreed on every deal, including each neighbouring pair of hand types.")


if __name__ == "__main__":
    main()
