# clause: C-3-107
# spec: section 3
# status: P1
# source: Objects/object.c (_PyObject_GetMethod); Python/bytecodes.c (LOAD_ATTR, LOAD_ATTR_METHOD_NO_DICT, CALL_METHOD_DESCRIPTOR_O, CALL_LIST_APPEND); Objects/descrobject.c (method_get, classmethod_get); Objects/listobject.c (list_dealloc)
"""A method called on an object of a built-in type (a list, a dict, a str, a tuple, a set), at one place, run several
times: the class's method is called with the object first, the object and the arguments are let go of as CPython's call
lets them go, and a temporary receiver dies after the call with what it holds. A name that is no method of the type (a
class method, a static method, `__hash__` set to None, `__class__`, a name the type lacks) gives what a plain read gives;
a slot wrapper is called as a method; an immediate int is a receiver too. One place meets receivers of several types, and
a method taken as an attribute is a bound method. Each row prints what was returned and what died, in order."""
from __future__ import annotations

from typing import Protocol

events: list[str] = []


class Tracked:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        events.append(f"{self.label} dies")


def logged(label: str, value: object) -> None:
    print(f"{label}: {value!r} {events}")
    events.clear()


# a list's append at one place: the argument goes into the list, nothing dies until the list does
def append_to(parts: list[Tracked], i: int) -> None:
    parts.append(Tracked(f"item {i}"))


parts: list[Tracked] = []
for i in range(4):
    append_to(parts, i)
    logged(f"append {i}", len(parts))
del parts
logged("the list let go of", None)


# a temporary receiver: the list dies after the call, its items last to first
def held(label: str) -> list[Tracked]:
    return [Tracked(f"{label} held 0"), Tracked(f"{label} held 1")]


def append_to_temporary(i: int) -> None:
    held(f"run {i}").append(Tracked(f"run {i} argument"))
    events.append(f"run {i} after the call")


for i in range(3):
    append_to_temporary(i)
    logged(f"temporary {i}", None)


# a dict's get, a str's methods, a tuple's count, a set's add, each at its place
def lookups(d: dict[str, int], s: str, t: tuple[int, ...], st: set[int], i: int) -> list[object]:
    st.add(i)
    return [d.get("a", -1), d.get(str(i), -1), s.upper(), s.split("-"), t.count(i), len(st), s.startswith("x")]


for i in range(3):
    logged(f"lookups {i}", lookups({"a": 1, "1": 2}, "x-y-" + str(i), (0, 1, 1, 2), {9}, i))


# names that are no method of the type: what a plain read gives
def not_methods(d: dict[str, int], s: str, lst: list[int]) -> list[object]:
    out: list[object] = [sorted(d.fromkeys(["b", "a"], 0).items()), s.maketrans("a", "b"), type(lst.__class__).__name__,
                         lst.__class__.__name__]
    try:
        lst.__hash__()  # type: ignore[misc]
    except TypeError as e:
        out.append(type(e).__name__)
    try:
        lst.no_such_method()  # type: ignore[attr-defined]
    except AttributeError as e:
        out += [e.name, type(e.obj).__name__]
    return out


for i in range(3):
    logged(f"not methods {i}", not_methods({"z": 1}, "abc", [i]))


# slot wrappers called as methods, and an immediate int as the receiver
def wrappers(lst: list[int], s: str, n: int) -> list[object]:
    return [lst.__len__(), s.__add__("!"), lst.__contains__(n), n.bit_length(), n.to_bytes(2, "big", signed=True), (n - 9).__abs__()]


for i in range(3):
    logged(f"wrappers {i}", wrappers([1, 2, i], "s", i + 5))


# one place, receivers of several types
class Counts(Protocol):
    def count(self, value: str, /) -> int: ...


class Own:
    def count(self, value: str, /) -> int:
        events.append(f"Own.count {value}")
        return 42


class Sub(list[str]):
    pass


def count_in(x: Counts, v: str) -> int:
    return x.count(v)


for x in (["a", "b", "a"], ("a", "a"), "banana", Own(), Sub(["a"]), ["a"]):
    logged(f"count in a {type(x).__name__}", count_in(x, "a"))


# a method taken as an attribute is a bound method, which keeps its object
def bound(lst: list[Tracked]) -> object:
    return lst.append


m = bound([Tracked("bound's list item")])
logged("bound", (type(m).__name__, len(getattr(m, "__self__"))))  # noqa: B009  # m is an object to mypy
del m
logged("bound let go of", None)
