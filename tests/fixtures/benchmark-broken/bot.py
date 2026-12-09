from allin.bot import Bot


class BrokenBot(Bot):
    def act(self, state):
        raise RuntimeError("intentional benchmark regression")
