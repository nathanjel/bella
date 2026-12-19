"""Review A68 (codex gpt-6.3-astra, high effort, on one-block instances as committed, ae9daf5) found two walks of an instance's
`__dict__` that see another order than CPython's when the program's code runs at a step (RL-1245, RL-1246). The class swept: every
walk of a dict that can run the program's code, at each of its first three steps each of seven changes of the dict that keep its
size, on an object's own dict, its copy, the dict of an object that is gone, one with an attribute stored again, and an ordinary
one. The sweep found two more of the class: a name made at run time (RL-1247) and a str subclass's object as a key (RL-1248);
and, of an ordinary dict, another sight of D-48's difference (RL-1249)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

WALKS = '''
# every walk of an instance's dict that can run the program's code at a step, the dict changed at that step with its size kept
import json
from collections.abc import Callable
from typing import cast

NAMES = ["a", "b", "z"]
trace: list[str] = []
turn = 0
at = -1
change: Callable[[], None] | None = None


def tick(who: object) -> None:
    global turn
    trace.append(str(who))
    turn += 1
    if change is not None and turn == at + 1:
        change()


class V:
    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        tick("r" + self.name)
        return self.name

    def __eq__(self, other: object) -> bool:
        tick("e" + self.name)
        return True

    def __hash__(self) -> int:
        tick("h" + self.name)
        return 7


class Key:
    def __init__(self, name: str) -> None:
        self.name = name

    def __hash__(self) -> int:
        return hash(self.name)

    def __eq__(self, other: object) -> bool:
        tick("k" + self.name)
        return self.name == (other.name if isinstance(other, Key) else other)


class Bye:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        tick("d" + self.name)


class Holder:
    def __init__(self, names: list[str]) -> None:
        for n in names:
            setattr(self, n, V(n))


class Fails(Exception):
    def __setattr__(self, name: str, value: object) -> None:
        tick("s" + name)


D = dict[str, object]


def w_keys(d: D) -> object:
    for k in d:
        tick(k)
    return None


def w_values(d: D) -> object:
    for v in d.values():
        tick(v.name if isinstance(v, V) else v)
    return None


def w_items(d: D) -> object:
    for k, _v in d.items():
        tick(k)
    return None


def w_rkeys(d: D) -> object:
    for k in reversed(d):
        tick(k)
    return None


def w_ritems(d: D) -> object:
    for k, _v in reversed(d.items()):
        tick(k)
    return None


def w_rvalues(d: D) -> object:
    for v in reversed(d.values()):
        tick(v.name if isinstance(v, V) else v)
    return None


def w_map(d: D) -> object:
    return len(list(map(tick, d)))


def w_repr(d: D) -> object:
    return repr(d)


def w_equal(d: D) -> object:
    return d == {"z": 1, "b": 2, "a": 3}


def w_equal_right(d: D) -> object:
    return {"z": 1, "b": 2, "a": 3} == d


def w_unequal(d: D) -> object:
    return d != {"a": 1, "z": 2, "b": 3}


def w_update(d: D) -> object:
    into: D = {n: Bye(n) for n in NAMES}
    into.update(d)
    return list(into)


def w_ior(d: D) -> object:
    into: D = {n: Bye(n) for n in ["q", "z", "a", "b"]}
    into |= d
    return list(into)


def w_json(d: D) -> object:
    def default(v: object) -> str:
        tick("j")
        return v.name if isinstance(v, V) else "?"
    return json.dumps(d, default=default)


def w_set_xor(d: D) -> object:
    s: set[object] = {Key(n) for n in ["b", "a", "z"]}
    s.symmetric_difference_update(d)
    return len(s)


def w_set_update(d: D) -> object:
    s: set[object] = {Key(n) for n in ["b", "a", "z"]}
    s.update(d)
    return len(s)


def w_set_minus(d: D) -> object:
    s: set[object] = {Key(n) for n in ["b"]}
    s.difference_update(d)
    return len(s)


def w_items_xor(d: D) -> object:
    other: D = {"b": 1, "a": 2, "z": 3}
    return len(d.items() ^ other.items())


def w_items_xor_right(d: D) -> object:
    other: D = {"b": 1, "a": 2, "z": 3}
    return len(other.items() ^ d.items())


def w_items_equal(d: D) -> object:
    other: D = {"b": 1, "a": 2, "z": 3}
    return d.items() == other.items()


def w_setstate(d: D) -> object:
    Fails().__setstate__(d)
    return None


class Sly(str):
    def __eq__(self, other: object) -> bool:
        tick("y" + str(self))
        return str(self) == other

    def __hash__(self) -> int:
        return str.__hash__(self)


def w_get(d: D) -> object:
    return [(v.name if isinstance(v, V) else v) for v in (d.get(Sly("b")), d.get(Sly("z")), d.get(Sly("a")))]


def w_in(d: D) -> object:
    return [Sly("b") in d, Sly("z") in d, Sly("a") in d]


WALKS: list[Callable[[D], object]] = [
    w_keys, w_values, w_items, w_rkeys, w_ritems, w_rvalues, w_map, w_repr, w_equal, w_equal_right, w_unequal, w_update, w_ior, w_json,
    w_set_xor, w_set_update, w_set_minus, w_items_xor, w_items_xor_right, w_items_equal, w_setstate, w_get, w_in]


def c_again(d: D, name: str) -> None:
    if name in d:
        del d[name]
        d[name] = 1


def c_other(d: D, name: str) -> None:
    if d.pop(name, None) is not None:
        d["late"] = 2


def c_two(d: D, name: str) -> None:
    for n in [name, "b"]:
        if n in d:
            del d[n]
    for n in [name, "b", "m"]:
        if len(d) < 3:
            d[n] = 3


def c_plain(d: D, name: str) -> None:
    if name in d:
        del d[name]
        cast(dict[object, object], d)[5] = 4


def c_replace(d: D, name: str) -> None:
    d[name] = 5


def c_made(d: D, name: str) -> None:
    if d.pop(name, None) is not None:
        d["".join(["la", "te"])] = 2


def c_made_again(d: D, name: str) -> None:
    if name in d:
        del d[name]
        d["".join([name, ""])] = 1


CHANGES: list[Callable[[D, str], None]] = [c_again, c_other, c_two, c_plain, c_replace, c_made, c_made_again]


def row(walk: Callable[[D], object], how: Callable[[D, str], None] | None, step: int, name: str, state: str) -> str:
    global turn, at, change
    order = Holder(list(NAMES))          # the class's keys' order: a, b, z
    x = Holder(["z", "b", "a"])
    d: D = vars(x)
    if state == "copy":
        d = d.copy()
    elif state == "left":
        del x
    elif state == "plain":
        d = {"z": V("z"), "b": V("b"), "a": V("a")}
    elif state == "holed":
        del d["b"]
        d["b"] = V("b")
    del order
    trace.clear()
    turn, at = 0, step

    def act() -> None:
        assert how is not None
        how(d, name)

    change = act if how is not None else None
    try:
        out = str(walk(d))
    except (RuntimeError, TypeError) as e:
        out = type(e).__name__
    change = None
    seen = " ".join(trace)
    return f"{seen} | {out} | {' '.join(map(str, d))}"


def main() -> None:
    for walk in WALKS:
        for state in ["own", "copy", "left", "holed", "plain"]:
            print(walk.__name__, state, row(walk, None, 0, "a", state))
            for how in CHANGES:
                for step in range(3):
                    for name in NAMES:
                        print(walk.__name__, state, how.__name__, step, name, row(walk, how, step, name, state))


main()
'''


def test_every_walk_of_an_instances_dict_changed_at_a_step() -> None:
    if not _HAVE_CXX:
        return
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(WALKS, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp, env=env)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=True, cwd=tmp, env=env)
    theirs, ours = ref.stdout.splitlines(), got.stdout.splitlines()
    assert len(theirs) == len(ours) == 7_360
    differ = [a.split()[:3] for a, b in zip(theirs, ours, strict=True) if a != b]
    # all that is left is D-48's: an ordinary dict of exact strs is rebuilt, its deleted entries' places with it, when it gets its
    # first other key (RL-1203, RL-1249); compiled keeps the places
    assert [d for d in differ if d[1:] != ["plain", "c_plain"]][:10] == [] and len(differ) == 111
    assert (got.stderr, ref.stderr) == ("", "")
    # the sweep reaches what it is for: a walk that skips an entry, one that ends early, one whose keys changed under it
    assert "w_keys own c_again 0 z z a z | None | b a z" in theirs
    assert any(" RuntimeError " in row for row in theirs if row.startswith("w_keys plain"))


if __name__ == "__main__":
    test_every_walk_of_an_instances_dict_changed_at_a_step()
    print("ok")
