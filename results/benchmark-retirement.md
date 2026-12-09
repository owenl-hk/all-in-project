# Official-local retirement and timeout regression

Run from the project root with the pinned kit and default opponents. Use the
original code at `132f73b` with the retiring fixture present for the before
command; the remaining commands used `ec4f9d2`. Each output directory must be new.

```sh
starter=vendor/all-in-kit/examples/starter_bot.py
retiring=tests/fixtures/benchmark-retiring/bot.py
slow=tests/fixtures/benchmark-timeout/bot.py
uv run --no-sync python -m experiments.benchmark --mode official-local --seed 19 --tables 1 --baseline "$starter" --candidate "$retiring" --output results/benchmark-retirement-before
uv run --no-sync python -m experiments.benchmark --mode official-local --seed 19 --tables 1 --baseline "$starter" --candidate "$retiring" --output results/benchmark-retirement-after
uv run --no-sync python -m experiments.benchmark --mode official-local --seed 19 --tables 1 --baseline "$retiring" --candidate "$starter" --output results/benchmark-retirement-reversed
uv run --no-sync python -m experiments.benchmark --mode official-local --seed 19 --tables 1 --baseline "$starter" --candidate "$slow" --output results/benchmark-retirement-timeout
uv run --no-sync python -m experiments.benchmark --mode seeded-replay --seed 19 --tables 1 --baseline "$starter" --candidate "$starter" --output results/benchmark-retirement-control
```

All five runs completed. Points and timeout counts shown here are measured;
the official-local cutoff can cause them to vary in later runs.

| Raw evidence | Baseline / candidate points | `comparison_suitability` |
| --- | ---: | --- |
| [Before](benchmark-retirement-before/) | 6 / 25 | `{"suitable":true,"issues":[]}` |
| [After](benchmark-retirement-after/) | 6 / 25 | `{"suitable":false,"issues":[{"arm":"candidate","kind":"died","count":3}],"timing_affected":false,"timeouts_by_arm":{"baseline":0,"candidate":0}}` |
| [Reversed](benchmark-retirement-reversed/) | 25 / 6 | `{"suitable":false,"issues":[{"arm":"baseline","kind":"died","count":3}],"timing_affected":false,"timeouts_by_arm":{"baseline":0,"candidate":0}}` |
| [Timeout only](benchmark-retirement-timeout/) | 6 / 25 | `{"suitable":true,"issues":[],"timing_affected":true,"timeouts_by_arm":{"baseline":0,"candidate":1}}` |
| [Clean replay control](benchmark-retirement-control/) | 6 / 6 | `{"suitable":true,"issues":[],"timing_affected":false,"timeouts_by_arm":{"baseline":0,"candidate":0}}` |

The retiring bot recorded three deaths but zero errors, invalid actions or
timeouts. Official scores remain intact even when fallback play generated them.
For clean strategy evidence, require both `suitable` and no `timing_affected`
flag; replay does not measure performance under official limits.
