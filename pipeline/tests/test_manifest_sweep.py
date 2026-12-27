"""1c's gate (Question 32: B): the sweep of the manifest's modules. Every public module of the closure (closure.lock.json:
compiled, core, mapped and shim, no part of its name private) is imported by one program, in a branch of its own so that
only the one asked for runs, and every public name of it (dir(), no leading underscore) is described: its type, the module
and qualified name of a class or function, and whether it is callable. So is every module of the closure that CPython's
own start imports, its name private or not: a program finds those imported under CPython and imports them itself compiled
(D-30), first if it likes, and genericpath imported first met a circular import there (Question 77, review log RL-1109).
CPython and the compiled program must agree, but where a deviation, an exclusion or [P2+] decides otherwise. What decides
is in the tables: the names a module lacks that stop by their entry's words (test_excluded_names.EXCLUDED) are left out of
the listing on both sides; KNOWN_NAMES are the names whose line differs as a deviation says, which must still differ;
KNOWN_MODULES stop where their row says, with those words. A name or a module in a table that comes to agree is a failure
too, so the tables say what is true. A module the lock gains is a row at once.

Run under pytest or directly: python3 -m pipeline.tests.test_manifest_sweep [module ...]
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.build import build

ROOT = Path(__file__).resolve().parents[2]
# a module's names whose line differs from CPython's, and the decision that lets it: D-20, a module the manifest omits behaves as
# not installed (no OpenSSL: hashlib's constructors are the built-in modules', pbkdf2_hmac and scrypt absent, compare_digest
# _operator's; decimal and datetime are the C modules since phase 2's B1 and B3)
_HASHES = {"md5", "new", "pbkdf2_hmac", "scrypt", "sha1", "sha224", "sha256", "sha384", "sha512", "sha3_224", "sha3_256",
           "sha3_384", "sha3_512", "shake_128", "shake_256"}
KNOWN_NAMES: dict[str, tuple[set[str], str]] = {
    "subprocess": ({"fcntl"}, "D-20"),  # Lib/subprocess.py binds None on ImportError.
    "hashlib": (_HASHES, "D-20"), "hmac": ({"compare_digest"}, "D-20"), "secrets": ({"compare_digest"}, "D-20"),
    # what site adds to the builtins: no site runs (spec section 6's Builtins row, D-18), so they are absent, a NameError
    "builtins": ({"copyright", "credits", "exit", "help", "license", "quit"}, "the Builtins row (site's names, D-18)"),
}
# the modules that stop as their row says, with the words they stop with
KNOWN_MODULES: dict[str, str] = {
    # First-use imports only. test_futures_import also checks the forces through the package.
    **{f"concurrent.futures.{pool}": f"importing 'concurrent.futures.{pool}' (the standard library: step 3b)"
       for pool in ("process", "thread", "interpreter")},
    # the import system's two: the runtime keeps names of its own in their namespaces (D-34)
    **{name: f"the namespace of {name} as a whole (dir, vars, __dict__ or a function's __globals__: the runtime keeps names of its "
             "own in it, which CPython's module does not have)" for name in ("_frozen_importlib", "_frozen_importlib_external")},
}

HEAD = '''\
import sys
import types


def describe(value: object) -> str:
    kind = type(value).__name__
    if isinstance(value, (type, types.FunctionType, types.BuiltinFunctionType, types.MethodType)):
        return f"{kind} {getattr(value, '__module__', None)}.{getattr(value, '__qualname__', None)} {callable(value)}"
    if isinstance(value, types.ModuleType):
        return f"module {value.__name__}"
    return f"{kind} {callable(value)}"


row = sys.argv[1]
'''


def child_env() -> dict[str, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    env.pop("PYTHONPYCACHEPREFIX", None)
    return env


def start_modules() -> set[str]:
    """The modules CPython's start has imported before a program's first statement, site's among them."""
    listed = subprocess.run([sys.executable, "-c", "import sys; print(*sys.modules)"], capture_output=True, text=True, check=True,
                            stdin=subprocess.DEVNULL, env=child_env())
    return set(listed.stdout.split())


def modules() -> list[str]:
    lock = json.loads((ROOT / "closure.lock.json").read_text(encoding="utf-8"))["modules"]
    start = start_modules()
    return sorted(n for n, v in lock.items() if v["status"] in ("compiled", "core", "mapped", "shim") and n != "__main__"
                  and (n in start or not any(part.startswith("_") for part in n.split("."))))


def decided_absent() -> dict[str, list[str]]:
    """The names each module lacks that stop with their entry's words: left out on both sides."""
    from pipeline.tests.test_excluded_names import EXCLUDED
    out: dict[str, list[str]] = {}
    for row in EXCLUDED:
        scope, name = row.split(":", 1)
        out.setdefault(scope, []).append(name)
    return {scope: sorted(names) for scope, names in out.items()}


def program(names: list[str]) -> str:
    def load(name: str) -> str:
        if name != "ssl":
            return f"    import {name} as module\n"
        # ssl.py is compiled but its unguarded import fails. Keep the error in the sweep.
        return """    try:
        import ssl as module
    except ModuleNotFoundError as error:
        print(type(error).__name__, error.name, error.path, "ssl" in sys.modules)
        raise SystemExit
"""

    branches = "".join(f'{"if" if i == 0 else "elif"} row == {name!r}:\n{load(name)}' for i, name in enumerate(names))
    tail = f'''else:
    raise SystemExit("no such row")
SKIP = {decided_absent()!r}.get(row, [])
print("module", module.__name__)
for name in sorted(dir(module)):
    if not name.startswith("_") and name not in SKIP:
        # Inspect the package's lazy bindings without ending the sweep at the first pool.
        if row == "concurrent.futures" and name.endswith("PoolExecutor"):
            print(name, describe(vars(module)[name]))
        else:
            print(name, describe(getattr(module, name)))
'''
    return HEAD + branches + tail


def without(text: str, names: set[str]) -> list[str]:
    return [line for line in text.splitlines() if line.split(" ", 1)[0] not in names]


def lines_of(text: str, name: str) -> list[str]:
    return [line for line in text.splitlines() if line.split(" ", 1)[0] == name]


def sweep(only: list[str] | None = None) -> dict[str, str]:
    """The modules that differ, each with the first line where it does."""
    names = modules()
    folder = Path(tempfile.mkdtemp(prefix="bella-sweep-"))
    try:
        prog = folder / "prog.py"
        prog.write_text(program(names), encoding="utf-8")
        binary = str(build(prog, "prog.py", notes=False))
        env = child_env()

        def both(name: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
            # D-20. Compare ssl and its guarded importers with the same omission.
            reference = [sys.executable, str(prog)]
            if name == "ssl" or name.startswith("asyncio."):
                reference = [sys.executable, "-c", "import sys\nsys.modules['_ssl'] = None\n" + prog.read_text(encoding="utf-8")]
            ref, got = (subprocess.run([*command, name], capture_output=True, text=True, env=env, cwd=folder, timeout=300,
                                       stdin=subprocess.DEVNULL) for command in (reference, [binary]))
            return ref, got

        asked = only or names
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = dict(zip(asked, pool.map(both, asked), strict=True))
        differ: dict[str, str] = {}
        for name, (ref, got) in results.items():
            said = got.stderr.strip().splitlines()[-1] if got.stderr.strip() else ""
            if ref.returncode != 0:
                differ[name] = f"CPython {ref.returncode}: {ref.stderr.strip().splitlines()[-1:]}"
            elif name in KNOWN_MODULES:
                if (got.returncode, said) != (70, "bella: not implemented: " + KNOWN_MODULES[name]):
                    differ[name] = f"compiled {got.returncode} {said!r}, where it is to stop with {KNOWN_MODULES[name]!r}"
            elif name in KNOWN_NAMES:
                known, why = KNOWN_NAMES[name]
                same_names = sorted(n for n in known if lines_of(ref.stdout, n) == lines_of(got.stdout, n))
                if got.returncode != 0 or without(ref.stdout, known) != without(got.stdout, known) or same_names:
                    differ[name] = f"compiled {got.returncode} {said!r}; outside {why}'s names it differs, or these agree: {same_names}"
            elif (got.returncode, got.stdout) != (0, ref.stdout):
                want, have = ref.stdout.splitlines(), got.stdout.splitlines()
                first = next((i for i, (a, b) in enumerate(zip(want, have, strict=False)) if a != b), min(len(want), len(have)))
                differ[name] = (f"exit {got.returncode} {said!r}; line {first}: CPython {want[first] if first < len(want) else None!r}, "
                                f"compiled {have[first] if first < len(have) else None!r}")
        return differ
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_the_manifest_sweep() -> None:
    if shutil.which("g++") is None:
        return
    differ = sweep()
    assert not differ, "\n".join(f"{n}: {why}" for n, why in sorted(differ.items()))


if __name__ == "__main__":
    found = sweep(sys.argv[1:] or None)
    for module, why in sorted(found.items()):
        print(f"{module}: {why}")
    print(f"{len(found)} differ")
