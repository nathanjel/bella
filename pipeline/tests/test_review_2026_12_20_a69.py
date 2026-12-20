"""Review A69 (codex gpt-6.3-astra, high effort, on df5eaa5): a pop whose key's hash empties the dict (RL-1251), a popitem of an
ordinary dict during a lookup in it (RL-1252), and an attribute's name of a str subclass beside a key of the program's own class
(RL-1253). The first two programs are the reviewer's reductions."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

SHORT = '''
from typing import cast

class C:
    pass

calls: list[str] = []
d: dict[object, int] = {}
mode = 0

class Q(str):
    def __hash__(self) -> int:
        calls.append("H")
        if mode == 0:
            d.clear()
        if mode == 1:
            del d["live"]
        return str.__hash__(self)

    def __eq__(self, other: object) -> bool:
        calls.append("E")
        if mode < 2:
            raise ValueError("unexpected comparison")
        if calls.count("E") == 1:
            d.popitem()
            return True
        return False

seed = C()
setattr(seed, "wanted", 1)
setattr(seed, "live", 2)
for mode in range(5):
    x = C()
    d = cast(dict[object, int], vars(x))
    if mode == 3:
        d = {}
    if mode == 4:
        d[0] = 4
    if mode >= 2:
        d["wanted"] = 7
    d["live"] = 2
    calls.clear()
    try:
        if mode < 2:
            print(mode, d.pop(Q("wanted"), 99), calls)
        else:
            print(mode, d.get(Q("wanted"), 99), calls)
    except ValueError as err:
        print(mode, str(err), calls)
'''

NAME = '''
from typing import cast

class C:
    pass

class Plain(str):
    pass

class Stored(str):
    def __hash__(self) -> int:
        return str.__hash__(self)

    def __eq__(self, other: object) -> bool:
        print("eq", type(other).__name__)
        return isinstance(other, Plain)

x = C()
d = cast(dict[str, int], vars(x))
d[Stored("q")] = 17
p = Plain("q")
print(d.get(p))
print(hasattr(x, p))
print(getattr(x, p, 0))
try:
    delattr(x, p)
except AttributeError:
    print("missing")
print(len(d))
'''

BUILT_IN_EQ = '''
import enum
from typing import cast

class C:
    pass

class Name(str):
    pass

class Other(str):
    pass

class Hashed:
    def __hash__(self) -> int:
        return hash("q")

class Member(enum.Enum):
    q = 1

class Text(enum.StrEnum):
    q = "q"

class Pair(tuple[int, ...]):
    def __hash__(self) -> int:
        return hash("q")

same = Name("q")
keys: list[object] = [same, Name("q"), Other("q"), Hashed(), Member.q, Text.q, Pair((1, 2)), "q"]
for first in keys:
    for second in keys:
        x = C()
        d = cast(dict[object, int], vars(x))
        d[first] = 17
        d[second] = 18
        row: list[object] = [type(first).__name__, type(second).__name__, len(d), d.get(same), hasattr(x, same), getattr(x, same, 0)]
        try:
            row.append(object.__getattribute__(x, same))
        except AttributeError:
            row.append("missing")
        try:
            delattr(x, same)
            row.append("gone")
        except AttributeError:
            row.append("missing")
        print(*row, len(d), [type(k).__name__ for k in d])
'''


def _both(source: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp, env=env)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, cwd=tmp, env=env)
    return ref, got


def test_rl_1251_1252_a_lookup_the_program_changes_the_dict_under() -> None:
    if not _HAVE_CXX:
        return
    ref, got = _both(SHORT)
    assert (got.returncode, got.stdout, got.stderr) == (0, ref.stdout, "")
    assert ref.stdout.splitlines()[0] == "0 99 ['H']" and ref.stdout.splitlines()[3] == "3 7 ['H', 'E']"


def test_rl_1253_a_name_beside_a_key_of_the_programs_class_stops() -> None:
    if not _HAVE_CXX:
        return
    ref, got = _both(NAME)
    assert ref.stdout.splitlines()[:4] == ["eq Plain", "17", "eq Plain", "True"]
    assert got.returncode == 70 and got.stdout.splitlines() == ["eq Plain", "17"]
    assert "not implemented: an attribute name of a subclass of str, on an object whose __dict__ has a key" in got.stderr


def test_rl_1253_a_key_with_a_built_in_types_eq_does_not_stop() -> None:
    if not _HAVE_CXX:
        return
    ref, got = _both(BUILT_IN_EQ)
    assert (got.returncode, got.stdout, got.stderr) == (0, ref.stdout, "")
    assert len(ref.stdout.splitlines()) == 64


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
