# Part C: faster decisions

Part A is the unchanged control. The first optimization reorganizes its
rank lookup around the five board ranks, and broadcasts the hero's rank
instead of creating a second full matrix. It retains the original rank
keys, clipped lookup semantics, equity reductions, bet sizes, and
adaptive run-out policy.

The CPU run replays the earlier 13,948-state Opus own-games corpus on
Linux using `rivals/astra-audit/opus_cpu.py` from the audit branch
(`7b82663`), with Part A, Part C, original Astra and the pinned starter
interleaved in rotating order, over three passes. This is an ordered
request replay, not a live table. The frozen-clock test instead plays
200 paired engine tables with both versions, preserving seat state.

Strength uses `experiments.benchmark` in seeded-replay mode, with
the same fresh seeds for every Part C
variant: **64237013, 64237031**, 100 pairs per seed per field. Field A is
`tag,tag,caller,caller,random`; Field B is five pinned kit starters. Astra
is the baseline in both, with no changes to payouts, blinds or hand cap.
The earlier Field C run was stopped after the follow-up requested A/B;
it is not used for a strength estimate.

`../claude-opus-fast-c-work/` is an independent optimization of Part A's
`study`, the largest postflop cost in the profile (165 ms cumulative in
381 ms across 990 postflop actions). It reuses the fixed board's rank
sum and per-suit masks instead of expanding it across run-outs, uses a
bit mask for already-known cards, and shares the run-out column lookup
between blocker counts and score masking. It retains Part A's run-out
samples and its last-column masking behavior.

`../claude-opus-fast-c-eight/` starts at Part A's existing minimum of
eight run-outs, rather than reducing to it after slow turns. It uses the
same evaluation as `claude-opus-fast-c-work` and does not change bet
sizes. This variant can change actions, even with frozen clocks.

`../claude-opus-fast-c-bet/` retains the adaptive run-out policy, but
only scores the 70%-pot raise and the existing eligible jam postflop
(instead of also trying 40% and 110%). Checking/calling, folding and
minimum/maximum raise handling are unchanged.

`../claude-opus-fast-c-four/` limits flop and turn evaluation to four
run-outs and retains all existing bet sizes. Its four-column win count
uses a NumPy integer sum because four bytes do not fill the original
packed 64-bit win counter.

From the repository root, with the audit checkout beside this one:

```sh
export OPENBLAS_NUM_THREADS=1 PYTHONPATH="$PWD"
v=rivals/claude-opus-fast-c
audit=../all-in-project/rivals/astra-audit
.venv/bin/python -B "$v/verify_identity.py" "$v-work/bot.py"
.venv/bin/python -B "$v/replay_cpu.py" "$audit" "$v/bot.py" "$output" \
  --also work "$v-work/bot.py" --also eight "$v-eight/bot.py" \
  --also bet "$v-bet/bot.py" --also four "$v-four/bot.py"
.venv/bin/python -B -m experiments.benchmark \
  --candidate "$v/bot.py" --baseline rivals/chatgpt-astra/bot.py \
  --against tag,tag,caller,caller,random --seed 64237013 --seed 64237031 \
  --tables 100 --mode seeded-replay --output "$strength_output"
```

For Field B, replace `--against` with the pinned kit starter's file path
five times, comma-separated. Use new output directories for each run.
