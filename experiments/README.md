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

For git refs, check them out into separate worktrees and pass their bot paths. Keep
each bot's sibling modules and assets alongside it, and record both worktree
commits when sharing results: the manifest hashes the entry-point files, not
their transitive inputs. The local kit runs bot files in ordinary subprocesses,
not in a security sandbox. The current root `bot.py` is only a placeholder;
use the official starter for a known-working fallback.

### Method and files

`allin.local.play_match` randomises starting seats and seeds tables/bots; the
runner matches each table's seed and seat assignment between arms. The underlying
hand seeds follow the same schedule until either table ends. The benchmark uses
the default event structure and runner limits, alternates which arm goes first
by seed, and reads points directly from `PlayedTable.points`, assigned by
[`allin.scoring.table_points` / `place_points`][scoring]. Later elimination hands
rank ahead of earlier ones, then larger stacks at the start of the same hand.
Equal stacks share their place range. Multiple survivors at the hand cap receive
ICM points across the open places rather than unique final positions.

Each run writes three files in a **new** output directory:

- `manifest.json`: kit pin, project commit/dirty state, entry-point hashes,
  Python/platform, seed list, opponents, limits, timestamps and run status.
- `tables.jsonl`: one record per tournament table per arm, with table and hand
  seeds, seat assignments, points, finishing ranges, stacks, elimination hands,
  per-seat wall-clock decision timings and kit-reported problems (including
  process deaths, exceptions and timeouts). Table wall time includes process
  startup and cleanup. CPU timing is unavailable on this local runner; zero
  wall time can be an official fallback without a bot decision.
- `summary.json`: mean tournament points, sample standard deviation and a
  percentile 95% bootstrap interval for each arm and for candidate minus
  baseline. The paired interval resamples table-level differences, not the two
  arms independently. The bootstrap uses 10,000 draws and seed 0. One pair
  has no estimable standard deviation or interval.

### Measured starter self-check

```sh
uv run --no-sync python -m experiments.benchmark \
  --baseline vendor/all-in-kit/examples/starter_bot.py \
  --candidate vendor/all-in-kit/examples/starter_bot.py \
  --seed 20261211 --seed 20261212 --tables 2 --output results/starter-self-check-rerun
```

Measured locally on the pinned kit (`5b2b58f`), Python 3.12.16, using the default
opponents. Four paired tables (eight actual games):

| Arm | Mean points | Sample SD | 95% bootstrap interval |
| --- | ---: | ---: | ---: |
| Baseline starter | 22.880 | 9.170 | [15.000, 30.760] |
| Candidate starter (same file) | 25.964 | 7.529 | [18.404, 31.136] |
| Paired difference | +3.084 | 6.677 | [−0.562, 9.814] |

The starter had three local timeouts in each arm and no deaths or exceptions.
Tables took 0.323–1.033 seconds. The points differed despite identical bot files
and seed/seat schedules: the kit's local wall-clock cutoff can change actions.
This is a smoke test, not evidence of a strategy advantage. See the original
[raw tables](../results/starter-self-check/tables.jsonl),
[manifest](../results/starter-self-check/manifest.json) and
[summary](../results/starter-self-check/summary.json).

### Open questions

- How representative are local wall-clock timeouts of server CPU-time results?
  Until server measurements are available, inspect timeouts alongside points.
- Which opponent lineups and sample sizes best represent the event? Predeclare
  them before using a benchmark for a strategy decision; four pairs do not
  make a reliable confidence interval.
- Does the competition twist change scoring or the match interface? Review the
  kit changes and revalidate before comparing old and new results.

[scoring]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/scoring.py
