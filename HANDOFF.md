# Handoff: taking over as HQ, Friday 11 December 2026

Written 16:52. Read this, then pull request #10 from 16:34 onwards. **Uploads close at about 18:00.**

## The rule

Lowball: the lowest hand wins. Aces are low, straights and flushes don't count, A-2-3-4-5 is best. Everything else is
the same. The organisers' kit is `b33d1ef` at github.com/KernlDigital/all-in-kit, and its `RULES.md` has every limit.

## What's live

`lowball-v1.zip`, uploaded by Owen at 16:47:52. SHA-256 `2f1d5d9ece5133065ce91322977f7892da7fe7953c91788d0bbbededd9ce7508`,
in `low-v1/` on the branch `practice/entries`. On the server it started in 0.12 s, and its slowest move was 0.9 ms against
a limit of 1 ms. It was at about 22 points a table at 16:50 after a few tables. The top team had about 25.

**To go back:** Owen presses **Use again** next to an earlier upload. Every upload starts the practice score from zero,
and practice doesn't count towards the final.

## Who is doing what

| Who | Job | How to reach them |
| --- | --- | --- |
| Bot chat (Claude, on this Mac) | v2: the same play, faster. Then strategy for lowball | Session "Poker bot for AllIn competition" |
| Devin | Trying one setting at a time on v1, by 17:10. Times every new ZIP on Linux first | Comment on pull request #10 |
| ChatGPT | Which settings look wrong for lowball, and what real hands show | Owen pastes `~/all-in-friday-2026/UPLOAD/chatgpt-job.txt` |

## Before a new version replaces the live one

1. Read what changed. It may import only the standard library, numpy, `allin.bot`, `allin.cards` and `allin.house`.
2. `TABLES=200 .venv/bin/python -B tools/friday/gate.py ~/all-in-friday-2026/evidence/reveal-163417 new=FILE.zip` says PASSES.
3. Devin, on a quiet Linux machine with Python 3.14: at most 5% of moves after the flop over 1 ms, ideally below v1's
   0.44%, and no failures inside `decide`.
4. If it plays differently: a win over the live bot on 1,000 fresh tables, with the 95% interval above zero, and no
   loss against strong opponents. `PYTHONPATH=~/all-in-friday-2026/evidence/reveal-163417/kit/src .venv/bin/python -B tools/friday/compare.py live.zip new.zip`
5. Owen says yes and uploads it. Nobody else uploads.

**Times:** last new version 17:25, confirming finished 17:40, last upload 17:45. **If in doubt, leave the live bot alone.**

## Version 1's results, points a table against the starter in the same seat

| Opponents | Starter | v1 |
| --- | ---: | ---: |
| Strong lowball bots | 16.1 | 26.2 |
| Likely mix | 14.2 | 27.2 |
| Callers | 23.9 | 38.4 |
| Five careful `tag` | 21.4 | 22.1, the weak spot |
| Devin's unseen opponents | 17.9 | 35.8 |
