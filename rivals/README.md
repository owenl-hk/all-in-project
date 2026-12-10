# Rival bots

Bots written by other AIs from the public kit and rules only, without seeing our own bot.
We play them against ours because our earlier opponents were all weak. Nothing here is
approved for competition entry. Owen decides that on Friday.

| Bot | Author | Received | SHA-256 |
| --- | --- | --- | --- |
| `chatgpt-astra/bot.py` | ChatGPT 6.2 Astra (medium), sent by Owen | 10 Dec 2026 | `782da0d6…e87540` |

## Results, 10 December 2026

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
