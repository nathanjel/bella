"""Question 81 (A, 2026-11-30; D-20): `decimal` and `datetime` are CPython's Python versions (`_pydecimal`, `_pydatetime`), and
to what looks at what they are they are those versions: `type()` and inspect's predicates see Python functions, properties,
members and class methods where CPython's C modules have built-in methods and descriptors, inspect's source functions read
`_pydecimal.py` and `_pydatetime.py`, and `decimal.__file__` and `__spec__` name `_pydecimal`. D-20 lists that as what CPython
gives with `_decimal` and `_datetime` not installed, and lists nothing else of the kind.

So one program describes every public name of the two modules and every attribute of their classes (its type, inspect's
three predicates, what inspect.getsource does) and the modules' file and spec, and is run three ways: compiled, under CPython
with `_decimal` and `_datetime` made impossible to import, and under CPython as it is. The compiled program must give the
second's output line for line (a difference not of this kind is a defect until D-20 lists it), and the third must differ
from it, or D-20 lists what is no longer so.

Run under pytest or directly: python3 -m pipeline.tests.test_pure_python_accelerators
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

PROGRAM = '''\
import sys

if sys.argv[1:] == ["blocked"]:
    sys.modules["_decimal"] = None
    sys.modules["_datetime"] = None

import datetime
import decimal
import inspect

for mod in (datetime, decimal):
    print("module", mod.__name__, mod.__file__.rsplit("/", 1)[-1], mod.__spec__.name)
    for name in sorted(dir(mod)):
        if name.startswith("_"):
            continue
        obj = getattr(mod, name)
        rows = [(name, obj)]
        if isinstance(obj, type):
            rows += [(f"{name}.{key}", value) for key, value in sorted(vars(obj).items())
                     if not key.startswith("__") or key in ("__init__", "__new__", "__repr__", "__add__")]
        for label, value in rows:
            try:
                source = f"{len(inspect.getsource(value).splitlines())} lines of {inspect.getsourcefile(value).rsplit('/', 1)[-1]}"
            except (OSError, TypeError) as e:
                source = type(e).__name__
            print(mod.__name__, label, type(value).__name__, inspect.isbuiltin(value), inspect.isfunction(value),
                  inspect.isroutine(value), source)
'''


def test_decimal_and_datetime_are_the_python_versions_to_introspection() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-accelerators-"))
    try:
        prog = folder / "prog.py"
        prog.write_text(PROGRAM, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}

        def run(command: list[str]) -> str:
            done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=300, stdin=subprocess.DEVNULL)
            assert done.returncode == 0, (command, done.stderr[-2000:])
            return done.stdout

        blocked = run([sys.executable, str(prog), "blocked"])
        with_c = run([sys.executable, str(prog), "as-is"])
        compiled = run([str(build(prog, "prog.py", notes=False)), "as-is"])
        assert len(blocked.splitlines()) > 250, len(blocked.splitlines())   # the two modules were described
        wrong = [f"compiled {got!r}, CPython without the C modules {want!r}"
                 for got, want in zip(compiled.splitlines(), blocked.splitlines(), strict=False) if got != want]
        assert len(compiled.splitlines()) == len(blocked.splitlines()) and not wrong, "\n".join(wrong[:20])
        differ = sum(a != b for a, b in zip(with_c.splitlines(), blocked.splitlines(), strict=False))
        assert differ > 100 and "module decimal decimal.py decimal" in with_c, (differ, with_c[:300])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_decimal_and_datetime_are_the_python_versions_to_introspection()
    print("ok")
