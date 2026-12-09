"""Held-out pot-pressure family; deterministic and stateless."""

from allin.bot import Action, Bot
from allin.cards import PAIR, TWO_PAIR, category, chen


class PotPressure(Bot):
    def act(self, state):
        if state.street == "preflop":
            strength = chen(state.hole_cards)
            if strength >= 8 and state.to_call <= 3 * state.big_blind:
                return self._bet(state, 3 * state.big_blind)
            if strength >= 6 and state.to_call <= 2 * state.big_blind:
                return Action.call()
        else:
            made = category(state.hole_cards + state.board)
            board = category(state.board)
            if not state.to_call or (made >= TWO_PAIR and made > board):
                return self._bet(state, state.pot)
            if made >= PAIR and made > board and 2 * state.to_call <= state.pot:
                return Action.call()
        return Action.fold() if state.to_call else Action.check()

    @staticmethod
    def _bet(state, size):
        if state.min_raise_to is None or state.max_raise_to is None:
            return Action.call() if state.to_call else Action.check()
        target = max(state.bets) + size
        return Action.raise_to(min(state.max_raise_to, max(state.min_raise_to, target)))
