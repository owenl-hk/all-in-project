# Opus Fast postflop weight lookup — engine and replay follow-up

**No exceptions in normal-order pinned-kit games:** 872 tables across the two bots; 372,140 instrumented decisions (30,572 postflop). Both bots raise `KeyError(2)` inside `decide` on a two-request **cross-seat** replay. No bot or kit changes.

## Real engine boards, actions, and eliminations

Each arm uses fresh instances, one per engine seat, through `allin.table.play_table` on kit `5b2b58fe4558e87c3bc6c4835041a9321900a8db`. The wrapper counts and re-raises exceptions from `decide` before the bot's own `act` can catch them; it leaves the action path and internal clock intact. It checks stable seat, nondecreasing hand number, and increasing history length within that hand. Both versions use the same table seed schedule, as separate arms. This is seeded in-process real engine play (no external timeouts or pause/resume); it does not claim to observe the competition server. The bot's own real CPU clock can change its behavior, so the seeds do not guarantee identical traces between arms.

| Field | Tables per arm | Part A exceptions / turns (postflop) | Fallback exceptions / turns (postflop) |
|---|---:|---:|---:|
| A: one audited bot vs tag, tag, caller, caller, random; audited seat rotates | 200 | 0 / 23,364 (6,258) | 0 / 23,599 (6,332) |
| Six-handed self-play, all six audited | 200 | 0 / 155,563 (8,587) | 0 / 155,506 (8,603) |
| Six seats, shallow 160-chip starts | 12 | 0 / 1,956 (3) | 0 / 1,956 (3) |
| Three seats from the start | 12 | 0 / 3,514 (303) | 0 / 3,514 (303) |
| Heads-up from the start | 12 | 0 / 1,584 (90) | 0 / 1,584 (90) |
| Total per version | 436 | 0 / 185,981 (15,241) | 0 / 186,159 (15,331) |

All engine problem counts were zero. The normal six-seat Field A and self-play runs alone recorded **1,962 / 1,965 eliminations** and **18,178 / 17,568 heads-up hand starts**, Part A / fallback respectively. The additional shallow runs had 60 eliminations in each arm. Exact seeds, per-table counts, stacks, and elimination hands are in `weight-tables.jsonl.gz`; `summarize.py` verifies the paired schedule and totals.

## Minimal witness: changing seat on a cached street

Take **requests 99 and 100**, indexed from 1 in the Step 1 standard own-game corpus, and call `act` on **one fresh bot instance** in that order. Both are from table seed **20261601**, hand **16**, flop; both have seats 2 and 4 still in the hand.

1. Request 99 is **seat 2**, `Ks 9h`, six history moves. `begin` clears the per-hand caches. `look` fills the flop cache and initializes weights for live seats **other than the current hero**, giving `weight.keys() == {4}`. The bot raises to 127.
2. Request 100 is **seat 4**, `Ac Td`, seven history moves (the extra move is seat 2's flop raise to 127). `follow` sees the same hand number and the cached flop, so it consumes the extra move but neither calls `begin` nor recomputes `look`. `note_post` does not create missing weights. `postflop` computes foes from the **new** view's hero and active seats, so now `foes == [2]`. Reading `self.weight[2]` raises. The previous hero was intentionally never given an opponent weight. No fold, elimination, new hand, or restart happens between the failing requests.

The requests are chronological **across the table**, but are not a valid stream for **one seated bot**. Collection appends moves from all six self-play seats to the one corpus; the prior timing replayer fed that flattened sequence to each fresh subprocess as a single stream. This makes the cross-seat transition reachable in the earlier audit, not in normal engine dispatch. Part A hides the error by treating it as no action; fallback logs once and uses the starter rule. Neither reply type reveals the exception count.

### Controls and reachability

Both versions behaved the same in the controls:

- **Fixed seat:** `94 → 100` (seat 4 preflop to seat 4 flop) initializes the weight for seat 2; no exception. Skipping other actors in one bot's request stream is normal: the next view includes those actions in history.
- **Fresh restart into this flop:** request `100` alone runs `begin` and creates the correct cache; no exception. The pinned runner's `SandboxedBot.act` bypasses a bot for the rest of the hand in which it died, then launches a fresh process for a later hand. No server-specific restart was tested.
- **Change seat before cache:** `98 → 100` changes seat 2 to 4 but the first flop cache is built for seat 4, so this transition does not raise. That isolates **reuse of a cache built for a different hero**, not seat change alone.
- **Next hand after the failing turn:** appending request `101` keeps seat 4 but advances to hand 17, calls `begin`, clears weights, and does not raise. Normal folds remove both internal membership and its weight; the kit drops folded players from the view's `in_hand` and does not return eliminated players in a later hand. `play_hand` dispatches by `bots[seat]`, and `play_table` keeps those instances seated as stacks and buttons change.

The evidence establishes this replay trigger and zero normal-order observations, not a proof for every possible engine, malformed history, or future release. The earlier standard timing figures describe the flattened replay, not clean fixed-seat play.

## Reproduction

Use the pinned standard kit and Python 3.11 with NumPy/PokerKit. Put the exact `bot.py` and `tables.npz` from each commit in distinct directories: Part A `4bc21fdd78b98782a296ae3a5d354c29fbcff708:rivals/claude-opus-fast/`, fallback `0c2cee84adff09305bdc8febcea786cbdae8f42b:rivals/claude-opus-fallback/`. Run from the audit repo root; `STD` is the kit checkout and `A`/`F` are the two extracted bot paths.

```sh
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$STD/src:$PWD"
audit=rivals/astra-audit
python -B "$audit/weight_probe.py" "$OUT/weight-tables.jsonl.gz" "$A" "$F"
python -B "$audit/weight_witness.py" "$audit/evidence/opus-step1/opus-states.jsonl.gz" "$A" "$F"
python -B "$audit/evidence/opus-weight-keyerror/summarize.py"
```

`weight-witness.jsonl` also embeds the exact input states, before/after cache keys, and dispatch trace for each control and version.
