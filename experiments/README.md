# Tournament benchmarks

From the project root, initialise the pinned official kit and install the locked environment:

```sh
git submodule update --init --recursive
uv sync --locked
uv run --no-sync python -m unittest discover -s tests -v
```

Compare two trusted bot files in separate arms against the same five opponents:

```sh
uv run --no-sync python -m experiments.benchmark \
  --baseline /path/to/baseline/bot.py --candidate /path/to/candidate/bot.py \
  --against tag,tag,caller,caller,random \
  --seed 20261211 --seed 20261212 --tables 20 --output results/baseline-v-candidate
```

For git refs, check them out into separate worktrees and record the commits.
Put each supplied bot and file opponent in a self-contained directory with the
entry point at its root and all shipped helpers and assets inside it. Keep
unrelated files, credentials, and the benchmark output outside that directory.
The manifest records the SHA-256 of every file recursively (excluding Git
metadata and `__pycache__`) and a bundle SHA-256 over the entry-point name and
sorted relative paths and hashes. Identical bundles have the same bundle digest
even at different paths. Symlinks within bundles are not supported, and files
outside the bundle are not part of its identity. The local kit runs trusted files
in ordinary subprocesses, not a security sandbox. The current root `bot.py` is
only a placeholder; use the official starter for a known-working fallback.

### Method and files

`allin.local.play_match` randomises starting seats and seeds tables/bots; the
runner matches each table's seed and seat assignment between arms. The underlying
hand seeds follow the same schedule until either table ends. The benchmark runs
the arms serially and alternates which goes first by seed. By default it uses
the kit's event structure and reads the kit's `PlayedTable.points` unchanged.
To test a written rule the kit does not hold, add `--max-hands 160` to override
only the hand cap, or `--points 50,25,12,7,4,2` to set the six finite payouts
from first to sixth. Either option applies to both arms; both can be used
together. Custom payouts use the same
[`allin.scoring.table_points` / `place_points`][scoring] function, with the
supplied payouts, on the results of the new run. The kit must still be clean
and match the project pin. Later elimination hands
rank ahead of earlier ones, then larger stacks at the start of the same hand.
Equal stacks share their place range. Multiple survivors at the hand cap receive
ICM points across the open places rather than unique final positions.

Each run writes three files in a **new** output directory:

- `manifest.json`: kit pin, project commit/dirty state, bot and file-opponent identities,
  Python/platform, seed list, opponents, mode, effective limits, timestamps and run status;
  the effective `event_structure`, six `points`, and `rule_source` (whether
  `max_hands` and `points` came from the kit or the command line).
- `tables.jsonl`: one record per tournament table per arm, with table and hand
  seeds, seat assignments, points, finishing ranges, stacks, elimination hands,
  a digest of the ordered actions by hand, per-seat wall-clock decision timings,
  and kit-reported problems with their hand, move, adopted action and duration.
  Table wall time includes process
  startup and cleanup. CPU timing is unavailable on this local runner; zero
  wall time can be an official fallback without a bot decision.
- `summary.json`: mode, mean tournament points, sample standard deviation and a
  percentile 95% bootstrap interval for each arm and for candidate minus
  baseline. The paired interval resamples table-level differences, not the two
  arms independently. The bootstrap uses 10,000 draws and seed 0. One pair
  has no estimable standard deviation or interval.

The summary is also printed as JSON on stdout, with a readable report on
stderr. Both include the effective structure and payouts and their sources.
The per-arm counts cover the **compared entrant**, not its opponents
(whose counts remain in the raw tables). Decision totals count the kit's
recorded moves, including fallback moves; the five problem counts come from
the corresponding [kit problem records][fallback]. A completed run can still
be **compromised**: any exception, invalid action, or process death in either compared entrant
flags the comparison, while scores and raw tables remain unchanged. In the
[always-raising regression](../results/benchmark-suitability-after/), the
candidate scores 25 points to the starter's 6 even though all 140 candidate
decisions raise. That is a result for the kit's fallback play, not evidence
that the candidate is better. The same applies to a bot that [retires after
three process deaths](../results/benchmark-retirement.md).

### Official-limit run versus seeded replay

`--mode official-local` (default) uses the official local limits unchanged.
`--mode seeded-replay` keeps the same subprocesses, game rules, seeds and scoring,
but sets the decision, backstop and local stuck wall-clock allowances to five
seconds through the kit's `Limits` argument. Any recorded timeout or process death
leaves the run incomplete rather than reporting a replay result. Use replay to
compare outcomes for bots whose decisions don't depend on wall time, unseeded
randomness or other external inputs. Timing fields and timestamps are not
repeatable. **Replay is not an official-limit performance benchmark.**

### Measured starter self-check

```sh
uv run --no-sync python -m experiments.benchmark \
  --baseline vendor/all-in-kit/examples/starter_bot.py \
  --candidate vendor/all-in-kit/examples/starter_bot.py \
  --seed 20261211 --seed 20261212 --tables 2 --output results/my-official-self-check
```

To repeat in replay mode, add `--mode seeded-replay` and choose a new output
directory. Each invocation here measured four pairs (eight tables) on
CPython 3.12.16 with kit `5b2b58f` and the default opponents.

| Run | Baseline / candidate mean | Paired difference (95% bootstrap interval) | Baseline / candidate timeouts |
| --- | ---: | ---: | ---: |
| [Original official-limit run](../results/starter-self-check/) | 22.880 / 25.964 | +3.084 [−0.562, 9.814] | 3 / 3 |
| [Official-limit rerun](../results/starter-official-rerun/) | 26.151 / 26.151 | 0.000 [0.000, 0.000] | 1 / 0 |
| [Seeded replay](../results/starter-seeded-replay/) | 26.151 / 26.151 | 0.000 [0.000, 0.000] | 0 / 0 |

The official-limit rerun and its repeat had identical points and adopted
actions, but different timeout locations; the repeat recorded 0 / 2 timeouts.
The two replay invocations matched on all eight tables (seeds, actions, scores,
finishes, stacks and diagnostics), and all four self-play pairs matched within
each invocation. See the [repeat check](../results/starter-repeat-check.md).

### Why the official-limit starter timed out

- The pinned kit's [local runner][local-runner] seeds and seats tables; it does
  not control OS scheduling. The [local clock][wall-clock] measures wall time.
  The [exchange][exchange] includes state serialisation, the subprocess pipe
  round trip and reply parsing. The [timeout check][timeout-check] rejects a
  missing or late answer at 1 ms; the [hand engine][fallback] applies a fold or
  free check instead. Thus a timeout can change the subsequent game even when
  a bot and the deals are unchanged. A timeout that yields the bot's intended
  action need not affect the score.
- [Startup][startup] precedes decision timing; the [harness][warmup] imports
  the bot and warms up a spare copy before sending ready. The original six
  timeouts were on hands 9–198 (1.073–10.119 ms); the rerun timeouts were on
  hands 85, 86 and 89 (1.075–3.851 ms). These were not startup failures or
  first decisions of their tables. Arms were already serial, with one file
  bot per table in this self-check.
- An in-process diagnostic with the same seeds and opponents timed only
  `StarterBot.act` with `thread_time_ns`: 954 decisions, median 13.608 µs,
  max 134.837 µs. This does not reproduce the exact timed-out calls, but
  provides evidence against starter CPU cost alone explaining millisecond
  misses. The local records cannot split an individual miss between scheduling,
  IPC and runtime overhead; they do not measure server CPU time.
- An official-local timeout can change points even when neither bot raises or
  returns an invalid action. Any compared-entrant timeout sets
  `comparison_suitability.timing_affected` and is counted in `timeouts_by_arm`;
  one timeout is enough. Treat a comparison as clean only if `suitable` is true
  and `timing_affected` is false. Timeouts alone do not set `suitable` to false,
  but the console labels them **TIMING-AFFECTED**, not clean strategy evidence.
  Repeat serial official-limit trials to quantify local variation and use
  seeded replay separately to inspect behavior with relaxed timing limits.

### Open questions

- How representative are local wall-clock timeouts of server CPU-time results?
  Until server measurements are available, inspect timeouts alongside points
  and use replay only to isolate outcomes from local timing.
- Which opponent lineups and sample sizes best represent the event? Predeclare
  them before using a benchmark for a strategy decision; four pairs do not
  make a reliable confidence interval.
- Does the competition twist change scoring or the match interface? Review the
  kit changes and revalidate before comparing old and new results.

[scoring]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/scoring.py
[local-runner]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/local.py#L133-L162
[wall-clock]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/runner.py#L167-L168
[exchange]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/runner.py#L463-L497
[timeout-check]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/runner.py#L344-L374
[fallback]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/hand.py#L156-L176
[startup]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/runner.py#L399-L449
[warmup]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/harness.py#L143-L194
