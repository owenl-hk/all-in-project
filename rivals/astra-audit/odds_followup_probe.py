"""Read-only probes for the PR #14 checker and range sampler."""

from dataclasses import replace
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from pokerkit import Card

import check_kit
from lookup import Odds
from odds import Game, Hands, combo_index


QUADS_DEAL = "9h Qs Ac Ad 6c 7h 9d Ks Kd Qh 5c 3s 3h 9s Ts Js 4h 9c 5h 2d"
WHEEL_DEAL = "5s 5c Ac Ad Kc Qc 7h 8h Kh Qh Jd Td 3h As 2c 3d 4h 4s 9c 9d"


def deck(prefix):
    first = list(Card.parse(prefix))
    return first + [c for c in check_kit.engine.shuffled_deck(0) if c not in first]


def quads():
    original = check_kit.engine.shuffled_deck
    fixed = deck(QUADS_DEAL)
    with patch.object(check_kit.engine, "shuffled_deck", lambda seed: fixed if seed == 0 else original(seed)):
        hand = check_kit.play(0)
        print(hand.board, hand.hole_cards, hand.final_stacks)
        assert hand.board == ("9s", "Ts", "Js", "9c", "2d") and hand.final_stacks[2] == 10_100
        check_kit.main()


def wheel(inject):
    original = check_kit.play
    fixed = deck(WHEEL_DEAL)
    splits = 0

    def suit_breaks_wheel_tie(seed, supplied=None):
        nonlocal splits
        hand = original(seed, supplied)
        if {c[0] for c in hand.board} != set("A2349"):
            return hand
        winners = [i for i, chips in enumerate(hand.final_stacks) if chips > 10_000]
        if len(winners) < 2 or any(sum(c[0] == "5" for c in hand.hole_cards[i]) != 1 for i in winners):
            return hand
        best = max(winners, key=lambda i: "cdhs".index(next(
            c[1] for c in hand.hole_cards[i] if c[0] == "5")))
        stacks = list(hand.final_stacks)
        stakes = min(stacks)
        for i in winners:
            stacks[i] = stakes
        stacks[best] = 60_000 - sum(stacks) + stakes
        splits += 1
        return replace(hand, final_stacks=tuple(stacks))

    hand = original(0, fixed)
    changed = suit_breaks_wheel_tie(0, fixed)
    print("Target:", hand.board, hand.hole_cards, hand.final_stacks, "vs", changed.final_stacks)
    assert hand.final_stacks != changed.final_stacks
    splits = 0

    def play(seed, supplied=None):
        return suit_breaks_wheel_tie(seed, fixed if inject and seed == 1 and supplied is None else supplied)

    with patch.object(check_kit, "play", play):
        try:
            check_kit.main()
        finally:
            print("Wheel suit tiebreaks reached by checker:", splits)


def ranges(path):
    odds = Odds(path)
    # Ac is visible; the only eligible holding on paper is AA (six ordered entries).
    assert len(odds.ranked) == 1326
    assert set((odds.ranked[:6] >> 2).ravel()) == {12}
    legal = odds.ranked[:6][~np.isin(odds.ranked[:6], [48]).any(1)]
    assert len(legal) == 3 and not any(not np.intersect1d(a, b).size for a in legal for b in legal)
    logged = []
    original = odds.parts

    def record(cards, size):
        if cards.ndim == 3 and not logged:
            logged.extend(cards.tolist())
        return original(cards, size)

    with patch.object(odds, "parts", record):
        equity = odds.win_chance(("Ac", "Kd"), ("Qs", "Jh", "9c", "8d", "7s"), 2, 6 / 1326)
    out = [sum(not np.any((np.asarray(row[seat]) >> 2) != 12) for row in logged) for seat in (1, 2)]
    print("AA-only range with Ac blocked: AA draws, first/second opponent:", out, "of", len(logged))
    print("Returned equity:", equity, "first deal:", logged[0])
    assert out == [len(logged), 0]
    for game in (Game(), Game(remove=("Qc",)), Game(wild=("Js",))):
        hands = Hands(game)
        classes = [int(hands.group[combo_index(np.sort(check_kit.numbers(h)))])
                   for h in (("Ac", "Kc"), ("As", "Ks"))]
        print(json.dumps({"removed": game.remove, "wild": game.wild, "classes": classes}))
        assert (classes[0] == classes[1]) == (game == Game())


if __name__ == "__main__":
    mode = sys.argv.pop(1)
    if mode == "quads":
        quads()
    elif mode in ("wheel", "wheel-injected"):
        wheel(mode == "wheel-injected")
    else:
        assert mode == "ranges"
        ranges(Path(sys.argv[1]))
