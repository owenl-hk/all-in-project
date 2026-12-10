"""Independent, deterministic reference strategy for the pinned game."""

import tomllib
from pathlib import Path

from allin.bot import CALL, CHECK, FOLD, RAISE, Action, Bot
from allin.cards import (
    FLUSH, FULL_HOUSE, HIGH_CARD, PAIR, QUADS, RANKS, STRAIGHT, STRAIGHT_FLUSH,
    TRIPS, TWO_PAIR, category, chen, rank,
)


_CARD_BITS = {
    rank_code + suit: (rank_index, 1 << rank_index, suit_index)
    for rank_index, rank_code in enumerate(RANKS, 1)
    for suit_index, suit in enumerate("cdhs")
}


def _has_straight(mask):
    mask |= mask >> 13
    runs = mask & (mask >> 1)
    return bool(runs & (runs >> 2) & (mask >> 4))


def _category(cards):
    counts = [0] * 14
    suits = [0] * 4
    ranks = 0
    for card in cards:
        rank_index, bit, suit = _CARD_BITS[card]
        counts[rank_index] += 1
        suits[suit] |= bit
        ranks |= bit
    flush = max(suits, key=int.bit_count)
    has_flush = flush.bit_count() >= 5
    if has_flush and _has_straight(flush):
        return STRAIGHT_FLUSH
    if 4 in counts:
        return QUADS
    trips = 3 in counts
    pairs = counts.count(2)
    if trips and (pairs or counts.count(3) > 1):
        return FULL_HOUSE
    if has_flush:
        return FLUSH
    if _has_straight(ranks):
        return STRAIGHT
    if trips:
        return TRIPS
    if pairs > 1:
        return TWO_PAIR
    if pairs:
        return PAIR
    return HIGH_CARD


def _load_profile():
    with Path(__file__).with_name("event.toml").open("rb") as profile:
        values = tomllib.load(profile)
    metric = values["scoring_metric"]
    cap = values["hand_cap"]
    stack = values["starting_stack"]
    blinds = tuple(tuple(level) for level in values["blind_levels"])
    points = values["points"]
    if (
        metric not in ("table_points", "chips")
        or type(points) is not list or len(points) != 6
        or any(type(payout) is not int or payout < 0 for payout in points)
        or any(higher <= lower for higher, lower in zip(points, points[1:]))
        or type(cap) is not int or cap < 1
        or type(stack) is not int or stack < 1
        or not blinds
        or any(
            len(level) != 2 or any(type(value) is not int for value in level)
            or not 0 < level[0] <= level[1]
            for level in blinds
        )
    ):
        raise ValueError("invalid event profile")
    # Scale the bust-risk discount by the loss from an equal share to last place.
    bust_discount = 0.06 * (1 / 6 - points[-1] / sum(points)) / (1 / 6 - 0.04)
    return (metric, cap, stack, blinds), bust_discount


def _give_up(state):
    return Action.fold() if state.to_call else Action.check()


def _passive(state):
    return Action.call() if state.to_call else Action.check()


def _raise_to(state, target):
    if state.min_raise_to is None or state.max_raise_to is None:
        return _passive(state)
    return Action.raise_to(min(state.max_raise_to, max(state.min_raise_to, target)))


def _legal(action, state):
    if not isinstance(action, Action):
        return False
    if action.kind == RAISE:
        low, high = state.min_raise_to, state.max_raise_to
        return (
            type(action.amount) is int and low is not None and high is not None
            and low <= action.amount <= high
        )
    return action.amount == 0 and (
        action.kind == CALL
        or (action.kind == CHECK and state.to_call == 0)
        or (action.kind == FOLD and state.to_call > 0)
    )


def _starter(state):
    if state.street == "preflop":
        strength = chen(state.hole_cards)
        if strength >= 9 and state.min_raise_to is not None:
            return Action.raise_to(state.min_raise_to)
        if strength >= 6 and state.to_call <= 2 * state.big_blind:
            return Action.call()
    elif category(state.hole_cards + state.board) >= PAIR and state.to_call <= state.pot // 3:
        return Action.call()
    return _give_up(state)


def _preflop(state, opponents, stack, price):
    bb = state.big_blind
    effective = min(stack + state.bets[state.seat], max(state.stacks[i] + state.bets[i] for i in opponents))
    seat_count = len(state.in_hand)
    position = (state.seat - state.button) % seat_count
    late = position == 0 or not any(
        (i - state.button) % seat_count in range(position + 1, seat_count) for i in opponents
    )
    high, low = sorted(map(rank, state.hole_cards), reverse=True)
    score = chen(state.hole_cards)
    if high == 14 and low >= 10:
        score += 1
    raised = max(state.bets) > bb
    open_threshold = 7 + (len(opponents) >= 4) - late

    if not raised:
        if score >= open_threshold:
            if effective <= 8 * bb and score >= open_threshold + 1:
                return _raise_to(state, effective)
            if effective <= 12 * bb:
                return _raise_to(state, 2 * bb)
            return _raise_to(state, 3 * bb + state.pot - sum(state.bets))
        if score >= open_threshold - 2 and price <= 0.19:
            return _passive(state)
    else:
        if score >= 14 and state.to_call <= stack // 3:
            target = max(state.bets) + min(state.pot, effective)
            return _raise_to(state, target)
        if score >= 12 or (score >= 9 and price <= 0.24 and state.to_call <= 4 * bb):
            return _passive(state)
    return _give_up(state)


def _postflop_strength(state):
    hole = state.hole_cards
    board = state.board
    cards = hole + board
    made = _category(cards)
    if made > _category(board):
        if made >= TRIPS:
            return 4
        board_ranks = [rank(card) for card in board]
        high, low = sorted(map(rank, hole), reverse=True)
        matches = int(high in board_ranks) + int(low in board_ranks)
        if made == TWO_PAIR and matches == 2 and high != low:
            return 4
        if max(board_ranks) in (high, low) or high == low > max(board_ranks):
            return 3
        return 2
    if made == FLUSH and any(
        sum(other[1] == card[1] and rank(other) < rank(card) for other in board) >= 1
        and sum(other[1] == card[1] for other in board) >= 4
        for card in hole
    ):
        return 4
    if state.street != "river" and made < STRAIGHT and any(
        sum(other[1] == suit for other in cards) == 4 for suit in {card[1] for card in hole}
    ):
        return 1
    return 0


def _unbeatable_straight_over_board(state):
    board = state.board
    if any(sum(card[1] == suit for card in board) >= 3 for suit in "cdhs"):
        return False
    board_ranks = 0
    for card in board:
        board_ranks |= _CARD_BITS[card][1]
    if board_ranks.bit_count() != 5 or not _has_straight(board_ranks):
        return False
    hero_ranks = board_ranks
    for card in state.hole_cards:
        hero_ranks |= _CARD_BITS[card][1]
    board_ranks |= board_ranks >> 13
    hero_ranks |= hero_ranks >> 13
    for low in range(9, -1, -1):
        run = 0b11111 << low
        # Two opponent hole cards can complete any run with three board ranks.
        if (board_ranks & run).bit_count() >= 3:
            return hero_ranks & run == run and board_ranks & run != run
    return False


def _postflop(state, opponents, stack, price, bust_discount):
    strength = _postflop_strength(state)
    if strength == 0 and state.to_call and state.street == "river" and _unbeatable_straight_over_board(state):
        return Action.call()
    if strength == 4 or (strength == 3 and not state.to_call):
        size = state.pot * (2 if strength == 4 else 1) // 3
        if not state.to_call or price <= 0.28:
            return _raise_to(state, max(state.bets) + size)
    if state.to_call:
        limit = (0.0, 0.18, 0.22, 0.34, 0.50)[strength]
        if strength < 4:
            limit -= 0.035 * (len(opponents) - 1)
            if state.to_call >= stack:
                limit -= bust_discount
        if price <= limit:
            return Action.call()
    return _give_up(state)


def _covered_call_pot(state, opponents):
    street_cap = state.bets[state.seat] + state.to_call
    collected = state.pot - sum(state.bets)
    if collected < 0 or not opponents or max(state.bets[i] for i in opponents) < street_cap:
        return None
    # A player with chips left paid the full uniform ante and matched every
    # completed street. Keep folded contributions up to the cap, but leave
    # newly formed side pots out.
    return collected + sum(min(bet, street_cap) for bet in state.bets) + state.to_call


class ChallengerBot(Bot):
    def __init__(self):
        try:
            self._profile, self._bust_discount = _load_profile()
        except Exception:
            self._profile = None

    def _decide(self, state):
        metric, cap, starting_stack, blinds = self._profile
        if (
            not 1 <= state.hand_number <= cap
            or not 1 <= state.blind_level <= len(blinds)
            or (state.small_blind, state.big_blind) != blinds[state.blind_level - 1]
            or sum(state.stacks) + state.pot != starting_stack * len(state.stacks)
            or len(state.hole_cards) != 2
            or len(state.board) != {"preflop": 0, "flop": 3, "turn": 4, "river": 5}[state.street]
        ):
            raise ValueError("unsupported game state")
        opponents = [i for i, active in enumerate(state.in_hand) if active and i != state.seat]
        stack = state.stacks[state.seat]
        if state.to_call and state.to_call == stack:
            contestable = _covered_call_pot(state, opponents)
            if contestable is None:
                return _give_up(state)
            price = state.to_call / contestable
        else:
            price = state.to_call / (state.pot + state.to_call)
        if state.street == "preflop":
            return _preflop(state, opponents, stack, price)
        bust_discount = 0.0
        if metric == "table_points":
            bust_discount = self._bust_discount if state.hand_number == cap else 0.06
        return _postflop(state, opponents, stack, price, bust_discount)

    def act(self, state):
        try:
            if self._profile is not None:
                action = self._decide(state)
                if _legal(action, state):
                    return action
        except Exception:
            pass
        try:
            action = _starter(state)
            if _legal(action, state):
                return action
        except Exception:
            pass
        return _give_up(state)
