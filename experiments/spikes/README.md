# Architecture spikes

Owner: Claude. These scripts produced the measurements in [ARCHITECTURE.md §2](../../ARCHITECTURE.md#2-measurements-behind-the-design). They are throwaway feasibility and timing evidence: none of them is bot code. The Monte Carlo spike fills its lookup tables with random values, so it measures cost only, never correctness.

Every script takes the kit's source folder as an argument, so it runs against the pinned, unmodified kit. Run from the repository root after `uv sync --locked`. Output goes to stdout.

- **Clocks.** Every cost in `microbench.py`, `mc_spike.py`, `icm_spike.py` and `icm_dp_spike.py` is timed with the process CPU clock (`time.process_time_ns`), which is what the server charges. The one exception is M7's clock-read cost in `icm_spike.py`, which divides a wall interval over 100,000 reads. `startup_cost.py` charges each child interpreter its user + system CPU from `getrusage(RUSAGE_CHILDREN)`.
- **Failures.** `microbench.py` and `startup_cost.py` exit nonzero and print `FAILED workload <name>` with the failing command's stderr. A failed import or startup can't be reported as a timing.
- **Watchdog.** `startup_cost.py` also kills and fails any child still running after `--watchdog-s` seconds of wall time (30 by default). That covers a bot that never replies `ready` and one that replies but never exits. The limit only stops a hang. It is not a startup budget, and it is separate from the reported CPU.
- **Tests.** `test_startup_cost.py` covers the watchdog. It sits beside the script, so the project suite (`-s tests`) does not run it. Run it with `uv run python -m unittest discover -s experiments/spikes -v`; it takes about 16 seconds.
- **Retained output.** The raw output, machine record and summary for the 9 December rerun of M1–M4 and the hand-200 regression are in [`results/architecture-spikes-20261209/`](../../results/architecture-spikes-20261209/README.md).

| Script | Measures | Command |
| --- | --- | --- |
| `microbench.py` | CPU cost of harness decode/encode by history length (M1), numpy dispatch (M4), `gc.collect()` before and after `gc.freeze()` (M2) | `uv run python -I experiments/spikes/microbench.py vendor/all-in-kit/src` |
| `startup_cost.py` | Whole-child CPU, launch through exit, for four workloads: an isolated interpreter, the harness's imports, the same plus numpy, and the real harness given one `start` request and then end of input (M3). The last row includes work after `ready` and interpreter shutdown, so it bounds start-to-ready from above but does not measure it | `uv run python experiments/spikes/startup_cost.py --python "$(uv run python -c 'import sys; print(sys.executable)')" --kit-src vendor/all-in-kit/src --repeats 7` |
| `hand200_regression.py` | The `RESEARCH.md` hand-200 fixture through the official engine and scorer: a W/T/L contract must fold 50/50 win-loss and call a guaranteed tie (§6.5) | `uv run python -I experiments/spikes/hand200_regression.py vendor/all-in-kit/src` |
| `mc_spike.py` | CPU cost of a vectorised Monte Carlo showdown pipeline by street, opponents and samples (M5) | `uv run python -I experiments/spikes/mc_spike.py` |
| `icm_spike.py` | The kit's recursive ICM against a permutation-vectorised ICM; clock-read cost (M6, M7) | `uv run python -I experiments/spikes/icm_spike.py vendor/all-in-kit/src` |
| `icm_dp_spike.py` | Exact subset-DP ICM: agreement with the kit on 300 random tables, and cost by players and batch size (M6) | `uv run python -I experiments/spikes/icm_dp_spike.py vendor/all-in-kit/src` |
| `depth_profile.py` | Stack depth in big blinds by blind level, history length, decisions per table and how tables end, from in-process tables of the starter against house bots (M8) | `uv run python -I experiments/spikes/depth_profile.py vendor/all-in-kit/src vendor/all-in-kit/examples/starter_bot.py 300` |

To test another interpreter, create a virtual environment with that Python and the pinned packages, for example `uv venv --python 3.11 /tmp/aip-py311 && uv pip install --python /tmp/aip-py311/bin/python numpy==2.4.6 pokerkit==0.7.7`. Then run the same scripts with its `python`; for `startup_cost.py`, pass it as `--python`. Seeds are fixed inside each script. Timings vary with machine load, so record the machine, OS and Python version beside any numbers you report.
