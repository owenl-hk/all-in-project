# Odds calculator for a changed game

If Friday's rule changes the cards, the deck or the hand rankings, the hold'em tables in our bots are wrong.
This rebuilds them in seconds.

## At the reveal

Run from the venue checkout, on the kit version the organisers released. `R` holds the rules:

```sh
R="--hole 3"
uv run python tools/odds/check_kit.py ${=R}          # must print PASSED
uv run python tools/odds/odds.py ${=R} --out odds.npz
```

`${=R}` is zsh; in bash write `$R`. **Run the check first.** It plays 2,000 showdowns on the installed kit and
compares the winners, so a misread rule shows up before anyone builds on it.

| Rule | Flags |
| --- | --- |
| Three hole cards, best five of all eight | `--hole 3` |
| Omaha: four hole cards, exactly two used | `--hole 4 --use 2` |
| Short deck, flush beats full house | `--ranks 6789TJQKA --order short-deck` |
| Twos wild, or single cards wild | `--wild 2` or `--wild Js,Jh` |
| Jokers | `--jokers 2` |
| Fewer board cards | `--board 4` |
| Cards removed | `--remove Qc,2d` |
| Weakest hand wins | `--lowest` |
| Any other ranking | `--order "high pair two-pair ..."`, all ten categories, weakest first |

Flags combine. The output prints the best hands, the hand at each cut-off and what usually wins.

## In a bot

Copy `lookup.py` and the `.npz` into the entry. `lookup.py` starts with examples: hand percentile, all-in win
chance against a range, share against several random hands, and win chance after the flop. The `.npz` also has
the arrays behind them, best hand first: `names`, `share`, `percent`, `widths`, `equity` and `crowd`.

## What was checked, 10 December

- **Showdowns:** 120,000 of 120,000 match PokerKit, 20,000 each for hold'em, three and four cards, Omaha, short
  deck and a three-card board. Wild cards match trying all 52 replacements on 101,010 comparisons.
- **Kit:** 2,000 of 2,000 winners match on the pinned kit and on the three-card practice kit. Wrong card counts,
  rankings, hole-card use and decks were all rejected.
- **Odds:** normal hold'em is within 0.3 points of eight published figures. It agrees with the Opus bot's own table to
  0.15 points on average, with 0.9 points of spread, which is about that table's sampling noise. Eighteen three-card
  figures match a separate PokerKit simulation, apart from one 2.5-point gap (9c 8d 7h against the top 30%).

| Game | Starting hands | Build on Owen's Mac | File | `win_chance` p99 on the Mac |
| --- | ---: | ---: | ---: | ---: |
| Hold'em | 169 | 3 s | 0.5 MB | 278 µs |
| Three cards | 1,755 | 3 s | 0.6 MB | 436 µs |
| Omaha | 16,432 | 13 s | 1.7 MB | 328 µs |

## Limits

- **It supplies odds, not a strategy.** Bet sizes, reads and all-in decisions still belong to the bot, and the Opus
  bot's after-the-flop code assumes opponents hold two cards.
- **`win_chance` is rough:** typically 3.5 to 4 points out with 128 samples. Its Linux speed has not been measured.
- **Four-card hands against tight ranges** are out by about 2 points. `--deals` buys accuracy with time.
- **Not supported:** more than five hole cards, split high-low pots, discarding or swapping cards, and extra suits.
- A wild card in a flush counts as the highest missing card. Five of a kind ranks highest. Check both against
  the announced rule.
