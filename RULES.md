# Verified competition requirements

Source: official starter kit README at <https://github.com/KernlDigital/all-in-kit>, pinned in this repository by the `vendor/all-in-kit` submodule. Verified on 2026-12-09 against upstream commit `5b2b58fe4558e87c3bc6c4835041a9321900a8db`.

The kit is the source of the local simulator contract, not proof of the private event server's behavior. See [ENGINEERING_REPORT.md](ENGINEERING_REPORT.md) for source citations, discrepancies with the public event site, and server- or organiser-only rules. Re-audit when upstream changes or another official source is supplied.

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

## Additional constraints relied on by ARCHITECTURE.md

Added 2026-12-09 by Claude (AGENTS.md rule 3). Kit references are to `vendor/all-in-kit` at `5b2b58fe4558e87c3bc6c4835041a9321900a8db`.

### Organiser rules page

Source: <https://poker.kernldigital.com/rules> ("Official rules", last updated 4 Dec 2026), read 2026-12-09. Paraphrased except where quoted.

- §3.2–3.3: the information pack carries the bot interface, starter bot and the game rules; the twist is revealed when the build starts and cannot change who can enter or the prizes.
- §4.2: "The game rules decide places." The kit (the information pack's game rules) is therefore the scoring authority unless the organisers say otherwise; the homepage's "Most chips wins" remains an open discrepancy.
- §4.3 and §6.1: winners' code is reviewed; organisers may run, test, review and replay submitted code.
- §5.1: disqualification for working with another team, copying code, interfering with tournament systems or other teams' work, or seeking an unfair advantage. Treat cross-table persistence through the filesystem, network access or probing the sandbox as out of bounds.

### Kit source details

- Charged decision time is the bot process's CPU from resume to pause, which includes the harness's JSON decoding and reply encoding, not only `act` (`runner.py:344–362`, `harness.py:159–194`).
- A late decision's unfinished work continues at the next decision and counts toward it (`runner.py:9–11`).
- A bot that spends 10ms of CPU (server) or 250ms of wall time (local) on one unanswered request, or has 10 unanswered, is stuck and dies (`runner.py:59–61,523–533`).
- `history` covers only the current hand and records legalised actions; timeouts appear as ordinary folds or checks. No state field ever shows other players' hole cards (`bot.py:58–79`, `hand.py:165–176`).
- Heads-up, the button posts the small blind; there are no antes (`hand.py:105–120`).
- Locally each table runs in fresh bot processes and seats are reshuffled per table, so no memory carries across tables (`local.py:148–155`).
- The bot's folder is put first on `sys.path`, and bots run under `python -I -B` (`loading.py:27–28`, `runner.py:285–292`). Sibling modules must not reuse standard-library names.
- `allin.hand`, `allin.table`, `allin.scoring`, `allin.local`, `allin.runner` and `allin.cli` import PokerKit directly or transitively and cannot be imported by a submitted bot; `allin.bot` and `allin.cards` can (`hand.py:19`, `table.py:10`, `scoring.py:14`).
- Added 2026-12-09 for ARCHITECTURE.md §6.8 decision telemetry:
  - The protocol has only `start` and `act` requests. A bot receives no end-of-table message, and each table's processes are killed when it ends (`harness.py:164–185`, `local.py:155`, `runner.py:376–387`).
  - The local runner keeps at most 65,536 bytes of a process's prints and stderr, and marks anything beyond as cut (`runner.py:66`, `runner.py:203–208`). The server's cap is unknown (ARCHITECTURE.md Q-O5).
  - Bot stderr is captured only when the launcher is created with `output="capture"`. `play_match`'s default launcher inherits it (`runner.py:286–291`, `local.py:144`).
- Added 2026-12-09 for ARCHITECTURE.md §6.8 (last-decision telemetry) and §12 (E1):
  - The harness sends a decision's reply only after `act` returns, so anything the bot flushes to stderr inside `act` is written before the engine sees the decision (`harness.py:185–194`).
  - The local runner drains a process's stderr in a reader thread while it runs. Killing a process reaps it and joins that reader, which reads to end of file, and a dead process's output is kept. `play_match` reaps each table's processes when its `sandboxed` block ends, before calling `progress` (`runner.py:99–100,120,191–201,254–263,559,563–574`; `local.py:155–161`).
  - The spare instance plays three warm-up states, all with `hand_number=1`, and the harness ignores anything they raise (`harness.py:95,143–149,169`).
  - `hand_number` counts from 1 at each table, and a table stops after `Structure.max_hands` hands, 200 at the pin. `GameState` has no field for the cap (`bot.py:63`, `table.py:29,52`).
- Added 2026-12-10 for ARCHITECTURE.md v1.4 (Check S, startup wording, E1's candidate actions):
  - `play_match` scores every table with `table_points(result)` and the scorer module's default `POINTS` (40, 25, 15, 10, 6, 4). The kit reads no written rule or configuration for scoring. A scoring change announced only in writing therefore leaves every local score on the old rule, with the kit SHA unchanged (`local.py:20,159`; `scoring.py:16,69–74`).
  - The kit's runner charges startup from its first usage sample after launch to the pause after `ready`. It enforces the CPU allowance only when the process measures CPU, and the local launcher does not (`runner.py:103,409,442–443,451–460`). For the same workload on the same machine, CPU measured through the child's exit therefore bounds the interval the kit's runner charges. The server launcher is not public, so this says nothing about the server's own boundary.
  - When no other player could respond to a raise, PokerKit allows none, and `min_raise_to` and `max_raise_to` are None (`hand.py:267–268`). Facing an all-in call that closes the action, a bot can therefore only fold or call, and a raise is legalised to a call (`hand.py:246–247`).
