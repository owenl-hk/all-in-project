"""Local preflight; the private uploader remains authoritative."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import warnings
from zipfile import BadZipFile, ZipFile

from experiments._submission_runtime import source_imports

MIN_PYTHON = (3, 11)
MAX_ZIP_BYTES = 4_000_000
SUBPROCESS_TIMEOUT = 5
RUNTIME_SCRIPT = Path(__file__).resolve().with_name("_submission_runtime.py")
KIT_SOURCE = RUNTIME_SCRIPT.parents[1] / "vendor/all-in-kit/src"
PERMITTED_PACKAGES = {"allin", "numpy"}


def run_target(executable, mode, *args, source=None, cwd=None):
    flags = ["-I", "-B"] if mode == "probe" else ["-I", "-S", "-B"]
    return subprocess.run(
        [executable, *flags, str(RUNTIME_SCRIPT), mode, *args],
        input=source,
        cwd=cwd,
        capture_output=True,
        timeout=SUBPROCESS_TIMEOUT,
    )


def probe_runtime(executable):
    path = shutil.which(executable) if executable else None
    if path is None:
        return None
    path = os.path.abspath(path)
    try:
        result = run_target(path, "probe")
        runtime = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    if runtime is None or tuple(runtime["version"][:2]) < MIN_PYTHON:
        return None
    return {**runtime, "executable": path}


def default_python311():
    return sys.executable if sys.version_info[:2] == MIN_PYTHON else "python3.11"


def find_python311():
    runtime = probe_runtime(default_python311())
    if runtime is not None and tuple(runtime["version"][:2]) == MIN_PYTHON:
        return runtime["executable"]
    return None


def stage_submission(path, directory):
    if path.suffix == ".py":
        entry = directory / path.name
        shutil.copyfile(path, entry)
        return entry
    if path.suffix != ".zip":
        raise ValueError("expected a .py or .zip submission")
    if path.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError(f"ZIP exceeds the conservative 4 MB limit ({MAX_ZIP_BYTES} bytes)")
    with ZipFile(path) as archive:
        names = [member.filename.rstrip("/") for member in archive.infolist()]
        if sum(member.filename == "bot.py" for member in archive.infolist()) != 1:
            raise ValueError("ZIP must contain exactly one bot.py at its top level")
        if len(names) != len(set(names)):
            raise ValueError("ZIP contains duplicate paths")
        for name in names:
            parts = PurePosixPath(name).parts
            if not parts or "/".join(parts) != name or ".." in parts or "\\" in name or ":" in name:
                raise ValueError(f"ZIP contains an unsafe path: {name!r}")
        archive.extractall(directory)
    return directory / "bot.py"


def check_sources(directory, runtime):
    paths = sorted(directory.rglob("*.py"))
    bundled = set()
    for path in paths:
        parts = path.relative_to(directory).parts
        bundled.add(path.stem if len(parts) == 1 else parts[0])
    stdlib = set(runtime["stdlib"]) if runtime else sys.stdlib_module_names
    allowed = stdlib | PERMITTED_PACKAGES | bundled
    issues = []
    for path in paths:
        name = path.relative_to(directory).as_posix()
        source = path.read_bytes()
        if runtime:
            result = run_target(runtime["executable"], "imports", name, source=source)
            if result.returncode:
                detail = result.stderr.decode(errors="replace").strip()
                issues.append(f"{name}: incompatible Python source: {detail or result.returncode}")
                continue
            imports = json.loads(result.stdout)
        else:
            try:
                imports = source_imports(name, source, feature_version=MIN_PYTHON)
            except (SyntaxError, ValueError, LookupError) as error:
                issues.append(f"{name}: incompatible Python source: {error}")
                continue
        for line, imported in imports:
            if imported.split(".", 1)[0] not in allowed:
                issues.append(f"{name}:{line}: import {imported!r} is not allowed or bundled")
    return issues


def check_startup(entry, runtime, directory):
    if runtime is None:
        return "unverified", "target runtime unavailable"
    if not runtime["numpy_parent"]:
        return "unverified", "NumPy is not installed for the target runtime"
    if not (KIT_SOURCE / "allin/harness.py").is_file():
        return "unverified", "initialize the pinned vendor/all-in-kit submodule"
    try:
        result = run_target(
            runtime["executable"], "startup", str(KIT_SOURCE), runtime["numpy_parent"], str(entry),
            source=b'{"type":"start","seed":1}\n', cwd=directory,
        )
    except subprocess.TimeoutExpired:
        return "failed", f"no completed startup within {SUBPROCESS_TIMEOUT} seconds"
    except OSError as error:
        return "unverified", f"could not launch target runtime: {error}"
    try:
        reply = json.loads(result.stdout)
    except ValueError:
        reply = {}
    if result.returncode == 0 and reply == {"type": "ready"}:
        return "passed", "pinned harness replied ready"
    detail = result.stderr.decode(errors="replace").strip()
    return "failed", detail or reply.get("error") or f"no ready reply (exit {result.returncode})"


def inspect_submission(path, runtime, *, startup=False):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        try:
            entry = stage_submission(path, directory)
        except (OSError, ValueError, BadZipFile, RuntimeError, NotImplementedError) as error:
            return "failed", [str(error)], ("not run", "submission could not be staged")
        try:
            issues = check_sources(directory, runtime)
            static = "failed" if issues else "passed" if runtime else "unverified"
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            static, issues = "unverified", [f"could not complete the static check: {error}"]
        boot = check_startup(entry, runtime, directory) if startup else ("not run", "use --startup for trusted artifacts")
        return static, issues, boot


def check_submission(path):
    python311 = find_python311()
    runtime = probe_runtime(python311)
    if runtime is None:
        warnings.warn(
            "python3.11 is unavailable; the syntax check is best-effort and does not verify "
            "Python 3.11 compatibility.",
            stacklevel=2,
        )
    return inspect_submission(path, runtime)[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission", type=Path)
    parser.add_argument("--python", help="target interpreter (default: Python 3.11)")
    parser.add_argument("--startup", action="store_true", help="run the pinned harness; trusted artifacts only")
    args = parser.parse_args()
    runtime = probe_runtime(args.python or default_python311())
    if not args.python and runtime and tuple(runtime["version"][:2]) != MIN_PYTHON:
        runtime = None
    print(__doc__)
    if runtime:
        version = ".".join(map(str, runtime["version"]))
        print(f"Target: Python {version} ({runtime['executable']})")
    else:
        print(f"Target: unverified ({args.python or 'Python 3.11'} unavailable; static checks are best-effort)")
    static, issues, (startup, startup_detail) = inspect_submission(args.submission, runtime, startup=args.startup)
    print(f"Static checks: {static}")
    for issue in issues:
        print(f"  {issue}")
    print(f"Startup: {startup} ({startup_detail})")
    if "failed" in (static, startup):
        return 1
    return 2 if "unverified" in (static, startup) else 0


if __name__ == "__main__":
    sys.exit(main())
