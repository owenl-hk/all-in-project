from random import Random

from allin.bot import Action, Bot


# Each suit occupies 13 bits. Higher bits within a suit are higher ranks.
MASK = 8191
DECK = tuple(1 << i for i in range(52))
CARD = dict(zip((r + s for s in "cdhs" for r in "23456789TJQKA"), DECK))
TOP = [0] * 8192
FIVE = [0] * 8192
STRAIGHT = [0] * 8192

for m in range(1, 8192):
    TOP[m] = 1 << (m.bit_length() - 1)
    v = m
    while v.bit_count() > 5:
        v &= v - 1
    FIVE[m] = v
    runs = m & (m >> 1) & (m >> 2) & (m >> 3) & (m >> 4)
    STRAIGHT[m] = runs.bit_length() + 4 if runs else (4 if m & 4111 == 4111 else 0)


def score(cards):
    a, b = cards & MASK, (cards >> 13) & MASK
    c, d = (cards >> 26) & MASK, cards >> 39
    ab, cd = a & b, c & d
    ranks = a | b | c | d
    pairs = ab | cd | ((a | b) & (c | d))
    trips = (ab & (c | d)) | (cd & (a | b))

    flush = 0
    if a.bit_count() >= 5:
        flush = a
    elif b.bit_count() >= 5:
        flush = b
    elif c.bit_count() >= 5:
        flush = c
    elif d.bit_count() >= 5:
        flush = d

    if flush and STRAIGHT[flush]:
        return (8, STRAIGHT[flush], 0)
    if ab & cd:
        q = ab & cd
        return (7, q, TOP[ranks ^ q])
    t = TOP[trips]
    if t and (pairs ^ t):
        return (6, t, TOP[pairs ^ t])
    if flush:
        return (5, FIVE[flush], 0)
    if STRAIGHT[ranks]:
        return (4, STRAIGHT[ranks], 0)
    if t:
        rest = ranks ^ t
        k = TOP[rest]
        return (3, t, k | TOP[rest ^ k])
    p = TOP[pairs]
    if p:
        p2 = TOP[pairs ^ p]
        if p2:
            return (2, p | p2, TOP[ranks ^ p ^ p2])
        rest = ranks ^ p
        k = TOP[rest]
        k |= TOP[rest ^ k]
        return (1, p, k | TOP[rest ^ k])
    return (0, FIVE[ranks], 0)


# Rows and columns run from deuce to ace. Suited hands are above the diagonal.
# Each four-digit entry holds two estimated heads-up equity percentages:
# the first against a random hand, the second against a tight raising range.
PREFLOP = [row.split() for row in """
5139 3629 3729 3830 3830 3828 4028 4228 4629 4830 5030 5233 5838
3126 5439 3930 3931 4029 4028 4128 4329 4528 4729 5031 5332 5737
3326 3627 5639 4132 4131 4231 4229 4429 4730 4931 5332 5634 6039
3526 3627 3929 6140 4432 4431 4531 4530 4830 5031 5331 5634 6037
3324 3726 3828 3928 6340 4632 4531 4732 4931 5130 5431 5734 6038
3423 3826 3926 3927 4329 6541 4833 4832 5031 5232 5531 5532 6137
3624 3725 3925 4328 4328 4529 6944 5133 5132 5534 5633 5934 6138
4025 4026 4125 4327 4428 4730 4830 7249 5435 5635 5734 6136 6239
4225 4326 4425 4526 4627 4627 5029 5232 7553 5836 6036 6137 6445
4426 4626 4726 4726 4627 4927 5230 5432 5432 7858 6339 6339 6549
4726 4827 4927 5027 5127 5228 5430 5631 5732 5834 8064 6443 6755
5129 5128 5229 5228 5528 5530 5529 5831 6034 6035 6240 8371 6862
5533 5635 5735 5735 5734 5934 6036 6136 6442 6446 6553 6560 8584
""".strip().splitlines()]

# Each batch covers every unseen card as a possible opponent hole card.
# Two distinct offsets supply runouts without duplicating either hole card.
rng = Random(739511)
BATCH = {}
for size in (45, 46, 47):
    batches = []
    for _ in range(32):
        order = list(range(size))
        rng.shuffle(order)
        offsets = [0, 1] + rng.sample(range(2, size), 2)
        batches.append(tuple(
            tuple(order[(i + k) % size] for k in offsets)
            for i in range(0, size, 2)
        ))
    BATCH[size] = batches

CHECK, CALL, FOLD = Action.check(), Action.call(), Action.fold()


def raise_to(s, target):
    if s.min_raise_to is None or s.max_raise_to is None:
        return CALL if s.to_call else CHECK
    return Action.raise_to(min(s.max_raise_to, max(s.min_raise_to, int(target))))


def rollout(s, pressure, opponents):
    board = sum(CARD[c] for c in s.board)
    hole = CARD[s.hole_cards[0]] | CARD[s.hole_cards[1]]
    known = board | hole
    deck = [c for c in DECK if not c & known]
    left = 5 - len(s.board)
    board_class = score(board)[0]
    fixed = score(known) if left == 0 else None
    seed = (known ^ (known >> 17) ^ (known >> 31)) + 7 * s.hand_number
    wins = mass = ties = 0.0

    for i, j, k, l in BATCH[len(deck)][seed % 32]:
        villain = board | deck[i] | deck[j]
        run = deck[k] if left else 0
        if left == 2:
            run |= deck[l]
        hero = fixed or score(known | run)
        other = score(villain | run)
        weight = 1.0
        if pressure:
            made = score(villain)[0] if left else other[0]
            improvement = made - board_class
            weight += pressure * (4 if improvement >= 2 else 1 if improvement else 0)
        mass += weight
        wins += weight * (hero > other)
        ties += weight * (hero == other)

    # Approximate multiway equity from one range-conditioned opponent.
    share = (wins + ties / (opponents + 1)) / mass
    return share * ((wins + ties) / mass) ** (0.72 * (opponents - 1))


class PlacementBot(Bot):
    def __init__(self):
        self.hand = None
        self.seen = 0
        self.folds = [2] * 6
        self.responses = [4] * 6
        self.raises = [2] * 6
        self.turns = [12] * 6

    def act(self, s):
        if s.hand_number != self.hand:
            self.hand, self.seen = s.hand_number, 0
        for m in s.history[self.seen:]:
            self.turns[m.seat] += 1
            self.raises[m.seat] += m.action.kind == "raise"
            if m.action.kind in ("fold", "call", "raise"):
                self.responses[m.seat] += 1
                self.folds[m.seat] += m.action.kind == "fold"
        self.seen = len(s.history)

        seat, bb, call = s.seat, s.big_blind, s.to_call
        stack, own = s.stacks[seat], s.bets[seat]
        rivals = [i for i, live in enumerate(s.in_hand) if live and i != seat]
        n = len(rivals)
        if not n:
            return CHECK if not call else CALL

        active = sum(live or chips > 0 for live, chips in zip(s.in_hand, s.stacks))
        cover = max(s.stacks[i] + s.bets[i] for i in rivals)
        effective = min(stack + own, cover) / bb
        risk = (0.075 + 0.018 * max(0, active - 3)) if active > 2 else 0.0
        if active > 2 and any(0 < v < stack / 3 for i, v in enumerate(s.stacks) if i != seat):
            risk += 0.045

        # Remove current-street contributions above the most we can contest.
        pot = s.pot - sum(max(0, bet - own - stack) for bet in s.bets)
        price = call / max(1, pot + call)
        fold_rate = sum(self.folds[i] / self.responses[i] for i in rivals) / n
        passive = CHECK if not call else FOLD
        stay = CALL if call else CHECK
        raised = [m for m in s.history if m.street == s.street and m.action.kind == "raise"]
        aggr = self.raises[raised[-1].seat] / self.turns[raised[-1].seat] if raised else 0.16

        if not s.board:
            a, b = s.hole_cards
            x, y = sorted(("23456789TJQKA".index(a[0]), "23456789TJQKA".index(b[0])))
            row, col = (x, y) if a[1] == b[1] else (y, x)
            entry = PREFLOP[row][col]
            loose, tight = int(entry[:2]) / 100, int(entry[2:]) / 100
            limps = sum(m.action.kind == "call" for m in s.history)
            deep_bonus = (0.025 if x == y or a[1] == b[1] else 0) if effective > 22 else 0

            if not raised:
                cutoff = 0.465 + 0.020 * (n - 1) + 0.012 * min(limps, 3)
                if seat == s.button or active == 2:
                    cutoff -= 0.035
                if effective <= 5:
                    cutoff -= 0.055
                if loose + deep_bonus >= cutoff:
                    if effective <= 11:
                        return raise_to(s, stack + own)
                    return raise_to(s, bb * (2.35 + 0.9 * limps + (fold_rate < 0.30)))
                if price < 0.19 and loose + deep_bonus > 0.455 and effective > 12:
                    return stay
                return passive

            last = max(s.bets) / bb
            mix = min(1.0, 0.43 + 0.028 * min(last, 12) + 0.22 * (len(raised) > 1))
            mix = max(0.15, mix - 1.7 * max(0, aggr - 0.18) - 0.15 * (active == 2))
            equity = loose + (tight - loose) * mix
            callers = sum(s.bets[i] >= max(s.bets) for i in rivals)
            equity **= 1 + 0.68 * max(0, callers - 1)

            if tight > 0.65 or (tight > 0.52 and (effective < 17 or aggr > 0.27)):
                target = max(s.bets) * (3.1 + 0.65 * max(0, callers - 1))
                return raise_to(s, stack + own if target > 0.38 * effective * bb else target)

            required = price + risk * min(1, call / max(1, stack) * 1.8)
            if call < stack and effective > last * 2:
                required += 0.11 + 0.025 * (n - 1) - deep_bonus
            return stay if equity >= required else passive

        fraction = call / max(1, pot - call)
        pressure = min(
            5.0,
            (0.8 + 2.2 * fraction + (len(raised) > 1)) * max(0.4, 1.35 - 2 * aggr),
        ) if call else 0
        if len(s.board) == 5 and score(sum(CARD[c] for c in s.board)) == (8, 13, 0):
            return stay

        equity = rollout(s, pressure, n)
        salt = (
            CARD[s.hole_cards[0]].bit_length() * 43
            + CARD[s.hole_cards[1]].bit_length() * 17 + s.hand_number * 31
        ) % 101

        if call:
            need = price + risk * min(1, 2 * call / max(1, stack))
            need += (0.055 if len(s.board) < 5 else 0.025) + 0.035 * (len(raised) > 1)
            if equity < need:
                return passive
            if equity < 0.78 + 0.04 * (n > 1):
                return stay
        else:
            value = 0.60 if n == 1 else 0.56
            if equity < value:
                bluff = (
                    n == 1 and not raised and fold_rate > 0.33
                    and salt < 12 + 14 * (seat == s.button)
                    and (len(s.board) == 5 or equity > 0.23)
                )
                return raise_to(s, own + pot * 0.42) if bluff else CHECK

        sizing = 0.48 if equity < 0.70 else 0.76 if equity < 0.87 else 1.0
        if fold_rate < 0.27 and equity > 0.78:
            sizing = 1.25
        target = own + call + (pot + call) * sizing
        if target >= 0.72 * min(stack + own, cover):
            target = stack + own
        return raise_to(s, target)
