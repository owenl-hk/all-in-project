from __future__ import annotations

import random

from allin.bot import Action, Bot, GameState
from allin.cards import HIGH_CARD, STRAIGHT, TWO_PAIR, category, chen, rank

class U2(Bot):
    def __init__(self):
        self.rng = random.Random(2)

    def act(self, state: GameState) -> Action:
        score = chen(state.hole_cards)
        if state.street == "preflop":
            if _bb_stack(state) <= 10:
                return _legal_raise(state, 10**9) if score >= 5 else _check_fold(state)
            if score >= 9 or (score >= 6 and state.to_call <= state.big_blind):
                return _legal_raise(state, 2.5 * max(state.bets) + state.big_blind)
            if score >= 4 and state.to_call <= 4 * state.big_blind:
                return Action.call()
            return _check_fold(state)
        s = _strength(state)
        if s >= 2 or (s == 1 and state.to_call == 0):
            return _legal_raise(state, max(state.bets) + state.pot * 3 // 4)
        if _draw(state) and state.to_call <= state.pot // 2:
            return Action.call() if state.to_call else _legal_raise(state, state.pot * 2 // 3)
        if state.to_call == 0 and self.rng.random() < 0.35:
            return _legal_raise(state, state.pot * 2 // 3)
        if s == 1 and state.to_call <= state.pot // 2:
            return Action.call()
        return _check_fold(state)

def _legal_raise(state, amount):
    if state.min_raise_to is None or state.max_raise_to is None:
        return Action.call()
    return Action.raise_to(min(max(int(amount), state.min_raise_to), state.max_raise_to))


def _check_fold(state):
    return Action.check() if state.to_call == 0 else Action.fold()


def _bb_stack(state):
    return (state.stacks[state.seat] + state.bets[state.seat]) / max(1, state.big_blind)


def _strength(state):
    """0 nothing, 1 weak pair, 2 top pair+, 3 two pair+, 4 straight+."""
    mine = category(state.hole_cards + state.board)
    board = category(state.board) if state.board else HIGH_CARD
    if mine <= board:
        return 0
    if mine >= STRAIGHT:
        return 4
    if mine >= TWO_PAIR:
        return 3
    top = max(rank(c) for c in state.board)
    if any(rank(c) >= top for c in state.hole_cards) or rank(state.hole_cards[0]) == rank(state.hole_cards[1]) > top:
        return 2
    return 1


def _draw(state):
    cards = state.hole_cards + state.board
    if len(state.board) >= 5:
        return False
    for s in "cdhs":
        if sum(c[1] == s for c in cards) == 4 and any(c[1] == s for c in state.hole_cards):
            return True
    ranks = {rank(c) for c in cards}
    if 14 in ranks:
        ranks.add(1)
    return any(all(t + k in ranks for k in range(4)) and t - 1 not in ranks and t + 4 not in ranks for t in ranks)


def _opponents(state):
    return sum(1 for i, live in enumerate(state.in_hand) if live and i != state.seat)

