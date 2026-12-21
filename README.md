# All In Liverpool: Poker Bot (2nd place)

Our entry for the **All In Liverpool Poker AI Competition** (11 December 2026), where teams of one or two had 90 minutes to build a Python poker bot. A secret rule change was announced on the night: the game became **lowball** (the lowest hand wins, aces are low, straights and flushes don't count).

**Result: 2nd place.** Team: Owen Leung (team lead), with teammate Khalid.

## How we worked

I led the team and made every decision about what to enter. The code was written and tested by AI coding agents that I directed, which the competition allowed:

- **Claude** wrote the bot and ran the team's checks
- **ChatGPT** researched strategy and reviewed changes
- **Devin** ran benchmarks and timed every version on Linux

Before the event we built rival bots, played them against each other and kept the strongest as the base. Khalid built his own separate bot, which I used as a benchmark; our bot beat it. On the night:

| Time | What happened |
| --- | --- |
| 16:34 | Lowball rule announced |
| 16:48 | Version 1 live |
| 16:55 | Version 2 live: the same play, much faster |
| 17:30 | Final decision: keep version 2 |

## How the bot plays

Version 2 counts lowball hands exactly (suits never matter, so a hand is just two ranks), uses all-in-or-fold ranges when stacks are short, and adjusts to how each opponent plays.

## How we chose what to enter

A new version could replace the live one only if it won over at least **1,000 fresh simulated tables**, with a 95% confidence interval above zero, and didn't lose against strong opponents. About 20 single-setting changes and four larger variants were tested, and none passed, so version 2 stayed.

## Where things are

| What | Where |
| --- | --- |
| Final entry (version 2) | [`low-v2/opus-low-v2.zip`](https://github.com/owenl-hk/all-in-project/tree/practice/entries/low-v2) on the `practice/entries` branch |
| Other versions we tested | the same branch |
| Decisions and why | [`DECISIONS.md`](DECISIONS.md) |
| Plan for the night | [`FRIDAY.md`](FRIDAY.md) |
| Odds calculator for changed rules | [`tools/odds/`](tools/odds/) |
| Official starter kit | [`vendor/all-in-kit`](vendor/all-in-kit), unmodified |

`bot.py` on this branch is an empty placeholder from the setup stage. The entry is the ZIP above.
