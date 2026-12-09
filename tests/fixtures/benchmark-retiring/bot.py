from allin.bot import Action, Bot


class RetiringBot(Bot):
    def act(self, state):
        if state.hand_number > 1:
            raise SystemExit(0)
        return Action.check() if state.to_call == 0 else Action.fold()
