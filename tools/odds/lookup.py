"""Read an `odds.py` file inside a bot. Copy this file and the .npz into the entry.

    ODDS = Odds(Path(__file__).with_name("odds.npz"), sha256="...")  # odds.py prints it
    ODDS.percent(state.hole_cards)            # 0.03 means a top-3% starting hand
    ODDS.versus(state.hole_cards, 0.2)        # all-in win chance against a top-20% range
    ODDS.crowd(state.hole_cards, 3)           # share of the pot won against 3 random hands
    ODDS.win_chance(state.hole_cards, state.board, opponents=2, width=0.4)
"""

import hashlib
import io
import os
from itertools import combinations
from math import comb
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

BASE = 14
FIVE = BASE**5
TRIES = 6  # hands drawn for each opponent, to find one that shares no card with the rest
MORE = 30  # and then, for the few deals where every one of those clashed


class Odds:
    def __init__(self, path, sha256=None, samples=64):
        raw = Path(path).read_bytes()
        if sha256 and hashlib.sha256(raw).hexdigest() != sha256:
            raise RuntimeError(f"{path} is not the odds file this bot was built with")
        with np.load(io.BytesIO(raw), allow_pickle=False) as saved:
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
        self.ranked = data["ranked"].astype(np.int64)  # every holding, best starting hand first
        self.ends = data["ends"]  # where each starting hand stops in ``ranked``
        self.chances = rng.random((samples, 5, TRIES))
        self.extra = rng.random((samples, MORE))
        self.rows = np.arange(samples)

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

    def holdings(self, chance, width):
        """Holdings from the top ``width`` of hands. If that cuts a starting hand, every suit version
        of it is equally likely, with the hand as a whole getting its part share."""
        within = max(len(self.ranked) * min(width, 1.0), 1.0)
        last = int(np.searchsorted(self.ends, within - 1e-9))
        start = int(self.ends[last - 1]) if last else 0
        at = chance * within
        spread = start + (at - start) * ((self.ends[last] - start) / (within - start))
        return self.ranked.take(np.where(at < start, at, spread).astype(np.int64), 0)

    def win_chance(self, hole, board, opponents=1, width=1.0):
        """Share of the pot won at showdown, from a fixed sample of opponent hands and cards to come.

        Each opponent is given a hand from the top ``width`` of starting hands."""
        known = self.numbers([*hole, *board])
        mine, shown = known[: len(hole)], known[len(hole) :]
        rest = self.board - len(shown)
        room = (self.shuffles.shape[1] - len(mine) - len(shown) - rest) // self.hole
        opponents = min(max(opponents, 1), room, 5)
        count = max(2 * len(self.shuffles) // (opponents + 1), 1)  # fewer deals when each costs more
        rows, shuffles = self.rows[:count], self.shuffles[:count]
        used = np.zeros((count, 54), bool)
        used[:, known] = True
        hands = np.empty((count, opponents + 1, self.hole), np.int64)
        hands[:, 0] = mine
        if width < 1:
            for k in range(opponents):
                drawn = self.holdings(self.chances[:count, k], width)
                free = ~used[rows[:, None, None], drawn].any(2)
                theirs = drawn[rows, free.argmax(1)]
                found = free.any(1)
                blocked = np.flatnonzero(~found)
                if len(blocked) and k == 0 and found.any():  # every draw clashed: reuse another deal's hand
                    theirs[blocked] = np.resize(theirs[found], (len(blocked), self.hole))
                elif len(blocked):  # or try more, and only then take any hand that's left
                    order = shuffles[blocked]
                    left = order[~used[blocked[:, None], order]].reshape(len(blocked), -1)
                    drawn = self.holdings(self.extra[blocked], width)
                    free = ~used[blocked[:, None, None], drawn].any(2)
                    again = drawn[np.arange(len(blocked)), free.argmax(1)]
                    theirs[blocked] = np.where(free.any(1)[:, None], again, left[:, : self.hole])
                hands[:, k + 1] = theirs
                used[rows[:, None], theirs] = True
        live = shuffles[~used[rows[:, None], shuffles]].reshape(count, -1)
        if width >= 1:
            hands[:, 1:] = live[:, rest : rest + opponents * self.hole].reshape(count, opponents, self.hole)
        boards = np.empty((count, self.board), np.int64)
        boards[:, : len(shown)] = shown
        boards[:, len(shown) :] = live[:, :rest]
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
