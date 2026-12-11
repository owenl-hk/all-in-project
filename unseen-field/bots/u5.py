from __future__ import annotations

import random

from allin.bot import Action, Bot, GameState
from allin.cards import HIGH_CARD, STRAIGHT, TWO_PAIR, category, chen, rank

class U5(Bot):
    def act(self, state: GameState) -> Action:
        n = len(state.stacks)
        live = [i for i in range(n) if state.stacks[i] + state.bets[i] > 0]
        pos = (state.seat - state.button) % n
        late = pos == 0 or pos >= n - 2
        score = chen(state.hole_cards)
        if state.street == "preflop":
            depth = _bb_stack(state)
            if depth <= 15:
                return _legal_raise(state, 10**9) if score >= (7 if late else 9) else _check_fold(state)
            opened = max(state.bets) > state.big_blind
            if not opened:
                if score >= (7 if late else 9):
                    return _legal_raise(state, 2.5 * state.big_blind + state.big_blind * sum(1 for i in live if state.bets[i] == state.big_blind and i != state.seat) // 2)
                return _check_fold(state)
            if score >= 12:
                return _legal_raise(state, 3 * max(state.bets))
            if score >= 9 and state.to_call <= 0.15 * depth * state.big_blind:
                return Action.call()
            return _check_fold(state)
        s = _strength(state)
        draw = _draw(state)
        opps = _opponents(state)
        eq = {0: 0.12, 1: 0.35, 2: 0.6, 3: 0.8, 4: 0.9}[s] - 0.05 * (opps - 1)
        if draw:
            eq = max(eq, 0.32 if len(state.board) == 3 else 0.18)
        odds = state.to_call / max(1, state.pot + state.to_call)
        if s >= 3 or (s == 2 and opps <= 2):
            if state.to_call == 0 or s >= 3:
                return _legal_raise(state, max(state.bets) + state.pot * 2 // 3)
        if state.to_call == 0:
            if draw and late:
                return _legal_raise(state, state.pot // 2)
            return Action.check()
        return Action.call() if eq > odds + 0.05 else Action.fold()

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

