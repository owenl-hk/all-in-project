"""Build and verify a trusted challenger bundle against the loaded kit."""

import argparse
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import tomllib
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import allin
from allin.house import HOUSE_BOTS
from allin.loading import BotLoadError, load_bot_class
from allin.local import Entrant, play_match
from allin.table import EVENT_STRUCTURE

from experiments import check_submission
from experiments.benchmark import bot_identity


TABLES = 20
SEED = 20261305
OPPONENTS = ("tag", "tag", "caller", "caller", "random")


def check_profile(directory, structure):
    with (directory / "event.toml").open("rb") as source:
        profile = tomllib.load(source)
    expected = {
        "starting_stack": structure.starting_stack,
        "hand_cap": structure.max_hands,
        "blind_levels": [list(level) for level in structure.blind_levels],
        "scoring_metric": "table_points",
    }

    def same(actual, target):
        if type(actual) is not type(target):
            return False
        if isinstance(target, list):
            return len(actual) == len(target) and all(same(a, b) for a, b in zip(actual, target))
        return actual == target

    mismatches = [
        f"{key}: event.toml={profile.get(key)!r}; kit={value!r}"
        for key, value in expected.items() if not same(profile.get(key), value)
    ]
    if mismatches:
        raise ValueError("event.toml does not match the loaded kit:\n  " + "\n  ".join(mismatches))


def build_bundle(directory, output):
    if output.suffix != ".zip" or output.is_relative_to(directory):
        raise ValueError("--output must be a .zip outside the bot directory")
    entry = directory / "bot.py"
    if entry.is_symlink() or not entry.is_file():
        raise ValueError("bot directory must contain a regular bot.py")
    files = bot_identity(entry)["files"]
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for name, digest in files.items():
            data = (directory / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"bundle changed while packaging: {name}")
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return hashlib.sha256(output.read_bytes()).hexdigest()


def startup_check(archive, python):
    runtime = check_submission.probe_runtime(python)
    if runtime is None or tuple(runtime["version"][:2]) != (3, 11):
        raise ValueError(f"an actual Python 3.11 interpreter is required: {python}")
    kit_source = Path(allin.__file__).resolve().parent.parent
    with (
        patch.object(check_submission, "KIT_SOURCE", kit_source),
        patch.object(sys, "argv", ["check_submission", str(archive), "--startup", "--python", python]),
    ):
        if check_submission.main():
            raise ValueError("check_submission --startup did not pass on Python 3.11")


def check_tables(entry):
    cls = load_bot_class(entry)
    namespace = getattr(cls.act, "__globals__", {})
    starter = namespace.get("_starter")
    if not callable(starter):
        raise ValueError("cannot audit internal starter fallbacks: bot.act has no _starter hook")

    fallbacks = 0
    first_fallback = None
    table_number = 1

    def count_starter(state):
        nonlocal fallbacks, first_fallback
        fallbacks += 1
        if first_fallback is None:
            first_fallback = f"table {table_number}, hand {state.hand_number}, {state.street}, seat {state.seat}"
        return starter(state)

    def progress(done, _total):
        nonlocal table_number
        table_number = done + 1

    lineup = [Entrant("challenger", lambda _: cls(), house=True), *(
        Entrant(name, HOUSE_BOTS[name], house=True) for name in OPPONENTS
    )]
    with patch.dict(namespace, _starter=count_starter):
        match = play_match(lineup, TABLES, SEED, structure=EVENT_STRUCTURE, progress=progress)
    problems = [
        (number, hand.hand_number, problem)
        for number, table in enumerate(match.tables, 1)
        for hand in table.result.hands for problem in hand.problems
    ]
    print(f"Tables: {len(match.tables)}; kit problems: {len(problems)}; "
          f"internal starter fallbacks: {fallbacks}", flush=True)
    failures = []
    if len(match.tables) != TABLES:
        failures.append(f"expected {TABLES} tables, completed {len(match.tables)}")
    if problems:
        table, hand, problem = problems[0]
        failures.append(f"kit {problem.kind} at table {table}, hand {hand}, seat {problem.seat}: "
                        f"{problem.detail}")
    if fallbacks:
        failures.append(f"internal starter fallback detected (first at {first_fallback})")
    if failures:
        raise ValueError("; ".join(failures))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bot_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="new upload ZIP path")
    parser.add_argument("--python", default=check_submission.default_python311(), help="Python 3.11 interpreter")
    args = parser.parse_args(argv)
    directory = args.bot_directory.resolve()
    archive = args.output.resolve()
    try:
        check_profile(directory, EVENT_STRUCTURE)
        print("Profile: matches loaded kit", flush=True)
        digest = build_bundle(directory, archive)
        print(f"ZIP SHA-256: {digest}  {archive}", flush=True)
        with TemporaryDirectory() as tmp:
            entry = check_submission.stage_submission(archive, Path(tmp))
            check_profile(entry.parent, EVENT_STRUCTURE)
            startup_check(archive, args.python)
            if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
                raise ValueError("upload ZIP changed during startup check")
            check_tables(entry)
    except (BotLoadError, OSError, RuntimeError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print("PASS: Friday readiness checks (local)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
