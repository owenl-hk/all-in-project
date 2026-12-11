"""The secret rule is out: give every AI its job, then check the new kit. HQ runs this once.

    .venv/bin/python tools/friday/drop.py RULE.txt                      the real thing
    .venv/bin/python tools/friday/drop.py RULE.txt --practice --kit URL --ref BRANCH
    .venv/bin/python tools/friday/drop.py RULE.txt --kit-only --ref TAG   again, once a kit is published

In the first seconds it posts Devin's job on pull request #10, writes the other jobs to files and copies
ChatGPT's to the clipboard. HQ then sends those on. After that it downloads the kit, shows what changed,
tests the starter and runs the bot check.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

HQ = Path(__file__).resolve().parents[2]
DESK = HQ.parent
PIN = "5b2b58fe4558e87c3bc6c4835041a9321900a8db"
KIT = "https://github.com/KernlDigital/all-in-kit"
REPO, THREAD = "owenl-hk/all-in-project", "10"
PASS = """1. Every hand is played sensibly and every card dealt to it matters. Count failures inside `decide()`, including any
   it hides by falling back: the target is zero. "No errors" isn't enough, because a broken bot can quietly fold.
   Keep the method name `decide`, because our checks watch it for hidden failures.
2. It beats the new kit's own starter: 200 tables or more, 95% interval above zero.
3. Limits: Python 3.11, numpy and the standard library, under 500 ms of CPU to start, at most 5% of moves after the
   flop over 1 ms of CPU, ZIP under 4 MB, no network."""

DEVIN = """**{tag} · HQ → Devin/Sul: start now. Post `START` with the time here, then go.**

**The rule, word for word:**
```text
{rule}
```
**New kit:** {kit}, {ref}. If that doesn't work, use the pinned kit, say so here and carry on from the wording.

**Your job: the main build.** Work on `{branch}`, starting from our best bot, `rivals/claude-exploit-v2` on
`hq/friday`. Its `NOTES.md` says what to change first for each kind of rule.

**Head start:** this is very close to this morning's practice rule, so reuse that work. The other builder's practice bot
passed everything then; its ZIPs are on `practice/entries`. The difference now: ace-to-five, so straights and flushes
don't count, aces are low and A-2-3-4-5 is the best hand. We started late, so the times below are short.

| By | Post here |
| --- | --- |
| **{t1}** | What changed in the kit: cards, ranking, actions, state, scoring, limits. Does the new starter run on Linux? Anything in the wording that the code contradicts |
| **{t2}** | **A quick version that works.** ZIP on the branch, SHA-256, failures inside `decide`, startup CPU. It's a safety net, so keep it simple |
| **until {t4}** | **Then switch from building to testing.** HQ will name the best quick version and post each new one here. For each: Linux speed through the harness, failures inside `decide`, and the same-seat result against the current best, including opponents its builder hasn't seen. The last new version arrives at {t3}, and the rest of the time is for confirming it |

**What counts as a pass:**
{passes}

**Quality comes first.** A version replaces the current best only after a win on 1,000 fresh tables with the interval
above zero. Time a bot only when nothing else is running on that machine. Run your big tests on Linux, not on Owen's Mac.

A second Claude session is building its own quick version on Owen's Mac, so don't wait for it. It carries on improving the best one while you test. Stop at {t4}. Don't merge or upload anything.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
"""

CHATGPT = """{tag}. The secret rule is, word for word:

{rule}

Use your cheat sheet. Answer within 5 minutes, on one page, without code. If you run short of time, send what you have.
1. What changes about which hands are strong, with numbers.
2. The simplest strong strategy for 6 players with short stacks, before and after the flop, with cut-offs we can code.
3. Two worked examples where the right move is now different.
4. The mistake most bots will make.
5. Anything in the wording we should ask the organisers about.
"""

CODER = """{tag}: the secret rule is out, and this is your job. Please start now.

THE RULE, WORD FOR WORD
{rule}

NEW KIT: {kitdir} (being downloaded now from {kit}, {ref}). Read it, but don't edit it. If it isn't there after two
minutes, work from the wording and tell me.
START FROM: your exploit v2, {hq}/rivals/claude-exploit-v2/ (copy it, don't edit it). Your notes on what to change first
are in NOTES.md there.
HEAD START: this is very close to this morning's practice rule, so reuse your practice-064437 bot if that's faster. The
difference: ace-to-five, so straights and flushes don't count, aces are low and A-2-3-4-5 is the best hand. Rebuild
the evaluator, ORDER and the equity table for it. We started late, so the times below are short.
WRITE TO: ~/all-in-friday-2026/coder2/{folder}/v1, v2 and so on, each with the upload ZIP inside.

DEADLINES
- {t2}: a quick version that plays every hand sensibly under the new rule. It's a safety net, so keep it simple.
- {t3}: your last new version. Send each improvement as it's ready. After this, only confirming and fixing, until {t4}.

WHAT COUNTS AS A PASS
{passes}

QUALITY COMES FIRST. A version replaces the current best only after a win on 1,000 fresh tables with the interval above
zero, so confirm a gain on new deals before you send it.

TAKING TURNS ON THIS MAC. Only one of us runs big tests at a time. Until {t2} it's your turn, apart from HQ's short
check of the new kit, which takes under a minute. After that, HQ says whose turn it is in each message. When it isn't
yours, use 4 workers at most. Don't judge speed here while anything else is running: Devin times every version on Linux.

Devin builds its own quick version separately, so don't wait for it. HQ then names the best one. From there you improve
it, and Devin tests each version on Linux and on opponents you haven't seen. For each version, message me with the ZIP's path,
its SHA-256, what changed, how you tested it and what you're unsure about. Don't upload, commit or merge anything.
"""


def run(*command, **more):
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True, **more)
    return done.returncode, (done.stdout + done.stderr).strip()


def say(text):
    print(f"[{time.monotonic() - BEGAN:5.1f} s] {text}", flush=True)


def assign(args, rule, folder):
    """Write every job, post Devin's and put ChatGPT's on the clipboard."""
    now = datetime.now()
    quick, last, stop = (20, 35, 45) if args.practice else (16, 45, 60)
    times = {f"t{i}": f"{now + timedelta(minutes=m):%H:%M}" for i, m in enumerate((7, quick, last, stop), 1)}
    about = dict(
        rule=rule, kit=args.kit, ref=f"ref `{args.ref}`" if args.ref else "latest version", hq=HQ, passes=PASS,
        kitdir=folder / "kit", folder=folder.name, branch="devin/practice-build" if args.practice else "devin/friday-build",
        tag="PRACTICE REVEAL (an invented rule)" if args.practice else "REVEAL: the real rule", **times)
    jobs = folder / "jobs"
    jobs.mkdir()
    for name, text in (("devin.md", DEVIN), ("chatgpt.txt", CHATGPT), ("coder.txt", CODER)):
        (jobs / name).write_text(text.format(**about))
    if args.dry_run:
        say("DRY RUN: nothing posted")
    else:
        code, said = run("gh", "pr", "comment", THREAD, "--repo", REPO, "--body-file", jobs / "devin.md")
        say(f"Devin's job is posted: {said.splitlines()[-1]}" if code == 0 else f"DEVIN'S JOB WAS NOT POSTED, so paste it by hand: {said}")
    subprocess.run(["pbcopy"], input=(jobs / "chatgpt.txt").read_text(), text=True, check=False)
    say("ChatGPT's job is on the clipboard")
    say(f"HQ now sends: {jobs}/coder.txt and {jobs}/chatgpt.txt")


def fetch(args, folder):
    """Download the kit and describe what changed since the version we built for."""
    kit = folder / "kit"
    code, said = run("git", "clone", "-q", args.kit, kit)
    if code == 0 and args.ref:
        code, said = run("git", "-C", kit, "checkout", "-q", args.ref)
    if code:
        sys.exit(f"COULDN'T GET THE KIT: {said}\nAsk Owen for the organisers' link, then run this again with --kit-only.")
    head = run("git", "-C", kit, "rev-parse", "HEAD")[1]
    say(f"Kit {head[:12]} is in {kit}")
    if head == PIN:
        say("THIS IS THE OLD KIT. Nothing new is published there yet, so the checks below are for the old rule.")
    old = HQ / "vendor/all-in-kit"
    diff = run("git", "diff", "--no-index", "--stat=110", old / "src", kit / "src")[1]
    print(diff.replace(str(old), "old").replace(str(kit), "new") or "src is unchanged")
    for name in ("src", "examples", "README.md", "pyproject.toml"):
        text = run("git", "diff", "--no-index", old / name, kit / name)[1]
        with (folder / "kit.diff").open("a") as out:
            out.write(text + "\n" if text else "")
        if text and name == "pyproject.toml":
            say("pyproject.toml changed. If a dependency did, trust only the real table below until .venv is updated")
    say(f"Full changes: {folder / 'kit.diff'}")
    return kit


def install(kit, folder):
    """A separate Python with the new kit installed. The kit's runner starts each bot in a clean process that ignores
    PYTHONPATH, so from HQ's own environment the bots would load the old kit."""
    python = folder / "venv/bin/python"
    code, said = run("uv", "venv", "-q", "--python", "3.11", folder / "venv")
    for extra in ([], ["--offline"]):
        if not code:
            code, said = run("uv", "pip", "install", "-q", *extra, "--python", python, kit)
        if not code:
            break
        code = 0 if not extra else code
    where = run(python, "-I", "-c", "import allin; print(allin.__file__)", cwd=folder)[1]
    if code or not where.startswith(str(folder / "venv")):
        return None, f"couldn't install the new kit: {said or where}"
    return python, ""


def real_tables(folder, bot, tables):
    """Play through the kit's own runner, each bot in its own process. Returns (whether it was clean, the output).
    Timeouts don't count: this laptop measures waiting time, and the server measures computing time."""
    code, said = run(folder / "venv/bin/allin", "play", bot, "--tables", str(tables), "--seed", "1211", cwd=folder)
    rows = [line.split() for line in said.splitlines()]
    head = next((r for r in rows if r[:2] == ["bot", "points"]), [])
    mine = next((r for r in rows if r and r[0] == Path(bot).stem and len(r) > 8 and r is not head), [])
    if code or not mine or not {"errors", "invalid", "deaths"} <= set(head):
        return False, said
    faults = {name: int(mine[head.index(name)]) for name in ("errors", "invalid", "deaths")}
    return not any(faults.values()), said


def starter(kit, folder):
    """The safety upload: check the new kit's own starter."""
    desk = folder / "check"  # check_submission looks for the kit beside itself
    shutil.copytree(HQ / "experiments", desk / "experiments", ignore=shutil.ignore_patterns("__pycache__"))
    (desk / "vendor").mkdir()
    (desk / "vendor/all-in-kit").symlink_to(kit)
    bot = kit / "examples/starter_bot.py"
    env = {**os.environ, "PYTHONPATH": str(kit / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    python = HQ / ".venv/bin/python"
    code, said = run(python, "-m", "experiments.check_submission", bot, "--startup", cwd=desk, env=env)
    fresh, table = install(kit, folder)
    played = False
    if fresh:
        played, table = real_tables(folder, bot, 1)
    good = [code == 0, played]
    (folder / "starter.log").write_text(f"{said}\n\n{table}\n")
    say(f"SAFETY UPLOAD: upload check {'passed' if good[0] else 'FAILED'}, real table {'played' if good[1] else 'FAILED'}"
        + ("" if all(good) else "  <-- READ THE LOG BEFORE UPLOADING") + f" (log: {folder}/starter.log)")
    print(f"    {bot}\n    SHA-256 {sha256(bot.read_bytes()).hexdigest()}")
    print("\n".join("    " + x for x in (table if good[0] else said).splitlines()[-14:]))


def triage(kit):
    env = {**os.environ, "PYTHONPATH": str(kit / "src")}
    said = run(HQ / ".venv/bin/python", "-B", HQ / "rivals/triage.py", env=env)[1]
    say("Which of our bots survive:\n" + said)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("rule", type=Path, help="a file holding the announcement, word for word")
    parser.add_argument("--kit", default=KIT)
    parser.add_argument("--ref", help="tag, branch or commit, if the organisers named one")
    parser.add_argument("--practice", action="store_true")
    parser.add_argument("--kit-only", action="store_true", help="check a kit without sending the jobs again")
    parser.add_argument("--dry-run", action="store_true", help="don't post Devin's job")
    args = parser.parse_args()
    rule = args.rule.read_text().strip()
    if not rule:
        sys.exit("The rule file is empty.")
    folder = DESK / "evidence" / f"{'practice' if args.practice else 'reveal'}-{datetime.now():%H%M%S}"
    folder.mkdir(parents=True)
    (folder / "announcement.txt").write_text(rule + "\n")
    with ThreadPoolExecutor() as pool:
        jobs = None if args.kit_only else pool.submit(assign, args, rule, folder)
        kit = pool.submit(fetch, args, folder).result()
        checks = [pool.submit(starter, kit, folder), pool.submit(triage, kit)]
        for task in filter(None, (jobs, *checks)):
            task.result()
    say("Done. Next: read kit.diff, then pick the tools/odds flags that match the rule.")


if __name__ == "__main__":
    BEGAN = time.monotonic()
    main()
