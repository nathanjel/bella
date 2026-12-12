"""D-49 (Question 88, the author's A, 2026-12-12; spec v0.93): a class whose metaclass's `mro()` lists a class that cannot be
reached from it by following `__bases__`, and special methods set on that class after the class is made. Attribute lookup sees
them on both sides; CPython's operations that go through the class's slots (`len()`, `+`, `repr()`, the class's call) do not,
since its slot updates go down the subclasses only, while a compiled program finds the methods by name. The row holds both
sides, so neither changes without the register."""
from __future__ import annotations

from pipeline.tests.test_typed_methods import _both
from pipeline.tests.test_typed_slice import _HAVE_CXX

PROBE = '''
import operator
from collections.abc import Callable, Sized
from typing import cast


class A:
    pass


class B:
    pass


class Meta(type):
    def mro(cls) -> list[type]:
        return [cls, B, A, object]


class R5(metaclass=Meta):
    pass


def length(self: object) -> int:
    return 3


def added(self: object, other: object) -> str:
    return "added"


def shown(self: object) -> str:
    return "B's repr"


def init(self: object, v: int) -> None:
    print("init", v)


r = R5()
setattr(B, "__len__", length)
setattr(B, "__add__", added)
setattr(B, "__repr__", shown)
print(getattr(r, "__len__")(), getattr(r, "__add__")(1))
rows: list[tuple[str, Callable[[], object]]] = [
    ("len", lambda: len(cast(Sized, r))), ("add", lambda: operator.add(r, 1)), ("repr", lambda: repr(r)[:9])]
for name, f in rows:
    try:
        print(name, f())
    except TypeError:
        print(name, "TypeError")
setattr(B, "__init__", init)
try:
    R5(54)  # type: ignore[call-arg]
    print("made")
except TypeError:
    print("init TypeError")
'''


def test_d49_special_methods_on_a_class_a_metaclass_mro_lists() -> None:
    if not _HAVE_CXX:
        return
    ref, got, _ = _both(PROBE)
    assert ref.stdout == "3 added\nlen TypeError\nadd TypeError\nrepr <__main__\ninit TypeError\n", ref
    assert got.stdout == "3 added\nlen 3\nadd added\nrepr B's repr\ninit 54\nmade\n", got
