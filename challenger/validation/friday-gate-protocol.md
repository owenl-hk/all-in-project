# Friday qualification protocol — frozen 10 December 2026

Source: [Owen's PR #10 instruction](https://github.com/owenl-hk/all-in-project/pull/10#issuecomment-7570765049).
Run each item once, with no extra seeds, tables or tuning. Candidate is the
unmodified challenger at `e9200ba`; baseline is the pinned kit's unmodified
`examples/starter_bot.py`. No competition entry is authorized.

**Strength:** `experiments.benchmark`, seeded-replay mode, seeds
`20261301 20261302 20261303 20261304`, 100 tables per seed per arm, 400
pairs per field:

| Field | Opponents, in order |
| --- | --- |
| A, house | tag, tag, caller, caller, random |
| B, starters | starter, starter, starter, starter, starter |
| C, mixed | starter, starter, tag, pressure, pressure |

Pass if all three paired 95% lower bounds are above zero. Fail if any upper
bound is below zero. Otherwise inconclusive; report and stop.

**Clean play:** Candidate must have zero errors, invalid actions,
adjustments, timeouts and deaths in those runs, and zero internal starter
fallbacks on in-process replay with matching table digests.

**CPU timing:** Send the existing 28,507-state corpus in
`challenger/evidence/follow-up/challenger-decision-states.jsonl.gz` through the
official harness on Linux, three passes per bot. Record child CPU per request.
Pass if no candidate state exceeds 1 ms in two or more passes and the
candidate's p99 is at most 500 µs. Report the starter beside it. This is not
a server measurement.

**Local runner death:** Run field A once in official-local mode on an idle
host, same seeds and 400 pairs. Record pending request IDs, ages and child CPU
on any death. Pass if there are zero candidate deaths; otherwise hold the
timing result pending HQ trace review. Report wall timeouts for both bots;
they are not a gate.

Keep raw artifacts, including partial output, in
`challenger/evidence/friday-gate/`. Report results separately for each item.
Stop by 12:00 Europe/London Thursday 10 December; push what is available.
No work on Job 2 before the Job 1 handoff, and no Job 3 without HQ's signal.
