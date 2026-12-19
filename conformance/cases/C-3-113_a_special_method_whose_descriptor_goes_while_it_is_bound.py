# clause: C-3-113
# spec: section 3
# status: P1
# source: Objects/typeobject.c (lookup_maybe_method, vectorcall_method, slot_tp_call, slot_tp_finalize, slot_tp_descr_get, slot_tp_getattr_hook, _PyObject_LookupSpecial); Objects/dictobject.c (dict_subscript); Objects/abstract.c (object_isinstance)
"""A special method supplied by a descriptor whose `__get__` takes it off the class: what it was bound to is called after the
descriptor is let go of, for every special method the interpreter looks up on the type; `__getattr__`, whose lookup holds it
through the call, and `__get__`, which is called as it is and never bound, are the two exceptions (review A66, RL-1242).
"""
import gc
import math
import operator
import os
from collections.abc import Callable
from typing import Protocol


class Made(Protocol):
    def __call__(self, *args: object) -> object: ...


class Binder:
    def __init__(self, name: str, answer: object) -> None:
        self.name = name
        self.answer = answer

    def __get__(self, obj: object, owner: type[object]) -> Made:
        name, answer = self.name, self.answer
        for c in owner.__mro__:
            if c.__dict__.get(name) is self:
                delattr(c, name)
        print("  bound", name)

        def called(*args: object) -> object:
            print("  called", name, len(args))
            return answer

        return called

    def __del__(self) -> None:
        print("  descriptor gone", self.name)


def give(kind: type, name: str, answer: object) -> None:
    setattr(kind, name, Binder(name, answer))


class Iter:
    def __iter__(self) -> Iter:
        return self

    def __next__(self) -> int:
        raise StopIteration


def row(name: str, answer: object, use: Callable[[object], object], **others: object) -> None:
    print(name)
    holder = type("Holder", (), {"__slots__": (), **others})
    give(holder, name, answer)
    obj = holder()
    try:
        use(obj)
        print("  done")
    except Exception as e:
        print("  raised", type(e).__name__)


def use_with(o: object) -> None:
    with o:  # type: ignore[attr-defined]
        print("  body")


def use_for(o: object) -> None:
    for _ in o:  # type: ignore[attr-defined]
        pass


def use_item(o: object) -> object:
    return o[1]  # type: ignore[index]


def use_setitem(o: object) -> None:
    o[1] = 2  # type: ignore[index]


def use_delitem(o: object) -> None:
    del o[1]  # type: ignore[attr-defined]


def use_add(o: object) -> object:
    return o + 1  # type: ignore[operator]


def use_radd(o: object) -> object:
    return 1 + o  # type: ignore[operator]


def use_iadd(o: object) -> None:
    o += 1  # type: ignore[operator]


def use_neg(o: object) -> object:
    return -o  # type: ignore[operator]


def use_call(o: object) -> object:
    return o(1)  # type: ignore[operator]


def use_method(o: object) -> object:
    return o.plain(1)  # type: ignore[attr-defined]


def use_lt(o: object) -> object:
    return o < 1  # type: ignore[operator]


def use_in(o: object) -> object:
    return 1 in o  # type: ignore[operator]


def use_next(o: object) -> object:
    return next(o)  # type: ignore[call-overload]


def use_getattr(o: object) -> object:
    return o.missing  # type: ignore[attr-defined]


def use_setattr(o: object) -> None:
    o.x = 1  # type: ignore[attr-defined]


def use_delattr(o: object) -> None:
    del o.x  # type: ignore[attr-defined]


row("plain", 1, use_method)
row("__len__", 3, len)  # type: ignore[arg-type]
row("__bool__", True, bool)
row("__repr__", "r", repr)
row("__str__", "s", str)
row("__hash__", 5, hash)
row("__eq__", True, lambda o: o == 1)
row("__lt__", True, use_lt)
row("__contains__", True, use_in)
row("__iter__", Iter(), use_for)
row("__next__", 4, use_next)
row("__getitem__", 4, use_item)
row("__setitem__", None, use_setitem)
row("__delitem__", None, use_delitem)
row("__add__", 4, use_add)
row("__radd__", 4, use_radd)
row("__iadd__", 4, use_iadd)
row("__neg__", 4, use_neg)
row("__call__", 4, use_call)
row("__int__", 4, int)  # type: ignore[arg-type]
row("__float__", 4.0, float)  # type: ignore[arg-type]
row("__index__", 4, lambda o: [0, 1, 2, 3, 4][o])  # type: ignore[call-overload]
row("__format__", "f", lambda o: format(o, "x"))
row("__bytes__", b"b", bytes)  # type: ignore[arg-type]
row("__getattr__", 4, use_getattr)
row("__setattr__", None, use_setattr)
row("__delattr__", None, use_delattr)
row("__reversed__", 4, reversed)  # type: ignore[arg-type]
row("__enter__", 4, use_with, __exit__=lambda s, *e: None)
row("__round__", 4, round)  # type: ignore[arg-type]
row("__abs__", 4, abs)  # type: ignore[arg-type]
row("__dir__", ["a"], dir)


def finaliser() -> None:
    print("__del__")
    holder = type("Holder", (), {"__slots__": ()})
    give(holder, "__del__", None)
    obj = holder()
    del obj
    print("  done")


finaliser()


# ---- the same at places the rows above do not reach ----
class Meta(type):
    pass


class Lookup(dict[str, int]):
    pass


class Data:
    pass


def meta_row(name: str, answer: object, use: Callable[[type], object]) -> None:
    print("metaclass", name)
    meta = type("M", (Meta,), {})
    made: type = meta("Made", (), {})
    give(meta, name, answer)
    try:
        use(made)
        print("  done")
    except Exception as e:
        print("  raised", type(e).__name__)


def data_row(name: str, use: Callable[[object], object]) -> None:
    print("descriptor", name)
    kind = type("D", (), {"__get__": lambda s, o, t: 7, "__set__": lambda s, o, v: None, "__delete__": lambda s, o: None})
    owner = type("Owner", (), {"x": kind()})
    obj = owner()
    give(kind, name, 8)
    try:
        use(obj)
        print("  done")
    except Exception as e:
        print("  raised", type(e).__name__)
    del kind, owner, obj
    gc.collect()                                 # one called as it is stays on its class: gone with it


def missing() -> None:
    print("__missing__")
    kind = type("Lost", (Lookup,), {})
    table = kind()
    give(kind, "__missing__", 5)
    print("  got", table["no"])


def in_a_cycle() -> None:
    print("__del__ of a ring")
    kind = type("Ringed", (), {})
    a, b = kind(), kind()
    a.next, b.next = b, a
    give(kind, "__del__", None)
    del a, b
    gc.collect()
    print("  done")


def subclassed() -> None:
    print("__init_subclass__")
    base = type("Base", (), {})
    give(base, "__init_subclass__", None)
    type("Sub", (base,), {})
    print("  done")


def named() -> None:
    print("__set_name__")
    kind = type("Named", (), {})
    give(kind, "__set_name__", None)
    type("Holds", (), {"a": kind()})
    print("  done")


meta_row("__call__", 4, lambda c: c())
meta_row("__len__", 4, len)  # type: ignore[arg-type]
meta_row("__instancecheck__", True, lambda c: isinstance(1, c))
meta_row("__subclasscheck__", True, lambda c: issubclass(int, c))
data_row("__set__", use_setattr)
data_row("__delete__", use_delattr)
data_row("__get__", lambda o: o.x)  # type: ignore[attr-defined]
missing()
in_a_cycle()
subclassed()
named()
row("__init__", None, lambda o: type(o)())
row("__new__", 3, lambda o: type(o)())
row("__class_getitem__", 3, lambda o: type(o)[1])  # type: ignore[index]
row("__length_hint__", 3, operator.length_hint)
row("__fspath__", "p", os.fspath)  # type: ignore[arg-type]
row("__divmod__", (3, 0), lambda o: divmod(o, 1))  # type: ignore[operator]
row("__pow__", 3, lambda o: pow(o, 1, 5))  # type: ignore[call-overload]
row("__matmul__", 3, lambda o: o @ 1)  # type: ignore[operator]
row("__invert__", 3, lambda o: ~o)  # type: ignore[operator]
row("__complex__", 1j, complex)  # type: ignore[arg-type]
row("__floor__", 3, math.floor)  # type: ignore[arg-type]
row("__ne__", True, lambda o: o != 1)
row("__index__", 1, lambda o: [0, 1, 2][o:])  # type: ignore[index]
row("__exit__", None, use_with, __enter__=lambda s: s)
row("__hash__", 5, lambda o: {o: 1})
row("__eq__", True, lambda o: [1].index(o))  # type: ignore[arg-type]
row("__str__", "s", lambda o: f"{o}")
