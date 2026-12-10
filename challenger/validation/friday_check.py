"""Build and verify a trusted challenger bundle against the loaded kit."""

import argparse
from dataclasses import asdict
import hashlib
from pathlib import Path
import subprocess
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
from experiments.benchmark import KIT, ROOT, bot_identity, git


TABLES = 20
SEED = 20261305
OPPONENTS = ("tag", "tag", "caller", "caller", "random")
STRUCTURE_SNAPSHOT = {
    "starting_stack": 2000,
    "blind_levels": (
        (10, 20), (15, 30), (25, 50), (50, 100),
        (75, 150), (100, 200), (150, 300), (200, 400),
    ),
    "hands_per_level": 25,
    "max_hands": 200,
}


def same(actual, target):
    if type(actual) is not type(target):
        return False
    if isinstance(target, (list, tuple)):
        return len(actual) == len(target) and all(same(a, b) for a, b in zip(actual, target))
    return actual == target


def check_structure(structure):
    actual = asdict(structure)
    differences = []
    for name in sorted(actual.keys() | STRUCTURE_SNAPSHOT.keys()):
        if name not in STRUCTURE_SNAPSHOT:
            differences.append(f"{name}: unexpected field (loaded {actual[name]!r})")
        elif name not in actual:
            differences.append(f"{name}: missing field (expected {STRUCTURE_SNAPSHOT[name]!r})")
        elif not same(actual[name], STRUCTURE_SNAPSHOT[name]):
            differences.append(f"{name}: expected {STRUCTURE_SNAPSHOT[name]!r}, loaded {actual[name]!r}")
    if differences:
        raise ValueError("EVENT_STRUCTURE does not match the recorded snapshot:\n  " + "\n  ".join(differences))


def kit_source_differences(loaded_src):
    pin = git(ROOT, "rev-parse", "HEAD:vendor/all-in-kit")
    pinned_files = set(git(KIT, "ls-tree", "-r", "--name-only", pin, "--", "src").splitlines())
    loaded_files = {
        "src/" + path.relative_to(loaded_src).as_posix()
        for path in loaded_src.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }
    differences = [(name, "added") for name in loaded_files - pinned_files]
    differences.extend((name, "missing") for name in pinned_files - loaded_files)
    for name in pinned_files & loaded_files:
        expected = subprocess.check_output(("git", "-C", str(KIT), "show", f"{pin}:{name}"))
        if (loaded_src.parent / name).read_bytes() != expected:
            differences.append((name, "modified"))
    return pin, sorted(differences)


def check_profile(directory, structure):
    with (directory / "event.toml").open("rb") as source:
        profile = tomllib.load(source)
    expected = {
        "starting_stack": structure.starting_stack,
        "hand_cap": structure.max_hands,
        "blind_levels": [list(level) for level in structure.blind_levels],
        "scoring_metric": "table_points",
    }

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
    print("This command does NOT check the written scoring rule (see #11).", flush=True)
    try:
        pin, differences = kit_source_differences(Path(allin.__file__).resolve().parent.parent)
        print(f"Kit source differences from pin {pin}:", flush=True)
        for name, status in differences:
            print(f"  {status}: {name}", flush=True)
        if not differences:
            print("  none", flush=True)
        check_structure(EVENT_STRUCTURE)
        print("EVENT_STRUCTURE: matches recorded snapshot", flush=True)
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
    except (BotLoadError, OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print("PASS: Friday readiness checks (local)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
