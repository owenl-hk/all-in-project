# HQ follow-up · 10 December 2026

Read-only source checks for [HQ's three jobs](https://github.com/owenl-hk/all-in-project/pull/10#issuecomment-7590535507). No kit, bot, submission or upstream branch was changed. Timing is local evidence, not an entry recommendation or approval.

## #14: current head `e800b9646567f274ec348a7ef6660b4de759f40d`

Compared to `46d5272`, against [HQ's fix list](https://github.com/owenl-hk/all-in-project/pull/14#issuecomment-7590340069). On the pinned kit, the correct order passed **1,357/1,357**; quads over a straight flush failed **1,353/1,378** without injection. With the earlier exact deck and `--hands 50`, agreement was **212/238** and the checker exited **1**. On the injected board `9s Ts Js 9c 2d`, the kit indeed paid `Qs Ks` over `9h 9d`. The targeted rare-deal fix catches the old false pass.

Correct three-card rules passed **1,358/1,358** on the disposable practice kit. Forcing the rare-deck generator to raise led to exit **1** despite **100/100** ordinary agreement, with the explicit diagnostic that rare hands were not tested.

- The eight focused tests cover asymmetric removed/wild cards, a wild that may break a flush in the low game, two visible jokers, the missing 12-holding floor, and equal sampling of suits across a range cut. The independent symmetry probe also separated `Ac Kc` and `As Ks` with either `Qc` removed or `Js` wild, and grouped them under standard rules.
- Joker labels are now accepted by treating unrecognized card text as a wild joker, and hole plus board are numbered together. The actual release format is unverified; there was no organizer joker kit to test.
- The 30 extra range draws are present in source, but the unrestricted fallback remains. With a range of only AA, hero holding `Ac Kd`, board `Qs Jh 9c 8d 7s`, and two opponents, three aces remain and no two disjoint AA holdings exist. A runtime probe saw AA **42/42** times for opponent one and **0/42** for opponent two, and still got a numeric equity. Treat this as an approximation, not a strict in-range guarantee.
- **New false pass, synthetic kit payout rule.** An otherwise unchanged pinned kit was wrapped to break ties between matching five-high straights by suit on an `A-2-3-4-9` board. Standard flags still printed **1,357/1,357, PASSED**, exercising zero such ties. Inject `As 2c 3d 4s 9d` with `5s 7h` and `5c 8h`: the baseline split 10,040/10,040, while the modified result pays 10,100/9,980. With that deal the check prints **1,356/1,357** and exits **1**. This is a limitation of the sample, not an organizer rule. Category adjacency coverage does not establish same-category tiebreak equivalence.

Recommendation: the prior quads defect is fixed; **do not merge as a release-rule qualification gate without clarifying the coverage and the out-of-range fallback**. The tool can still be useful as a sampled diagnostic. A real-release run and targeted checks of the announced differences remain necessary. The review did not independently repeat HQ's full 32-swap matrix on all four games.

### Function-only CPU

Same 6,000 seeded deals per cell as the prior review, balanced across flop, turn and river; eight cells interleaved, default 64 samples, Linux process CPU. All p99s were under 500 µs in this session; this excludes a bot's strategy and harness and is not a same-session comparison to `46d5272`.

| Game | Opponents | Width | p50 µs | p99 µs |
|---|---:|---:|---:|---:|
| Three cards | 1 | 0.3 | 294.787 | 411.238 |
| Three cards | 1 | 1.0 | 242.543 | 343.370 |
| Three cards | 3 | 0.3 | 357.281 | 494.924 |
| Three cards | 3 | 1.0 | 220.932 | 308.709 |
| Omaha | 1 | 0.3 | 196.842 | 285.536 |
| Omaha | 1 | 1.0 | 131.464 | 183.470 |
| Omaha | 3 | 0.3 | 319.623 | 446.899 |
| Omaha | 3 | 1.0 | 119.736 | 170.588 |

Reproduce from the detached #14 checkout, with a Python 3.11 environment with NumPy and PokerKit. Set `STD` to the clean `5b2b58f` kit, `E` to this evidence directory (absolute path), and `OUT` to an existing output directory.

```sh
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$STD/src:$PWD/tools/odds"
python -B -m unittest discover -s tests -p test_odds.py
python -B tools/odds/odds.py --hole 3 --out "$OUT/three.npz"
python -B tools/odds/odds.py --hole 4 --use 2 --out "$OUT/omaha.npz"
python -B tools/odds/odds.py --out "$OUT/holdem.npz"
python -B "$E/win_chance_cpu.py" "$OUT"
order='high pair two-pair trips straight flush full-house straight-flush quads five-kind'
python -B tools/odds/check_kit.py
python -B tools/odds/check_kit.py --order "$order"
python -B "$E/../../odds_followup_probe.py" quads --hands 50 --order "$order"
python -B "$E/../../odds_followup_probe.py" wheel
python -B "$E/../../odds_followup_probe.py" wheel-injected
python -B "$E/../../odds_followup_probe.py" ranges "$OUT/holdem.npz"
```

## Postflop child CPU, strictly above 1 ms

Each row is a fresh three-pass run within its kit group, with all three bots receiving the same states and rotating order each request triplet. Linux child process CPU is sampled around the request/reply (same clock as Step 1). The practice replay preserves per-bot/per-table stream boundaries from the saved qualification corpus; standard uses Step 1's ordered own-game corpus and per-pass fresh children. No actions during the replay affect the supplied states.

| Kit | Bot | All decisions | Postflop >1 ms | Share |
|---|---|---:|---:|---:|
| Practice | Version 3 `5be6d63` | 49,401 | 63 / 6,849 | 0.920% |
| Practice | Devin 2 `e0d86c2` | 49,401 | 25 / 6,849 | 0.365% |
| Practice | Starter | 49,401 | 12 / 6,849 | 0.175% |
| Standard | Part A `4bc21fd` | 41,844 | 9 / 2,970 | 0.303% |
| Standard | Fallback `0c2cee8` | 41,844 | 11 / 2,970 | 0.370% |
| Standard | Starter | 41,844 | 4 / 2,970 | 0.135% |

All four requested bots were below HQ's 5% timing limit **in these replays**. The 10,000-decision minimum is applied to all decisions, not to the postflop subset. Replay stderr logged fallback once in each standard pass. A separate external `decide` wrapper on the ordered standard corpus reproduced 259 hidden `KeyError` instances at `postflop`'s `self.weight[s]` access (first: request 100, hand 16, seat 4, missing seat 2). The same state played alone on a fresh bot did not raise; the failure is replay-context dependent. This separate probe does not identify the exact failures inside the timed processes or establish their rate in live play. Fallback timings include fallback-path replies. This is **not** a zero-fault check for either standard bot.

Use the clean pinned standard kit and the existing disposable practice clone at the same pin plus HQ patch (manifest records the diff hash). Extract the bot bundles with `git show COMMIT:PATH` into separate directories using these exact sources:

| Source | Files in bundle |
|---|---|
| `5be6d63b1d7b53c3a2ad17006ece0c94a590b54f:rivals/claude-opus-three-card/` | `bot.py`, `three_card_eval.py`, `three-card.npz`, `board-ranks.npz` |
| `e0d86c2efbaa6204282b11b12605972dee9f0495:rivals/devin-2/` | `bot.py` |
| `4bc21fdd78b98782a296ae3a5d354c29fbcff708:rivals/claude-opus-fast/` | `bot.py`, `tables.npz` |
| `0c2cee84adff09305bdc8febcea786cbdae8f42b:rivals/claude-opus-fallback/` | `bot.py`, `tables.npz` |

The practice corpus is `5be6d63:rivals/claude-opus-three-card/evidence/qualification-board/states.jsonl.gz`. Standard corpus is `rivals/astra-audit/evidence/opus-step1/opus-states.jsonl.gz`. Manifests include SHA-256 for both corpora and all bundles. From this repository root:

```sh
export OPENBLAS_NUM_THREADS=1
audit=rivals/astra-audit
standard="$audit/evidence/opus-step1/opus-states.jsonl.gz"
PYTHONPATH="$PRACTICE/src:$PWD" python -B "$audit/postflop_followup.py" "$practice_corpus" "$OUT/practice" --practice \
  --bot version-3 "$BUNDLES/version3/bot.py" --bot devin-2 "$BUNDLES/devin2/bot.py" \
  --bot starter "$PRACTICE/examples/starter_bot.py"
PYTHONPATH="$STD/src:$PWD" python -B "$audit/postflop_followup.py" "$standard" "$OUT/standard" \
  --bot part-a "$BUNDLES/part-a/bot.py" --bot fallback "$BUNDLES/fallback/bot.py" \
  --bot starter "$STD/examples/starter_bot.py"
PYTHONPATH="$STD/src:$PWD" python -B "$E/explain_replay_fallback.py" "$standard" "$BUNDLES/fallback/bot.py"
python -B "$E/validate.py" "$practice_corpus" "$standard"
```

## #15: Friday access and execution gaps

Reviewed [PR #15](https://github.com/owenl-hk/all-in-project/pull/15), [`FRIDAY.md` at `10f00e0`](https://github.com/owenl-hk/all-in-project/blob/10f00e050ae6c92570c14ae7869d79a130ef5a18/FRIDAY.md). Its column is labeled **Devin**.

| Exact plan wording | What works / what is missing |
|---|---|
| L3: “**Owen's job at 16:15 GMT:** paste the organiser's words or a screenshot into the existing HQ chat. Include an announced kit ref or a clarification if supplied. Keep your upload link on your laptop.” L88: “HQ posts Devin's instructions on pull request #10.” | I can read authenticated GitHub comments when asked; I have no demonstrated push-to-session notification or bounded latency and cannot see the HQ chat or announcement directly. Arrange for HQ/the lead to hand off the announcement, URL/ref and start signal directly. A PR comment alone is not a reliable 16:15 trigger. |
| L10: “Devin retrieves the release and runs the smoke test.” L23 (Devin): “Run the smoke test. Report what changed in the kit”. L119: “Default fetch target is the official remote's HEAD. Set ALLIN_RELEASE_REF if the organisers name a tag, branch or commit.” L131: `git -C "$kit" fetch origin "${ALLIN_RELEASE_REF:-HEAD}"` | The URL **is specified** (L76: `https://github.com/KernlDigital/all-in-kit`, also the current submodule URL). Direct public Git fetch discovery without global credential helpers or proxy rewriting worked: HEAD is still `5b2b58f`, not proof of any new release. The command takes a ref on that remote, not an alternate release URL, private attachment, or archive. If HEAD is unchanged, a different remote is named, or a download needs credentials, Owen/HQ must supply the precise URL/ref or exact copy and publication/permission provenance. No organizer credentials or private uploader access verified. |
| L92: “Devin or Claude can run these blocks on the venue laptop.” L94: “**Owen's Mac is already set up** at `~/all-in-friday-2026/team`.” L103: `git clone --branch main --recurse-submodules https://github.com/owenl-hk/all-in-project.git "$desk/team"` | I can run on Linux in a separate checkout; no access to that Mac or its files/credentials is established. Private **team** repo is readable via Devin's provisioned GitHub path; direct anonymous clone discovery failed (“could not read Username”). Its credentials are separate from the public kit. Do not assume the Mac checkout or private team access exists in another chat. |
| L155: `git -C "$kit" checkout --detach "$new"`. L284: “For paired benchmarks the runner verifies the project's committed kit pin. Use a separate review branch with the new gitlink and matching dependencies.” | **No tracked submodule bump for the smoke test**: detached release checkout plus dependency refresh is the intended path. **Yes for paired benchmarks**: `experiments/benchmark.py::provenance` checks clean kit source and compares its HEAD to the parent's committed gitlink. Prepare a separate authorized review branch with pin and matching lockfile; a detached kit alone fails this gate. Scorer/runner interface changes may need changes beyond a pin and cannot be preverified. |
| PR body: “The plan's commands need #14, which adds `tools/odds`, and the `hq/friday` branch, which is already set up on the venue Mac.” L48: “**HQ commands**, in `~/all-in-friday-2026/hq` (branch `hq/friday`), with `NEW` set to a checkout of the released kit:” L52: `PYTHONPATH=$NEW/src .venv/bin/python -B tools/odds/check_kit.py --hole 3` | Authenticated read of `hq/friday` at `98f06d4` found triage, Devin 2, fallback and odds sources, with the same three odds source blobs as #14. PR #14 is unmerged; the `main` rehearsal clone alone is not that checkout. `--hole 3` is an example only; match the actual rule, and don't equate sampled agreement with equivalence. |
| L25–26 (Devin): “Every hand played sensibly, with no failures”; “Full version, one change at a time”. L36–40: “`check_submission --startup` passes on the exact ZIP, with startup CPU under 500 ms on Linux.” / “The bot check says `works`: no failures, no kit errors, and every hole card affects its play.” / “It beats the starter in at least 200 tables, and the 95% interval is above zero.” / “On Linux, no more than 5% of its moves after the flop take over 1 ms.” / “Owen says yes.” | Compatibility and reaching all five gates by the fixed times are unknown until release. Triage is a sampled check on this branch, not the 200-table paired strength gate or universal proof every hand works; also collect CPU and exact-ZIP evidence on Linux. Do not substitute the Mac's wall-clock timing or the upload receipt for those gates. |
| L9: “Owen has the private uploader available on his laptop.” L11: “Owen uploads, checks for a passing receipt and records the time, source, kit and hash.” L71: “**Prompt 2, to the Claude chat that wrote the bot, with `~/all-in-friday-2026/send/claude-bot.zip` attached:**” | Uploads, receipts, and cross-chat attachment handoffs are Owen's, not actions I can verify or perform here. The pinned fallback and backup source can be read; availability of the staged attachment on the venue machine was not checked. |

If the announcement is written-only, save it and apply only supported scorer overrides, then validate against the written rule before interpreting points. There is no release-specific smoke, scoring, or upload evidence yet.
