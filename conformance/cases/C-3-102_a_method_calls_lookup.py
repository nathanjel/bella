# clause: C-3-102
# spec: section 3
# status: P1
# source: Objects/object.c (_PyObject_GetMethod); Python/codegen.c (maybe_optimize_method_call); Python/bytecodes.c (LOAD_ATTR's method form, CALL)
"""A call of an attribute, `o.name(args)`, finds what a read of `o.name` finds and calls it: a function the class has is
called with the object first, unless the instance holds the name (then that is called, with no object given) or the class
has a data descriptor of that name (its `__get__` runs, once, and what it gives is called). A class attribute that is not a
descriptor is called as it is, a static method without the object, a class method with the class. The name is looked up
before any argument is evaluated: a missing name stops the call there, and an argument that replaces or deletes the
class's function does not change what is called. The object lives until the call returns when it was given as the first
argument, and goes before the arguments are evaluated when it was not (the instance's own function was called). Each row
prints what was called with what, or the class of the exception. An AttributeError a descriptor raises in such a call
(a property, an empty slot) has no name and object, where reading the attribute gives them; a class with `__getattr__`
gives them to both, and so does a name nothing has."""
# ruff: noqa: B009, B010, F821
# (getattr and setattr with a name written out, to replace and to store a function; a row's object deleted after its lambdas ran)
from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

log: list[str] = []


class Called(Protocol):
    def __call__(self, *a: object) -> str: ...


def took() -> str:
    s = " ".join(log) or "-"
    log.clear()
    return s


class Owner:
    def __init__(self, n: str) -> None:
        self.n = n

    def __del__(self) -> None:
        log.append(f"del {self.n}")

    def __repr__(self) -> str:
        return self.n

    def m(self, *a: object) -> str:
        log.append(f"m {self.n}")
        return f"m({self.n}, {', '.join(map(str, a))})"

    def put(self, name: str, fn: Called) -> Owner:
        setattr(self, name, fn)
        return self


def plain(*a: object) -> str:
    log.append("plain")
    return f"plain({', '.join(map(str, a))})"


def arg(n: str) -> str:
    log.append(f"arg {n}")
    return n


class CallableThing:
    def __call__(self, *a: object) -> str:
        return f"callable({', '.join(map(str, a))})"


class Getter:
    def __init__(self) -> None:
        self.calls = 0

    def __get__(self, obj: object, owner: type | None = None) -> Called:
        self.calls += 1
        return plain

    def __set__(self, obj: object, value: object) -> None:
        raise AttributeError("read-only")


class Kinds(Owner):
    data = Getter()
    attr = CallableThing()

    @staticmethod
    def st(*a: object) -> str:
        return f"st({', '.join(map(str, a))})"

    @classmethod
    def cm(cls, *a: object) -> str:
        return f"cm({cls.__name__}, {', '.join(map(str, a))})"

    @property
    def prop(self) -> Called:
        log.append("prop")
        return plain


def outcome(f: Callable[[], object]) -> str:
    try:
        return str(f())
    except (AttributeError, TypeError) as e:
        return type(e).__name__


def row_what_is_called() -> None:
    print("what is called")
    k = Kinds("k")
    print(f"  the class's function: {k.m(1, 2)} [{took()}]")
    print(f"  the instance's: {k.put('m', plain).m(1)} [{took()}]")
    del k.m
    print(f"  deleted, the class's again: {k.m(1)} [{took()}]")
    print(f"  a data descriptor: {k.data(1)} (get ran {vars(Kinds)['data'].calls} times) [{took()}]")
    k.__dict__["data"] = plain
    print(f"  over the instance's: {k.data(2)} (get ran {vars(Kinds)['data'].calls} times) [{took()}]")
    print(f"  a property: {k.prop(3)} [{took()}]")
    print(f"  a callable instance: {k.attr(4)}")
    print(f"  a static method: {k.st(5)}")
    print(f"  a class method: {k.cm(6)}")
    print(f"  through the class: {Kinds.m(k, 7)} [{took()}]")
    print(f"  not callable: {outcome(lambda: k.n())}")  # type: ignore[operator]  # a str, on purpose
    print(f"  missing: {outcome(lambda: k.nothing())}")  # type: ignore[attr-defined]  # on purpose
    try:
        k.nothing()  # type: ignore[attr-defined]  # on purpose
    except AttributeError as e:
        print(f"  the error's name and object: {e.name} {e.obj is k}")
    del k                                        # the row's object goes at a statement, not with whatever holds the row's names


def row_the_order() -> None:
    print("the name first, then the arguments")
    k = Owner("k")
    print(f"  missing: {outcome(lambda: k.nothing(arg('a')))} [{took()}]")  # type: ignore[attr-defined]  # on purpose

    def replace() -> str:
        setattr(Owner, "m", plain)
        return "r"
    saved = vars(Owner)["m"]
    print(f"  replaced by an argument: {k.m(replace())} [{took()}]")
    print(f"  then: {k.m(1)} [{took()}]")
    setattr(Owner, "m", saved)

    def remove() -> str:
        delattr(Owner, "m")
        return "d"
    print(f"  deleted by an argument: {k.m(remove())} [{took()}]")
    print(f"  then: {outcome(lambda: k.m(1))}")
    setattr(Owner, "m", saved)
    del k


def row_lifetimes() -> None:
    print("when the object goes")
    print(f"  given first: {Owner('a').m(arg('x'))} [{took()}]")
    print(f"  not given: {Owner('b').put('f', plain).f(arg('y'))} [{took()}]")  # type: ignore[attr-defined]  # stored by put
    print(f"  missing: {outcome(lambda: Owner('c').nothing(arg('z')))} [{took()}]")  # type: ignore[attr-defined]  # on purpose
    print(f"  a static method: {Kinds('d').st(arg('w'))} [{took()}]")


class Hooked(Owner):
    def __getattr__(self, name: str) -> Called:
        if name.startswith("g"):
            return plain
        raise AttributeError(name)


class Numbered(int):
    def twice(self) -> int:
        return self * 2


class Listed(list[int]):
    def total(self) -> int:
        return sum(self)


def row_other_classes() -> None:
    print("other classes")
    h = Hooked("h")
    print(f"  a class with __getattr__: {h.m(1)} {h.go(2)} {outcome(lambda: h.x())} [{took()}]")
    print(f"  an int's subclass: {Numbered(21).twice()}")
    print(f"  a list's: {Listed([1, 2, 3]).total()}")
    out: list[int] = []
    out.append(1)
    print(f"  a list's own: {out} {', '.join(['a', 'b'])} {dict(a=1).get('a')}")
    del h


def row_a_site_that_changes() -> None:
    print("one place, three times")
    k = Owner("k")
    seen: list[str] = []
    saved = vars(Owner)["m"]
    for turn in range(4):
        if turn == 1:
            k.put("m", plain)
        elif turn == 2:
            del k.m
            setattr(Owner, "m", lambda self, *a: f"new({self}, {', '.join(map(str, a))})")
        elif turn == 3:
            setattr(Owner, "m", saved)
        seen.append(k.m(turn))
    print(f"  {seen} [{took()}]")
    del k


def row_a_method_kept() -> None:
    print("a method kept")
    k = Owner("k")
    f = k.m
    print(f"  {f(1)} {f.__self__ is k} {f.__func__ is vars(Owner)['m']} [{took()}]")  # type: ignore[attr-defined]  # a bound method's
    del k
    print(f"  the method holds the object: [{took()}]")
    del f
    print(f"  then: [{took()}]")


def row_starred() -> None:
    print("with a star")
    k = Owner("k")
    t = (1, 2)
    d = {"x": 3}
    print(f"  {k.m(*t)} {outcome(lambda: k.m(**d))} [{took()}]")
    del k


class Raising:
    @property
    def p(self) -> Called:
        raise AttributeError("inner")


class Slotted:
    __slots__ = ("a",)
    a: Called


class HookedRaising(Raising):
    def __getattr__(self, name: str) -> Called:
        raise AttributeError("hook")


def context(f: Callable[[], object]) -> str:
    try:
        f()
    except AttributeError as e:
        return f"{e} | {e.name} {type(e.obj).__name__}"
    return "no error"


def row_the_errors() -> None:
    print("an AttributeError's name and object")
    r = Raising()
    print(f"  a property's, called: {context(lambda: r.p())}")
    print(f"  a property's, read: {context(lambda: r.p)}")
    s = Slotted()
    print(f"  an empty slot's, called: {context(lambda: s.a())}")
    print(f"  an empty slot's, read: {context(lambda: s.a)}")
    h = HookedRaising()
    print(f"  through __getattr__, called: {context(lambda: h.p())}")
    print(f"  nothing there, called: {context(lambda: r.zz())}")  # type: ignore[attr-defined]  # on purpose
    print(f"  an int's, called: {context(lambda: (5).zz())}")  # type: ignore[attr-defined]  # on purpose


for row in (row_what_is_called, row_the_order, row_lifetimes, row_other_classes, row_a_site_that_changes, row_a_method_kept,
            row_starred, row_the_errors):
    row()
    took()                                       # what the row's own objects leave as it returns
