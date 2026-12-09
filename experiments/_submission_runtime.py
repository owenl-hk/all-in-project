"""Child entry point for the selected interpreter's preflight operations."""

import ast
from importlib.machinery import PathFinder
from importlib.util import find_spec
import json
from pathlib import Path
import sys


def source_imports(name, source, feature_version=None):
    tree = ast.parse(source, filename=name, feature_version=feature_version)
    compile(tree, name, "exec")
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imports.append((node.lineno, node.module))
    return imports


def probe():
    numpy = find_spec("numpy")
    print(json.dumps({
        "version": list(sys.version_info[:3]),
        "stdlib": sorted(sys.stdlib_module_names),
        "numpy_parent": str(Path(numpy.origin).parent.parent) if numpy and numpy.origin else None,
    }))


def startup(kit_src, numpy_parent, bot_file):
    class RuntimeImports:
        def find_spec(self, fullname, path=None, target=None):
            if fullname == "pokerkit":
                raise ModuleNotFoundError("No module named 'pokerkit'", name=fullname)
            if fullname == "numpy":
                return PathFinder.find_spec(fullname, [numpy_parent])
            return None

    sys.meta_path.insert(0, RuntimeImports())
    sys.path.insert(0, kit_src)
    from allin.harness import main

    return main([bot_file])


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "probe":
        probe()
    elif mode == "imports":
        try:
            print(json.dumps(source_imports(args[0], sys.stdin.buffer.read())))
        except (SyntaxError, ValueError, LookupError) as error:
            print(error, file=sys.stderr)
            sys.exit(1)
    elif mode == "startup":
        sys.exit(startup(*args))
