# Architecture spike measurements, 9 December 2026

Owner: Claude. Raw output behind [ARCHITECTURE.md §2](../../ARCHITECTURE.md#2-measurements-behind-the-design) M1–M4 and the hand-200 regression in §6.5. These measurements replace the earlier M1–M3 figures, which were taken with a wall clock (`perf_counter`) or with `/usr/bin/time` at 10 ms resolution.

The machine, interpreters and script hashes are in [`machine.txt`](machine.txt). Every exit status is in [`exit-codes.txt`](exit-codes.txt).

## Reproduce

From the repository root after `uv sync --locked` (Python 3.15.2 project environment):

```sh
PY=$(uv run python -c 'import sys; print(sys.executable)')
"$PY" -I experiments/spikes/microbench.py vendor/all-in-kit/src
"$PY" experiments/spikes/startup_cost.py --python "$PY" --kit-src vendor/all-in-kit/src --repeats 7
"$PY" -I experiments/spikes/hand200_regression.py vendor/all-in-kit/src
```

For 3.11:

```sh
uv venv --python 3.11 /tmp/aip-py311
uv pip install --python /tmp/aip-py311/bin/python numpy==2.4.6 pokerkit==0.7.7
/tmp/aip-py311/bin/python -I experiments/spikes/microbench.py vendor/all-in-kit/src
"$PY" experiments/spikes/startup_cost.py --python /tmp/aip-py311/bin/python --kit-src vendor/all-in-kit/src --repeats 7
```

Each timing script ran three times per interpreter, back to back, with the hand-200 regression once per interpreter. The files are `microbench-py311-run1.txt` to `startup-py315-run3.txt`.

## Clocks

- **`microbench.py`** times every loop with `time.process_time_ns()`. That is the process CPU clock (`CLOCK_PROCESS_CPUTIME_ID`, 1 µs resolution, all threads), which is what the event server charges.
- **`startup_cost.py`** runs each workload in a fresh child interpreter. It charges the child its user + system CPU from `resource.getrusage(RUSAGE_CHILDREN)` deltas, at 1 µs resolution.
  - **What a row covers: whole-child CPU from launch through exit.** The usage is read only after the child exits. Every row therefore includes interpreter start-up and shutdown, and the `harness-start` row also includes everything the child does after replying `ready`: it reads end of input and exits.
  - **So `harness-start` is not the start-to-ready interval.** The kit charges startup from its first usage sample after launch to the pause after `ready` (`runner.py:409,458–459`). This row bounds that interval from above, but it does not measure it.
  - **Control.** HQ measured a child that replies `ready` at once at 12.8 ms. The same child doing 120 ms of CPU work after `ready` measured 132.7 ms. Rerun here with the same `run` function, the figures were 15.0 and 135.7 ms. Claims about start-to-ready need a boundary measurement.
  - **Script hash.** `machine.txt` records `d0254f32…`, the version that produced these files (as at `c1508ab`). The outputs have not been regenerated since.
    - v1.4 changed only its docstring, which is also its `--help` text, giving `c05fc17f…`.
    - v1.5 added a wall-clock watchdog and moved the failure handling into shared functions, giving `1d533242…`. It still reads CPU the same way: the change in `getrusage(RUSAGE_CHILDREN)` across each child.
- Both scripts exit nonzero and name the failed workload if anything fails. [`negative-checks.txt`](negative-checks.txt) shows five failure cases:
  - a missing kit path;
  - a bot that raises at import;
  - a missing interpreter;
  - a bad kit path given to `microbench.py`;
  - no argument at all.

## Summary

Ranges below are the lowest and highest per-run median across the three runs. Units are CPU µs unless marked.

**M1. Harness decode + `state_from_json` + reply encode, per decision.**

| Moves in history | 0 | 10 | 16 | 25 | 40 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3.11.18 | 9.7–12.6 | 18.6–22.6 | 24.4–28.5 | 33.3–37.1 | 45.7–51.6 |
| 3.15.2 | 15.1–16.2 | 25.4–27.2 | 31.4–34.0 | 40.4–43.4 | 57.2–59.0 |

Least-squares fit over all nine runs' medians:
- 3.11: H(h) = 11.7 + 0.95·h µs, with the largest residual +2.0 µs.
- 3.15: H(h) = 15.8 + 1.05·h µs.

This is a lower bound on the harness's share, because it excludes the stdin read and stdout write system calls. T3 measures the full path.

**M2. `gc.collect()` with numpy imported.**

| | Before `gc.freeze()` | After |
| --- | ---: | ---: |
| 3.11.18 | 887–902 µs (21,704 tracked objects) | 0.1 µs |
| 3.15.2 | 1,165–1,228 µs (24,233 tracked objects) | 0.1 µs |

**M3. Startup: whole-child CPU ms, launch through exit** (7 repeats per run):

| Workload | 3.11.18 | 3.15.2 |
| --- | ---: | ---: |
| Bare interpreter (`-I -B -c pass`) | 8.1–8.9 | 12.0–13.0 |
| + the harness's imports | 22.6–22.8 | 28.3–29.3 |
| + `import numpy` | 47.9–49.8 | 58.2–59.2 |
| Real harness with the kit starter, given one `start` and then end of input: load, three spare warm-up turns, real instance, `ready`, exit. **Not start-to-ready:** it includes the work after `ready` and interpreter shutdown. | 25.3–26.5 | 30.7–32.9 |

The starter imports no numpy. On the same whole-child measure, our bot will therefore cost at least the `+ import numpy` row plus our own import work, which §8.2 budgets.

**M4. numpy dispatch.**
- Elementwise and index calls on arrays up to 1,000 elements cost 0.33–0.88 µs on both versions.
- A 10,000-element add costs 0.87–1.09 µs.
- The full per-row ranges are in the raw files.

**Hand-200 regression.** It passes on both interpreters. The official engine and scorer reproduce `RESEARCH.md`'s four values exactly:
- fold 25.755109;
- win 35.25;
- lose 15.0;
- tie 26.898207.

The W/T/L contract folds the 50/50 win-loss case and calls the guaranteed tie. A single-equity contract folds both.

## Caveats

- **One machine.** These are one fast core on machine A. The server may be slower; Q-D1 asks Devin to repeat these on Linux x86.
- **Two earlier passes were discarded.**
  - **The first used pre-final versions of the scripts.** It read higher: up to 2.2× for startup CPU, 1.9× for `gc.collect()` and 1.6× for M1. Its cause was not investigated.
  - **The second used the final scripts.** It fell within or slightly below these ranges, and was replaced by the three-run set.

  Only the three retained runs are quoted.
- **Paths are redacted.** Absolute paths in the raw files were replaced with `<repo>` and `<scratch>`, using `sed -e "s#$PWD#<repo>#g" -e "s#<scratchpad dir>#<scratch>#g"`. Nothing else was edited.
