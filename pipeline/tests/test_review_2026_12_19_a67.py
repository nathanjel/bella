"""Review A67 (codex gpt-6.3-astra, high effort, on the plan and draft of one-block instances, Question 94's A): the order of an
object's attributes where C-9-18's rows do not reach. The programs of WIDE and LAYOUT are the reviewer's.

* SWEEP (RL-1244): a deletion that finds nothing, at an object whose dict was asked for, as its class's shared names fill up;
* WIDE: an object of 65,535 cells and one of 65,537, either side of what a place in an instance's block can number;
* LAYOUT: a slot a class declares again beside promoted names, and 61 promoted names of three classes, more than a class shares."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

SWEEP = '''
from collections.abc import Callable

log: list[str] = []


class V:
    def __init__(self, n: str) -> None:
        self.n = n

    def __del__(self) -> None:
        log.append(self.n)


class Small:
    a: V
    z: V

    def put(self) -> None: ...


def own() -> type[Small]:
    class Own(Small):                                # its shared names start with its methods' own: a, then z
        def put(self) -> None:
            self.z = V("z")
            self.a = V("a")

    return Own


def attempt(o: Small, name: str) -> None:
    try:
        delattr(o, name)
    except AttributeError:
        pass


def nothing(o: Small) -> None:
    pass


def expose(o: Small) -> None:
    vars(o)


def fail(o: Small) -> None:
    attempt(o, "absent")


def many(o: Small) -> None:
    for i in range(30):
        attempt(o, f"absent{i}")


def by_dict(o: Small) -> None:
    vars(o).pop("absent", None)


def store(o: Small) -> None:
    setattr(o, "new", V("new"))


def gone(o: Small) -> None:
    if hasattr(o, "z"):
        del o.z


def back(o: Small) -> None:
    o.z = V("z2")


ACTS: tuple[Callable[[Small], None], ...] = (nothing, expose, fail, many, by_dict, store, gone, back)
for width in (0, 26, 27, 28, 30):
    for first in ACTS:
        row = []
        for second in ACTS:
            for third in (nothing, fail, store):
                kind = own()
                seed: Small = kind()
                for i in range(width):
                    setattr(seed, f"w{i}", i)
                o: Small = kind()
                o.put()
                first(o)
                second(o)
                third(o)
                log.clear()
                del o
                row.append(",".join(log))
                log.clear()
        print(width, first.__name__, *row)
'''

WIDE = '''
class Fields:
    def write(self) -> None:
        self.z = 1
        self.a = 2
        self.m = 3

def wide(slots: int) -> None:
    names = tuple(f's{i:05}' for i in range(slots))
    cls: type[Fields] = type('Wide', (Fields,), {'__slots__': names})
    for mode in range(3):
        x = cls()
        setattr(x, names[0], -2)
        setattr(x, names[-1], -1)
        x.write()
        del x.z
        x.z = 10
        if mode:
            setattr(x, 'other', 11)
            del x.a
            x.a = 12
        if mode == 2:
            del x.__dict__
            x.write()
        print(slots, mode, getattr(x, names[0]), getattr(x, names[-1]), list(vars(x).items()))
        del x

wide(65532)
wide(65534)
'''

_LAYOUT_HEAD = '''
class Trace:
    def __init__(self, label: str) -> None:
        self.label = label
    def __del__(self) -> None:
        print('drop', self.label)

class Parent:
    s: Trace
    __slots__ = ('s', '__dict__')
    def populate(self) -> None:
        self.a = Trace('a')
        self.z = Trace('z')

class Again(Parent):
    __slots__ = ('s', 'u')
    def other(self) -> None:
        self.m = Trace('m')
        self.u = Trace('u')

def slots(show: bool) -> None:
    p = Again()
    p.populate()
    p.other()
    setattr(p, 'extra', Trace('extra'))
    p.s = Trace('front')
    desc = vars(Parent)['s']
    desc.__set__(p, Trace('back'))
    print('slots', desc.__get__(p).label, p.s.label)
    del p.z
    p.z = Trace('last')
    if show:
        print('visible', list(vars(p)))
    del p
    print('end')

slots(False)
slots(True)


'''
_LAYOUT_TAIL = '''

class Final(Set60):
    def short(self) -> None:
        self.tail = Trace('tail')

def many(expose: bool, mixed: bool, all_keys: bool) -> None:
    print('inherited', expose, mixed, all_keys)
    cls: type[Final] = type('Fresh', (Final,), {})
    x = cls()
    x.k59 = Trace('59first')
    x.k0 = Trace('0first')
    x.short()
    if mixed:
        setattr(x, 'outside', Trace('outside'))
    del x.k0
    x.k0 = Trace('0again')
    if all_keys:
        x.fill30()
        x.fill60()
    if expose:
        print('visible', list(vars(x)))
    del x
    print('end')

for flag in (False, True):
    for extra in (False, True):
        for full in (False, True):
            many(flag, extra, full)
'''


def _fill(cls: str, base: str, method: str, names: range) -> str:
    return "\n".join([f"class {cls}({base}):", f"    def {method}(self) -> None:", *(f"        self.k{i} = Trace('{i}')" for i in names), ""])


LAYOUT = (_LAYOUT_HEAD + _fill("Set30", "object", "fill30", range(30)) + "\n\n" + _fill("Set60", "Set30", "fill60", range(30, 60))
          + _LAYOUT_TAIL)


def _same(source: str) -> str:
    """The program's output, the same compiled as under CPython."""
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp, env=env)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=True, cwd=tmp, env=env)
    assert (got.stdout, got.stderr) == (ref.stdout, ref.stderr)
    return ref.stdout


def test_rl_1244_a_deletion_that_finds_nothing_leaves_the_order() -> None:
    if not _HAVE_CXX:
        return
    rows = _same(SWEEP).splitlines()
    seen = {x for r in rows for x in r.split(" ")[2:]}
    # the keys' order and the insertion order both occur; "z,a" alone was the defect's (25 of the 40 rows differed)
    assert len(rows) == 40 and {"a,z", "a,z,new", "z,a,new", "z2,a,new"} <= seen and "z,a" not in seen


def test_an_object_of_more_cells_than_a_place_numbers() -> None:
    if not _HAVE_CXX:
        return
    out = _same(WIDE)
    assert out.startswith("65532 0 -2 -1 [('a', 2), ('m', 3), ('z', 10)]") and "65534 1 -2 -1 [('m', 3), ('z', 10), ('other', 11), ('a', 12)]" in out


def test_a_slot_declared_again_and_more_inherited_names_than_a_class_shares() -> None:
    if not _HAVE_CXX:
        return
    assert "slots back front" in _same(LAYOUT)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
