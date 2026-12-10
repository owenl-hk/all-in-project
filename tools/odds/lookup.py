"""Read an `odds.py` file inside a bot. Copy this file and the .npz into the entry.

    ODDS = Odds(Path(__file__).with_name("odds.npz"))
    ODDS.percent(state.hole_cards)            # 0.03 means a top-3% starting hand
    ODDS.versus(state.hole_cards, 0.2)        # all-in win chance against a top-20% range
    ODDS.crowd(state.hole_cards, 3)           # share of the pot won against 3 random hands
    ODDS.win_chance(state.hole_cards, state.board, opponents=2, width=0.4)
"""

import os
from itertools import combinations
from math import comb

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

BASE = 14
FIVE = BASE**5
TRIES = 4  # hands drawn for each opponent when looking for one inside their range


class Odds:
    def __init__(self, path, samples=128):
        with np.load(path, allow_pickle=False) as saved:
            data = {key: saved[key] for key in saved.files}
        self.group, self.percents, self.names = data["group"], data["percent"], data["names"]
        self.widths, self.equity, self.crowds = data["widths"].tolist(), data["equity"], data["crowd"]
        self.table, self.rank, self.suit = data["table"], data["rank"], data["suit"]
        self.hole, self.board = (int(n) for n in data["cards"])
        self.number = {r + s: i * 4 + j for i, r in enumerate("23456789TJQKA") for j, s in enumerate("cdhs")}
        self.choose = np.array([[comb(c, k) for c in range(54)] for k in range(6)])
        self.picks = {(n, k): np.array(list(combinations(range(n), k)), np.int64)
                      for n in (self.hole, self.board) for k in range(6) if k <= n}
        self.uses = data["uses"].tolist()
        rng = np.random.default_rng(7)
        self.shuffles = np.array([rng.permutation(data["deck"]) for _ in range(samples)])

    def numbers(self, cards):
        """Card numbers. Anything that isn't a normal card counts as a joker."""
        found, jokers = [], 52
        for card in cards:
            at = self.number.get(card)
            if at is None:
                at, jokers = jokers, jokers + 1
            found.append(at)
        return found

    def place(self, hole):
        """Which starting hand this is; 0 is the best."""
        return int(self.group[sum(self.choose[i + 1, c] for i, c in enumerate(sorted(self.numbers(hole))))])

    def percent(self, hole):
        return float(self.percents[self.place(hole)])

    def versus(self, hole, width):
        """All-in win chance against one hand from the top ``width`` of hands. Ties count half."""
        return float(np.interp(width, self.widths, self.equity[:, self.place(hole)]))

    def crowd(self, hole, opponents):
        return float(self.crowds[min(max(opponents, 1), len(self.crowds)) - 1, self.place(hole)])

    def parts(self, cards, size):
        picks = self.picks[cards.shape[-1], size]
        total = np.zeros(cards.shape[:-1] + (len(picks),), np.int32)
        shared = np.full(total.shape, 15, np.int8)
        for column in picks.T:
            chosen = cards[..., column]
            total = total * BASE + self.rank[chosen]
            shared &= self.suit[chosen]
        return total, shared

    def win_chance(self, hole, board, opponents=1, width=1.0):
        """Share of the pot won at showdown, from a fixed sample of opponent hands and cards to come.

        Each opponent is given a hand from the top ``width`` of starting hands."""
        mine, shown = self.numbers(hole), self.numbers(board)
        dead = np.zeros(54, bool)
        dead[mine + shown] = True
        count = len(self.shuffles)
        live = self.shuffles[~dead[self.shuffles]].reshape(count, -1)
        rest = self.board - len(shown)
        boards = np.empty((count, self.board), np.int64)
        boards[:, : len(shown)] = shown
        boards[:, len(shown) :] = live[:, :rest]
        room = (live.shape[1] - rest) // self.hole
        opponents = min(max(opponents, 1), room)
        tries = min(TRIES, room // opponents) if width < 1 else 1
        theirs = live[:, rest : rest + opponents * tries * self.hole].reshape(count, opponents, tries, self.hole)
        if tries > 1:  # the first drawn hand inside the range, or else the best one drawn
            cards = np.sort(theirs, axis=3)
            index = self.choose[1].take(cards[..., 0])
            for i in range(1, self.hole):
                index = index + self.choose[i + 1].take(cards[..., i])
            percent = self.percents.take(self.group.take(index))
            pick = np.where((percent <= width).any(2), (percent <= width).argmax(2), percent.argmin(2))
            theirs = np.take_along_axis(theirs, pick[..., None, None], 2)
        hands = np.empty((count, opponents + 1, self.hole), np.int64)
        hands[:, 0] = mine
        hands[:, 1:] = theirs[:, :, 0]
        best = None
        for k in self.uses:
            held, suits = self.parts(hands, k)
            common, board_suits = self.parts(boards, 5 - k)
            at = held[..., None] * np.int32(BASE ** (5 - k)) + common[:, None, None, :]
            at += ((suits[..., None] & board_suits[:, None, None, :]) != 0) * np.int32(FIVE)
            value = self.table.take(at).max((2, 3))
            best = value if best is None else np.maximum(best, value)
        other = best[:, 1:].max(1)
        level = best[:, 0] == other
        ties = (best[:, 1:] == best[:, :1]).sum(1)
        return float(((best[:, 0] > other) + level / (1.0 + ties)).mean())
