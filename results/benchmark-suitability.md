# Benchmark suitability regression

The following uses the pinned kit and its default opponents
(`tag,tag,caller,caller,random`). The fixture always raises `RuntimeError`.
For the before run, the benchmark code was at `cdee4af` with the fixture
present in the worktree. The three after runs used the repaired benchmark
with PR #4's merge integrated. Use new output directories for repeats.

```sh
starter=vendor/all-in-kit/examples/starter_bot.py
broken=tests/fixtures/benchmark-broken/bot.py
uv run --no-sync python -m experiments.benchmark --mode seeded-replay --seed 19 --tables 1 --baseline "$starter" --candidate "$broken" --output results/benchmark-suitability-before
uv run --no-sync python -m experiments.benchmark --mode seeded-replay --seed 19 --tables 1 --baseline "$starter" --candidate "$broken" --output results/benchmark-suitability-after
uv run --no-sync python -m experiments.benchmark --mode seeded-replay --seed 19 --tables 1 --baseline "$broken" --candidate "$starter" --output results/benchmark-suitability-reversed
uv run --no-sync python -m experiments.benchmark --mode seeded-replay --seed 19 --tables 1 --baseline "$starter" --candidate "$starter" --output results/benchmark-suitability-control
```

| Raw evidence | Baseline / candidate official points | Baseline / candidate errors per decision | Completion and suitability |
| --- | ---: | ---: | --- |
| [Before](benchmark-suitability-before/) | 6 / 25 | 0/6 · 140/140 | Complete; no suitability flag |
| [After](benchmark-suitability-after/) | 6 / 25 | 0/6 · 140/140 | Complete; compromised (candidate) |
| [Reversed](benchmark-suitability-reversed/) | 25 / 6 | 140/140 · 0/6 | Complete; compromised (baseline) |
| [Starter control](benchmark-suitability-control/) | 6 / 6 | 0/6 · 0/6 | Complete; suitable |

None of the compared entrants recorded invalid actions, adjustments, timeouts
or deaths in these runs. The kit's fallback actions explain why an entrant
that gives no successful decision can still score points.
