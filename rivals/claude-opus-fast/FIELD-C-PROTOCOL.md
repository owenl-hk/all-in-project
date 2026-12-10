# Frozen Opus Fast vs Astra Field C protocol

Run once using the unmodified `experiments.benchmark` in seeded-replay
mode, under pinned kit `5b2b58fe4558e87c3bc6c4835041a9321900a8db` with
the kit's blind schedule, 200-hand cap, and 40/25/15/10/6/4 payouts.
Use 100 tables per seed per arm, 400 pairs total; report the benchmark's
paired mean and 10,000-resample table-pair bootstrap 95% interval (seed 0).

- Candidate: Part A Opus Fast, staged from the exact ZIP at `4bc21fd`
  (ZIP SHA-256 `175839a45450db937b2304cdcb2547f855894886b233d1af4015f7ad0967e3b7`).
- Baseline: original Astra from `d26614f`, SHA-256
  `782da0d66a8ec7f8585afb28d78dbd3d97be23a98571dd410533178378e87540`.
- Field: two pinned kit starters, house `tag`, then two copies of the
  unchanged Job 1 pressure bot from
  `9d5f0be5aa603f2dbe50683908003b83523787b2:challenger/validation/pressure/pressure_bot.py`,
  SHA-256 `0aa82b6fe8ca5c45db465dbd60ef871541c32a8aac39e08b83da27dd92d4c46e`.
  Pressure is passed as a file, not as a house-bot alias.
- Fresh match seeds: **64188023, 64188029, 64188047, 64188061**. These
  are disjoint from the original A/B, Part A, and HQ arena seeds.

From the repository root, with the exact ZIP unpacked into a dedicated
directory and with the pressure bot copied out by `git show`:

```sh
starter="$PWD/vendor/all-in-kit/examples/starter_bot.py"
.venv/bin/python -B -m experiments.benchmark \
  --candidate "$fast_bundle/bot.py" --baseline "$PWD/rivals/chatgpt-astra/bot.py" \
  --against "$starter,$starter,tag,$pressure,$pressure" \
  --seed 64188023 --seed 64188029 --seed 64188047 --seed 64188061 \
  --tables 100 --mode seeded-replay --output "$output"
```

Fields A and B are the original-Opus runs under their earlier frozen
protocol (`5bec7ca` on `devin/astra-audit`). Carry them over based on
Part A's frozen-clock action check; it does not establish that the
original and Fast have identical timing-driven decisions.
