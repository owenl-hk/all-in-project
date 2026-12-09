# Bot reliability and timing

Verified 2026-12-09 against the [pinned official kit, `5b2b58f`](https://github.com/KernlDigital/all-in-kit/tree/5b2b58fe4558e87c3bc6c4835041a9321900a8db). Paths and line numbers below refer to that revision. The private `bot.py` is still a placeholder; the tests and benchmark use the pinned starter as the known-working reference. Neither bot was changed.

## Execution contract

| Surface | Verified behavior and source |
| --- | --- |
| Entry point | Define exactly one subclass of `allin.bot.Bot` in the submitted Python entry file. The loader imports the file, adds its directory to the import path and looks for a subclass defined by that module, not an imported one. The harness constructs it with no arguments and calls `act(state)`. See `src/allin/loading.py:21–44`, `src/allin/bot.py:82–84`, `src/allin/harness.py:165–195`. |
| Input | The bot receives a `GameState` with hole cards, board, street, seat/button, blinds and hand counters, pot, seat-indexed stacks/bets/in-hand flags, `to_call`, raise bounds and move history. Zero `to_call` means checking is free; raise bounds are `None` when raising is unavailable. See `src/allin/bot.py:49–79`, `src/allin/hand.py:136–155,266–272`. |
| Output | Return `Action.fold()`, `Action.check()`, `Action.call()` or `Action.raise_to(amount)`. A raise amount is the total committed this street, not the increment; `max_raise_to` is all-in. A short all-in may have equal minimum and maximum. See `src/allin/bot.py:18–46,76–78`, `examples/starter_bot.py:17–27`. |
| Process protocol | The local launcher runs `python -I -B -m allin.harness BOT_FILE`. The harness handles UTF-8 JSON lines on the bot's behalf: `start` with a seed → `ready` or `failed`; `act` with an ID and state → same ID with `kind` and `amount`, `returned` (non-action), or `error`. History moves are `[street, seat, kind, amount]`. Bot prints go to stderr, not the reply pipe. Replies are capped at 1,024 bytes including newline; the harness accepts requests up to 1 MiB. See `src/allin/runner.py:54–65,285–292`, `src/allin/protocol.py:1–16,26,52–69,83–144`, `src/allin/harness.py:22–23,51–75,153–219`. |
| Illegal or malformed | Calling for free becomes a check without a problem; folding for free becomes a check with `ADJUSTED`. A numeric raise is floored and clamped, or becomes a call/check if no raise is available. Checking against a bet, unknown kinds, nonnumeric raise sizes, non-actions and unreadable replies are `INVALID`: fold if facing a bet, otherwise check. A Python exception in `act` is `ERROR` with the same fallback, not by itself a process death. See `src/allin/hand.py:156–175,215–252`, `src/allin/runner.py:366–374,484–517`, `src/allin/harness.py:185–194`. |
| Timeouts and crashes | The event documents a 1 ms computing-time decision limit and 1 s computing-time startup. The pinned shared runner also defines a 20 ms decision wall backstop and 5 s startup wall cap. An ordinary timeout is `TIMEOUT` and uses the fold/check fallback; late replies are discarded by ID. A closed or stuck process is a death: the runner gives up for the current hand, starts a fresh process next hand, and retires it after three deaths at the table. The startup harness plays three synthetic states on a spare instance before constructing the live bot. See `README.md:45–52`, `examples/starter_bot.py:32–42`, `src/allin/runner.py:54–69,326–374,434–461,463–545`, `src/allin/hand.py:156–175`, `src/allin/harness.py:143–175`. |

## Packaging and local checks

- The kit declares Python **3.11 or later** (`pyproject.toml:7–11`, `README.md:7`). A submitted bot may import the standard library, `allin` and `numpy` (`README.md:45–50`). PokerKit is a *local kit dependency*, not a permitted bot import (`pyproject.toml:8–11`, `src/allin/harness.py:1–5`).
- The organizer accepts a standalone `.py` or a ZIP up to 4 MB with top-level `bot.py` (`README.md:54–56`). `experiments.check_submission` checks that shape, uses 4,000,000 bytes as a conservative ZIP limit, and checks absolute static imports in submitted Python files. For authoritative syntax checking, run it under Python 3.11 or put `python3.11` on `PATH`. It warns if no real 3.11 interpreter is available and falls back to a best-effort grammar check. Helpers included in a ZIP can be imported; a standalone file cannot assume a sibling is uploaded. The check does not execute the submission, prove module availability or detect all dynamic imports. Use trusted local artifacts, and follow it with the official local CLI against the entry point for load/start/play coverage.
- No changes to project dependencies, the lockfile, or the official kit. The current placeholder does not subclass `Bot`; a static preflight pass on a file alone does not imply the official loader would accept it.

Run from this repository's root:

```sh
git submodule update --init -- vendor/all-in-kit
uv sync --locked
uv run --no-sync python -B -m unittest discover -s tests -v
uv run --no-sync python -B -m experiments.check_submission vendor/all-in-kit/examples/starter_bot.py
uv run --no-sync python -B -m experiments.decision_timing --iterations 10000 --seed 1
uv run --no-sync allin play vendor/all-in-kit/examples/starter_bot.py --tables 1 --seed 1
```

**Observed:** `Ran 18 tests in 0.068s`, `OK`. Tests cover starter actions, engine normalization and fallback, malformed replies, the real harness pipe boundary, package checks and percentile calculation. The starter file passed local format, Python syntax and static import checks. The seed-1 CLI smoke run produced zero errors, invalid actions, adjustments, timeouts and deaths for the starter, and printed **0.241 ms/decision mean**, **0.3 ms maximum** (CLI display precision). One table is a reliability smoke check, not a strategy or throughput estimate.

## Measured direct timing

One run on Linux `6.8.0-1060-aws` x86_64 (glibc 2.35), Intel Xeon Processor, 4 logical CPUs, CPython 3.12.16, kit 2026.12.4. The script measures elapsed wall time around each direct `act` call with `perf_counter_ns` (`CLOCK_MONOTONIC`). It warms a spare instance, then cycles the same three kit states on a fresh instance, 10,000 times with Python random seed 1. p50 is the median; p95 is nearest rank. The timing CLI sends Python prints from the bot to stderr so stdout contains only the JSON report.

| State | Samples | p50 (µs) | p95 (µs) | Max (µs) | Above 1 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Overall | 30,000 | 13.596 | 16.624 | 419.213 | 0 |
| Preflop | 10,000 | 2.803 | 2.908 | 288.571 | 0 |
| Flop | 10,000 | 13.596 | 14.037 | 81.432 | 0 |
| River | 10,000 | 16.436 | 16.906 | 419.213 | 0 |

Direct timing excludes startup, serialization, IPC, and legalization; it does not cover the turn, diverse decision paths, or the full distribution of tournament states. The CLI uses plain child processes for file entries and charges elapsed wall time around the harness exchange, including process scheduling and pipe/JSON overhead. The event's documented CPU budget is different: waiting for CPU is not charged as compute, but server CPU throughput can differ. Local startup enforces the wall cap rather than the event's CPU startup budget. See `src/allin/local.py:38–60,133–159`, `src/allin/runner.py:95–104,167–174,344–371,434–461,463–497`, `README.md:45–52`. Neither local run measures server performance or establishes that a submission meets the event deadline.

## Unresolved

- The server launcher and upload checker are not in the public kit (`src/allin/cli.py:9–12`). Exact server Python/NumPy versions, CPU speed, accounting overhead and upload-validator enforcement (including the byte interpretation of 4 MB) are not independently verified.
- This branch tests the pinned public kit before the event twist. Re-check the contract and rerun the suite once the official revision changes, and repeat timing on diverse states against the actual candidate before submission.
