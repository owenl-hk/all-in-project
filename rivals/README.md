# Rival bots

Bots written by other AIs from the public kit and rules only, without seeing our own bot.
We play them against ours because our earlier opponents were all weak. Nothing here is
approved for competition entry. Owen decides that on Friday.

| Bot | Author | Received | SHA-256 |
| --- | --- | --- | --- |
| `chatgpt-astra/bot.py` | ChatGPT 6.2 Astra (medium), sent by Owen | 10 Dec 2026 | `782da0d6…e87540` |
| `claude-opus/bot.py` | Claude Opus (xhigh), sent by Owen in two parts and joined | 10 Dec 2026 | `a85543e2…b9a68f` |
| `devin-2/bot.py` | A second Devin session, sent by Owen; three wrapped lines rejoined | 10 Dec 2026 | `7acc5b61…a0982f` |

## Does Opus's speed matter? Not much

On Devin's Linux host (`8812c11`), Opus went over 1 ms on 0.25% of all moves and 1.1% after the flop. HQ took each bot's
share of moves over the limit at several server speeds, and lost moves at random at that rate, 400 tables a cell.

| Server against Devin's host | Opus moves lost after the flop | Opus − ChatGPT, all six different | Opus − ChatGPT, two of each | Opus − Devin 2, all six different |
| --- | ---: | ---: | ---: | ---: |
| Same | 1.1% | +6.10 | +7.05 | +5.22 |
| 1.5 times slower | 7.7% | +6.66 | +6.05 | +5.62 |
| 2 times slower | 40.5% | +3.80 | +5.70 | +1.86 (interval includes 0) |
| 3 times slower | 58.7% | +2.93 | +4.09 | −0.95 (interval includes 0) |
| 1.5 times, harsh | all facing a bet | +6.86 | +5.24 | +7.28 |
| 2 times, harsh | all facing a bet | +4.37 | +5.61 | +3.96 |

Opus − ChatGPT is above zero in every cell. Devin 2 and the rest were given the starter's timings, since Devin 2 has
no Linux timing of its own. The harsh runs double the rate and only lose moves that face a bet. The simulation doesn't
cover a server that kills the bot for being stuck (10 ms).

## Which bots survive new rules

`triage.py` answers this in about 20 seconds. On practice kits:

| Rule | Starter | Opus with fallback | ChatGPT | Devin 2 |
| --- | --- | --- | --- | --- |
| Three hole cards | works | fails before the flop | fails | ignores card 3 at first |
| Omaha | fails, because HQ's kit didn't update `chen` | fails | fails | ignores cards 3 and 4 |
| Short deck | works | works | works | works |

"Works" means no failures and every card matters. It doesn't mean the odds inside the bot are still right: short deck
changes them all.

## Four-way contest: Claude Opus still leads

| Line-up | Tables | Opus | ChatGPT | Devin 2 | Ours |
| --- | ---: | ---: | ---: | ---: | ---: |
| All four, starter, tag | 1,500 | **23.51** | 17.67 | 18.78 | 14.97 |
| Two each of Opus, ChatGPT, Devin 2 | 1,500 | **20.38** | 14.80 | 14.81 | |
| Three Opus, three Devin 2 | 1,000 | **19.60** | | 13.74 | |
| Three ChatGPT, three Devin 2 | 1,000 | | 16.54 | 16.80 | |
| One Opus among five Devin 2 | 400 | **19.12** | | 16.18 | |
| One Devin 2 among five Opus | 400 | 17.82 | | 10.88 | |

Opus − Devin 2 is +4.74 [3.41, 6.03] with all four and +5.86 [5.15, 6.58] three against three.
ChatGPT and Devin 2 can't be separated: −0.01 [−0.63, 0.62] with two each, and −0.26 [−0.97, 0.43]
three against three. Alone in the three weaker fields, Devin 2 scored 33.77, 36.82 and 29.01.

**Repeatability.** Devin 2 uses unseeded random numbers, and Opus does less work after a slow
decision. Their tables therefore don't replay exactly. With Opus's timer frozen, the original and
Devin's fast-start version at `4bc21fd` gave identical results on 600 of 600 tables.

**Three hole cards, no bot changed** (200 tables each against house bots, `three-card-kit.patch`):

| Bot | Points | What happened |
| --- | ---: | --- |
| Opus | 24.54 | `decide` failed on every decision, so it gave up every hand. The kit reported no error. |
| ChatGPT | 25.05 | 19,086 errors, reported by the kit |
| Devin 2 | 29.52 | No error, but it ignores the third card preflop |
| Ours | 20.34 | Silently played the starter's rule on every decision |
| Starter | 20.34 | Works, because the patch updates the kit's `chen` |

Opus and ChatGPT outscored the starter there while giving up most or all hands, because the house
bots knock each other out. So a good score against house bots doesn't show that a bot works.

## Three-card practice: the quick version carries most of the gain

Devin's version 2 (best pair, ready in 4 minutes, `83632f3`) and version 3 (full rebuild, 22 minutes, `5be6d63`),
in the three-card game with HQ's seeds:

| Line-up | Tables | Version 2 | Version 3 | Devin 2, unchanged |
| --- | ---: | ---: | ---: | ---: |
| One each, three starters | 400 | 27.13 | 25.38 | 16.95 |
| One each, two tag, one starter | 400 | 18.64 | **20.80** | 18.79 |
| Three of each | 300 | 15.35 | **17.98** | |

Version 2 − version 3 is +1.76 [−0.42, 3.86], −2.16 [−4.10, −0.19] and −2.63 [−3.78, −1.46]. So the full rebuild
helps against stronger tables and shows no gain against starters. There were no faults or hidden exceptions.

## Three-way contest: Claude Opus leads

Mean points per table, 95% percentile-bootstrap intervals, plans fixed before each run.
"Ours" is Devin's `challenger/entry/` at `e9200ba`. **The winner's author and the judge (HQ) are
both Claude, so someone else should confirm this.**

| Line-up | Tables | Opus | ChatGPT | Ours | Opus − ChatGPT |
| --- | ---: | ---: | ---: | ---: | ---: |
| All three, starter, tag, pressure | 1,000 | 27.70 | 19.74 | 14.71 | +7.96 [6.31, 9.58] |
| The same, fresh seeds | 1,000 | 27.95 | 20.07 | 14.66 | +7.88 [6.10, 9.55] |
| Three Opus, three ChatGPT | 1,000 | 20.31 | 13.02 | | +7.29 [6.62, 7.95] |
| The same, fresh seeds | 1,000 | 20.09 | 13.24 | | +6.85 [6.18, 7.54] |
| Two of each | 1,000 | 22.36 | 14.71 | 12.93 | +7.65 [6.65, 8.63] |
| Three Opus, three ours | 500 | 22.59 | | 10.74 | |
| One Opus among five ChatGPT | 400 | 21.80 | 15.64 | | +6.15 [4.64, 7.67] |
| One ChatGPT among five Opus | 400 | 17.99 | 10.06 | | +7.93 [6.81, 9.01] |
| Practice twist: all three, starter, tag, pressure | 500 | 31.83 | 26.00 | 12.99 | +5.83 [2.50, 9.14] |
| Practice twist: three against three | 500 | 20.54 | 12.80 | | +7.74 [6.47, 8.99] |

As the only strong bot at the table (400 tables each, same seeds for every bot):

| Field | Opus | ChatGPT | Ours |
| --- | ---: | ---: | ---: |
| House bots | 28.93 | **33.11** | 30.48 |
| Five starters | **39.18** | 34.82 | 27.54 |
| Starters, tag, pressure | **34.59** | 27.96 | 22.03 |

No errors, invalid actions or adjustments. Opus catches its own exceptions and gives up the hand,
which the kit can't see. `arena.py` counts those from outside, and there were none.

**Speed is the open risk.** CPU in `act()` alone during 150 real tables on an Apple Silicon Mac,
postflop: Opus p50 149 µs, p99 325 µs, max 753 µs; ChatGPT 44, 89 and 434 µs. After a decision over
500 µs, Opus simulates fewer run-outs for the rest of the table. That saves only about a tenth of
the time. Starting it in its lowest setting, it still beat ChatGPT's by +6.08 [3.70, 8.61] at the
all-three table and +5.67 [4.65, 6.68] three against three, 500 tables each.

**It depends on the rules staying close to these.** It assumes a 52-card deck, two hole cards and
five board cards. On anything else it would probably raise inside `decide` and give up every hand
without the kit reporting an error.

## First round: ChatGPT against ours, 10 December 2026

Mean points per table, with 95% percentile-bootstrap intervals. Plans were fixed before the
runs, on seeds not used before. "Ours" is `challenger/entry/` at `e9200ba`.

| Line-up | Tables | Ours | ChatGPT | ChatGPT − ours |
| --- | ---: | ---: | ---: | ---: |
| House bots (one hero each, same seeds) | 400 + 400 | 30.48 | 33.11 | |
| Five starters (same seeds) | 400 + 400 | 27.54 | 34.82 | |
| Starters, tag and pressure (same seeds) | 400 + 400 | 22.03 | 27.96 | |
| Both at a mixed table | 1,000 | 17.73 | 30.05 | +12.32 [11.13, 13.53] |
| Three against three | 1,000 | 14.21 | 19.13 | +4.92 [4.52, 5.29] |
| One ChatGPT among five of ours | 400 | 13.42 | 32.91 | +19.49 [17.90, 21.02] |
| One of ours among five ChatGPT | 400 | 16.82 | 16.64 | −0.18 [−0.99, 0.59] |

With the practice twist (half-big-blind ante, points 50/25/12/7/4/2) and neither bot changed:

| Line-up | Tables | Ours | ChatGPT | ChatGPT − ours |
| --- | ---: | ---: | ---: | ---: |
| House bots (same seeds) | 300 + 300 | 39.57 | 41.30 | |
| Both at a mixed table | 500 | 17.77 | 37.73 | +19.96 [17.43, 22.42] |
| Three against three | 500 | 11.80 | 21.53 | +9.73 [9.09, 10.39] |

No errors, invalid actions or adjustments in any run.

**Limits.** Bots ran in process, so these runs don't enforce the time limit. `act()` alone
used at most 183 µs of CPU on an Apple Silicon Mac over the 28,507-state corpus, five passes
(p99 68 µs; ours 8 µs). That leaves out the harness and isn't a Linux or server measurement.
The corpus comes from our bot's games. Under local wall-clock limits, one quiet 40-table run
had no timeouts. A noisier one had 77 and one process death, when ours had 510 timeouts.

## Reproduce

`arena.py` loads bots in process, so only use it on code you have read.

```sh
python -B rivals/arena.py rivals/results/pinned-plan.txt out.jsonl ours=PATH astra=rivals/chatgpt-astra/bot.py \
  starter=vendor/all-in-kit/examples/starter_bot.py pressure=PATH
```

Set `PTS=50,25,12,7,4,2` to score with other points. For the ante runs, apply
`results/practice-kit.patch` to a disposable kit clone and put its `src` first on `PYTHONPATH`.
