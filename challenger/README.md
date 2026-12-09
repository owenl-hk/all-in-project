# General challenger (pre-twist)

This is an independent baseline for the known rules, not a new competition
entry or a change to HQ's plan. [Research's first reference](../RESEARCH.md)
prioritizes a compact, legal strategy; HQ's architecture plans a separate
controlled experiment on point-versus-chip utility for closing all-in calls
on the cap hand. This bot does not implement or test that experiment.

## Decisions

- Preflop uses Chen hand classes, position, active opponents, effective
  stack depth and pot price to choose from a small set of legal sizes.
- Postflop uses made hand strength, whether the hole cards improve the
  board, pair quality and flush draws. It value-bets and calls by price;
  it does not estimate exact equity, model opponents or search.
- [`entry/event.toml`](entry/event.toml) supplies the scoring metric, hand
  cap, blind levels and starting stack. The strategy checks live blinds and
  chip totals against that profile, and sizes using live stacks and bounds.
  The `chips` setting removes the placement-risk discount on marginal
  postflop calls for the remaining stack; it does not change the kit scorer.
- Missing or mismatched configuration, strategy exceptions and invalid
  actions use the pinned starter rule. If the starter rule also fails or
  returns an invalid action, the bot checks when free and folds otherwise.
  An external timeout is handled by the kit, not by this guard.

After the reveal, compare the new kit's state, actions and scoring to the
pin, update the profile for supported structure changes, and rerun the
tests and benchmark. A changed deck, card API, legality or scoring contract
needs a code review as well; a pre-twist comparison cannot validate it.

## Reproduce

Run from the repository root with Python 3.11. To bundle this bot on its own,
put just `entry/bot.py` and `entry/event.toml` at the root of a zip; neither
the root placeholder nor the starter submission is affected.

```sh
git submodule update --init --recursive
uv sync --locked --python 3.11
uv run --no-sync python -B -m unittest discover -s challenger -v
uv run --no-sync python -B -m unittest discover -s tests -v
```

Each benchmark command needs a new output directory. The arms use the same
five house bots, paired seeds and seats, and the pinned kit's table points.

```sh
uv run --no-sync python -B -m experiments.benchmark \
  --baseline vendor/all-in-kit/examples/starter_bot.py \
  --candidate challenger/entry/bot.py --against tag,tag,caller,caller,random \
  --seed 20261211 --seed 20261212 --tables 20 --mode official-local \
  --output "$HOME/all-in-challenger-official"
uv run --no-sync python -B -m experiments.benchmark \
  --baseline vendor/all-in-kit/examples/starter_bot.py \
  --candidate challenger/entry/bot.py --against tag,tag,caller,caller,random \
  --seed 20261211 --seed 20261212 --tables 20 --mode seeded-replay \
  --output "$HOME/all-in-challenger-replay"
```

## Incumbent results (`3b4d5c0`)

CPython 3.11.16, kit `5b2b58f`, 40 matched table pairs per mode.
The interval is the paired bootstrap 95% CI for challenger minus starter.

| Mode | Starter mean points | Challenger mean points | Difference (95% CI) | `suitable` | `timing_affected` | Timeouts (starter / challenger) |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| Official local limits | 21.040 | 31.394 | +10.354 [6.568, 14.185] | true | true | 71 / 111 |
| Seeded replay | 21.023 | 31.309 | +10.286 [6.464, 14.125] | true | false | 0 / 0 |

Neither arm had kit-reported errors, invalid actions, adjustments or deaths.
The official-local result is timing-affected, not clean strategy evidence.
The replay shows an advantage over the starter in this house lineup under
the pinned rules; its relaxed timeout does not establish server performance,
performance against other entrants, or performance after the twist.

The original [official-local](evidence/3b4d5c0/all-in-challenger-official)
and [seeded-replay](evidence/3b4d5c0/all-in-challenger-replay) artifacts are
preserved byte for byte.

## Timing-only follow-up

The incumbent's postflop strength path called the kit category evaluator
twice per decision. In the development `cProfile` pass, those 12,212
calls accounted for 315 ms cumulative of 607 ms in `act`, including
110 ms in straight detection. These are instrumented times, not decision
latency. The candidate replaces those two calls with a rank-count and
suit-bitmask evaluator; the starter fallback still uses the kit helper.
Tests compare both evaluators on edge cases, including two trips, wheel
straights and straight flushes. No strategy thresholds changed.

The fixed [state corpus](evidence/follow-up/challenger-decision-states.jsonl.gz)
contains 28,507 states from development and held-out in-process tables
driven by the official starter and incumbent. All 80 archived development
replay table action digests match the in-process capture. Both challengers
returned identical raw actions on every corpus state. The
[audit](evidence/follow-up/challenger-profile-after.json) separately
instrumented configuration availability, strategy/validation/starter
exceptions, invalid strategy/starter actions and starter fallback calls:
all seven counters were zero in each support group, before and after.
The audit ran on the corpus, not inside timed subprocesses, and so does
not assert zero internal faults on different official-local trajectories.

Whole `act` thread CPU, in µs, measured without audit instrumentation on
the same corpus. The second pass reversed arm order. Some CPU maxima
exceeded 1 ms; the low percentiles do not establish a server timing gate.

| Pass | Bot | p50 | p95 | p99 | Max |
| --- | --- | ---: | ---: | ---: | ---: |
| Incumbent first | Incumbent | 9.263 | 28.170 | 53.994 | 8519.574 |
| Incumbent first | Candidate | 8.836 | 13.373 | 39.809 | 8228.295 |
| Candidate first | Candidate | 8.640 | 12.824 | 18.367 | 4078.717 |
| Candidate first | Incumbent | 8.935 | 26.736 | 29.220 | 160.820 |

For example, postflop river median CPU moved from 26.258 to 10.501 µs
in the first pass and from 25.810 to 10.179 µs in the reverse-order pass.
The raw profile includes the per-street tails and cProfile output.

Reproduce the corpus and audit from the repository root (use an empty
work directory):

```sh
work="$(mktemp -d "$HOME/challenger-profile.XXXXXX")"
git show 3b4d5c0:challenger/entry/bot.py > "$work/bot.py"
git show 3b4d5c0:challenger/entry/event.toml > "$work/event.toml"
uv run --no-sync python -B -m challenger.validation.profile \
  --incumbent "$work/bot.py" --corpus "$work/challenger-decision-states.jsonl.gz" > "$work/actions.json"
uv run --no-sync python -B -m challenger.validation.profile \
  --incumbent "$work/bot.py" --candidate challenger/entry/bot.py \
  --corpus "$work/challenger-decision-states.jsonl.gz" > "$work/profile.json"
```

The bot-review findings on [all-in pot odds](https://github.com/owenl-hk/all-in-project/pull/8#discussion_r4861457849),
[same-category river straights](https://github.com/owenl-hk/all-in-project/pull/8#discussion_r4861458050),
and [stack depth after posting the big blind](https://github.com/owenl-hk/all-in-project/pull/8#discussion_r4861458237)
are behavior changes, not part of this timing-only comparison.

### Paired confirmation

Repeat the two development commands above on the candidate, with fresh
output paths. Before collecting the new runs, the held-out schedule was
fixed at 20 tables per seed and arm, seeds `20261213` and `20261214`.
Two seats use the new [pot-pressure family](validation/pressure/pressure_bot.py),
which makes wide pot-sized bets when checked to, alongside one each of
`tag`, `caller` and `random`. The opponent policies, seating seeds and
deal schedule stay fixed between the starter and candidate arms.

```sh
pressure=challenger/validation/pressure/pressure_bot.py
for mode in official-local seeded-replay; do
  uv run --no-sync python -B -m experiments.benchmark \
    --baseline vendor/all-in-kit/examples/starter_bot.py \
    --candidate challenger/entry/bot.py --against "$pressure,$pressure,tag,caller,random" \
    --seed 20261213 --seed 20261214 --tables 20 --mode "$mode" \
    --output "$HOME/challenger-8-held-out-$mode"
done
```

The [follow-up artifacts](evidence/follow-up/) contain the manifest, raw
per-table diagnostics and summary for each run. Each row below is 40
independent table pairs; the paired 95% bootstrap interval is on the
candidate-minus-starter difference.

| Schedule/mode | Starter | Candidate | Difference (95% CI) | `suitable` | `timing_affected` |
| --- | ---: | ---: | ---: | --- | --- |
| Development replay | 21.023 | 31.309 | +10.286 [6.464, 14.125] | true | false |
| Held-out replay | 19.757 | 24.964 | +5.206 [1.595, 8.731] | true | false |
| Development official local | 20.529 | 31.340 | +10.811 [7.135, 14.493] | false | true |
| Held-out official local | 19.677 | 24.776 | +5.098 [1.452, 8.662] | true | true |

The development replay reproduced all 80 prior table action digests and
all per-seat points. All 80 held-out replay digests also matched the
old-policy corpus. The replay edge is the same strategy's edge, not a
strength gain from the speed fix.

Counts below are starter/candidate in each run. All compared arms recorded
zero kit errors, invalid actions and adjustments. Wall times include the
local runner and IPC; they are not server CPU. Wall percentiles are in µs
and use the nearest rank except for the median.

| Schedule/mode | Decisions | Timeouts | Deaths | Starter p50/p95/p99/max | Candidate p50/p95/p99/max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development replay (incumbent) | 8180/7770 | 0/0 | 0/0 | 236/355/585/11000 | 257/671/9036/28324 |
| Development official local (incumbent) | 8150/7721 | 71/111 | 0/0 | 241/368/825/17387 | 247/390/1088/26590 |
| Development replay (follow-up) | 8180/7770 | 0/0 | 0/0 | 232/341/557/5500 | 228/351/459/4409 |
| Held-out replay (follow-up) | 5974/6583 | 0/0 | 0/0 | 209/291/378/1187 | 216/314/503/28585 |
| Development official local (follow-up) | 8092/7659 | 134/126 | 0/1 | 237/399/1250/25012 | 236/412/1096/24432 |
| Held-out official local (follow-up) | 6064/6534 | 63/11 | 0/0 | 209/308/1073/20828 | 216/319/433/9390 |

The held-out official run also recorded 51/12 timeouts across the two
pressure opponents, with no other problems for them. The development
official candidate death was `stuck` at seed 20261212, table 6, hand 89,
on a preflop request. The kit can kill a local process for unanswered
requests under its wall-clock rules; the report does not identify which
request or what caused it to go unanswered. Neither official run is
clean strength evidence, and neither proves timing readiness. Treat the
candidate as reviewable, not promoted.

## Investigation: seed 20261212, table 6, hand 89

**Cause unresolved.** The original challenger `stuck` death did not
recur in the [fixed budget](evidence/stuck-investigation/protocol.md):
three candidate runs interleaved with three serial starter controls.
Each ran seed 20261212 from table 1 through table 6, with no concurrent
benchmark or project workload. The recorded one-minute load at the
start of the attempts ranged from 0.00 to 0.154.

The raw [attempts, tables, traces, and environment](evidence/stuck-investigation/run/)
retain every run. All six completed the same target table seed
`11264824444235247995` with the compared bot in seat 3. Errors,
invalid and adjusted actions, and deaths were zero in every run.

| Pair | Instrumentation | Arm | Decisions | Timeouts | p50/p95/p99/max kit wall (µs) | Meets proposed local gate |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 1 | None | Challenger | 1091 | 24 | 194/274/1071/3990 | No |
| 1 | None | Starter | 1010 | 1 | 190/261/325/1077 | No |
| 2 | IPC + process clock | Challenger | 1181 | 7 | 207/273/555/2307 | No |
| 2 | IPC + process clock | Starter | 1010 | 5 | 212/288/666/3145 | No |
| 3 | IPC + process clock | Challenger | 1143 | 3 | 216/277/387/4475 | No |
| 3 | IPC + process clock | Starter | 1010 | 1 | 207/276/463/14603 | No |

Both traced challenger runs reached a preflop request on hand 89 of
table 6 and returned a fold with no kit problem. From pre-write to
parsed reply the wall/child-process CPU intervals were about
152/95 µs in pair 2 and 177/114 µs in pair 3. This is the same
hand number and seat, not proof of an identical decision state:
timeouts can change the action history and the old log lacks the state.
All traced requests had parsed replies. The 24 traced table subprocesses
were sleeping and had no return code before normal kit cleanup, which
killed and reaped them (return code −9); no trace hit the stuck predicate.

| Pair / arm | Send-to-parse wall p50/p95/p99 (µs) | Child process CPU p50/p95/p99 (µs) |
| --- | ---: | ---: |
| 2 / Challenger | 172/225/485 | 106/145/214 |
| 2 / Starter | 177/240/531 | 110/153/205 |
| 3 / Challenger | 180/230/324 | 111/151/197 |
| 3 / Starter | 173/231/361 | 107/147/204 |

The runner enforces the local limit with wall time. The traces separately
read cumulative Linux child CPU at the request and reply probes; these
intervals include harness work, do not isolate `act()`, and do not change
the runner clock. For example, one pair-3 challenger request took
5,390 µs wall but added 394 µs child CPU; a pair-3 starter request took
15,092 µs wall and added 248 µs child CPU. Elapsed IPC time is not a
server CPU measurement.

In the original table, all nine challenger timeouts came before hand
89. The death has a recorded 3,871 µs decision wall time, which
identifies the runner's post-exchange stuck check: it resets the timing
to zero before its initial stuck check and only fills it after the
exchange on this path. The local predicate fires for ten pending requests
or an oldest pending request at least 250 ms old. The original table
logged neither pending request IDs nor their age, so it cannot distinguish
those branches or explain why replies were outstanding. No successful
repeat resolves that missing evidence, and no local result establishes
server readiness.

No production file changed. The repeat matched the archived official
manifest's bot bundles, benchmark and kit hashes, CPython 3.11.16,
platform, event structure and limits. The official runner consumes bot
files, not ZIPs. The preserved [preflight ZIP](evidence/stuck-investigation/72d70a1-preflight.zip)
has SHA-256 `b57c75cd848d9f27499e58db466c641d910ecda4e1f664ddb81339b009dc39bd`
and consists of root-level `bot.py` (8,071 bytes) and `event.toml`
(184 bytes), both byte-identical to the executed candidate bundle.
The environment record also gives member hashes, the interpreter
binary hash, and dependency versions.

The command used for the fixed budget (choose a new output path if
reproducing the investigation):

```sh
.venv/bin/python -B -m challenger.validation.stuck_investigation \
  challenger/evidence/stuck-investigation/run
```
