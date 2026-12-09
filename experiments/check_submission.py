"""Local preflight; the private uploader remains authoritative."""

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path, PurePosixPath
from queue import Empty, Queue
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread
from time import monotonic
import warnings
from zipfile import BadZipFile, ZipFile

from experiments._submission_runtime import source_imports

MIN_PYTHON = (3, 11)
MAX_ZIP_BYTES = 4_000_000
SUBPROCESS_TIMEOUT = 5
SHUTDOWN_TIMEOUT = 0.2
MAX_REPLY_BYTES = 1024
MAX_DIAGNOSTIC_BYTES = 65_536
RUNTIME_SCRIPT = Path(__file__).resolve().with_name("_submission_runtime.py")
KIT_SOURCE = RUNTIME_SCRIPT.parents[1] / "vendor/all-in-kit/src"
PERMITTED_PACKAGES = {"allin", "numpy"}


def target_command(executable, mode, *args):
    flags = ["-I", "-B"] if mode == "probe" else ["-I", "-S", "-B"]
    return [executable, *flags, str(RUNTIME_SCRIPT), mode, *args]


def run_target(executable, mode, *args, source=None):
    return subprocess.run(
        target_command(executable, mode, *args),
        input=source,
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


def read_reply(stream, replies):
    try:
        line = stream.readline(MAX_REPLY_BYTES + 1)
    except (OSError, ValueError):
        line = b""
    replies.put((monotonic(), line))


def stop_harness(process):
    with suppress(BrokenPipeError):
        process.stdin.close()
    try:
        code = process.wait(timeout=SHUTDOWN_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        return f"timed out after {SHUTDOWN_TIMEOUT:g} s; process terminated"
    return "clean exit" if code == 0 else f"exit status {code}"


def startup_reply(command, directory):
    with TemporaryFile() as stderr:
        deadline = monotonic() + SUBPROCESS_TIMEOUT
        with subprocess.Popen(
            command, cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
            bufsize=0,
        ) as process:
            try:
                with suppress(BrokenPipeError):
                    process.stdin.write(b'{"type":"start","seed":1}\n')
                replies = Queue()
                Thread(target=read_reply, args=(process.stdout, replies), daemon=True).start()
                try:
                    received, line = replies.get(timeout=max(0, deadline - monotonic()))
                except Empty:
                    line = None
                else:
                    if received > deadline:
                        line = None
                shutdown = stop_harness(process)
            finally:
                if process.poll() is None:
                    process.kill()
        size = stderr.seek(0, os.SEEK_END)
        stderr.seek(max(0, size - MAX_DIAGNOSTIC_BYTES))
        return line, stderr.read().decode(errors="replace").strip(), shutdown


def check_startup(entry, runtime, directory):
    if runtime is None:
        return "unverified", "target runtime unavailable", "not run"
    if not runtime["numpy_parent"]:
        return "unverified", "NumPy is not installed for the target runtime", "not run"
    if not (KIT_SOURCE / "allin/harness.py").is_file():
        return "unverified", "initialize the pinned vendor/all-in-kit submodule", "not run"
    command = target_command(
        runtime["executable"], "startup", str(KIT_SOURCE), runtime["numpy_parent"], str(entry),
    )
    try:
        line, diagnostic, shutdown = startup_reply(command, directory)
    except OSError as error:
        return "unverified", f"could not run target harness: {error}", "not verified"
    if line is None:
        return "failed", f"no ready reply within {SUBPROCESS_TIMEOUT:g} s", shutdown
    try:
        reply = json.loads(line) if len(line) <= MAX_REPLY_BYTES and line.endswith(b"\n") else None
    except ValueError:
        reply = None
    if isinstance(reply, dict) and reply.get("type") == "ready":
        return "passed", "pinned harness replied ready", shutdown
    detail = reply.get("error") if isinstance(reply, dict) else None
    return "failed", diagnostic or detail or "no ready reply", shutdown


def inspect_submission(path, runtime, *, startup=False):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        try:
            entry = stage_submission(path, directory)
        except (OSError, ValueError, BadZipFile, RuntimeError, NotImplementedError) as error:
            return "failed", [str(error)], ("not run", "submission could not be staged", "not run")
        try:
            issues = check_sources(directory, runtime)
            static = "failed" if issues else "passed" if runtime else "unverified"
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            static, issues = "unverified", [f"could not complete the static check: {error}"]
        boot = check_startup(entry, runtime, directory) if startup else (
            "not run", "use --startup for trusted artifacts", "not run",
        )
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
    static, issues, (startup, startup_detail, shutdown) = inspect_submission(
        args.submission, runtime, startup=args.startup,
    )
    print(f"Static checks: {static}")
    for issue in issues:
        print(f"  {issue}")
    print(f"Startup: {startup} ({startup_detail})")
    print(f"Shutdown: {shutdown}")
    if "failed" in (static, startup):
        return 1
    return 2 if "unverified" in (static, startup) else 0


if __name__ == "__main__":
    sys.exit(main())
