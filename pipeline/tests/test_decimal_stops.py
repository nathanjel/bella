"""The `_decimal` prelude's two stops by name, both at a bug of the pinned CPython (the author's decisions of 2026-12-03).

* A signal dict compared with an object that is neither a signal dict, a dict nor one of the types whose first word is
  known (gh-158063, open: `signaldict_richcompare` reads the other operand's memory as a signal dict's before it checks
  its type). `None` stops with the rest (the author's B): the read goes past it, to whatever the pinned binary's linker
  put there. The answers that are known (numbers, the sized built-ins) are rows of tools/decimal/harness.py's probes.
* A signal dict that belongs to no context given to a context's traps or flags (gh-161389: CPython reads through its null
  pointer; fixed after 3.15.2, a ValueError from 3.15.3). The stop stays until the pin moves to a release with the fix
  (the author's A); that release's answer is recorded then.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

COMPARED = "comparing a decimal signal dict with a '{}' object (CPython's signaldict_richcompare reads that object's memory"
NO_CONTEXT = "a decimal signal dict with no context given to a context's traps or flags"
STOPS: dict[str, tuple[str, str]] = {
    "flags == None": ("print(decimal.getcontext().flags == None)\n", COMPARED.format("NoneType")),
    "traps != None": ("print(decimal.getcontext().traps != None)\n", COMPARED.format("NoneType")),
    "flags == a program's object": ("class X:\n    pass\nprint(decimal.getcontext().flags == X())\n", COMPARED.format("X")),
    "traps == a set": ("print(decimal.getcontext().traps == set())\n", COMPARED.format("set")),
    "a new signal dict as traps": ("c = decimal.Context()\nc.traps = type(c.traps)()\n", NO_CONTEXT),
    "a new signal dict as flags": ("c = decimal.Context()\nc.flags = type(c.flags)()\n", NO_CONTEXT),
}


@pytest.mark.parametrize("name", sorted(STOPS))
def test_stops_by_name(name: str) -> None:
    source, words = STOPS[name]
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("import decimal\nprint('start')\n" + source + "print('went on')\n", encoding="utf-8")
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, cwd=tmp)
    assert (got.returncode, got.stdout) == (70, "start\n") and "bella: not implemented" in got.stderr and words in got.stderr, (name, got)
