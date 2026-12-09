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

## Measured results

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
