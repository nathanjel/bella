"""Entries of the deviation register decided on 2026-12-24 (the author, Questions 110, 112 and 119), each held on both sides.

D-67 and D-68 (RL-1420, RL-1365): two places where CPython 3.15.2 departs from its own documentation and a compiled program
follows the documentation.

* D-67: a `StopIteration` that leaves the body of a generator made by a lambda that yields. CPython's compiler gives a
  lambda's code no conversion, so it leaves as it is; every other generator's becomes RuntimeError (PEP 479), and a compiled
  program's lambda does the same.
* D-68: a function reads a variable of an enclosing function; a list, set or dict comprehension in it uses the same name as
  a target, and a function made inside the comprehension captures the target. CPython runs the comprehension inside the
  function (PEP 709) and afterwards the function reads the comprehension's last value; the language reference gives a
  comprehension a scope of its own, and a compiled program reads the enclosing function's variable.

Three orders in which values are let go of when something raises (RL-1348, RL-1350, RL-1354), where a compiled program's is
the reverse of CPython's and no exact fix is free:

* D-63: the attributes a class pattern takes out, when the guard raises (with names in place of wildcards both sides agree).
* D-43: a dictionary comprehension's key and value, when the key's hash raises.
* D-69: the two bounds of a slice in an augmented assignment whose right side raises (with a step both sides agree).

The rows (registered_departures.txt) are run on both sides; the lines that differ are exactly the entries' own, each with
the compiled program's answer written here, so that a change on either side shows. The second evaluator is held to the
compiled program's lines, since both follow L2's scopes and its generators.

Run under pytest or directly: python3 -m pipeline.tests.test_registered_departures
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

ROWS = Path(__file__).with_name("registered_departures.txt")
RUN = Path(__file__).resolve().parents[1] / "l2" / "run.py"
# the lines CPython and a compiled program print differently: CPython's, then the compiled program's
DEPARTURES = {
    "lambda, thrown:": ("StopIteration (12,)", "RuntimeError StopIteration"),                       # D-67
    "lambda, next of an empty iterator:": ("StopIteration ()", "RuntimeError StopIteration"),       # D-67
    "list, declared nonlocal:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                    # D-68
    "list, only read:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                            # D-68
    "set, only read:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                             # D-68
    "dict, only read:": ("2 [2, 2, 2]", "70 [2, 2, 2]"),                                            # D-68
    "class pattern, wildcards, the guard raises:": ("subject a b handler", "subject b a handler"),  # D-63
    "dict comprehension, the key's hash raises:": ("key value handler", "value key handler"),       # D-43
    "two bounds, the right side raises:": ("old hi lo box handler", "old lo hi box handler"),       # D-69
}


def _lines(*cmd: str, cwd: Path) -> list[str]:
    proc = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, PYTHONHASHSEED="0"), capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and not proc.stderr, (cmd[0], proc.returncode, proc.stderr[-400:])
    return proc.stdout.splitlines()


def _expected(reference: list[str]) -> list[str]:
    """CPython's lines with the registered departures replaced by the compiled program's; each must be there as CPython's."""
    out = []
    seen = set()
    for line in reference:
        for label, (theirs, ours) in DEPARTURES.items():
            if line.startswith(label):
                assert line == f"{label} {theirs}", line
                line = f"{label} {ours}"
                seen.add(label)
        out.append(line)
    assert seen == set(DEPARTURES), sorted(set(DEPARTURES) - seen)
    return out


def _program(tmp: Path) -> Path:
    source = tmp / "prog.py"
    source.write_text("# mypy: ignore-errors\n" + ROWS.read_text(encoding="utf-8"), encoding="utf-8")
    return source


def test_the_second_evaluator_follows_the_documentation(tmp_path: Path) -> None:
    source = _program(tmp_path)
    reference = _lines(sys.executable, "-P", "-s", str(source), cwd=tmp_path)
    assert len(reference) == 23
    assert _lines(sys.executable, str(RUN), str(source), cwd=tmp_path) == _expected(reference)


def test_a_compiled_program_follows_the_documentation(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    source = _program(tmp_path)
    reference = _lines(sys.executable, "-P", "-s", str(source), cwd=tmp_path)
    assert _lines(str(build(source, source.name, notes=False)), cwd=tmp_path) == _expected(reference)


if __name__ == "__main__":
    for test in (test_the_second_evaluator_follows_the_documentation, test_a_compiled_program_follows_the_documentation):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp))
        print("ok", test.__name__)
