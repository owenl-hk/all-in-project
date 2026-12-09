# Verified competition requirements

Source: official starter kit README at <https://github.com/KernlDigital/all-in-kit>, pinned in this repository by the `vendor/all-in-kit` submodule. Verified on 2026-12-09 against upstream commit `5b2b58fe4558e87c3bc6c4835041a9321900a8db`.

These are the only requirements currently treated as verified. Update this file whenever the upstream kit changes or another official source is supplied.

## Event and setup

- Competition: All In, Friday 11 December 2026 at Central Tech, Liverpool.
- Use `uv` with Python 3.11 or later.
- The official kit is cloned from `https://github.com/KernlDigital/all-in-kit`.
- The starter bot can be tested with `uv run allin play examples/starter_bot.py` from the kit.

## Bot interface

- A bot is one class with an `act(state)` method returning an action.
- Legal returned actions are `Action.fold()`, `Action.check()`, `Action.call()` and `Action.raise_to(amount)`.
- Raise amounts are totals for the current street.
- The bot may import only the Python standard library, `allin` and `numpy` on the competition server.

## Runtime limits

- Each decision receives 1ms of server computing time; a slower decision folds, or checks when checking is free.
- The bot receives 1 second of computing time to start at each table.
- Large lookup tables should be built beforehand, shipped as files beside the bot, and loaded at import time.
- A spare copy plays three made-up turns at startup, and the constructor runs twice.
- If the bot crashes, it restarts for the next hand with memory gone.
- Three crashes make the bot fold for the rest of that table.

## Game format

- No-limit Texas hold'em.
- Six bots per table.
- Each bot starts with 2,000 chips.
- Blinds start at 10/20 and increase every 25 hands through: 15/30, 25/50, 50/100, 75/150, 100/200, 150/300, then 200/400.
- A table ends when one bot has every chip or after 200 hands.
- Finishing-place points are 40, 25, 15, 10, 6 and 4.
- Bots still in at hand 200 share remaining places by ICM on their stacks.
- Standing is average points per table over many tables.
- House bots are `tag` (tight-aggressive), `caller` (calls everything) and `random`.

## Local testing

- `uv run allin play my_bot.py` plays 100 tables against house bots.
- `uv run allin play my_bot.py --against tag,examples/starter_bot.py` selects opponents.
- `uv run allin play my_bot.py --show 1` prints every hand of table 1.
- `allin play` applies the same 1ms wall-clock limit locally; occasional timeouts on a busy machine are normal.

## Submission

- Use the private submission link from the competition emails.
- Uploads open at 4:30pm on the competition night.
- Submit either a `.py` file or a zip up to 4MB with `bot.py` at the top level.
- Each upload is checked.
- The newest passing upload plays practice tables until 6pm, when it is locked in for the final.

## Twist

- At 4:15pm on the competition night, the organisers will reveal a twist that changes the game.
- The official kit says to run `git pull` in the kit to receive it.
- In this repository, the equivalent controlled action is the documented submodule update in `README.md`; do not edit the kit checkout directly.

## Licensing constraint

- The kit belongs to Kernl Digital and may be used to build and enter a bot for All In.
