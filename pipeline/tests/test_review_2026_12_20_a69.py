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

HOLDERS = '''
import functools
import io
import sys
import types
import weakref
from collections.abc import Callable
from typing import cast

class Plain(str):
    pass

class Stored(str):
    def __hash__(self) -> int:
        return str.__hash__(self)

    def __eq__(self, other: object) -> bool:
        print("eq", type(other).__name__)
        return isinstance(other, Plain)

class C: ...
class Error(ValueError): ...
class Int(int): ...
class Float(float): ...
class Str(str): ...
class Bytes(bytes): ...
class List(list[int]): ...
class Dict(dict[str, int]): ...
class Tuple(tuple[int, ...]): ...
class Set(set[int]): ...
class Text(io.StringIO): ...
class Slots:
    __slots__ = ("__dict__",)

def function() -> None: ...

class Methods:
    def bound(self) -> None: ...

    @staticmethod
    def static() -> None: ...

    @classmethod
    def of(cls) -> None: ...

@functools.lru_cache
def cached() -> None: ...

kept = C()

HOLDERS: dict[str, Callable[[], object]] = {
    "C": C, "Error": Error, "Int": Int, "Float": Float, "Str": Str, "Bytes": Bytes, "List": List, "Dict": Dict, "Tuple": Tuple, "Set": Set,
    "Text": Text, "Slots": Slots, "module": lambda: types.ModuleType("m"), "function": lambda: function,
    "namespace": types.SimpleNamespace, "partial": lambda: functools.partial(print), "error": ValueError,
    "bound": lambda: Methods().bound, "of": lambda: Methods.of, "static": lambda: Methods.__dict__["static"],
    "classmethod": lambda: Methods.__dict__["of"], "cached": lambda: cached, "proxy": lambda: weakref.proxy(kept),
}
WAYS: dict[str, Callable[[object, str], object]] = {
    "getattr": lambda x, n: getattr(x, n, 0), "hasattr": hasattr, "delattr": lambda x, n: delattr(x, n),
    "get": object.__getattribute__, "delete": object.__delattr__,
}
for holder in sys.argv[1].split(","):
    for way in sys.argv[2].split(","):
        x = HOLDERS[holder]()
        d = cast(dict[str, int], vars(x))
        d[Stored("q")] = 17
        try:
            print(holder, way, WAYS[way](x, Plain("q")), flush=True)
        except AttributeError:
            print(holder, way, "missing", flush=True)
        print(len(d), flush=True)
        d.clear()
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


def test_rl_1253_every_kind_of_object_matches_or_stops() -> None:
    """Each kind of object with a __dict__ and each way to ask by a name: CPython's output, or the stop by name before any of it."""
    if not _HAVE_CXX:
        return
    from pipeline.build import build
    holders = ["C", "Error", "Int", "Float", "Str", "Bytes", "List", "Dict", "Tuple", "Set", "Text", "Slots", "module", "function", "namespace",
               "partial", "error", "bound", "of", "static", "classmethod", "cached", "proxy"]
    ways = ["getattr", "hasattr", "delattr", "get", "delete"]
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(HOLDERS, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        exe = str(build(prog, "prog.py"))
        silent = []
        for holder in holders:
            asked = False
            for way in ways:
                ref = subprocess.run([sys.executable, str(prog), holder, way], capture_output=True, text=True, check=True, cwd=tmp, env=env)
                got = subprocess.run([exe, holder, way], capture_output=True, text=True, check=False, cwd=tmp, env=env)
                asked = asked or "eq Plain" in ref.stdout
                if not (got.returncode == 70 and "eq" not in got.stdout and "bella: not implemented" in got.stderr) and got.stdout != ref.stdout:
                    silent.append((holder, way, got.returncode, got.stdout, got.stderr[-200:]))
            assert asked, holder                                 # CPython hands the key's __eq__ the object given, by one way at least
    assert silent == []


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
