"""A class's calls through its __init__ entry (phase 2's C4, C-3-106: CPython's _spec_cache.init and
CALL_ALLOC_AND_ENTER_INIT), compiled against CPython where a recorded case cannot hold the row: the runtime's own stop at
a place whose calls were already served by the entry, and a finaliser that calls the class while `__abstractmethods__` is
being set, before the class's `abstract` flag follows the new value (the entry's hit tests the flag itself); and
D-45's two sides, CPython's and the compiled call's."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build
from pipeline.tests.test_review_2026_11_19 import same

GETATTRIBUTE = "[P2+] a class that overrides __getattribute__"

WARM = """class Base:
    pass
class C(Base):
    def __init__(self, n):
        self.n = n
def make(n):
    return C(n)
for i in range(3):
    print(make(i).n)
"""


def stops_after(source: str, said: str, words: str) -> None:
    """The program prints `said`, then stops by name with the runtime's words, exit 70."""
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source + "print('went on')\n", encoding="utf-8")
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, cwd=tmp,
                             stdin=subprocess.DEVNULL)
    assert (got.returncode, got.stdout) == (70, said) and "bella: not implemented" in got.stderr and words in got.stderr, got


def test_a_getattribute_stored_in_the_class_after_warm_calls_stops() -> None:
    stops_after(WARM + "C.__getattribute__ = lambda self, name: 1\nmake(4)\n", "0\n1\n2\n", GETATTRIBUTE)


def test_a_getattribute_stored_in_a_base_after_warm_calls_stops() -> None:
    stops_after(WARM + "Base.__getattribute__ = lambda self, name: 1\nmake(4)\n", "0\n1\n2\n", GETATTRIBUTE)


def test_a_finaliser_calls_the_class_while_its_abstract_methods_are_set() -> None:
    same("""class Releasing(frozenset):
    def __del__(self):
        try:
            print("in the finaliser", make(10).n)
        except TypeError:
            print("in the finaliser: TypeError")
class C:
    def __init__(self, n):
        self.n = n
def make(n):
    return C(n)
for i in range(3):
    print(make(i).n)
C.__abstractmethods__ = Releasing()
print(make(3).n)
C.__abstractmethods__ = frozenset({"m"})
for i in range(2):
    try:
        print(make(4 + i).n)
    except TypeError:
        print("TypeError")
C.__abstractmethods__ = frozenset()
print(make(6).n)
# reaches: 6
""")


def test_a_recursion_through_a_class_call_raises_where_it_did() -> None:
    """D-17: the counter takes one entry per Python call, the entry's hit as the generic call (test_recursion_counts holds
    CPython's second entry as registered)."""
    same("""import sys
sys.setrecursionlimit(80)
depth = 0
class C:
    def __init__(self):
        global depth
        depth += 1
        if depth < 30:
            C()
for i in range(3):
    depth = 0
    C()
    print(depth)
# reaches: 30
""")


D45 = """events = []
class Temp:
    def __init__(self, n):
        self.n = n
    def __del__(self):
        events.append(f"temp {self.n} dies")
class C:
    def __init__(self, t):
        del t
        events.append("after del")
def make(n):
    return C(Temp(n))
for i in range(8):
    make(i)
    print(i, events)
    events.clear()
"""


def test_d45_an_argument_lives_in_the_call_until_init_returns() -> None:
    """D-45 (Question 85): CPython's first run of a place holds a class call's argument until `__init__` returns, and from
    its second run `CALL_ALLOC_AND_ENTER_INIT` gives it to `__init__`'s frame, where `del t` ends it; a compiled call holds it
    at every run, the entry's hit as the generic call. Both sides are held, so neither changes without the register."""
    if shutil.which("g++") is None:
        return
    env = dict(os.environ, PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(D45, encoding="utf-8")
        ref = subprocess.run([sys.executable, "prog.py"], capture_output=True, text=True, check=False, env=env, cwd=tmp,
                             stdin=subprocess.DEVNULL)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, env=env, cwd=tmp,
                             stdin=subprocess.DEVNULL)
    held = [f"{i} ['after del', 'temp {i} dies']" for i in range(8)]
    assert ref.stdout.splitlines() == held[:1] + [f"{i} ['temp {i} dies', 'after del']" for i in range(1, 8)], ref
    assert (got.returncode, got.stdout.splitlines()) == (0, held), got
