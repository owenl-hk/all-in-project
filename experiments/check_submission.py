"""Check the documented upload shape and static imports of a local bot artifact."""

import argparse
import ast
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import warnings
from zipfile import BadZipFile, ZipFile

MIN_PYTHON = (3, 11)
MAX_ZIP_BYTES = 4_000_000
ALLOWED_IMPORTS = sys.stdlib_module_names | {"allin", "numpy"}


def find_python311():
    if sys.version_info[:2] == MIN_PYTHON:
        return sys.executable
    executable = shutil.which("python3.11")
    if executable:
        try:
            result = subprocess.run(
                [executable, "-I", "-S", "-c", "import sys; print(sys.version_info[:2])"],
                capture_output=True,
                check=False,
            )
        except OSError:
            return None
        if result.returncode == 0 and result.stdout.strip() == b"(3, 11)":
            return executable
    return None


def check_source(name, source, bundled, python311):
    issues = []
    if python311 is not None:
        result = subprocess.run(
            [python311, "-I", "-S", "-c",
             'import sys; compile(sys.stdin.buffer.read(), sys.argv[1], "exec")', name],
            input=source,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            detail = result.stderr.decode(errors="replace").strip().splitlines()
            return [f"{name}: incompatible Python source: {detail[-1] if detail else result.returncode}"]
    try:
        tree = ast.parse(source, filename=name, feature_version=MIN_PYTHON)
        if python311 is None:
            compile(tree, name, "exec")
    except (SyntaxError, ValueError, LookupError) as error:
        return [f"{name}: incompatible Python source: {error}"]
    allowed = ALLOWED_IMPORTS | bundled
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imports = [node.module]
        else:
            continue
        for imported in imports:
            if imported.split(".", 1)[0] not in allowed:
                issues.append(f"{name}:{node.lineno}: import {imported!r} is not allowed or bundled")
    return issues


def check_submission(path):
    if sys.version_info < MIN_PYTHON:
        return ["run this check with Python 3.11 or later"]
    python311 = find_python311()
    if python311 is None:
        warnings.warn(
            "python3.11 is unavailable; the syntax check is best-effort and does not verify "
            "Python 3.11 compatibility.",
            stacklevel=2,
        )
    try:
        if path.suffix == ".py":
            return check_source(path.name, path.read_bytes(), set(), python311)
        if path.suffix != ".zip":
            return ["expected a .py or .zip submission"]
        if path.stat().st_size > MAX_ZIP_BYTES:
            return [f"ZIP exceeds the conservative 4 MB limit ({MAX_ZIP_BYTES} bytes)"]
        with ZipFile(path) as archive:
            names = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
            if names.count("bot.py") != 1:
                return ["ZIP must contain exactly one bot.py at its top level"]
            sources = [name for name in names if name.endswith(".py")]
            if len(sources) != len(set(sources)):
                return ["ZIP contains duplicate Python source paths"]
            bundled = set()
            for name in sources:
                parts = PurePosixPath(name).parts
                if len(parts) == 1:
                    bundled.add(PurePosixPath(name).stem)
                elif parts[0].isidentifier() and ".." not in parts:
                    bundled.add(parts[0])
            return [
                issue
                for name in sources
                for issue in check_source(name, archive.read(name), bundled, python311)
            ]
    except (OSError, BadZipFile, RuntimeError, NotImplementedError) as error:
        return [f"could not read submission: {error}"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission", type=Path)
    args = parser.parse_args()
    issues = check_submission(args.submission)
    if issues:
        for issue in issues:
            print(issue, file=sys.stderr)
        return 1
    print(f"{args.submission}: passed local format, Python syntax and static import checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
