# Coder 2 lowball practice variant

C1 starts from `coder2-v1/low-v1.zip` at `66ac97390132d77751f31f75bd4e65ed05bbd4aa` (SHA-256 `04641c540b624e043508f344f57c6ab54b40518dc796241a9288011abdf96643`).
It uses the original suit table for all flushes on the sampled completed board, including runner-runner flushes. Preflop logic and the bundled `tables.npz` are unchanged.

`low-c1.zip`: SHA-256 `a5d7db19fb13de02c92e23ce056cf40726f5ffa4f744d7c6601968efa228817d`, 406,388 bytes.

Run the tools with Python 3.11 and put the disposable practice kit's `src` and the repository root on `PYTHONPATH`. The kit must be at `9715278b3450ad1258edc23d8bb32fbbb4a7103c`.

- Extract the ZIP and run `python rivals/coder2-lowball/verify_ranks.py PATH/TO/bot.py --verify` for sampled ranking agreement with PokerKit, including a forced runner-runner flush.
- Run the `observe` and `startup` modes of `rivals/claude-opus-lowball/run_practice.py` for hidden exceptions and startup checks on the exact ZIP. Use `time_practice.py` in the same directory to interleave C1, the original ZIP, and the starter.
- Use `python rivals/coder2-lowball/benchmark_practice.py --help` for the paired seeded-replay options.
