# Agent responsibilities and access

This file defines how ChatGPT, Claude and Devin contribute without overwriting one another. Owen remains the repository owner and final approver unless he delegates a decision explicitly.

## Ownership matrix

| Agent | Primary responsibility | Primary files |
| --- | --- | --- |
| ChatGPT | Research, competitor/rule analysis, experiment ideas | `RESEARCH.md`, `experiments/` proposals |
| Claude | Architecture, implementation design, code-quality review | `ARCHITECTURE.md`, design reviews |
| Devin | Repository operations, implementation, tests, benchmark runs, pull requests | `bot.py`, `tests/`, `experiments/`, `results/`, `submissions/` |
| Shared | Decisions and verified competition constraints | `DECISIONS.md`, `RULES.md` |

Primary ownership means the named agent drafts and maintains the file. It does not mean unilateral merge authority.

## Operating rules

1. Do not implement poker strategy until Owen explicitly starts that phase.
2. Keep `vendor/all-in-kit` unmodified. Upstream updates move only the submodule pin and are reviewed in a pull request.
3. Add every new competition requirement to `RULES.md` with its source before relying on it.
4. Record material technical or process decisions in `DECISIONS.md` before or with the pull request that applies them.
5. Keep generated secrets, credentials, local environments and caches out of git.
6. Keep submissions immutable once copied into `submissions/`; corrections go in a new dated submission backup.

## Branch and pull-request workflow

1. Create one branch per unit of work, named `<agent>/<short-topic>` where practical.
2. Pull the latest `main` before starting work.
3. Commit related changes together with a narrow commit message.
4. Open a pull request instead of pushing directly to `main`.
5. Do not force-push a branch another agent may have checked out unless the branch owner agrees.
6. Resolve merge conflicts by rebasing or merging the current `main` into the feature branch, never by discarding another agent's work.
7. A pull request that touches shared files (`RULES.md`, `DECISIONS.md`, `AGENTS.md`) must say why the shared contract is changing.

## Access for Claude and ChatGPT

This repository is private. Claude and ChatGPT can access it only when Owen connects or grants access through the relevant product or machine account; private GitHub repositories are not anonymously readable.

Recommended access pattern:

1. Owen keeps ownership of `owenl-hk/all-in-project` and controls collaborators in GitHub.
2. Any machine account or integration used by Claude or ChatGPT receives the minimum GitHub permission needed, normally read/write through pull requests rather than direct administration.
3. Each external agent authenticates with its own GitHub credential or integration token; credentials are never committed or pasted into repository files.
4. Each agent works on its own branch and opens a pull request. Owen or Devin merges after review.
5. If direct GitHub access is unavailable for a tool, Owen or Devin exports that tool's patch or document and applies it on a branch naming the source in the commit or pull request.

## Conflict avoidance

- ChatGPT may update `RESEARCH.md` while Claude updates `ARCHITECTURE.md` in parallel.
- Only Devin applies implementation changes unless Owen explicitly directs otherwise.
- Two agents should not edit the same section of a shared file in parallel; coordinate through `DECISIONS.md` first.
- `bot.py`, experiment runners and benchmark automation require passing tests before merge.
