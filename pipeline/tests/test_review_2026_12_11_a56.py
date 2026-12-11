"""Review A56 (codex, C4's store site, site form and class call, `0801aa2..4b5e663`; docs/reviews/2026-12-11-codex-astra-56-
review.md). The review found no regression of its range. Its two findings, RL-1201 and RL-1202, are older differences that
CPython's adaptive interpreter makes once a place is specialised, registered by the author as D-46 and D-47 (Question 86).
Each row holds both sides: CPython's first run and later runs, and the compiled program's first run at every run, so neither
changes without the register."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

STORE = """class Box:
    def write(self, value):
        self.x = value
class Incoming:
    def __del__(self):
        print("incoming dies")
class Outgoing:
    def __del__(self):
        del box.x
        print("outgoing done")
def replace():
    box.x = Incoming()
box = Box()
for i in range(4):
    box.write(Outgoing())
    replace()
"""

ABSTRACT = """class C:
    def __init__(self):
        pass
def make():
    return C()
for i in range(8):
    make()
C.__abstractmethods__ = frozenset({"pending"})
count = 0
for i in range(200):
    try:
        make()
        count += 1
    except TypeError:
        pass
print(count)
"""


def both(source: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]] | None:
    """The program under CPython and compiled, or None where there is no compiler."""
    if shutil.which("g++") is None:
        return None
    env = dict(os.environ, PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source, encoding="utf-8")
        ref = subprocess.run([sys.executable, "prog.py"], capture_output=True, text=True, check=False, env=env, cwd=tmp,
                             stdin=subprocess.DEVNULL)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, env=env, cwd=tmp,
                             stdin=subprocess.DEVNULL)
    return ref, got


def test_d46_a_stores_new_value_dies_after_the_store_returns() -> None:
    """RL-1201, D-46: the old value's finaliser deletes the attribute. CPython's specialised store has given the object the new
    value already, from the place's second run, so it dies inside the finaliser; a compiled store holds it to its end."""
    runs = both(STORE)
    if runs is None:
        return
    ref, got = runs
    first = ["outgoing done", "incoming dies"]
    assert (ref.returncode, ref.stdout.splitlines()) == (0, first + ["incoming dies", "outgoing done"] * 3), ref
    assert (got.returncode, got.stdout.splitlines()) == (0, first * 4), got


def test_d47_a_class_made_abstract_after_warm_calls_refuses_every_call() -> None:
    """RL-1202, D-47: CPython's specialised class call does not ask whether the class is abstract, so once the place is
    specialised again it makes instances (148 of 200 at 3.15.2, the same at each run); a compiled call raises at every call."""
    runs = both(ABSTRACT)
    if runs is None:
        return
    ref, got = runs
    assert (ref.returncode, ref.stdout) == (0, "148\n"), ref
    assert (got.returncode, got.stdout) == (0, "0\n"), got
