# All In Liverpool Poker AI Competition

Private team repository for the **All In Liverpool Poker AI Competition**. This repository coordinates research, architecture, decisions, experiments, results and submissions for our competition bot.

The official starter kit is kept separately as an unmodified git submodule at [`vendor/all-in-kit`](vendor/all-in-kit), pinned to a known upstream commit.

## Current status

Repository setup only. No poker strategy or competition bot implementation has been started.

## Quick start

```sh
git clone --recurse-submodules git@github.com:owenl-hk/all-in-project.git
cd all-in-project
uv sync
uv run python -m unittest discover -s tests -v
```

If the repository was cloned without submodules:

```sh
git submodule update --init --recursive
```

## Repository layout

| Path | Purpose |
| --- | --- |
| `AGENTS.md` | Responsibilities and operating rules for ChatGPT, Claude and Devin |
| `RULES.md` | Verified competition requirements from the official starter kit |
| `RESEARCH.md` | ChatGPT-owned research notes |
| `ARCHITECTURE.md` | Claude-owned architecture notes |
| `DECISIONS.md` | Shared decision log |
| `bot.py` | Placeholder for the future competition bot |
| `tests/` | Automated repository and bot tests |
| `experiments/` | Simulation and experiment scripts |
| `results/` | Benchmark outputs and summaries |
| `submissions/` | Submission backups and metadata |
| `vendor/all-in-kit/` | Official starter kit submodule, unmodified |

## Upstream starter-kit updates

The official kit remains a separate upstream repository. Never edit files inside `vendor/all-in-kit`; update it only by moving the submodule pin:

```sh
git submodule update --remote vendor/all-in-kit
git add vendor/all-in-kit
git commit -m "Update official all-in-kit submodule"
```

Review upstream changes before committing the updated pin, especially after the competition twist is published. If the pin must be inspected locally, use `git -C vendor/all-in-kit log` and `git -C vendor/all-in-kit diff <old-commit>..<new-commit>`.

## Collaboration model

Work happens on short-lived branches and is merged through pull requests. ChatGPT, Claude and Devin have separate primary ownership areas defined in `AGENTS.md`; shared files are changed only through pull requests with the decision recorded in `DECISIONS.md`. See `AGENTS.md` for access and conflict-avoidance rules.

## Competition rule source

The only verified rule source currently imported into this repository is the official starter kit README: <https://github.com/KernlDigital/all-in-kit>. Treat every other claim as unverified until it is added to `RULES.md` with its source.
