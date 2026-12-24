# clause: C-3-114
# spec: section 3 (D-08)
# status: P1
# source: Objects/abstract.c (PyObject_SetItem, PyObject_DelItem, PySequence_SetItem, PySequence_DelItem, PyNumber_InPlaceMultiply);
#         review A73, RL-1262 (the author: Question 96, point 3: A)
"""A store or deletion of an item that fails: on a type with a sequence table (tuple, str, bytes, set, range, dict views,
mappingproxy, a struct sequence, every class of the program's, and CPython's own heap types such as re.Pattern or partial) the
key is made an index first, so its __index__ runs and a key that does not fit is an IndexError, and a deletion says "doesn't";
on one without (int, float, None, a function, a type, an iterator) the TypeError comes at once. And `*=` on such a type tries
no other operand's repeat. A deque, whose item methods are its sequence table's, has the key made an index once."""
import collections
import functools
import itertools
import re
import sys
import types
from typing import NamedTuple, Protocol, cast


class Setter(Protocol):
    def __setitem__(self, k: object, v: object) -> None: ...


class Deleter(Protocol):
    def __delitem__(self, k: object) -> None: ...


class Repeater(Protocol):
    def __imul__(self, other: object) -> Repeater: ...


class Index:
    def __init__(self, n: int) -> None:
        self.n = n

    def __index__(self) -> int:
        print("  index", self.n, end="")
        return self.n


class Plain:
    pass


class OnlyGet:
    def __getitem__(self, k: object) -> int:
        return 0


class Pair(NamedTuple):
    x: int
    y: int


class Tup(tuple[int, ...]):
    pass


class Num(int):
    pass




def attempt(label: str, o: object, k: object, delete: bool) -> None:
    print(label, "del" if delete else "set", end="")
    try:
        if delete:
            del cast(Deleter, o)[k]
        else:
            cast(Setter, o)[k] = 1
    except Exception as e:
        print(" ", type(e).__name__, e.args)
    else:
        print("  ok")


objects: list[tuple[str, object]] = [
    ("tuple", (1, 2)), ("str", "ab"), ("bytes", b"ab"), ("set", {1}), ("frozenset", frozenset({1})), ("range", range(3)),
    ("keys", {1: 2}.keys()), ("values", {1: 2}.values()), ("items", {1: 2}.items()), ("plain", Plain()), ("only get", OnlyGet()),
    ("tuple subclass", Tup((1, 2))), ("namedtuple", Pair(1, 2)), ("int subclass", Num(3)), ("int", 5), ("float", 2.5), ("None", None),
    ("function", len), ("class", Plain), ("iterator", iter([1])), ("complex", 1j), ("bool", True), ("Ellipsis", ...),
    ("pattern", re.compile("a")), ("partial", functools.partial(len)), ("count", itertools.count()), ("deque", collections.deque([1, 2])),
    ("mappingproxy", types.MappingProxyType({1: 2})), ("flags", sys.flags), ("slice", slice(1)), ("object", object()), ("exception", Exception())]
keys: list[tuple[str, object]] = [("index", Index(1)), ("big", 2**63), ("small", -(2**63) - 1), ("True", True), ("str", "k"), ("float", 1.5)]
for label, o in objects:
    for key_label, k in keys:
        for delete in (False, True):
            attempt(f"{label} [{key_label}]", o, k, delete)
for label, o in objects:
    try:
        r = cast(Repeater, o)
        r *= [1]
        print(label, "*= [1]", type(r).__name__)
    except Exception as e:
        print(label, "*= [1]", type(e).__name__, e.args)
# a type whose item slot is its sequence table's (deque): the key is made an index once, and that index is what the slot gets
dq = collections.deque([1, 2, 3])
print(dq[Index(-1)])
dq[Index(-1)] = 9
print(list(dq))
del dq[Index(-1)]
print(list(dq))
for k in (5, -9, 2**63):
    for delete in (False, True):
        attempt(f"deque [{k}]", dq, k, delete)
    try:
        print(dq[k])
    except Exception as e:
        print("deque get", k, type(e).__name__, e.args)
