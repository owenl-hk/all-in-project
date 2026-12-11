# Verified competition requirements

Source: official starter kit README at <https://github.com/KernlDigital/all-in-kit>, pinned in this repository by the `vendor/all-in-kit` submodule. Verified on 2026-12-09 against upstream commit `5b2b58fe4558e87c3bc6c4835041a9321900a8db`.

The kit is the source of the local simulator contract, not proof of the private event server's behavior. See [ENGINEERING_REPORT.md](ENGINEERING_REPORT.md) for source citations, discrepancies with the public event site, and server- or organiser-only rules. Re-audit when upstream changes or another official source is supplied.

## Final twist and server contract — 2026-12-11

- Showdown uses ace-to-five lowball: the lowest best five cards win, aces count as one, and straights and flushes are ignored. A-2-3-4-5 is best. The final kit's `allin.cards.low_rank` orders hands with lower values first. Deal, betting, blinds, and table points are unchanged.
- The server documents Python 3.14 with NumPy 2.4.6 and permits only the standard library, NumPy, `allin.bot`, `allin.cards`, and `allin.house` in bot code. A bundle is limited to 4 MB unzipped and the process to 256 MB. No network or subprocesses. The project tests Python 3.11 as well, and uses `bot.py` at the ZIP root.
- The documented server limits are 1 ms CPU per move, a 20 ms wall backstop, death at 10 ms CPU on one move, and 1 second CPU / 5 seconds wall for startup. HQ targets under 500 ms startup CPU and at most 5% of postflop moves over 1 ms; under 0.5 ms per move is advisory.
- The upload check includes five tricky turns, then 60 hands against three TAGs, a caller, and a random bot. Every hand starts at 2,000 chips, and blinds rise every 10 hands. Crashes, non-actions, or more than 10% timeouts fail.

Sources: [HQ reveal](https://github.com/owenl-hk/all-in-project/pull/10#issuecomment-7627352270), [HQ testing update](https://github.com/owenl-hk/all-in-project/pull/10#issuecomment-7627383141), and [final kit rules](https://github.com/KernlDigital/all-in-kit/blob/b33d1efe27a2f3fcd7ddd81c87b847da2e6469b0/RULES.md).

## Event and setup

- Competition: All In, Friday 11 December 2026 at Central Tech, Liverpool.
- Use `uv` with Python 3.11 or later.
- The official kit is cloned from `https://github.com/KernlDigital/all-in-kit`.
- The starter bot can be tested with `uv run allin play examples/starter_bot.py` from the kit.

## Bot interface

- A bot file defines exactly one subclass of `allin.bot.Bot`, constructible with no arguments, whose `act(state)` method returns an `Action`.
- Legal returned actions are `Action.fold()`, `Action.check()`, `Action.call()` and `Action.raise_to(amount)`.
- Raise amounts are totals for the current street.
- The kit documents only the Python standard library, `allin` and `numpy` as permitted on the competition server. Local imports are not a check of that allowlist; PokerKit is a simulator dependency, not a permitted bot dependency.

## Runtime limits

- Each decision receives 1ms of server computing time as documented by the kit; a slower decision folds, or checks when checking is free. The shared runner also configures a 20ms wall-clock backstop for CPU-timed decisions.
- The kit documents 1 second of server computing time to start at each table. The runner uses this ceiling only when CPU timing is available; the local launcher uses a 5-second wall-clock startup allowance instead.
- Large lookup tables should be built beforehand, shipped as files beside the bot, and loaded at import time.
- A spare copy plays three made-up turns at startup, and the constructor runs twice.
- If the bot crashes, it restarts for the next hand with memory gone.
- Three process deaths retire the bot for the rest of that table: it checks if free and otherwise folds. An ordinary exception in `act` is a decision error and does not itself count as a process death.

## Game format

- No-limit Texas hold'em.
- Six bots per event table per the kit. The local CLI defaults to six and allows non-six lineups via `--against`.
- Each bot starts with 2,000 chips.
- Blinds start at 10/20 and increase every 25 hands through: 15/30, 25/50, 50/100, 75/150, 100/200, 150/300, then 200/400.
- A table ends when one bot has every chip or after 200 hands.
- Finishing-place points are 40, 25, 15, 10, 6 and 4.
- Bots still in at hand 200 share remaining places by ICM on their final stacks. Simultaneous knockouts are ordered by starting stacks for that hand; equal stacks split the covered points.
- Local standings are average points per entry per table. The kit documents average table points for the event; the organiser's public homepage says “Most chips wins.” The final server's scoring and schedule remain unverified.
- House bots are `tag` (tight-aggressive), `caller` (calls everything) and `random`.

## Local testing

- `uv run allin play my_bot.py` plays 100 tables against house bots.
- `uv run allin play my_bot.py --against tag,examples/starter_bot.py` selects opponents.
- `uv run allin play my_bot.py --show 1` prints every hand of table 1.
- `allin play` applies a 1ms wall-clock limit to bot files in subprocesses, including request/reply overhead, but not to in-process house bots. Occasional timeouts on a busy machine are normal.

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

## Phase-one source checks, 9 December 2026

- The event page advertises 10,000 games and describes a chip leaderboard. The general rules §3.3 delegates scoring to the game pack. The pinned kit explicitly ranks average table points. The allocation of games per entrant and the final leaderboard tiebreak are unspecified in these sources. [Event](https://poker.kernldigital.com/liverpool) · [General rules](https://poker.kernldigital.com/rules) · [Pinned kit](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/README.md)
- The scorer orders busts on the same hand by starting stack, larger first. Equal starting stacks on that hand split the affected place awards. At the cap, only surviving stacks enter ICM for the highest remaining places. [Scorer](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/scoring.py)
- The pre-twist engine uses a standard deck, no ante, rolling stacks and a button that advances past eliminated seats. PokerKit settles side pots. Bots receive their own cards, visible board, per-seat stacks, street bets and in-hand flags, current-hand public moves excluding blinds, seat, button, level, blind amounts, hand number, pot and legal call/raise amounts. Opponents are identified by seat. The bot gets no end-of-hand callback or other players' cards from this interface. [Hand engine](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/hand.py) · [Table](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/table.py) · [Bot API](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/bot.py)
- A simple timeout retains bot memory. The runner distinguishes a returned decision exception from a dead process. A dead process forfeits the rest of the hand, then restarts on a later hand, up to the three-death retirement rule. The kit declares a 20 ms wall backstop per turn and a 5 s wall backstop at startup in addition to the CPU allowances. [Runner](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/runner.py) · [Starter notes](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/examples/starter_bot.py)
- Teams of one or two have 90 minutes to build in Python. AI coding tools and appropriately licensed code are permitted. Keep game rules and unreleased details private until the event ends. The organiser's 4 December participant pack schedules the twist for 16:15, uploads/build for 16:30, public board freeze for 17:30 and final lock for 18:00, all Liverpool time. [General rules §§1, 3, 5, 6](https://poker.kernldigital.com/rules) · [Kit schedule and submission](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/README.md)
