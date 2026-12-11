"""All In entry for ace-to-five lowball: ICM-aware push/fold, exact range-versus-range equity, per-seat reads.

Suits never matter, so a holding is just two ranks: 91 of them, and every run-out can be counted exactly."""

import gc
import math
import os
import sys
from bisect import bisect_left
from pathlib import Path
from time import process_time_ns
from zlib import crc32

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

from allin.bot import Action, Bot
from allin.cards import LOW_VALUE, low_rank

POINTS = (40, 25, 15, 10, 6, 4)
RANKS = "23456789TJQKA"

# How to play. Tuned by simulation against a mixed field; results are flat around these values.
OPEN = (0.8, 0.47, 0.39, 0.26, 0.195, 0.155)  # share of hands to open, by players left to act
OPEN_SIZE = 2.15  # opening raise, in big blinds
LIMP_EXTRA = 1.0  # plus this for each limper
JAM_DEPTH = 13.0  # at or below this many big blinds, all in or fold
JAM_WIDTH = 1.2  # scales every assumed shoving range
JAM_CURVE = 0.6  # how fast shoving ranges widen as stacks shrink
CALLER_CAUTION = 1.35  # how much more opponents value the chips they risk
RAISE_PRIOR = 3.0  # weight on the standard opening range before reads count
RERAISE = 0.5  # re-raise this share of the raiser's range for value
CALL_MARGIN = 0.07  # extra pot share wanted before calling
REALISE = 0.82  # share of raw equity a preflop caller gets to keep
REALISE_IP = 0.06  # and this much more in position
PAIR_COST = 0.05  # and a pair keeps less, because one of its cards is wasted
REJAM_DEPTH = 24.0  # at or below this many big blinds, consider shoving over a raise
CALL_WIDTH = 0.22  # typical share of hands that call a raise
FOLDY = 1.1  # how often bets get folds, against the pot-odds benchmark
FOLD_PRIOR = 3.0  # weight on that before reads count
BET_RATE = 0.4  # how often opponents bet when checked to
BET_PRIOR = 4.0  # weight on that before reads count
BLUFFS = 0.22  # share of those bets that are bluffs
RAISE_RATE = 0.1  # how often opponents raise a bet
SLOWPLAY = 0.45  # how often a strong hand checks anyway
KEEP_IP = 0.95  # equity kept on later streets in position
KEEP_OOP = 0.86  # and out of position
CHECK_KEEP = 0.95  # discount for checking instead of betting
CAUTION = 1.4  # weight on the points lost by going broke
MIN_CALL = 0.05  # nobody folds more than all but this
BET_MARGIN = 0.02  # pot share a bet must beat checking by
BLUR = 0.2  # how soft range cut-offs are
# Reading opponents: how far play moves away from the settings above once a seat has shown its habits.
CONTINUE = 0.22  # how often an unknown seat plays on against a raise before the flop
CONTINUE_PRIOR = 4.0  # decisions that guess is worth, before what the seat really does takes over
ENTER_PRIOR = 1.0  # weight on a seat entering pots as often as the table does, before its own record counts
ENTER_POWER = 0.8  # how strongly entering few pots predicts folding to raises
TABLE_PRIOR = 1.0  # weight on the table being standard, before what everyone has done counts
LIMP_PRIOR = 4.0  # the same for how often a seat just calls the big blind
FLAT = 1.5  # a raise is never read as wider than this many times how often the seat really raises
TIGHT = 2.0  # how much further to narrow it for a seat that raises less than standard players do
FLAT_PRIOR = 4.0  # chances to raise that the standard rate is worth, before the seat's own record counts
EDGE = 25.0  # how much dearer lost chips are at a calm table: one that calls a lot but rarely raises or bets
CALM = 2.0  # how fast raising and betting end the calm; at 2, half the standard amount is enough
TIGHTEST = 0.08  # a seat's raising range can shrink to this share of the standard one
JAM_READ = 0.5  # how fully a seat's calling habits count when going all in (0.5 was the old rule)
JAM_LOOSEST = 4.5  # and the most they can widen its calls
SLOW_US = 400  # past this much CPU in one decision, stop refining ranges

# The 91 starting hands, best first (ordered offline by all-in equity against good ranges), and
# the range widths, as shares of all hands, used for the offline all-in equities.
ORDER = (
    "A2 A3 32 A4 42 A5 43 52 A6 53 62 54 A7 63 72 64 A8 73 65 82 74 A9 75 83 AA 76 AT 92 84 AJ 93 85 "
    "T2 AQ 86 AK 94 87 T3 J2 22 95 96 Q2 T4 97 J3 K2 98 T5 33 Q3 J4 T6 K3 T7 J5 T8 Q4 T9 44 J6 K4 Q5 "
    "J7 J8 55 Q6 K5 J9 JT Q7 K6 66 Q8 K7 Q9 77 QT K8 QJ 88 K9 99 KT TT KJ KQ JJ QQ KK "
).split()
WIDTHS = (0.04, 0.08, 0.13, 0.2, 0.3, 0.42, 0.56, 0.75, 1.0)


DATA_CRC32 = 153348534


def _load_tables():
    """Everything slow to work out, ready-made in one raw file so that starting up stays quick."""
    path = Path(__file__).with_name("tables.bin")
    try:
        data = path.read_bytes()
    except OSError as error:
        raise RuntimeError(f"Opus Low cannot read required data file {path.name}: {error}") from error
    if crc32(data) != DATA_CRC32:
        raise RuntimeError(f"Opus Low data file {path.name} is damaged or wrong (CRC-32 mismatch)")
    tables, at = [], 0
    for kind, shape in (
        ("<i8", (13,)), ("<f8", (9, 91)), ("<f8", (9, 61)), ("<i4", (15286,)), ("<i2", (89010,)),
        ("u1", (455, 91)), ("u1", (455, 4186)),
    ):
        array = np.frombuffer(data, kind, math.prod(shape), at).reshape(shape)
        tables.append(array)
        at += array.nbytes
    return tables


# A hand's rank KEYs add up to a number that stands for its ranks alone. PACKED says how good (low) the
# best five of them are; bigger is better. Its rows overlap, so that it all fits in the processor's cache.
# FLOP_ODDS has the exact odds between any two holdings on each of the 455 flops by rank, where 254 is a
# certain win, and FLOP_PLACE each holding's strength rank there.
KEY, _eq, _calls, SLIDE, PACKED, FLOP_PLACE, FLOP_ODDS = _load_tables()
SHIFT = 9
COLUMN = (1 << SHIFT) - 1


def rate(keys):
    return PACKED.take(SLIDE.take(keys >> SHIFT, mode="clip") + (keys & COLUMN), mode="clip")


# Holdings as pairs of ranks.
HIGH = np.array([a for a in range(13) for b in range(a + 1)])
LOW = np.array([b for a in range(13) for b in range(a + 1)])
SIZE = len(HIGH)
SAME = np.flatnonzero(HIGH == LOW)
PAIR_KEYS = KEY[HIGH] + KEY[LOW]
TAKES = np.zeros((13, SIZE), np.float32)  # how many of each rank a holding uses
TAKES[HIGH, np.arange(SIZE)] += 1
TAKES[LOW, np.arange(SIZE)] += 1
TURN_KEYS = KEY[:, None] + PAIR_KEYS
# FLOP_ODDS keeps each pair of holdings once: where to find mine against each other one, and whether to flip it.
_mine, _his = np.arange(SIZE)[:, None], np.arange(SIZE)
FLOP_AT = np.where(_mine >= _his, _mine * (_mine + 1) // 2 + _his, _his * (_his + 1) // 2 + _mine)
FLOP_SIGN = np.where(_mine >= _his, 1 / 254, -1 / 254).astype(np.float32)
FLOP_FROM = np.where(_mine >= _his, 0, 1).astype(np.float32)

INDEX = {name: i for i, name in enumerate(ORDER)}
_size = np.array([6 if n[0] == n[1] else 16 for n in ORDER])
_pct = (np.cumsum(_size) - _size / 2) / 1326
PCT = _pct.tolist()


def _name(a, b):
    a, b = a[0], b[0]
    return a + b if RANKS.index(a) >= RANKS.index(b) else b + a


COMBO_PCT = _pct[[INDEX[RANKS[a] + RANKS[b]] for a, b in zip(HIGH, LOW, strict=True)]].astype(np.float32)


EQ = _eq.tolist()
# CALLS[w][r]: share of hands with at least (20 + r)% equity against the top WIDTHS[w].
CALLS = _calls.tolist()


def clip(x, low, high):
    return low if x < low else high if x > high else x


def _between(table, width, column):
    """Read ``table`` at a range width between the WIDTHS rows."""
    if width <= WIDTHS[0]:
        return table[0][column]
    for k in range(1, 9):
        if width <= WIDTHS[k]:
            t = (width - WIDTHS[k - 1]) / (WIDTHS[k] - WIDTHS[k - 1])
            return table[k - 1][column] * (1 - t) + table[k][column] * t
    return table[8][column]


def versus(hand, width):
    return _between(EQ, width, hand)


def callers(width, need):
    """Share of hands that can call a top-``width`` all-in needing ``need`` equity."""
    return _between(CALLS, width, int(clip(round(need * 100) - 20, 0, 60)))


# For n opponents: each set of them as (set without its lowest member, that member, size, ways on).
def _sets(n):
    plan = []
    for m in range(1 << n):
        low = (m & -m).bit_length() - 1
        plan.append((m & (m - 1), low, m.bit_count(), [(i, m | 1 << i) for i in range(n) if not m >> i & 1]))
    return plan


SETS = [_sets(n) for n in range(6)]


def icm(stacks, me):
    """My expected points if the rest of the table went by chip share."""
    mine = stacks[me]
    others = [c for s, c in enumerate(stacks) if c > 0 and s != me]
    n = len(others)
    if mine <= 0:
        return POINTS[n]
    left = [mine + sum(others)] * (1 << n)
    chance = [0.0] * (1 << n)  # that exactly this set finishes ahead of everyone else
    chance[0] = 1.0
    value = 0.0
    for m, (rest, low, size, more) in enumerate(SETS[n]):
        if m:
            left[m] = left[rest] - others[low]
        rate = chance[m] / left[m]
        value += rate * POINTS[size]
        for i, bigger in more:
            chance[bigger] += rate * others[i]
    return value * mine


BINS = SIZE
PLACES = np.arange(SIZE)


def study(hole, board):
    """My equity against every holding, each holding's strength rank, and how many ways it can be held.

    Cards are ranks, 0 for a two up to 12 for an ace. Every run-out counts, so nothing here is sampled."""
    left = [4] * 13
    for r in hole + board:
        left[r] -= 1
    left = np.array(left, np.float32)
    live = left.take(HIGH) * left.take(LOW)
    live[SAME] = left * (left - 1) * np.float32(0.5)
    if len(board) == 3:
        c, b, a = sorted(board)
        flop = a * (a + 1) * (a + 2) // 6 + b * (b + 1) // 2 + c
        high, low = max(hole), min(hole)
        me = high * (high + 1) // 2 + low
        equity = FLOP_ODDS[flop].take(FLOP_AT[me]) * FLOP_SIGN[me] + FLOP_FROM[me]
        return equity, FLOP_PLACE[flop].astype(np.int64), live
    base = sum(int(KEY[r]) for r in board)
    own = base + int(KEY[hole[0]]) + int(KEY[hole[1]])
    if len(board) == 5:
        strength = rate(base + PAIR_KEYS)
        mine = rate(own)
        equity = ((mine > strength) + (mine >= strength).astype(np.float32)) * np.float32(0.5)
    else:  # a row for each river card, a column for each holding
        ways = np.maximum(left[:, None] - TAKES, 0)  # cards of each rank left, once a holding is dealt
        X = rate(base + TURN_KEYS)
        mine = rate(own + KEY)
        ahead = np.sign(mine[:, None] - X).astype(np.float32)
        equity = (np.einsum("ij,ij->j", ways, ahead) * np.float32(1 / 44) + 1) * np.float32(0.5)
        strength = np.einsum("ij,ij->j", ways, X.astype(np.float32))
    place = np.empty(SIZE, np.int64)
    place[np.argsort(strength, kind="stable")] = PLACES  # 0 is weakest, BINS - 1 strongest
    return equity, place, live


JAM = 10**9


def ramp(x, middle, width, low):
    """From ``low`` up to 1 as x passes ``middle``."""
    return np.minimum(np.maximum((x - middle) * (1.0 / width) + 0.5, low), 1.0)


class Seat:
    """What we've seen one opponent do at this table."""

    __slots__ = ("raises", "raises_due", "calls", "calls_due", "bets", "bets_due", "folds", "folds_due", "limps", "limps_due", "chances")

    def __init__(self):
        self.raises = self.raises_due = self.calls = self.calls_due = 0.0
        self.bets = self.bets_due = self.folds = self.folds_due = self.limps = self.limps_due = 0.0
        self.chances = 0.0


class RangeBot(Bot):
    def __init__(self):
        self.seats = [Seat() for _ in range(10)]
        self.table = Seat()  # everyone else's record added together
        self.hand = None
        self.reported_failure = False

    def act(self, state):
        self.began = process_time_ns()
        try:
            action = self.decide(state)
        except Exception:
            if not self.reported_failure:
                self.reported_failure = True
                print("Opus Low: decide failed; using starter fallback", file=sys.stderr, flush=True)
            return self.starter_action(state)
        return self.legal(state, action)

    @staticmethod
    def starter_action(state):
        if state.street == "preflop":
            low, high = sorted(LOW_VALUE[card[0]] for card in state.hole_cards)
            if low != high and high <= 6 and state.to_call <= 2 * state.big_blind:
                return Action.call()
        else:
            shape, top, *_ = low_rank(state.hole_cards + state.board)
            if shape == 0 and top <= 9 and state.to_call <= state.pot // 3:
                return Action.call()
        return Action.check() if state.to_call == 0 else Action.fold()

    def spent(self):
        return (process_time_ns() - self.began) / 1000

    @staticmethod
    def legal(state, action):
        """None means give up. Everything else is forced into the legal range."""
        if action is None or action == 0:
            return Action.check() if state.to_call == 0 else Action.fold()
        if action == 1 or state.min_raise_to is None or state.max_raise_to is None:
            return Action.check() if state.to_call == 0 else Action.call()
        return Action.raise_to(int(clip(action, state.min_raise_to, state.max_raise_to)))

    # ---- following the hand -------------------------------------------------------------

    def begin(self, st):
        n = len(st.stacks)
        self.hand = st.hand_number
        self.seen = 0
        self.street = "preflop"
        self.board = {}  # street -> what study() found
        self.range = {}  # seat -> (best, worst) percentile band from preflop
        self.weight = {}  # seat -> weight per combo
        self.start = [st.stacks[s] + st.bets[s] for s in range(n)]
        moved = {m.seat for m in st.history}
        self.alive = [s for s in range(n) if self.start[s] > 0 or st.in_hand[s] or s in moved]
        order = [(st.button + 1 + i) % n for i in range(n)]
        order = [s for s in order if s in self.alive]
        self.order = order  # seat order after the button
        self.bets = [0] * n
        if len(order) == 2:
            blinds = ((order[1], st.small_blind), (order[0], st.big_blind))
            self.turn = [order[1], order[0]]
        else:
            blinds = ((order[0], st.small_blind), (order[1], st.big_blind))
            self.turn = order[2:] + order[:2]
        self.bb_seat = blinds[1][0]
        for s, b in blinds:
            self.bets[s] = min(b, self.start[s])
        self.left = [self.start[s] - self.bets[s] for s in range(n)]
        self.pot = sum(self.bets)
        self.raisers = []
        self.risks = {}
        self.in_hand = set(order)

    def behind(self, seat):
        """How many players act after ``seat`` before the flop."""
        i = self.turn.index(seat)
        return sum(1 for s in self.turn[i + 1 :] if s in self.in_hand)

    def follow(self, st):
        if st.hand_number != self.hand:
            self.begin(st)
        for move in st.history[self.seen :]:
            if move.street != self.street:
                self.street = move.street
                self.bets = [0] * len(self.bets)
                if move.street == st.street:
                    self.look(st)
            self.note(move.seat, move.action, move.seat == st.seat, st.big_blind)
        self.seen = len(st.history)
        if st.street != self.street:
            self.street = st.street
            self.bets = [0] * len(self.bets)
        if st.street != "preflop" and st.street not in self.board:
            self.look(st)

    def note(self, s, action, me, bb):
        """One move: update the pot, the opponent's record and the opponent's range."""
        top = max(self.bets)
        due = min(top - self.bets[s], self.left[s])
        kind = action.kind
        paid = action.amount - self.bets[s] if kind == "raise" else due if kind == "call" else 0
        pre = self.street == "preflop"
        if not me:
            (self.note_pre if pre else self.note_post)(s, kind, paid, due, top, bb)
        if kind == "fold":
            self.in_hand.discard(s)
            self.weight.pop(s, None)
        elif kind == "raise":
            self.raisers.append(s)
        self.bets[s] += paid
        self.left[s] -= paid
        self.pot += paid

    def note_pre(self, s, kind, paid, due, top, bb):
        seat, table = self.seats[s], self.table
        deep = min(self.start[s], max(self.start[x] for x in self.in_hand if x != s)) / bb
        if not self.raisers:
            width = self.first_in(self.behind(s), deep)
            seat.raises_due += width
            table.raises_due += width
            seat.chances += 1
            table.chances += 1
            if due > 0:
                seat.limps_due += 1
                table.limps_due += 1
                seat.limps += kind == "call"
                table.limps += kind == "call"
            if kind == "raise":
                seat.raises += 1
                table.raises += 1
                loose = self.ratio(s)
                often = self.often(s)
                most = FLAT * often * min(1.0, often / 0.25) ** TIGHT
                self.range[s] = (0.0, clip(min(width * loose, most), 0.035, 0.95))
            elif kind == "call":
                often = (seat.limps + 0.15 * LIMP_PRIOR) / (seat.limps_due + LIMP_PRIOR)
                best = clip(width * self.ratio(s), 0.0, 1 - often)
                self.range[s] = (0.5 * best, clip(max(best + often, 0.3), 0.3, 1.0))
            else:
                self.range[s] = (min(width, 0.3), 1.0)
            return
        raiser = self.raisers[-1]
        wide = self.range.get(raiser, (0.0, 0.2))[1]
        seat.calls_due += 1
        table.calls_due += 1
        loose = self.looseness(s)
        if kind == "call":
            seat.calls += 1
            table.calls += 1
            if s in self.range and self.range[s][0] == 0.0:
                self.range[s] = (0.25 * self.range[s][1], self.range[s][1] * 0.75)
            else:
                cheap = due / (self.pot + due)
                width = CALL_WIDTH * loose * (1.5 if cheap < 0.3 else 1.0) * (0.5 + 1.5 * wide) / len(self.raisers)
                jam = due >= 0.6 * self.start[s]
                self.range[s] = (0.0 if jam else 0.15 * width, clip(width * (0.75 if jam else 1.0), 0.04, 0.9))
        elif kind == "raise":
            seat.calls += 1
            table.calls += 1
            before = self.range.get(s, (0.0, 1.0))[1]
            width = clip(0.36 * wide * loose ** 0.5, 0.015, 0.5) * (1 if len(self.raisers) == 1 else 0.8)
            if deep < 14:
                width *= 1.4
            self.range[s] = (0.0, min(before, width))

    def note_post(self, s, kind, paid, due, top, bb):
        seat, table = self.seats[s], self.table
        pot = self.pot
        if due == 0:
            seat.bets_due += 1
            table.bets_due += 1
            seat.bets += kind == "raise"
            table.bets += kind == "raise"
        else:
            x = due / max(1, pot - due)
            seat.folds_due += x / (1 + x)
            table.folds_due += x / (1 + x)
            seat.folds += kind == "fold"
            table.folds += kind == "fold"
        if kind != "fold" and s in self.weight and self.street in self.board and self.spent() < SLOW_US:
            self.narrow(s, kind, paid, due, pot)

    def ratio(self, s):
        """How much looser than the standard chart this seat raises first in."""
        k, seat, table = RAISE_PRIOR * 0.3, self.seats[s], self.table
        usual = (table.raises + TABLE_PRIOR) / (table.raises_due + TABLE_PRIOR)
        return clip((seat.raises + k * usual) / (seat.raises_due + k), TIGHTEST, 4.0)

    def often(self, s):
        """How often this seat raises when it could be first in, wherever it sits."""
        seat, table = self.seats[s], self.table
        usual = (table.raises + 0.25 * FLAT_PRIOR) / (table.chances + FLAT_PRIOR)
        return (seat.raises + usual * FLAT_PRIOR) / (seat.chances + FLAT_PRIOR)

    def enters(self, s=None):
        """How much more often than standard a seat, or the whole table, gets involved before the flop."""
        enters = 1.0
        for seat, k in ((self.table, TABLE_PRIOR), (self.seats[s] if s is not None else None, ENTER_PRIOR)):
            if seat is not None:
                done = seat.raises + seat.limps + seat.calls
                enters = (done + k * enters) / (seat.raises_due + CONTINUE * seat.calls_due + k)
        return clip(enters, 0.1, 5.0)

    def calm(self):
        """0 at a normal table, up to 1 where they enter lots of pots but rarely raise or bet."""
        table = self.table
        raises = (table.raises + TABLE_PRIOR) / (table.raises_due + TABLE_PRIOR)
        bets = (table.bets + BET_PRIOR * BET_RATE) / (table.bets_due + BET_PRIOR) / BET_RATE
        return clip((self.enters() - 1) / 2, 0.0, 1.0) * max(0.0, 1 - CALM * max(raises, bets))

    def looseness(self, s):
        """How much more often than a standard player this seat continues against a raise."""
        return clip(self.sticky(s) / CONTINUE, 0.2, JAM_LOOSEST)

    def sticky(self, s):
        """How often this seat plays on against a raise before the flop. Seats rarely face raises, so
        how often they enter pots at all, and what the rest of the table does, fill in until they have."""
        seat = self.seats[s]
        guess = min(0.95, CONTINUE * self.enters(s) ** ENTER_POWER)
        return (seat.calls + guess * CONTINUE_PRIOR) / (seat.calls_due + CONTINUE_PRIOR)

    def stubborn(self, s, x):
        """The share of a seat's range that continues against a bet of ``x`` pots."""
        seat = self.seats[s]
        k = FOLD_PRIOR * 0.4
        usual = (self.table.folds + k * FOLDY) / (self.table.folds_due + k)
        foldy = (seat.folds + k * usual) / (seat.folds_due + k)
        return clip(1 - x / (1 + x) * foldy, MIN_CALL, 1.0)

    def betting(self, s):
        seat = self.seats[s]
        usual = (self.table.bets + BET_PRIOR * BET_RATE) / (self.table.bets_due + BET_PRIOR)
        return clip((seat.bets + BET_PRIOR * usual) / (seat.bets_due + BET_PRIOR), 0.03, 0.95)

    def first_in(self, nb, deep):
        """The standard share of hands to come in with, ``nb`` players still to act."""
        return self.jam_width(nb, deep) if deep < JAM_DEPTH else OPEN[min(nb, 5)]

    def jam_width(self, nb, deep):
        base = (0.5, 0.52, 0.36, 0.27, 0.21, 0.17)[min(nb, 5)]
        return clip(base * JAM_WIDTH * (10 / max(1.0, deep)) ** JAM_CURVE, 0.05, 0.95)

    # ---- ranges after the flop ----------------------------------------------------------

    def narrow(self, s, kind, paid, due, pot):
        """Reweight a seat's range for an action, by where each holding ranks in the range."""
        place = self.board[self.street][1]
        w = self.weight[s]
        share = np.bincount(place, w, BINS)
        total = float(share.sum())
        if total <= 0:
            return
        rank = (np.cumsum(share) - 0.5 * share) / total
        if kind == "raise":
            if due == 0:
                often, bluff = self.betting(s), BLUFFS
            else:
                often, bluff = RAISE_RATE * (0.5 + 0.5 * self.betting(s) / BET_RATE), 0.6 * BLUFFS
            size = paid / max(1, pot)
            often *= clip(1.25 - 0.35 * size, 0.5, 1.15)
            value = often * (1 - bluff)
            floor = often * bluff / max(0.05, 1 - value)
            like = ramp(rank, 1 - value, BLUR, floor)
        elif kind == "call":
            x = due / max(1, pot - due)
            keep = self.stubborn(s, x)
            like = ramp(rank, 1 - keep, BLUR, 0.04) - 0.5 * ramp(rank, 1 - 0.5 * RAISE_RATE, RAISE_RATE, 0.0)
        else:
            value = self.betting(s) * (1 - BLUFFS)
            like = 1 - (1 - SLOWPLAY) * ramp(rank, 1 - value, BLUR, 0.0)
        self.weight[s] = w * like.astype(np.float32)[place]

    def band(self, s):
        best, worst = self.range.get(s, (0.0, 0.6))
        w = ramp(-COMBO_PCT, -worst, 0.04, 0.0)
        if best > 0:
            w *= ramp(COMBO_PCT, best, 0.04, 0.15)
        return w + 0.002

    # ---- decisions ----------------------------------------------------------------------

    def decide(self, st):
        self.follow(st)
        return self.preflop(st) if st.street == "preflop" else self.postflop(st)

    def settle(self, st, me, delta, seat=None, other=0):
        """Points if my stack changes by delta and a seat's by other (both from right now)."""
        stacks = list(st.stacks)
        stacks[me] += delta
        if seat is not None:
            stacks[seat] += other
        return icm(stacks, me)

    def preflop(self, st):
        me, bb = st.seat, st.big_blind
        hand = INDEX[_name(*st.hole_cards)]
        q = PCT[hand]
        foes = [s for s in self.alive if s != me and st.in_hand[s]]
        top = max(st.bets)
        mine = st.stacks[me] + st.bets[me]
        eff = min(mine, max(st.stacks[s] + st.bets[s] for s in foes))
        deep = eff / bb
        moved = {m.seat for m in st.history}
        raised = [m.seat for m in st.history if m.action.kind == "raise"]
        if not raised:
            waiting = [s for s in foes if s not in moved and st.stacks[s] > 0]
            limpers = [s for s in foes if s in moved]
            if deep <= JAM_DEPTH:
                gain = self.jam(st, hand, foes, None, deep)
                if st.to_call == 0:
                    return JAM if gain > 0.05 and q < 0.35 else 1
                return JAM if gain > 0 else 0
            width = OPEN[min(len(waiting), 5)] if waiting else 0.2
            # steal more from seats that give up, less from seats that don't
            loose = 1.0
            for s in waiting:
                loose *= self.looseness(s) ** 0.5
            width = clip(width / clip(loose, 0.5, 1.6) ** (0.6 if len(waiting) < 4 else 0.3), 0.1, 1.0)
            if limpers:
                width = min(width, 0.30) * 0.8
            size = OPEN_SIZE + LIMP_EXTRA * len(limpers) + (0.5 if loose > 1.4 else 0)
            if q < width:
                return self.sized(st, size * bb)
            if limpers and st.to_call and q < 0.45 and st.to_call <= 0.03 * mine:
                return 1
            return 1 if st.to_call == 0 else 0
        # facing a raise
        raiser = raised[-1]
        wide = self.range.get(raiser, (0.0, 0.2))[1]
        tc = st.to_call
        level = st.bets[me] + tc
        pot = sum(min(b, level) for b in st.bets)
        others = [s for s in foes if s != raiser]
        waiting = [s for s in others if st.stacks[s] > 0 and (s not in moved or st.bets[s] < top)]
        callers_in = [s for s in others if s in moved and s not in waiting]
        e = versus(hand, wide)
        for s in callers_in:
            if s in self.range:
                e *= clip(versus(hand, self.range[s][1]) * 1.25, 0, 1)
        committed = tc >= 0.33 * st.stacks[me] or st.stacks[raiser] <= 0.2 * top
        best, choice = 0.0, 0
        if committed or tc >= st.stacks[me]:
            # treat it as an all-in decision
            risk = min(st.stacks[me], max(st.stacks[raiser] + top - st.bets[me], tc))
            more = max(0, risk - tc)
            fold = self.settle(st, me, 0, raiser, st.pot)
            dead = clip(0.10 * len(waiting), 0, 0.35)
            ee = e * (1 - dead * 0.35)
            win = self.settle(st, me, pot + more, raiser, (st.pot - pot) - more)
            lose = self.settle(st, me, -risk, raiser, st.pot + risk)
            gain = ee * win + (1 - ee) * lose - fold
            if gain > 0:
                return JAM if more > 0 or waiting else 1
            return 0
        # re-raise all in
        if deep <= REJAM_DEPTH:
            gain = self.jam(st, hand, foes, raiser, deep)
            if gain > 0.02:
                best, choice = gain, 3
        # call
        position = self.order.index(me) > self.order.index(raiser)
        real = REALISE + (REALISE_IP if position else 0) - 0.04 * len(waiting)
        name = ORDER[hand]
        if name[0] == name[1]:
            real -= PAIR_COST
        r = e * real
        chips = r * (pot + tc) - tc * (1 + 0.5 * tc / st.stacks[me])
        unit = self.slope(st, me)
        gain = (chips - CALL_MARGIN * (pot + tc)) * unit
        if gain > best:
            best, choice = gain, 1
        # value re-raise
        if q < RERAISE * wide * (1 if len(raised) == 1 else 0.8) and choice != 3 and not (choice == 0 and deep < 14):
            size = (3.0 if position else 3.6) * top + top * len(callers_in) if len(raised) == 1 else 2.3 * top
            return self.sized(st, size)
        if choice == 3:
            return JAM
        return choice

    def slope(self, st, me):
        """Roughly the points a chip is worth."""
        return 55.0 / sum(self.start)

    def jam(self, st, hand, foes, raiser, deep):
        """Points gained over folding by going all in now."""
        me = st.seat
        mine = st.stacks[me]
        all_mine = mine + st.bets[me]
        nb = len([s for s in foes if s != raiser and st.stacks[s] > 0])
        look = self.jam_width(max(1, nb), deep)  # how wide they should think I am
        if raiser is not None:
            look = clip(0.4 * self.range.get(raiser, (0, 0.2))[1], 0.04, 0.35)
        pot = st.pot
        if raiser is None:
            fold = self.settle(st, me, 0, self.bb_seat if self.bb_seat != me else foes[0], pot)
        else:
            fold = self.settle(st, me, 0, raiser, pot)
        steal = self.settle(st, me, pot)
        none = 1.0
        value = 0.0
        for s in sorted(foes, key=lambda s: s != raiser):
            all_his = st.stacks[s] + st.bets[s]
            risk = min(all_mine, all_his)
            cost = risk - st.bets[s]
            if cost <= 0:
                chance = 1.0
                width = self.range.get(s, (0, 0.5))[1]
            else:
                dead = sum(min(b, risk) for x, b in enumerate(st.bets) if x != me and x != s)
                need = CALLER_CAUTION * cost / (CALLER_CAUTION * cost + 2 * risk + dead - cost)
                width = callers(look, need)
                loose = self.looseness(s) ** JAM_READ
                if s == raiser:
                    wide = self.range.get(s, (0, 0.2))[1]
                    width = min(wide, width * 1.1)
                    chance = clip(width / wide, 0.15, 1.0)
                else:
                    width = clip(width * loose, 0.02, 1.0)
                    chance = width
            e = versus(hand, width)
            dead = pot - st.bets[me] - st.bets[s]
            win = self.settle(st, me, st.bets[me] + risk + dead, s, st.bets[s] - risk)
            lose = self.settle(st, me, st.bets[me] - risk, s, st.bets[s] + risk + dead)
            value += none * chance * (e * win + (1 - e) * lose)
            none *= 1 - chance
        return value + none * steal - fold

    def look(self, st):
        """First sight of a new street: value every holding on it."""
        hole, board = [RANKS.index(c[0]) for c in st.hole_cards], [RANKS.index(c[0]) for c in st.board]
        self.board[st.street] = cut = study(hole, board)
        for s in self.in_hand:
            if s != st.seat:
                w = self.weight[s] if s in self.weight else self.band(s)
                self.weight[s] = w * cut[2]

    def risk(self, st, me, foes):
        """How many points a lost chip costs per point a won chip brings, for a whole stack."""
        eff = min(self.start[me], max(self.start[s] for s in foes))
        rival = max(foes, key=lambda s: self.start[s])
        stacks = list(self.start)
        now = icm(stacks, me)
        stacks[me] -= eff
        stacks[rival] += eff
        down = now - icm(stacks, me)
        stacks[me] += 2 * eff
        stacks[rival] -= 2 * eff
        up = icm(stacks, me) - now
        return clip(down / max(up, 1e-6), 1.0, 3.0), eff

    def postflop(self, st):
        me = st.seat
        equity, place, live = self.board[st.street]
        foes = [s for s in self.alive if s != me and st.in_hand[s]]
        tc, top, behind = st.to_call, max(st.bets), st.stacks[me]
        level = st.bets[me] + tc
        pot = st.pot - sum(b - level for b in st.bets if b > level)
        river = st.street == "river"
        ranges = []
        ahead = 1.0
        for s in foes:
            w = self.weight[s]
            mass = np.bincount(place, w, BINS)
            if mass.sum() <= 1e-6:
                w = live
                mass = np.bincount(place, w, BINS)
            mass = np.cumsum(mass[::-1])  # strongest first
            good = np.cumsum(np.bincount(place, w * equity, BINS)[::-1])
            total = float(mass[-1])
            ranges.append((s, mass.tolist(), good.tolist(), total))
            ahead *= float(good[-1]) / total
        mine = self.order.index(me)
        after = [s for s in foes if st.stacks[s] > 0 and self.order.index(s) > mine]
        ip = not after
        waiting = [s for s in foes if st.stacks[s] > 0 and st.bets[s] < top]  # still to answer a bet
        key = tuple(foes)
        if key not in self.risks:
            self.risks[key] = self.risk(st, me, foes)
        factor, eff = self.risks[key]
        factor = 1 + (factor - 1) * CAUTION + EDGE * self.calm()

        def cost(chips):
            return chips * (1 + (factor - 1) * min(1.0, (self.start[me] - behind + chips) / eff))

        free_run = river or not any(st.stacks[s] > 0 for s in foes)
        keep = 1.0 if free_run else KEEP_IP if ip else KEEP_OOP
        if tc == 0:
            best, choice = ahead * pot * (1.0 if river and ip else keep * CHECK_KEEP), 1
        else:
            real = min(1.0, ahead * (keep if ahead < 0.75 else 1.0))
            if tc >= behind:
                real = ahead
            value = (real - 0.04 * len(waiting)) * (pot + tc) - cost(tc) - CALL_MARGIN * pot
            best, choice = (value, 1) if value > 0 else (0.0, 0)
        if st.min_raise_to is None:
            return choice
        most = st.max_raise_to
        room = pot + tc
        tried = set()
        for f in (0.4, 0.7, 1.1, 99):
            to = top + f * room
            if f == 99:
                if behind > 2.2 * room:
                    continue
                to = most
            to = int(clip(to, st.min_raise_to, most))
            if st.bets[me] + behind - to < 0.35 * (pot + to):
                to = most
            if to in tried:
                continue
            tried.add(to)
            mine_in = to - st.bets[me]
            cap = max(st.stacks[s] + st.bets[s] for s in foes) - st.bets[me]
            chips = min(mine_in, cap)
            nobody, wins, count = 1.0, 1.0, 0.0
            for s, mass, good, total in ranges:
                if st.stacks[s] == 0:
                    c = 1.0
                else:
                    x = min(chips, st.stacks[s] + st.bets[s] - st.bets[me]) / pot
                    c = self.stubborn(s, x)
                    if st.bets[s] > 0 and tc > 0:
                        c = 1 - 0.8 * (1 - c)
                k = min(bisect_left(mass, c * total), BINS - 1)
                called = good[k] / max(mass[k], 1e-9)
                nobody *= 1 - c
                wins *= 1 - c + c * called
                count += c
            met = 1 - nobody
            if met > 0:
                share = (wins - nobody) / met
                if to < most and not river:
                    share *= keep if share < 0.75 else 1.0
                more = chips * max(1.0, count / met) - tc
                value = nobody * pot + met * (share * (pot + more) - (1 - share) * cost(chips))
            else:
                value = pot
            value -= BET_MARGIN * pot
            if value > best:
                best, choice = value, to
        return choice

    def sized(self, st, amount):
        """A raise to about ``amount``, or all in when that would commit most of the stack."""
        if st.max_raise_to is not None and amount > 0.4 * st.max_raise_to:
            return JAM
        return max(amount, 2)


gc.freeze()  # keeps the garbage collector from pausing a decision to scan the tables
