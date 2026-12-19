# clause: C-9-17
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Objects/typeobject.c (subtype_dealloc: the finaliser looked up at each death, weak references, slots, the dict),
#         Objects/dictobject.c (clear_inline_values: the values in the order of the class's shared keys)
"""What an instance's death does is asked of its class as the class is then, not as it was when an earlier instance died.
Many instances of one class die first, with nothing but their values to let go of; then the class, or its base, gets a
finaliser, loses it, gets it back; an instance is named by a weak reference, shows its `__dict__`, lacks a value or has one
more; a subclass adds slots, or has a built-in base. A value's own finaliser makes and drops
instances of the class that is dying, gives the class a finaliser or a new attribute, runs a collection, or keeps the value.
Each row prints the deaths in order. A long chain of instances dies from its head."""
from __future__ import annotations

import gc
import weakref
from collections.abc import Callable

events: list[str] = []
kept: list[Value] = []
chained: list[int] = [0]


def show(title: str) -> None:
    print(title, events)
    events.clear()


def nothing() -> None:
    return None


class Value:
    def __init__(self, name: str, then: Callable[[], None] = nothing) -> None:
        self.name = name
        self.then = then

    def __del__(self) -> None:
        events.append(self.name)
        self.then()


class Pair:
    def __init__(self, first: object, second: object) -> None:
        self.first = first
        self.second = second

    def swapped(self) -> Pair:
        return Pair(self.second, self.first)


class Third(Pair):
    def __init__(self, first: object, second: object, third: object) -> None:
        super().__init__(first, second)
        self.third = third


class Backwards(Pair):
    def __init__(self, first: object, second: object) -> None:
        self.second = second
        self.first = first


class WithSlot(Pair):
    __slots__ = ("slot",)

    def __init__(self, first: object, second: object) -> None:
        super().__init__(first, second)
        self.slot: object = Value("slot")


class Failure(Exception):
    def __init__(self, first: object, second: object) -> None:
        super().__init__("failure")
        self.first = first
        self.second = second


class Node:
    def __init__(self, after: Node | None, value: object) -> None:
        self.after = after
        self.value = value


def says_gone(self: object) -> None:
    events.append(type(self).__name__ + " gone")


def many(cls: type[Pair], count: int) -> None:
    for _ in range(count):
        cls(1, 2)


def turns(count: int) -> Pair:
    p = Pair(Value("left"), Value("right"))
    for _ in range(count):
        p = p.swapped()
    return p


def plain() -> None:
    many(Pair, 50)
    Pair(Value("a"), Value("b"))
    show("plain")
    Third(Value("a"), Value("b"), Value("c"))
    show("a subclass")
    Backwards(Value("a"), Value("b"))
    show("stored backwards")
    WithSlot(Value("a"), Value("b"))
    show("a subclass with a slot")
    Failure(Value("a"), Value("b"))
    show("a built-in base")
    last = turns(7)
    show("turns")
    del last
    show("the last turn's")


def finalisers() -> None:
    Pair.__del__ = says_gone  # type: ignore[attr-defined]  # the class gets a finaliser, on purpose
    Pair(Value("a"), Value("b"))
    Third(Value("a"), Value("b"), Value("c"))
    WithSlot(Value("a"), Value("b"))
    show("the base has a finaliser")
    delattr(Pair, "__del__")
    Pair(Value("a"), Value("b"))
    Third(Value("a"), Value("b"), Value("c"))
    show("and lost it")
    Third.__del__ = says_gone  # type: ignore[attr-defined]  # the class gets a finaliser, on purpose
    Pair(Value("a"), Value("b"))
    Third(Value("a"), Value("b"), Value("c"))
    show("only the subclass has one")
    delattr(Third, "__del__")
    Third(Value("a"), Value("b"), Value("c"))
    show("nor the subclass")


def gone(ref: weakref.ref[Pair]) -> None:
    events.append("ref " + str(ref() is None))


def instances() -> None:
    p = Pair(Value("a"), Value("b"))
    ref = weakref.ref(p, gone)
    del p
    show("a weak reference")
    p = Pair(Value("a"), Value("b"))
    ref = weakref.ref(p, gone)
    del ref
    del p
    show("a weak reference that went first")
    p = Pair(Value("a"), Value("b"))
    d = vars(p)
    del p
    show("its dict kept")
    del d
    show("its dict gone")
    p = Pair(Value("a"), Value("b"))
    len(vars(p))
    del p
    show("its dict shown")
    p = Pair(Value("a"), Value("b"))
    del p.first
    del p
    show("a value deleted")
    p = Pair(Value("a"), Value("b"))
    del p.first
    p.first = Value("a again")
    del p
    show("a value stored again")
    p = Pair(Value("a"), Value("b"))
    p.extra = Value("extra")  # type: ignore[attr-defined]  # a name its class does not declare, on purpose
    del p
    Pair(Value("a"), Value("b"))
    show("one more value")


def in_values() -> None:
    Pair(Value("a", lambda: many(Pair, 20)), Value("b"))
    show("instances made and dropped")
    Pair(Value("a", lambda: setattr(Pair, "__del__", says_gone)), Value("b"))
    Pair(Value("c"), Value("d"))
    show("a finaliser given during a death")
    Pair(Value("a", lambda: delattr(Pair, "__del__")), Value("b"))
    Pair(Value("c"), Value("d"))
    show("and taken during one")

    def grow() -> None:
        other = Pair(Value("x"), Value("y"))
        other.late = Value("late")  # type: ignore[attr-defined]  # a name its class does not declare, on purpose

    Pair(Value("a", grow), Value("b"))
    Pair(Value("c"), Value("d"))
    show("the class's keys grow during a death")
    Pair(Value("a", lambda: events.append(str(gc.collect() >= 0))), Value("b"))
    show("a collection during a death")
    Pair(Pair(Value("a"), Value("b")), Pair(Value("c"), Value("d")))
    show("nested")


class Keeping(Value):
    def __del__(self) -> None:
        events.append(self.name + " kept")
        kept.append(self)


def keeping() -> None:
    Pair(Keeping("a"), Value("b"))
    show("a value that stays")
    print(len(kept), kept[0].name)
    kept.clear()
    show("its finaliser does not run again")


def chain(length: int) -> None:
    def count() -> None:
        chained[0] += 1

    head: Node | None = None
    for i in range(length):
        head = Node(head, Value(str(i), count) if i % 2_000 == 0 else i)
    del head
    print("a chain", chained[0], events[:3], events[-1])
    events.clear()


plain()
finalisers()
instances()
in_values()
keeping()
chain(10_000)
plain()
