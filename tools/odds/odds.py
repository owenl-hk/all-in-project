"""Work out hand values and starting-hand odds for a changed game of hold'em.

Describe the rules with flags; the result is one .npz file that `lookup.py` reads inside a bot.

    python tools/odds/odds.py --hole 3 --out three.npz
    python tools/odds/odds.py --hole 4 --use 2 --out omaha.npz
    python tools/odds/odds.py --ranks 6789TJQKA --order short-deck --out short.npz
    python tools/odds/odds.py --wild 2 --out deuces.npz

Before using a result, run `check_kit.py` with the same flags. It compares these rules with
showdowns played by the installed kit.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import combinations, permutations
from math import comb
from pathlib import Path

import numpy as np

RANKS = "23456789TJQKA"
SUITS = "cdhs"
WILD = 13  # rank code of a wild card
BASE = 14
FIVE = BASE**5
JOKER = 52  # card numbers are rank * 4 + suit, then 52 and 53 for jokers
CARDS = 54

ORDERS = {
    "standard": "high pair two-pair trips straight flush full-house quads straight-flush five-kind",
    "short-deck": "high pair two-pair trips straight full-house flush quads straight-flush five-kind",
}
# Shares of all hands an opponent might be playing. The same widths as the Opus bot.
WIDTHS = (0.04, 0.08, 0.13, 0.2, 0.3, 0.42, 0.56, 0.75, 1.0)
MAX_OPPONENTS = 5
NEIGHBOURS, STEADY = 15, 20  # rare hands get the weight of 20 extra samples from 15 neighbours
CHUNK = 20_000


@dataclass(frozen=True)
class Game:
    """The rules that decide who wins a showdown."""

    hole: int = 2
    board: int = 5
    use: tuple[int, ...] = ()  # how many hole cards may go in the final five; empty means any
    ranks: str = RANKS
    remove: tuple[str, ...] = ()  # single cards taken out of the deck, such as "Qc"
    wild: tuple[str, ...] = ()  # ranks ("2") or single cards ("Js") that are wild
    jokers: int = 0
    order: str = ORDERS["standard"]  # weakest category first
    lowest: bool = False  # the weakest five cards win
    ace_high: bool = False  # an ace never counts as low, so A-2-3-4-5 isn't a straight

    def __post_init__(self):
        assert 1 <= self.hole <= 4, "1 to 4 hole cards; five make a file too big to upload"
        assert self.hole + self.board >= 5, "a player needs five cards"
        assert 0 <= self.jokers <= 2, "0 to 2 jokers"
        assert sorted(self.order.split()) == sorted(ORDERS["standard"].split()), "name every category once"
        assert set(self.ranks) <= set(RANKS) and len(set(self.ranks)) == len(self.ranks), "unknown rank"
        for card in self.remove + self.wild:
            assert card[0] in RANKS and card[1:] in ("", *SUITS), f"unknown card {card}"
        assert self.uses(), "no legal way to make five cards"

    def uses(self):
        return [k for k in (self.use or range(6)) if k <= self.hole and 0 <= 5 - k <= self.board]

    def deck(self):
        cards = [r * 4 + s for r, rank in enumerate(RANKS) if rank in self.ranks for s in range(4)
                 if rank + SUITS[s] not in self.remove]
        return np.array(cards + list(range(JOKER, JOKER + self.jokers)))

    def is_wild(self, card):
        return card >= JOKER or RANKS[card >> 2] in self.wild or name(card) in self.wild


def name(card):
    return "**" if card >= JOKER else RANKS[card >> 2] + SUITS[card & 3]


def number(text):
    return RANKS.index(text[0]) * 4 + SUITS.index(text[1])


def numbers(cards):
    """Card numbers for cards seen together. Anything that isn't a normal card counts as a joker."""
    found, joker = [], JOKER
    for card in cards:
        if card in NORMAL:
            found.append(number(card))
        else:
            found.append(joker)
            joker = min(joker + 1, CARDS - 1)
    return found


NORMAL = {r + s for r in RANKS for s in SUITS}


# ---- hand values -----------------------------------------------------------------------------


def value_table(game):
    """Values of every five cards, as (table, category of each value).

    table[flush * 14**5 + the five ranks in base 14, in any order] is a dense value, higher better.
    """
    cats = {c: i for i, c in enumerate(game.order.split())}
    ranks = np.array(np.unravel_index(np.arange(13**5), (13,) * 5)).T
    count = np.zeros((len(ranks), 13), np.int8)
    for column in ranks.T:
        count[np.arange(len(ranks)), column] += 1
    most = np.sort(count, axis=1)[:, ::-1]
    kind = np.select(
        [most[:, 0] == 5, most[:, 0] == 4, (most[:, 0] == 3) & (most[:, 1] == 2), most[:, 0] == 3,
         (most[:, 0] == 2) & (most[:, 1] == 2), most[:, 0] == 2],
        [cats[c] for c in ("five-kind", "quads", "full-house", "trips", "two-pair", "pair")], cats["high"])
    # break ties on the biggest group first, then the highest card
    groups = np.take_along_axis(count, ranks, 1) * 13 + ranks
    tie = np.sort(groups, axis=1)[:, ::-1] % 13 @ 13 ** np.arange(4, -1, -1)

    distinct = most[:, 0] == 1
    bits = np.bitwise_or.reduce(1 << ranks, axis=1)
    present = [r for r, rank in enumerate(RANKS) if rank in game.ranks]
    top = np.full(len(ranks), -1)
    runs = [(list(range(low, low + 5)), low + 4) for low in range(9)]
    if 12 in present and present[3] - present[0] == 3 and not game.ace_high:
        runs.append((present[:4] + [12], present[3]))  # the ace also plays low
    for run, high in runs:
        top[distinct & (bits == sum(1 << r for r in run))] = high
    straight = top >= 0
    plain = np.where(straight, cats["straight"], kind) * 13**5 + np.where(straight, top, tie)
    suited = np.where(straight, cats["straight-flush"], cats["flush"]) * 13**5 + np.where(straight, top, tie)
    suited = np.where(distinct, suited, plain)  # paired cards share a suit only through a wild card
    legal = np.isin(ranks, present).all(1)
    plain, suited = np.where(legal, plain, -1), np.where(legal, suited, -1)

    every = np.unique(np.concatenate([plain, suited]))
    every = every[every >= 0]
    category = every // 13**5
    if game.lowest:
        category = category[::-1]
    tables = []
    for raw in (plain, suited):
        dense = np.searchsorted(every, raw)
        if game.lowest:
            dense = len(every) - 1 - dense
        table = np.full((BASE,) * 5, -1, np.int16)
        table[(slice(13),) * 5] = np.where(legal, dense, -1).reshape((13,) * 5)
        for axis in range(5):  # a wild card takes whichever rank is worth most
            at = [slice(None)] * 5
            at[axis] = WILD
            table[tuple(at)] = np.delete(table, WILD, axis).max(axis)
        tables.append(table)
    # beside a wild card, cards of one suit needn't be a flush: the wild card may take another suit
    has_wild = (np.indices((BASE,) * 5) == WILD).any(0)
    tables[1] = np.where(has_wild, np.maximum(*tables), tables[1])
    return np.concatenate([table.ravel() for table in tables]), category.astype(np.int8)


class Evaluator:
    """Values for arrays of hands. A hand is its best five cards under the game's rules."""

    def __init__(self, game):
        self.game = game
        self.table, self.category = value_table(game)
        wild = np.array([game.is_wild(c) for c in range(CARDS)])
        self.rank = np.where(wild, WILD, np.arange(CARDS) >> 2).astype(np.int32)
        self.suit = np.where(wild, 15, 1 << (np.arange(CARDS) & 3)).astype(np.int8)

    def parts(self, cards, size):
        """Each choice of ``size`` cards as (ranks in base 14, suits they all share)."""
        rank, suit = self.rank[cards], self.suit[cards]
        for pick in combinations(range(cards.shape[-1]), size):
            total = np.zeros(cards.shape[:-1], np.int32)
            shared = np.full(cards.shape[:-1], 15, np.int8)
            for i in pick:
                total = total * BASE + rank[..., i]
                shared = shared & suit[..., i]
            yield total, shared

    def __call__(self, hole, board):
        """``hole`` is (..., hole cards) and ``board`` must broadcast against it."""
        best = np.full(np.broadcast_shapes(hole.shape[:-1], board.shape[:-1]), -1, np.int16)
        for k in self.game.uses():
            rest = list(self.parts(board, 5 - k))
            for mine, my_suits in self.parts(hole, k):
                mine = mine * BASE ** (5 - k)
                for shared, suits in rest:
                    at = mine + shared + ((my_suits & suits) != 0) * np.int32(FIVE)
                    np.maximum(best, self.table.take(at), out=best)
        return best


# ---- starting hands --------------------------------------------------------------------------


def combo_index(cards):
    """A unique number for each set of cards. ``cards`` must be in ascending order on the last axis."""
    total = 0
    for i in range(cards.shape[-1]):
        total = total + CHOOSE[i + 1][cards[..., i]]
    return total


CHOOSE = np.array([[comb(c, k) for c in range(CARDS)] for k in range(6)], np.int64)


class Hands:
    """Every starting hand, grouped so that hands differing only by suit count as one."""

    def __init__(self, game):
        deck = game.deck()
        sets = np.fromiter((c for h in combinations(deck.tolist(), game.hole) for c in h), np.int64)
        sets = sets.reshape(-1, game.hole)
        wild = np.array([game.is_wild(c) for c in range(CARDS)])
        normal = {c for c in deck.tolist() if c < JOKER}
        key = None
        for swap in permutations(range(4)):
            moved = {c: (c & ~3) + swap[c & 3] for c in normal}
            if set(moved.values()) != normal or any(wild[c] != wild[m] for c, m in moved.items()):
                continue  # a missing or wild card makes these suits different
            to = np.array([JOKER if wild[c] else (c & ~3) + swap[c & 3] for c in range(CARDS)])
            coded = np.sort(to[sets], axis=1) @ 64 ** np.arange(game.hole)
            key = coded if key is None else np.maximum(key, coded)
        _, first, group = np.unique(key, return_index=True, return_inverse=True)
        self.size = np.bincount(group)
        self.group = np.full(comb(CARDS, game.hole), -1, np.int32)  # by combo_index
        self.group[combo_index(sets)] = group
        self.sets, self.of = sets, group
        self.example = sets[first][:, ::-1]
        self.names = [self.label(game, e, n) for e, n in zip(self.example.tolist(), self.size.tolist())]

    @staticmethod
    def label(game, cards, size):
        if game.hole == 2 and not (game.wild or game.jokers):
            (a, s), (b, t) = name(cards[0]), name(cards[1])
            return a + b + ("" if a == b else "s" if s == t else "o")
        return "".join("**" if game.is_wild(c) else name(c) for c in cards)


# ---- dealing ---------------------------------------------------------------------------------

_worker = {}


def _setup(game):
    _worker["game"], _worker["value"], _worker["hands"] = game, Evaluator(game), Hands(game)


def _deal(job):
    """Deal one chunk of full tables and save each player's starting hand and final value."""
    path, seed, players = job
    game, value, hands = _worker["game"], _worker["value"], _worker["hands"]
    rng = np.random.default_rng(seed)
    deck = game.deck()
    need = players * game.hole + game.board
    cards = deck[rng.random((CHUNK, len(deck)), np.float32).argsort(1)[:, :need]]
    board = cards[:, None, : game.board]
    hole = np.sort(cards[:, game.board :].reshape(CHUNK, players, game.hole), axis=2)
    np.savez(path, group=hands.group[combo_index(hole)], value=value(hole, board))
    return path


def _compare(job):
    """Compare every pair of players in a chunk. Gives points (2 a win, 1 a tie) and counts by
    starting hand and by the opponent's place in ``order``."""
    path, seed, order = job
    with np.load(path) as saved:
        group, value = saved["group"], saved["value"]
    size = _worker["hands"].size
    n = len(size)
    rng = np.random.default_rng(seed)
    if order is None:
        wide, bucket = 1, np.zeros(group.shape, np.int64)
    else:  # spread each starting hand over the share of hands it covers, so widths cut exactly
        wide = len(WIDTHS)
        before = np.empty(n)
        before[order] = np.cumsum(size[order]) - size[order]
        place = (before[group] + rng.random(group.shape) * size[group]) / size.sum()
        bucket = np.searchsorted(np.array(WIDTHS[:-1]), place)
    points, counts = np.zeros(n * wide), np.zeros(n * wide)
    for shift in range(1, group.shape[1]):
        other = np.roll(value, shift, 1)
        at = (group * wide + np.roll(bucket, shift, 1)).ravel()
        points += np.bincount(at, ((value > other).view(np.int8) + (value >= other)).ravel(), n * wide)
        counts += np.bincount(at, minlength=n * wide)
    return points.reshape(n, wide), counts.reshape(n, wide)


def _crowd(path):
    """Share of the pot won against 1 to 5 random hands, and the winning categories at each size."""
    with np.load(path) as saved:
        group, value = saved["group"], saved["value"]
    n, category = len(_worker["hands"].size), _worker["value"].category
    most = min(MAX_OPPONENTS, group.shape[1] - 1)
    won, made = np.zeros((most, n)), np.zeros((most, 10))
    best, ties = np.full(value.shape, -1, np.int16), np.zeros(value.shape, np.int8)
    for k in range(most):
        other = np.roll(value, k + 1, 1)
        ties = np.where(other > best, 1, ties + (other == best)).astype(np.int8)
        best = np.maximum(best, other)
        share = np.where(value > best, 1.0, np.where(value == best, 1 / (1 + ties), 0.0))
        won[k] = np.bincount(group.ravel(), share.ravel(), n)
        made[k] = np.bincount(category[value].ravel(), share.ravel(), 10)
    return won, made, np.bincount(group.ravel(), minlength=n)


def build(game, deals=0, seed=1, workers=None):
    """Deal ``deals`` tables twice: once to order the starting hands, once to measure them."""
    began = time.perf_counter()
    deals = deals or max(400_000, 250 * comb(len(game.deck()), game.hole) // 24)
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    players = min(24, (len(game.deck()) - game.board) // game.hole)
    assert players >= 2, "not enough cards for two players"
    chunks = max(1, round(deals / CHUNK))
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(
        workers, initializer=_setup, initargs=(game,)
    ) as pool:
        jobs = [(f"{folder}/{part}-{i}.npz", [seed, part, i], players) for part in range(2) for i in range(chunks)]
        paths = list(pool.map(_deal, jobs))
        hands = Hands(game)
        n = len(hands.size)

        def versus(part, order):
            todo = [(p, [seed, 2 + part, i], order) for i, p in enumerate(paths[part * chunks :][:chunks])]
            points = counts = 0
            for p, c in pool.map(_compare, todo):
                points, counts = points + p, counts + c
            points, counts = points.cumsum(1), counts.cumsum(1)
            if order is not None:  # steady the rarest hands with the hands ranked next to them
                points, counts = points[order], counts[order]
                near = np.ones(NEIGHBOURS)
                around = [np.convolve(a[:, w], near, "same") for a in (points, counts) for w in range(len(WIDTHS))]
                prior = np.array(around[: len(WIDTHS)]).T / np.maximum(2 * np.array(around[len(WIDTHS) :]).T, 1)
                back = np.argsort(order)
                points, counts = (points + 2 * STEADY * prior)[back], counts[back]
                return points / (2 * (counts + STEADY)), counts
            return points / np.maximum(2 * counts, 1), counts

        # order by equity against any hand, then again by equity against good hands and any hand
        order = np.argsort(-versus(0, None)[0][:, 0], kind="stable")
        equity = versus(0, order)[0]
        order = np.argsort(-equity[:, ORDER_BY].mean(1), kind="stable")
        equity, counts = versus(1, order)
        won = made = seen = 0
        for w, m, s in pool.map(_crowd, paths):
            won, made, seen = won + w, made + m, seen + s
    share = hands.size[order] / hands.size.sum()
    place = np.empty(n, np.int32)
    place[order] = np.arange(n)
    result = {
        "group": np.where(hands.group >= 0, place[hands.group], -1).astype(np.int16 if n < 32768 else np.int32),
        "share": share.astype(np.float32),
        "percent": (np.cumsum(share) - share / 2).astype(np.float32),
        "widths": np.array(WIDTHS, np.float32),
        "equity": equity[order].T.astype(np.float32),
        "crowd": (won / np.maximum(seen, 1))[:, order].astype(np.float32),
        "ranked": hands.sets[np.argsort(place[hands.of], kind="stable")].astype(np.uint8),
        "ends": np.cumsum(hands.size[order]),
        "table": Evaluator(game).table, "deck": game.deck(), "cards": np.array([game.hole, game.board]),
        "rank": Evaluator(game).rank, "suit": Evaluator(game).suit, "uses": np.array(game.uses()),
        "names": np.array([hands.names[i] for i in order]),
        "wins_by": (made / made.sum(1, keepdims=True)).astype(np.float32),
        "categories": np.array(game.order.split()),
    }
    facts = {
        "game": asdict(game), "deals": chunks * CHUNK, "players": players, "seed": seed,
        "starting_hands": n, "seconds": round(time.perf_counter() - began, 1),
        # roughly, treating pairs dealt together as independent
        "standard_error": {str(w): round(float(np.median(0.5 / np.sqrt(np.maximum(counts[:, i], 1)))), 4)
                           for i, w in enumerate(WIDTHS)},
        "fewest_samples": int(counts[:, 0].min()),
    }
    return result, facts


ORDER_BY = [3, 8]  # the WIDTHS whose average equity decides the final order


def report(result, facts):
    names, percent = result["names"], result["percent"]
    print(f"{len(names)} starting hands, {facts['deals']:,} tables x2 of {facts['players']} players, "
          f"{facts['seconds']} s")
    print("Best: ", " ".join(names[:16]))
    print("Worst:", " ".join(names[-8:]))
    print(f"{'hands':>9} {'edge hand':>10}   win chance against the top 13%, 30%, any hand   against 5 any hands")
    for cut in (0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0):
        i = min(int(np.searchsorted(percent, cut)), len(names) - 1)
        e = result["equity"][:, i]
        print(f"  top {cut:4.0%} {names[i]:>10}   {e[2]:6.1%} {e[4]:6.1%} {e[8]:6.1%}   {result['crowd'][-1, i]:6.1%}")
    print("Winning hand at showdown:", *(f"{n + 1} players" for n in (1, len(result["wins_by"]))), sep="  ")
    for c, label in enumerate(result["categories"]):
        if result["wins_by"][:, c].max() > 0.0005:
            print(f"  {label:15} {result['wins_by'][0, c]:9.1%} {result['wins_by'][-1, c]:9.1%}")


def add_rules(parser):
    parser.add_argument("--hole", type=int, default=2, help="cards each player is dealt")
    parser.add_argument("--board", type=int, default=5, help="shared cards by the river")
    parser.add_argument("--use", default="", help="hole cards allowed in the final five, such as 2 or 0,1,2")
    parser.add_argument("--ranks", default=RANKS, help="ranks in the deck, such as 6789TJQKA")
    parser.add_argument("--remove", default="", help="cards taken out, such as Qc,2d")
    parser.add_argument("--wild", default="", help="wild ranks or cards, such as 2 or Js,Jh")
    parser.add_argument("--jokers", type=int, default=0, help="wild jokers added to the deck")
    parser.add_argument("--order", default="standard", help="standard, short-deck, or all ten categories, weakest first")
    parser.add_argument("--lowest", action="store_true", help="the weakest five cards win")
    parser.add_argument("--ace-high", action="store_true", help="an ace is never low, so A-2-3-4-5 isn't a straight")


def rules(args):
    split = lambda text: tuple(t for t in text.replace(" ", "").split(",") if t)
    return Game(args.hole, args.board, tuple(int(u) for u in split(args.use)), args.ranks, split(args.remove),
                split(args.wild), args.jokers, ORDERS.get(args.order, args.order.replace(",", " ")), args.lowest,
                args.ace_high)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_rules(parser)
    parser.add_argument("--deals", type=int, default=0, help="tables to deal in each pass; more for more cards by default")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result, facts = build(rules(args), args.deals, args.seed)
    np.savez_compressed(args.out, **result)
    out = args.out if args.out.suffix == ".npz" else args.out.with_name(args.out.name + ".npz")
    facts["sha256"], facts["bytes"] = sha256(out.read_bytes()).hexdigest(), out.stat().st_size
    out.with_suffix(".json").write_text(json.dumps(facts, indent=2) + "\n")
    report(result, facts)
    print(f"{facts['sha256']}  {out}  ({facts['bytes']:,} bytes)")


if __name__ == "__main__":
    main()
