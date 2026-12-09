"""`datetime` and `decimal` are CPython's C modules to introspection: `decimal` since phase 2's first step (B1; RL-1137, the
author's C, 2026-12-03), `datetime` since B3 (2026-12-09: `_datetime` in C++, runtime/src/datetime.cpp; the author's C on
RL-1168), which ended what D-20 listed of `datetime` as the Python version (Question 81, A, 2026-11-30).

So one program describes every public name of the two modules and every attribute of their classes (its type, inspect's
three predicates, what inspect.getsource does) and the modules' file and spec, and is run compiled and under CPython as it is:
the two outputs agree line for line. Under CPython with `_datetime` made impossible to import, datetime's lines differ (the
Python version's functions, properties and source), which shows the program looks at what it should.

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


def test_datetime_and_decimal_are_the_c_modules_to_introspection() -> None:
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
        assert len(with_c.splitlines()) > 250, len(with_c.splitlines())   # the two modules were described
        wrong = [f"compiled {got!r}, CPython {want!r}" for got, want in zip(compiled.splitlines(), with_c.splitlines(), strict=False)
                 if got != want]
        assert len(compiled.splitlines()) == len(with_c.splitlines()) and not wrong, "\n".join(wrong[:20])
        # without `_datetime`, datetime's rows are the Python version's (and more in number), decimal's the same
        differ = sorted(set(with_c.splitlines()) ^ set(blocked.splitlines()))
        assert len(differ) > 50 and all(line.startswith("datetime ") for line in differ), [d for d in differ if not d.startswith("datetime ")][:5]
        assert "module decimal decimal.py decimal" in compiled, compiled[:300]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_datetime_and_decimal_are_the_c_modules_to_introspection()
    print("ok")
