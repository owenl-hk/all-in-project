# Architecture spikes

Owner: Claude. These scripts produced the measurements in [ARCHITECTURE.md §2](../../ARCHITECTURE.md#2-measurements-behind-the-design). They are throwaway feasibility and timing evidence: none of them is bot code. The Monte Carlo spike fills its lookup tables with random values, so it measures cost only, never correctness.

Every script takes the kit's source folder as its first argument, so it runs against the pinned, unmodified kit. Run from the repository root after `uv sync`. Output goes to stdout; the reviewed numbers are recorded in ARCHITECTURE.md rather than under `results/`.

| Script | Measures | Command |
| --- | --- | --- |
| `microbench.py` | Harness decode/encode cost by history length (M1), numpy dispatch (M4), `gc.collect()` before and after `gc.freeze()` (M2) | `uv run python -I experiments/spikes/microbench.py vendor/all-in-kit/src` |
| `startup_cost.sh` | CPU to start an isolated interpreter, import the harness's modules and numpy (M3) | `sh experiments/spikes/startup_cost.sh "$(uv run python -c 'import sys; print(sys.executable)')" vendor/all-in-kit/src` |
| `mc_spike.py` | CPU cost of a vectorised Monte Carlo showdown pipeline by street, opponents and samples (M5) | `uv run python -I experiments/spikes/mc_spike.py` |
| `icm_spike.py` | The kit's recursive ICM against a permutation-vectorised ICM; clock-read cost (M6, M7) | `uv run python -I experiments/spikes/icm_spike.py vendor/all-in-kit/src` |
| `icm_dp_spike.py` | Exact subset-DP ICM: agreement with the kit on 300 random tables, and cost by players and batch size (M6) | `uv run python -I experiments/spikes/icm_dp_spike.py vendor/all-in-kit/src` |
| `depth_profile.py` | Stack depth in big blinds by blind level, history length, decisions per table and how tables end, from in-process tables of the starter against house bots (M8) | `uv run python -I experiments/spikes/depth_profile.py vendor/all-in-kit/src vendor/all-in-kit/examples/starter_bot.py 300` |

To test another interpreter, create a virtual environment with that Python and `numpy==2.4.6`, and add `pokerkit==0.7.7` for the scripts that compare against the kit. Then run the same scripts with its `python`. Seeds are fixed inside each script. Timings vary with machine load, so record the machine, OS and Python version beside any numbers you report.
