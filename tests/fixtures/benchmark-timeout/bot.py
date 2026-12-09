from time import sleep

from allin.bot import Action, Bot


class SlowOnceBot(Bot):
    def __init__(self):
        self.delayed = False

    def act(self, state):
        if not self.delayed:
            self.delayed = True
            sleep(0.01)
        return Action.check() if state.to_call == 0 else Action.fold()
