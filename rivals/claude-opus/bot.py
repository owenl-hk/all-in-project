"""All In entry: ICM-aware push/fold and exact range-versus-range equity, with per-seat reads."""

import gc
from bisect import bisect_left
from itertools import combinations_with_replacement
from time import process_time_ns

import numpy as np

from allin.bot import Action, Bot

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
SLOW_US = 500  # a decision past this much CPU makes the bot do less from then on

# The 169 starting hands, best first (ordered offline by all-in equity against good ranges), and
# the range widths, as shares of all hands, that all-in equity is worked out against at startup.
ORDER = (
    "AA KK QQ JJ TT AKs AKo 99 AQs AQo AJs 88 ATs AJo 77 ATo A9s 66 KQs A8s 55 A9o KJs KQo A7s A8o "
    "KTs 44 A5s A6s KJo A4s A7o QJs A3s A2s K9s KTo QTs 33 A5o A6o JTs A4o K8s QJo 22 A3o Q9s K7s A2o "
    "K9o QTo K6s J9s T9s K5s JTo Q8s K4s K8o J8s T8s Q9o K3s 98s K7o Q7s K2s Q6s J9o K6o J7s T9o T7s "
    "Q5s 87s 97s K5o Q4s Q8o 76s J6s Q3s T6s K4o J5s J8o 86s Q2s T8o 96s 98o K3o Q7o J4s 65s Q6o K2o "
    "75s J3s 85s T5s J7o 95s T7o 54s 87o Q5o T4s J2s 97o Q4o T3s 64s 76o 74s T2s J6o T6o 84s Q3o 53s "
    "94s 86o J5o 96o Q2o 93s 63s 43s 65o 92s J4o 73s 75o J3o 52s 83s T5o 85o 95o 82s 54o T4o J2o 62s "
    "42s 72s T3o 64o 32s 74o T2o 53o 84o 94o 93o 43o 63o 92o 73o 52o 83o 82o 42o 62o 72o 32o "
).split()
WIDTHS = (0.04, 0.08, 0.13, 0.2, 0.3, 0.42, 0.56, 0.75, 1.0)


def _tables():
    """Seven-card evaluator: T maps a sum of rank keys to a hand value, F a suit's rank mask."""
    key = np.array([0, 1, 5, 22, 98, 453, 2031, 8698, 22854, 83661, 262349, 636345, 1479181])
    hands = np.fromiter(
        (r for c in combinations_with_replacement(range(13), 7) for r in c), np.int64, 50388 * 7
    ).reshape(-1, 7)
    count = np.zeros((len(hands), 13), np.int64)
    for k in range(7):
        count[np.arange(len(hands)), hands[:, k]] += 1
    legal = count.max(1) <= 4
    count, keys = count[legal], key[hands[legal]].sum(1)
    bit = 1 << np.arange(13)
    masks = np.arange(8192)
    high = np.zeros(8192, np.int64)
    for i in range(13):
        high[1 << i : 2 << i] = 1 << i
    straight = np.zeros(8192, np.int64)
    for low in range(-1, 9):
        need = sum(1 << (12 if low + k < 0 else low + k) for k in range(5))
        straight[(masks & need) == need] = low + 5

    def top(mask, n):
        kept = 0
        for _ in range(n):
            best = high[mask]
            kept, mask = kept | best, mask & ~best
        return kept

    m1, m2, m3, m4 = ((count >= k) @ bit for k in (1, 2, 3, 4))
    one, two, trip = top(m2, 1), top(m2, 2), top(m3, 1)
    cat = 1 << 26
    v = top(m1, 5)
    v = np.where(m2 > 0, cat | one << 13 | top(m1 & ~one, 3), v)
    v = np.where(two & (two - 1) > 0, 2 * cat | two << 13 | top(m1 & ~two, 1), v)
    v = np.where(m3 > 0, 3 * cat | trip << 13 | top(m1 & ~trip, 2), v)
    v = np.where(straight[m1] > 0, 4 * cat | straight[m1], v)
    v = np.where((m3 > 0) & (m2 & ~trip > 0), 6 * cat | trip << 13 | top(m2 & ~trip, 1), v)
    v = np.where(m4 > 0, 7 * cat | m4 << 13 | top(m1 & ~m4, 1), v)
    flush = np.where(straight > 0, 8 * cat | straight, 5 * cat | top(masks, 5))
    flush[((masks[:, None] & bit) > 0).sum(1) < 5] = 0
    every = np.unique(np.concatenate([v, flush]))
    # Space the values by how often they're beaten, so an average over run-outs means something.
    ways = np.array([1, 4, 6, 4, 1])[count].prod(1)
    share = np.zeros(len(every))
    np.add.at(share, np.searchsorted(every, v), ways)
    scale = (np.arange(len(every)) + np.cumsum(share) / share.sum() * 27000).astype(np.int16)
    table = np.zeros(4 * key[12] + 3 * key[11] + 1, np.int16)
    table[keys] = scale[np.searchsorted(every, v)]
    return key, table, np.where(flush > 0, scale[np.searchsorted(every, flush)], 0).astype(np.int16)


KEY, T, F = _tables()
# Villain holdings (card = rank * 4 + suit): every pair and suited hand, and 4 of the 12 suit
# mixes of each offsuit hand, with each suit once on either card. Those count three times.
PAIRS = np.array([
    (a, b) for a in range(52) for b in range(a)
    if a >> 2 == b >> 2 or (a - b) & 3 == 0 or ((a & 3) + 1) & 3 == b & 3
])
SIZE = len(PAIRS)
_hi, _lo = PAIRS[:, 0] >> 2, PAIRS[:, 1] >> 2
COPIES = np.where((_hi == _lo) | ((PAIRS[:, 0] - PAIRS[:, 1]) & 3 == 0), 1, 3).astype(np.float32)
PAIR_KEYS = np.array([KEY[a] + KEY[b] for a in range(13) for b in range(a + 1)])
PAIR_ID = _hi * (_hi + 1) // 2 + _lo
SUITED = [[], [], [], []]  # per suit: combos with two of it, then combos with at least one
for _s in range(4):
    _a, _b = (PAIRS[:, 0] & 3) == _s, (PAIRS[:, 1] & 3) == _s
    _m = np.where(_a, 1 << _hi, 0) | np.where(_b, 1 << _lo, 0)
    for _on in (_a & _b, _a | _b):
        _ix = np.flatnonzero(_on)
        SUITED[_s].append((_ix[:, None], _m[_ix][:, None]))
HOLDS = [np.flatnonzero((PAIRS == c).any(1)) for c in range(52)]  # combos with each card
FIRST, SECOND = PAIRS[:, 0].copy(), PAIRS[:, 1].copy()
_rng = np.random.default_rng(11)
SHUFFLES = [_rng.permutation(52) for _ in range(16)]

INDEX = {name: i for i, name in enumerate(ORDER)}
_size = np.array([6 if len(n) == 2 else 4 if n[2] == "s" else 12 for n in ORDER])
_pct = (np.cumsum(_size) - _size / 2) / 1326
PCT = _pct.tolist()


def _name(a, b):
    if RANKS.index(a[0]) < RANKS.index(b[0]):
        a, b = b, a
    return a[0] + b[0] + ("" if a[0] == b[0] else "s" if a[1] == b[1] else "o")


_cards = [r + s for r in RANKS for s in "cdhs"]
NUM = {c: i for i, c in enumerate(_cards)}
COMBO_CLASS = np.array([INDEX[_name(_cards[a], _cards[b])] for a, b in PAIRS.tolist()])
COMBO_PCT = _pct[COMBO_CLASS].astype(np.float32)


def _equities(deals, seed):
    """Each starting hand's all-in equity against the top WIDTHS of hands, over random boards."""
    board = np.random.default_rng(seed).random((deals, 52)).argpartition(5, 1)[:, :5]
    ranks, suits = board >> 2, board & 3
    X = T.take(KEY[ranks].sum(1) + PAIR_KEYS[:, None], mode="clip").take(PAIR_ID, 0)
    for s in range(4):
        cols = np.flatnonzero((suits == s).sum(1) > 2)
        mask = ((suits[cols] == s) << ranks[cols]).sum(1)
        ix, m = SUITED[s][1]
        X[:, cols] = np.maximum(X[:, cols], F.take(mask))
        X[ix, cols] = np.maximum(X[ix, cols], F.take(m | mask))
    seen = np.ones((52, deals), bool)
    seen[board, np.arange(deals)[:, None]] = False

    def bits(a):
        return np.packbits(a, axis=1).view(np.uint64)

    def count(a):
        return np.bitwise_count(a).sum(1, dtype=np.int64)

    possible = bits(seen[FIRST] & seen[SECOND])
    inside = np.array(WIDTHS)[:, None] * 1326 - np.cumsum(_size) + _size
    weight = np.clip(inside / _size, 0, 1)[:, COMBO_CLASS] * COPIES
    table = np.empty((9, 169))
    for hand in range(169):
        h = int(np.argmax(COMBO_CLASS == hand))
        both = possible & possible[h]
        won = count(bits(X[h] > X) & both) + count(bits(X[h] >= X) & both)
        apart = (PAIRS[:, :, None] != PAIRS[h]).all((1, 2))
        w = weight * apart
        table[:, hand] = w @ (won / (2 * count(both))) / w.sum(1)
    return table


_eq = _equities(1024, 2)
EQ = _eq.tolist()
# CALLS[w][r]: share of hands with at least (20 + r)% equity against the top WIDTHS[w].
CALLS = [[float(_size[_eq[w] >= 0.2 + r / 100 - 1e-9].sum()) / 1326 for r in range(61)] for w in range(9)]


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


BINS = 64
RANK_BIN = np.arange(SIZE) * BINS // SIZE
ROW = np.arange(SIZE)
WIN_LANES, VALUE_LANES = np.uint64(0x0101010101010101), np.uint64(0x0001000100010001)


def add_up(a, lanes, shift):
    """Row sums of a small-integer array, adding eight bytes at a time."""
    words = a.view(np.uint64)
    total = words[:, 0]
    for k in range(1, words.shape[1]):
        total = total + words[:, k]
    return (total * lanes) >> np.uint64(shift)


def study(hole, board, width):
    """My equity against every holding, each holding's strength bucket, and their base weights.

    Uses up to ``width`` run-outs (24, 16 or 8)."""
    known = hole + board
    if len(board) == 5:
        n, r = 1, np.array([board])
    else:
        dead = np.zeros(52, bool)
        dead[known] = True
        mix = SHUFFLES[sum(known) & 15]
        if len(board) == 4:  # half the river cards, taken evenly through the ranks
            extra = np.flatnonzero(~dead)[sum(known) & 1 :: 48 // width, None]
        else:  # deal the unseen cards out in pairs, so each one turns up exactly once
            extra = mix[~dead[mix]][: min(46, 2 * width)].reshape(-1, 2)
        n = len(extra)
        r = np.empty((n, 5), np.int64)
        r[:, : len(board)] = board
        r[:, len(board) :] = extra
    ranks = r >> 2
    width = width if n > 1 else 1
    keys = np.zeros(width, np.int64)
    keys[:n] = KEY[ranks].sum(1)
    X = T.take(keys + PAIR_KEYS[:, None], mode="clip").take(PAIR_ID, 0)
    mine = T.take(keys + (KEY[hole[0] >> 2] + KEY[hole[1] >> 2]), mode="clip")
    flat = X.reshape(-1)
    shown = [c & 3 for c in board]
    for s in range(4):
        if shown.count(s) < 2:
            continue  # ignores runner-runner flushes
        on = (r & 3) == s
        count = on.sum(1)
        mask = np.zeros(width, np.int64)
        mask[:n] = (on << ranks).sum(1)
        own = sum(1 << (c >> 2) for c in hole if c & 3 == s)
        mine = np.maximum(mine, F.take(mask | own))
        for (ix, m), cols in (
            (SUITED[s][0], np.flatnonzero(count == 3)),
            (SUITED[s][1], np.flatnonzero(count > 3) if len(board) + shown.count(s) > 5 else ()),
        ):
            if len(cols):
                at = ix * width + cols
                flat[at] = np.maximum(flat.take(at), F.take(m | mask[cols]))
        if shown.count(s) > 3:
            X = np.maximum(X, F.take(mask))
            flat = X.reshape(-1)
    live = COPIES.copy()
    for c in known:
        live[HOLDS[c]] = 0
    if n == 1:
        strength = flat
        equity = ((mine > flat) + (mine >= flat).astype(np.float32)) * np.float32(0.5)
    else:
        mine[n:] = -1
        X[:, n:] = 0
        # a villain can't hold a card that comes on the board
        uses = np.zeros(52, np.int64)
        uses[extra] = 1
        left = n - uses.take(FIRST) - uses.take(SECOND)
        uses[extra] = np.arange(n)[:, None] - (width - 1)  # each used card's column, else the last
        at = ROW * width + width - 1
        flat[at + uses.take(FIRST)] = 0
        flat[at + uses.take(SECOND)] = 0
        if len(board) == 3:
            left += (uses.take(FIRST) == uses.take(SECOND)) & (uses.take(FIRST) < 0)
        full = np.empty_like(X)
        full[:] = mine
        wins = add_up((full > X).view(np.uint8) + (full >= X).view(np.uint8), WIN_LANES, 56)
        part = np.float32(0.5) / left.astype(np.float32)
        equity = (wins.astype(np.float32) - (2 * (n - left)).astype(np.float32)) * part
        strength = (add_up(X >> 6, VALUE_LANES, 48).astype(np.float32) * part * 100).astype(np.int16)
    place = np.empty(SIZE, np.int64)
    place[np.argsort(strength, kind="stable")] = RANK_BIN  # 0 is weakest, BINS - 1 strongest
    return equity, place, live


JAM = 10**9


def ramp(x, middle, width, low):
    """From ``low`` up to 1 as x passes ``middle``."""
    return np.minimum(np.maximum((x - middle) * (1.0 / width) + 0.5, low), 1.0)


class Seat:
    """What we've seen one opponent do at this table."""

    __slots__ = ("raises", "raises_due", "calls", "calls_due", "bets", "bets_due", "folds", "folds_due")

    def __init__(self):
        self.raises = self.raises_due = self.calls = self.calls_due = 0.0
        self.bets = self.bets_due = self.folds = self.folds_due = 0.0


class RangeBot(Bot):
    def __init__(self):
        self.seats = [Seat() for _ in range(10)]
        self.hand = None
        self.width = 24  # run-outs to deal; cut for good if this machine turns out to be slow

    def act(self, state):
        self.began = process_time_ns()
        try:
            action = self.decide(state)
        except Exception:
            action = None
        if self.spent() > SLOW_US and self.width > 8:
            self.width -= 8
        return self.legal(state, action)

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
        seat = self.seats[s]
        deep = min(self.start[s], max(self.start[x] for x in self.in_hand if x != s)) / bb
        if not self.raisers:
            width = self.first_in(self.behind(s), deep)
            seat.raises_due += width
            if kind == "raise":
                seat.raises += 1
                loose = self.ratio(s)
                self.range[s] = (0.0, clip(width * loose, 0.03, 0.95))
            elif kind == "call":
                self.range[s] = (0.5 * width, clip(width + 0.35, 0.3, 1.0))
            else:
                self.range[s] = (min(width, 0.3), 1.0)
            return
        raiser = self.raisers[-1]
        wide = self.range.get(raiser, (0.0, 0.2))[1]
        seat.calls_due += 1
        loose = self.looseness(s)
        if kind == "call":
            seat.calls += 1
            if s in self.range and self.range[s][0] == 0.0:
                self.range[s] = (0.25 * self.range[s][1], self.range[s][1] * 0.75)
            else:
                cheap = due / (self.pot + due)
                width = CALL_WIDTH * loose * (1.5 if cheap < 0.3 else 1.0) * (0.5 + 1.5 * wide) / len(self.raisers)
                jam = due >= 0.6 * self.start[s]
                self.range[s] = (0.0 if jam else 0.15 * width, clip(width * (0.75 if jam else 1.0), 0.04, 0.9))
        elif kind == "raise":
            seat.calls += 1
            before = self.range.get(s, (0.0, 1.0))[1]
            width = clip(0.36 * wide * loose ** 0.5, 0.015, 0.5) * (1 if len(self.raisers) == 1 else 0.8)
            if deep < 14:
                width *= 1.4
            self.range[s] = (0.0, min(before, width))

    def note_post(self, s, kind, paid, due, top, bb):
        seat = self.seats[s]
        pot = self.pot
        if due == 0:
            seat.bets_due += 1
            seat.bets += kind == "raise"
        else:
            x = due / max(1, pot - due)
            seat.folds_due += x / (1 + x)
            seat.folds += kind == "fold"
        if kind != "fold" and s in self.weight and self.street in self.board and self.spent() < SLOW_US:
            self.narrow(s, kind, paid, due, pot)

    def ratio(self, s):
        """How much looser than the prior this seat raises first in."""
        k = RAISE_PRIOR * 0.3
        seat = self.seats[s]
        return clip((seat.raises + k) / (seat.raises_due + k), 0.25, 4.0)

    def looseness(self, s):
        """How much more often than the prior this seat continues against a raise."""
        seat = self.seats[s]
        return clip((seat.calls + 1.2) / (0.22 * seat.calls_due + 1.2), 0.3, 3.5)

    def stubborn(self, s, x):
        """The share of a seat's range that continues against a bet of ``x`` pots."""
        seat = self.seats[s]
        k = FOLD_PRIOR * 0.4
        foldy = (seat.folds + k * FOLDY) / (seat.folds_due + k)
        return clip(1 - x / (1 + x) * foldy, MIN_CALL, 1.0)

    def betting(self, s):
        seat = self.seats[s]
        return clip((seat.bets + BET_PRIOR * BET_RATE) / (seat.bets_due + BET_PRIOR), 0.03, 0.95)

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
            if q < width:
                size = OPEN_SIZE + LIMP_EXTRA * len(limpers) + (0.5 if loose > 1.4 else 0)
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
        if name[-1] == "s":
            real += 0.05
        if deep > 30 and len(name) == 2:
            real += 0.08
        elif len(name) == 3 and name[2] == "o" and RANKS.index(name[1]) < 7:
            real -= 0.06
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
                loose = clip(self.looseness(s), 0.5, 2.0) ** 0.5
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
        hole, board = [NUM[c] for c in st.hole_cards], [NUM[c] for c in st.board]
        self.board[st.street] = cut = study(hole, board, self.width)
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
        factor = 1 + (factor - 1) * CAUTION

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
