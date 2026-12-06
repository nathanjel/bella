"""object.__init__ with arguments, for the C types and a class over each, against CPython (D9, 2026-12-06).

`object_init` (Objects/typeobject.c) refuses arguments when the type's `__init__` is another's, or when its `tp_new` is
object's. The runtime answers the second from CPython's names table for each class of the MRO that is no class statement's
(`allocator_is_objects`: the type's flags and whether it has a `__new__`); D9 keeps that answer per class, by the name and
kind the table reads it under, and reads a class's own dict at each call as before. The rows call each type with arguments,
which runs `object_init` where the type keeps object's `__init__`, then `object.__init__` of an instance with an argument,
for the type and for a class over it, and for classes of the program's whose `__new__` comes and goes.

Run under pytest or directly: python3 -m pipeline.tests.test_object_init_of_c_types
"""
from __future__ import annotations

import shutil

from pipeline.tests.test_compiled import same

_HAVE_CXX = shutil.which("g++") is not None

ROWS = r'''
import collections, decimal, fractions, functools, io, itertools, operator, re, struct, sys, types, weakref

def show(label, f):
    try:
        r = f()
        print(label, "->", type(r).__name__)
    except Exception as e:
        print(label, "->", type(e).__name__, e)

MAKERS = [
    ("int", int, ("5",)), ("float", float, ("1.5",)), ("complex", complex, (1, 2)), ("bool", bool, (1,)), ("str", str, (5,)),
    ("bytes", bytes, (b"a",)), ("bytearray", bytearray, (b"a",)), ("tuple", tuple, ([1],)), ("list", list, ([1],)),
    ("dict", dict, ({},)), ("set", set, ([1],)), ("frozenset", frozenset, ([1],)), ("range", range, (3,)),
    ("slice", slice, (1, 2)), ("enumerate", enumerate, ([1],)), ("zip", zip, ([1], [2])), ("map", map, (str, [1])),
    ("filter", filter, (None, [1])), ("reversed", reversed, ([1],)), ("memoryview", memoryview, (b"a",)),
    ("property", property, (None,)), ("staticmethod", staticmethod, (len,)), ("classmethod", classmethod, (len,)),
    ("super", lambda *a: super(int, 1), ()), ("object", object, ()), ("type", type, (1,)),
    ("deque", collections.deque, ([1],)), ("defaultdict", collections.defaultdict, (list,)),
    ("OrderedDict", collections.OrderedDict, ()), ("partial", functools.partial, (len,)),
    ("count", itertools.count, (1,)), ("chain", itertools.chain, ([1],)), ("islice", itertools.islice, ([1], 1)),
    ("attrgetter", operator.attrgetter, ("x",)), ("itemgetter", operator.itemgetter, (0,)),
    ("Struct", struct.Struct, ("i",)), ("StringIO", io.StringIO, ("a",)),
    ("BytesIO", io.BytesIO, (b"a",)), ("SimpleNamespace", types.SimpleNamespace, ()), ("Decimal", decimal.Decimal, ("1",)),
    ("Fraction", fractions.Fraction, (1, 2)), ("Pattern", re.compile, ("a",)), ("ref", lambda *a: weakref.ref(show), ()),
]
for name, maker, args in MAKERS:
    show(name + " made", lambda: maker(*args))
    show(name + " object.__init__ with 1", lambda: object.__init__(maker(*args), 1))
    show(name + " object.__init__ with a keyword", lambda: object.__init__(maker(*args), x=1))
for name, maker, args in MAKERS:
    if not isinstance(maker, type):
        continue
    try:
        Over = type("Over" + name, (maker,), {})
    except TypeError as e:
        print(name, "is no base:", e)
        continue
    show(name + " class over it made", lambda: Over(*args))
    show(name + " class over it, object.__init__ with 1", lambda: object.__init__(Over(*args), 1))

class Plain:
    pass
class Assigned:
    pass
Assigned.__new__ = lambda cls, *a: object.__new__(cls)
class Deleted:
    def __new__(cls, *a):
        return object.__new__(cls)
del Deleted.__new__
class OverInt(int):
    pass
for _ in range(3):                               # the answer is the same at a later call, the memo made
    for cls in (Plain, Assigned, Deleted, OverInt):
        show(cls.__name__ + " called with 1", lambda: cls(1))
        show(cls.__name__ + " object.__init__ with 1", lambda: object.__init__(cls.__new__(cls) if cls is not OverInt else cls(1), 1))
Plain.__name__ = "int"                           # a program's class named after a C type is not that type
show("Plain named int, called with 1", lambda: Plain(1))
show("Plain named int, object.__init__ with 1", lambda: object.__init__(Plain(), 1))
'''


def test_object_init_of_c_types_and_classes_over_them() -> None:
    if not _HAVE_CXX:
        return
    same(ROWS)


if __name__ == "__main__":
    test_object_init_of_c_types_and_classes_over_them()
