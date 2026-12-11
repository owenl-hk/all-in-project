"""Card helpers. Cards are two-character strings: rank then suit, e.g. "As", "Td", "2c"."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from itertools import combinations

RANKS = "23456789TJQKA"

HIGH_CARD, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL_HOUSE, QUADS, STRAIGHT_FLUSH = range(9)


def rank(card: str) -> int:
    """2 for a two, up to 14 for an ace."""
    return RANKS.index(card[0]) + 2


def category(cards: Sequence[str]) -> int:
    """The highest hand category among the cards, from HIGH_CARD (0) to STRAIGHT_FLUSH (8).
    Works with any number of cards; fewer than five can still make pairs and trips."""
    ranks = [rank(card) for card in cards]
    counts = sorted(Counter(ranks).values(), reverse=True) + [0, 0]
    by_suit = [[rank(card) for card in cards if card[1] == suit] for suit in "cdhs"]
    flush = max(by_suit, key=len)
    if len(flush) >= 5 and _has_straight(flush):
        return STRAIGHT_FLUSH
    if counts[0] == 4:
        return QUADS
    if counts[0] == 3 and counts[1] >= 2:
        return FULL_HOUSE
    if len(flush) >= 5:
        return FLUSH
    if _has_straight(ranks):
        return STRAIGHT
    if counts[0] == 3:
        return TRIPS
    if counts[0] == 2 and counts[1] == 2:
        return TWO_PAIR
    if counts[0] == 2:
        return PAIR
    return HIGH_CARD


def chen(hole: Sequence[str]) -> int:
    """Bill Chen's quick score for two hole cards in the ordinary high game: 20 for a pair
    of aces, down to about -1. For tonight's game see low_start."""
    high, low = sorted((rank(card) for card in hole), reverse=True)
    score = {14: 10, 13: 8, 12: 7, 11: 6}.get(high, high / 2)
    if high == low:
        return math.ceil(max(score * 2, 5))
    if hole[0][1] == hole[1][1]:
        score += 2
    gap = high - low - 1
    score -= (0, 1, 2, 4)[gap] if gap < 4 else 5
    if gap <= 1 and high < 12:
        score += 1
    return math.ceil(score)


def low_rank(cards: Sequence[str]) -> tuple[int, ...]:
    """The lowest five-card hand among five or more cards, as a tuple to compare: the
    smaller one wins the showdown, and equal ones split. It starts with the category, then
    the ranks that decide it, so a nine-high hand starts (HIGH_CARD, 9, ...)."""
    hand = [(rank(card), card[1]) for card in cards]
    lowest = sorted({r for r, _ in hand})[:5]
    suits = [suit for _, suit in hand]
    if len(lowest) == 5 and lowest[4] - lowest[0] > 4 and max(map(suits.count, "cdhs")) < 5:
        return (HIGH_CARD, *reversed(lowest))  # the usual case, without trying every five
    return min(map(_low_five, combinations(hand, 5)))


def low_start(hole: Sequence[str]) -> float:
    """A quick score for two hole cards in the low game: 19 for the best, down to about -6
    for the worst. Around 14 or more is a strong starting hand."""
    high, low = sorted((rank(card) for card in hole), reverse=True)
    score = 20 - (high - 2) - (low - 2) / 2
    return score - 8 if high == low else score


_SHAPES = {
    (1, 1, 1, 1, 1): HIGH_CARD,
    (2, 1, 1, 1): PAIR,
    (2, 2, 1): TWO_PAIR,
    (3, 1, 1): TRIPS,
    (3, 2): FULL_HOUSE,
    (4, 1): QUADS,
}


def _low_five(five: Sequence[tuple[int, str]]) -> tuple[int, ...]:
    ranks = [r for r, _ in five]
    groups = sorted(((ranks.count(r), r) for r in set(ranks)), reverse=True)
    kind = _SHAPES[tuple(count for count, _ in groups)]
    if kind == HIGH_CARD:
        straight = groups[0][1] - groups[4][1] == 4
        if len({suit for _, suit in five}) == 1:
            kind = STRAIGHT_FLUSH if straight else FLUSH
        elif straight:
            kind = STRAIGHT
    return (kind, *(r for _, r in groups))


def _has_straight(ranks: Sequence[int]) -> bool:
    present = set(ranks)
    if 14 in present:
        present.add(1)  # an ace also plays low
    return any(all(top - k in present for k in range(5)) for top in present)
