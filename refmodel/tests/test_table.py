"""refmodel/table.py against the running CPython (3.15.2): after every operation of random programs on ordinary dicts, the table's
size and kind by ``__sizeof__``, the entries, and where an iterator goes on after the dict changed under it."""
from __future__ import annotations

import random
import sys
from collections.abc import Callable
from typing import Any

from refmodel.table import RefTable

BASE = {}.__sizeof__()


class Sub(str):
    """A str subclass's object: no exact str, equal to and hashed as its text."""
    __slots__ = ()


STRS = [f"k{i}" for i in range(40)]
OTHERS: list[Any] = [*range(8), None, (1, 2), 2.5, Sub("sub"), Sub("k1"), Sub("k7")]


def _keywords(**kw: int) -> dict[Any, Any]:
    return kw


def same(t: RefTable, d: dict[Any, Any], what: str) -> None:
    assert t.items() == list(d.items()), what
    assert [type(k) for k, _ in t.items()] == [type(k) for k in d], what
    assert t.sizeof() == d.__sizeof__() - BASE, (what, t.size, t.general, t.sizeof(), d.__sizeof__() - BASE)
    assert t.used == len(d) and sum(e is None for e in t.entries) == len(t.entries) - t.used, what


def walked(t: RefTable, d: dict[Any, Any], step: int, key: Any, new: Any) -> None:
    """A walk during which, at `step`, one key is deleted and another stored: dictiter_iternextkey on both."""
    theirs: list[Any] = []
    try:
        for k in d:
            theirs.append(k)
            if len(theirs) == step + 1 and key in d and new not in d:
                del d[key]
                d[new] = -1
    except RuntimeError as e:
        theirs.append(str(e))
    ours: list[Any] = []
    left, pos = t.used, 0
    while (found := t.next_(pos)) is not None:
        if left == 0:
            ours.append("dictionary keys changed during iteration")
            break
        pos, k, _ = found
        left -= 1
        ours.append(k)
        if len(ours) == step + 1 and t.find(key) >= 0 and t.find(new) < 0:
            t.delete(key)
            t.store(new, -1)
    assert ours == theirs, (step, key, new)


def program(rng: random.Random, strs: float) -> None:
    def key() -> Any:
        return rng.choice(STRS) if rng.random() < strs else rng.choice(OTHERS)

    def some(n: int) -> list[Any]:
        return [key() for _ in range(rng.randrange(n))]

    def made() -> tuple[RefTable, dict[Any, Any]]:
        pick = rng.randrange(6)
        if pick == 0:
            return RefTable(), {}
        if pick == 1:                            # a call's keywords: _PyDict_FromItems
            names = rng.sample(STRS, rng.randrange(20))
            return RefTable.from_items((k, 1) for k in names), _keywords(**dict.fromkeys(names, 1))
        if pick == 2:
            keys = some(16)
            text = "{" + ", ".join(f"K[{i}]: {i}" for i in range(len(keys))) + "}"
            return RefTable.from_items((k, i) for i, k in enumerate(keys)), eval(text, {"K": keys})  # noqa: S307  # a display
        keys = some(20)
        if pick == 3:
            return RefTable.from_keys(keys, 0), dict.fromkeys(keys, 0)
        if pick == 4:
            held = set(keys)
            return RefTable.from_keys(list(held), 0, of_set=True), dict.fromkeys(held, 0)
        t, d = RefTable(), {}
        for k in keys:
            t.store(k, 0)
            d[k] = 0
        for k in rng.sample(list(d), len(d) // 2):
            t.delete(k)
            del d[k]
        return RefTable.from_keys(t, 5), dict.fromkeys(d, 5)

    t, d = made()
    same(t, d, "made")
    for _ in range(40):
        pick = rng.random()
        k = key()
        if pick < 0.35:
            t.store(k, 1)
            d[k] = 1
            what = f"store {k!r}"
        elif pick < 0.55 and d:
            k = rng.choice(list(d))
            t.delete(k)
            del d[k]
            what = f"delete {k!r}"
        elif pick < 0.62 and d:
            assert t.popitem() == d.popitem()
            what = "popitem"
        elif pick < 0.70:
            assert t.setdefault(k, 2) == d.setdefault(k, 2)
            what = f"setdefault {k!r}"
        elif pick < 0.80:
            t2, d2 = made()
            t.update(t2)
            d.update(d2)
            what = "update"
        elif pick < 0.86:
            t, d = t.copy(), d.copy()
            what = "copy"
        elif pick < 0.89:
            t2, d2 = RefTable(), dict(d)         # dict(d): dict_merge into a new one
            t2.update(t)
            t, d = t2, d2
            what = "dict(d)"
        elif pick < 0.91:
            t.clear()
            d.clear()
            what = "clear"
        else:
            walked(t, d, rng.randrange(4), rng.choice(list(d)) if d else k, key())
            what = "walk"
        same(t, d, what)


def test_random_programs() -> None:
    for seed in range(600):
        program(random.Random(seed), (1.0, 0.95, 0.8, 0.3)[seed % 4])


def test_large_tables() -> None:
    for n in (100, 171, 172, 11_000, 44_000):
        t, d = RefTable(), {}
        for i in range(n):
            t.entries.append([i, 0])             # find is linear: the entries put in by hand, the sizes by the rule
            d[i] = 0
        t.used = n
        size = 8
        used = 0
        while True:                              # grown as store grows it: three times the entries at each full table
            room = (size << 1) // 3
            if n <= room:
                break
            used = room
            size = max(8, 1 << (used * 3 - 1).bit_length())
        t.size, t.general = size, True
        assert t.sizeof() == d.__sizeof__() - BASE, n


def test_a_split_table_ends() -> None:
    """An object's dict that ends sharing its class's keys: by a name too many, by a key that is no exact str, by popitem."""
    def shared(n: int) -> tuple[list[tuple[str, int]], dict[Any, Any]]:
        cls = type("C", (), {})
        x = cls()
        for i in range(n):
            setattr(x, f"a{i}", i)
        return [(f"a{i}", i) for i in range(n)], vars(x)

    ends: list[tuple[str, Callable[[list[tuple[str, int]]], RefTable], Callable[[dict[Any, Any]], None]]] = [
        ("int key", lambda items: _stored(RefTable.from_split(items, general=True), 5), lambda d: d.__setitem__(5, 5)),
        ("popitem", lambda items: _popped(RefTable.from_split(items, 64)), lambda d: (d.popitem(), None)[1]),
    ]
    for n in (1, 2, 5, 6, 10, 11, 21, 22, 28):
        for what, model, real in ends:
            items, d = shared(n)
            t = model(items)
            real(d)
            same(t, d, f"{what} of {n}")


def _stored(t: RefTable, key: Any) -> RefTable:
    t.store(key, key)
    return t


def _popped(t: RefTable) -> RefTable:
    t.popitem()
    return t


if __name__ == "__main__":
    if sys.version_info[:3] != (3, 15, 2):
        print("not the pinned CPython:", sys.version.split()[0])
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
