# clause: C-3-108
# spec: section 3
# status: P1
# source: Python/bytecodes.c (LOAD_ATTR_INSTANCE_VALUE, STORE_ATTR_INSTANCE_VALUE, LOAD_ATTR_METHOD_WITH_VALUES, CALL_PY_EXACT_ARGS, CALL_ALLOC_AND_ENTER_INIT, BINARY_OP_ADD_INT); Objects/typeobject.c (type_call, slot_tp_init); Objects/object.c (_PyObject_GenericGetAttrWithDict, _PyObject_GenericSetAttrWithDict)
"""A program's class whose methods read and store their instance's attributes, make new instances and call each other,
run many times through one place, as the methods benchmark does: what each read, store and call gives is the generic
operation's while things change between the runs: ints that leave 63 bits, an int subclass with its own `+`, bools; a
subclass with its own method, a subclass that inherits it; the method replaced on the class by a finaliser in the middle of
a loop; an attribute named as the method set on one instance; an attribute deleted, with and without
`__getattr__`; the instance's `__dict__` written to; a property put on the class over an attribute; `__init__` replaced by
one that returns something; a class with `__slots__`; a class attribute an instance shadows later. Each row prints what
the loop made, or what was raised (its type), and the deaths it saw, in order."""
# ruff: noqa: B009, B010
# (getattr, setattr and delattr with a name written out: methods replaced on classes after they are made)
from __future__ import annotations

events: list[str] = []


def logged(label: str, value: object) -> None:
    print(f"{label}: {value} {events}")
    events.clear()


def failed(label: str, error: BaseException) -> None:
    print(f"{label}: {type(error).__name__} {events}")
    events.clear()


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def moved(self, d: int) -> Point:
        return Point(self.x + d, self.y - d)

    def where(self) -> tuple[int, int]:
        return (self.x, self.y)


def walk(p: Point, n: int) -> Point:
    for _ in range(n):
        p = p.moved(1)
    return p


# the benchmark's loop, and ints past 63 bits on both sides of the immediates
logged("walk", walk(Point(0, 0), 1000).where())
logged("past 63 bits", walk(Point(2**62 - 3, -(2**62) + 3), 6).where())
logged("big", walk(Point(2**100, -(2**100)), 3).where())


# an int subclass with its own +, and bools
class Counted(int):
    def __add__(self, other: int) -> int:
        events.append(f"Counted {int(self)} + {other}")
        return int(self) + other


logged("int subclass", walk(Point(Counted(5), 0), 2).where())
logged("bools", walk(Point(True, False), 2).where())


# a subclass with its own method, and one that inherits it (moved makes a Point either way)
class Shifted(Point):
    def moved(self, d: int) -> Point:
        events.append(f"Shifted {self.x}")
        return Shifted(self.x + 10 * d, self.y)


class Inherits(Point):
    pass


s = walk(Shifted(0, 0), 3)
logged("own method", (type(s).__name__, s.where()))
s = walk(Inherits(0, 0), 3)
logged("inherited method", (type(s).__name__, s.where()))


# the method replaced on the class by an old instance's finaliser, in the middle of the loop
class Mover:
    def __init__(self, x: int) -> None:
        self.x = x

    def step(self, d: int) -> Mover:
        return Mover(self.x + d)

    def __del__(self) -> None:
        events.append(f"dies {self.x}")
        if self.x == 3:
            setattr(Mover, "step", step_by_ten)


def step_by_ten(self: Mover, d: int) -> Mover:
    return Mover(self.x + 10 * d)


def run(n: int) -> int:
    m = Mover(0)
    for _ in range(n):
        m = m.step(1)
    return m.x


logged("replaced by a finaliser", run(6))


# an attribute named as the method, set on one instance between calls
class Named:
    def __init__(self, x: int) -> None:
        self.x = x

    def moved(self, d: int) -> Named:
        return Named(self.x + d)


def walk_named(p: Named, n: int) -> Named:
    for _ in range(n):
        p = p.moved(1)
    return p


def stand_in(d: int) -> Named:
    events.append(f"stand-in {d}")
    return Named(-d)


shadowed = Named(5)
setattr(shadowed, "moved", stand_in)
logged("shadowed method", walk_named(shadowed, 3).x)
logged("not shadowed", walk_named(Named(5), 3).x)


# an attribute deleted, without and with __getattr__
p = Point(1, 2)
delattr(p, "x")
try:
    walk(p, 2)
except AttributeError as e:
    failed("deleted", e)


class Answers(Point):
    def __getattr__(self, name: str) -> int:
        events.append(f"getattr {name}")
        return 40


a = Answers(1, 2)
delattr(a, "x")
logged("deleted with __getattr__", walk(a, 2).where())

# the instance's __dict__ written to, then read by the method
p = Point(1, 2)
vars(p)["x"] = 100
vars(p)["extra"] = 1
logged("__dict__ written", walk(p, 2).where())


# a property put on the class over an attribute: reads go to it, and the store in __init__ fails
class Later:
    def __init__(self, x: int) -> None:
        self.x = x

    def moved(self, d: int) -> Later:
        return Later(self.x + d)


def walk_later(p: Later, n: int) -> int:
    for _ in range(n):
        p = p.moved(1)
    return p.x


logged("before the property", walk_later(Later(0), 3))
held = Later(0)
setattr(Later, "x", property(lambda self: 7))
try:
    walk_later(held, 3)
except AttributeError as e:
    failed("property without a setter", e)
delattr(Later, "x")
logged("property gone", walk_later(Later(0), 3))


# __init__ replaced by one that returns something
def returns_one(self: Point, x: int, y: int) -> int:
    self.x = x
    return 1


original = Point.__init__
made_before = Point(0, 0)
setattr(Point, "__init__", returns_one)
try:
    walk(made_before, 2)
except TypeError as e:
    failed("__init__ returns 1", e)
setattr(Point, "__init__", original)
logged("__init__ given back", walk(Point(0, 0), 2).where())


# a class with __slots__, and a class attribute an instance shadows later
class Slotted:
    __slots__ = ("x",)

    def __init__(self, x: int) -> None:
        self.x = x

    def moved(self, d: int) -> Slotted:
        return Slotted(self.x + d)


def walk_slotted(p: Slotted, n: int) -> int:
    for _ in range(n):
        p = p.moved(1)
    return p.x


logged("slots", walk_slotted(Slotted(0), 5))


class Defaulted:
    x = 5

    def moved(self, d: int) -> Defaulted:
        made = Defaulted()
        if self.x > 6:
            made.x = self.x + d
        else:
            made.x = self.x + 2 * d
        return made


def walk_defaulted(p: Defaulted, n: int) -> int:
    for _ in range(n):
        p = p.moved(1)
    return p.x


logged("class attribute, then the instance's", walk_defaulted(Defaulted(), 4))
