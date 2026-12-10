# Part C: compact postflop rank lookup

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
the same Field C opposition, pinned kit and rules as the Part A Field C
run, but with fresh seeds **64236011, 64236017, 64236023, 64236037**
and 100 pairs per seed. Report Part C minus Astra, using the benchmark's
paired mean and 10,000-resample bootstrap interval. See Part A's
field protocol for opponent file hashes and the command template.

The subsequent A/B comparison uses the same fresh seeds for every Part C
variant: **64237013, 64237031**, 100 pairs per seed per field. Field A is
`tag,tag,caller,caller,random`; Field B is five pinned kit starters. Astra
is the baseline in both, with no changes to payouts, blinds or hand cap.
