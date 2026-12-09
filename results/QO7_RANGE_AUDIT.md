# Q-O7 · When can a hand-200 decision override the starter?

**Decision for HQ.** Override the starter’s preflop fold with A♠ A♦ in the tested spot. Keep its river call with Q♠ J♦. On the river, changing to a fold pays against a value-heavy shove and loses against a plausible aggressive shove. One held-out opponent confirms the call can be profitable. The experiment measures points per occurrence of each spot. Its frequency in the tournament remains unknown.

| Fixture | Starter → proposed change | Break-even call | Change in points, behavioural priors | Change, all models including stress and holdout | Held-out change | Recommendation |
|---|---|---:|---:|---:|---:|---|
| Preflop, A♠ A♦ | Fold → call 3,600 | q > 53.6842% | +4.89 to +6.10 | +4.89 to +6.37 | +6.03 | Override |
| River, Q♠ J♦ on Q♥ 9♣ 6♠ 3♦ 2♣ | Call → fold facing 2,000 | q > 33.3333% | −3.14 to +6.67 | −10.56 to +6.67 | −10.29 | Keep starter |

Here q = P(win) + (7/12)P(tie), a point-weighted probability for these two fixtures. Positive change favours deviating from the starter. River values are exact under each range. Across the five preflop estimates, simultaneous 95% Monte Carlo half-width is 0.211 points rounded up. Even the lowest lower bound exceeds +4.68. Range misspecification is outside this interval.

## States and point calculation

Hand 200, blinds 200/400, three remaining equal start stacks of 4,000. Seats 0, 1 and 2 are hero in the big blind, the button and the opposing small blind respectively. All positions and bets are public. The button folds before the small blind acts. Its fold is modelled as card-independent, so unknown mucked cards are marginalised. Each case closes the action with exactly one eligible opponent, both covering the same total and no side pots.

- Preflop the small blind open-shoves to 4,000. Hero faces 3,600 into 4,400. The pinned starter folds even aces because no further raise is legal and the call exceeds two big blinds.
- On the river line, the small blind raises to 1,000 preflop, bets 1,000 on the flop, checks the turn, then shoves the final 2,000 on the river. The starter’s legal earlier actions are call, call, check. Holding a pair and facing exactly one third of the displayed 6,000 pot, it calls. The study runs the kit starter and legaliser on each observed state, with the specified visible cards.

The scorer assigns hero 35 points for winning, 26⅔ for tying and 15 for losing in either fixture. Folding gives 25.736842 preflop or 21⅔ on the river. Subtracting fold value F from the weighted call value gives 15 + 20P(win) + (35/3)P(tie) − F. The break-even boundary follows directly. Assigning half a win to a tie would misprice the three equal stacks after a split. [Pinned scorer](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/scoring.py)

## Range sensitivity

Range weights condition on the entire displayed betting line. The model never selects a prior using the actual hidden holding. Each legal combo in a named range has equal weight, including suited and offsuit versions unless a suit restriction is written. All models remove hero's cards, and river models also remove the five board cards.

| Preflop SB shove at 10 BB | Legal combos | Win / tie, % | Call minus starter fold |
|---|---:|---:|---:|
| KK+ | 7 | 69.89 / 14.16 | +4.89 |
| QQ+, AK | 21 | 81.03 / 5.30 | +6.09 |
| 77+, ATs+, AJo+, KQs | 73 | 83.02 / 1.96 | +6.10 |
| Any two, stress | 1,225 | 85.20 / 0.55 | +6.37 |
| Held-out stochastic policy | 1,225 weighted | 82.90 / 1.59 | +6.03 |

A ten-big-blind shove after the button folds can represent a pair-heavy strategy or one that also shoves high cards. The narrowest range has six KK combos and just one AA combo after removal. This helps explain its unusually high tie rate.

| River SB shove after betting flop and checking turn | Legal combos | Win / tie, % | Fold minus starter call |
|---|---:|---:|---:|
| Value only, V | 51 | 0 / 0 | +6.67 |
| V plus JTs, 87s | 58 | 12.07 / 0 | +4.25 |
| V plus JT, T8, 87, QTs, Q8s, QJ | 105 | 45.71 / 5.71 | −3.14 |
| Any two, stress | 990 | 85.76 / 0.61 | −10.56 |
| Held-out stochastic policy | 990 weighted | 84.18 / 1.03 | −10.29 |

V comprises AA, KK, QQ, 99, 66, 33, 22, AQ, KQ, Q9 and 54s. It covers better pairs, sets, two pair and the rivered straight. The selective range adds suited missed draws. The aggressive range adds more missed draws, thinner queens and ties. In that model hero wins 48 combos, ties 6 and loses 51. The sign reversal already occurs among the three behavioural priors, independently of the any-two stress case.

## Freeze, confirmation and reproduction

The range lists, action lines, decision rule, sampling budget and stochastic policy generator were frozen in Git before confirmation. Final freeze commit `b662c16`, manifest SHA-256 `d702adc4fb3604b3879d14b1d0820d311f8a6c5bfe62b96a151f0f813845a48a`. The confirmation opponent is a new synthetic policy. Its parameter realisation was derived from the committed manifest, and none of its outputs were used to choose the named ranges. It is one held-out policy from a prespecified generator. Independent entrant behaviour and field frequencies were not measured.

The holdout posterior weights each legal holding by the likelihood of the observed actions under that policy. On the river this multiplies the small-open, flop-bet, turn-check and river-shove probabilities, exposing only cards visible at each street. Hero's responses are fixed by its own cards and the observed actions. All holdout action probabilities were integrated directly. The opaque parameter draw is reproducible from seed **15493136729647744179**.

- **Preflop.** Python seeds **7102000–7102004** in the five-row order above. Per row, 24,000 independent holdings drawn at model weights and random five-card boards drawn without replacement after card removal. Score both players with PokerKit 0.7.7. Simultaneous two-sided Hoeffding half-width over five means is 20√[ln(2×5/0.05)/(2×24,000)] = 0.21013 points.
- **River.** Exhaust the 990 legal holdings and include complete hand ranks and split outcomes. Enumeration needs no board seed.
- **Fixture audit.** Seed **19** creates each betting sequence in the official engine. Replace observable cards with the stated fixture cards when testing the legal starter action. The separate equity computation uses fresh legal decks. Kit `5b2b58fe4558e87c3bc6c4835041a9321900a8db`, CPython 3.15.2. From this research checkout's root:

```sh
git -C vendor/all-in-kit rev-parse HEAD
uv run python experiments/qo7/confirm.py
```

[Freeze manifest](../experiments/qo7/FREEZE.md) · [Reproduction script](../experiments/qo7/confirm.py)

**Reversal evidence.** Withdraw the preflop override if a credible new shove model brings the lower bound on the gain to zero, or if a different stack or payout vector moves its decision boundary across the supported odds. For the river, switch to a fold only when independent evidence for this betting line puts the *upper* plausible q below one third, including uncertainty in tendency estimates and ties. Until then, keeping the starter is the fallback for an unresolved decision. These conclusions apply to the specified states at the pre-twist cap.
