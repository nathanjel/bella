"""Question 81 (A, 2026-11-30; D-20): `datetime` is CPython's Python version (`_pydatetime`), and to what looks at what it is it
is that version: `type()` and inspect's predicates see Python functions, properties, members and class methods where CPython's
C module has built-in methods and descriptors, and inspect's source functions read `_pydatetime.py`. D-20 lists that as what
CPython gives with `_datetime` not installed, and lists nothing else of the kind. `decimal` is CPython's C module (phase 2's
first step, B1; RL-1137, the author's C, 2026-12-03), and to introspection it is that module.

So one program describes every public name of the two modules and every attribute of their classes (its type, inspect's
three predicates, what inspect.getsource does) and the modules' file and spec, and is run three ways: compiled, under CPython
with `_datetime` made impossible to import, and under CPython as it is. The compiled program must give the second's output
line for line (a difference not of this kind is a defect until D-20 lists it), and the third must differ from it in
datetime's lines alone, or D-20 lists what is no longer so.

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


def test_datetime_is_the_python_version_and_decimal_the_c_module_to_introspection() -> None:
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
        # with `_datetime` or without, decimal's rows are the C module's; datetime's differ (and in number: the Python
        # version has more names), so the two runs are compared as sets of rows, not line by line
        differ = sorted(set(with_c.splitlines()) ^ set(blocked.splitlines()))
        assert len(differ) > 50 and all(line.startswith("datetime ") for line in differ), [d for d in differ if not d.startswith("datetime ")][:5]
        assert "module decimal decimal.py decimal" in compiled, compiled[:300]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_datetime_is_the_python_version_and_decimal_the_c_module_to_introspection()
    print("ok")
