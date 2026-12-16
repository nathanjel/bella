# clause: C-9-16
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the frame's local outlives the borrowed
#         reference), Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_ATTR_INSTANCE_VALUE, STORE_ATTR_INSTANCE_VALUE,
#         LOAD_ATTR_PROPERTY), Objects/frameobject.c (framelocalsproxy_setitem)
"""A method's reads and stores of its instance's attributes, run many times through one place as the methods benchmark
runs them, while the code they reach drops every other reference to the instance or to the value stored: a property's
getter, `__getattr__` after a deletion, `__setattr__`, a getter that raises. The instance is the method's own
`self` (the caller's name, or a temporary the call handed over), and a method rebinds `self` between two reads. The
frame's local keeps the instance until the method lets it go, so each object dies where CPython lets go of its last
reference; each row prints what the loop made, or what was raised (its type), and the deaths it saw, in order."""
from __future__ import annotations

events: list[str] = []
held: list[Cell] = []


def logged(label: str, value: object) -> None:
    print(f"{label}: {value} {events}")
    events.clear()


def failed(label: str, error: BaseException) -> None:
    print(f"{label}: {type(error).__name__} {events}")
    events.clear()


class Cell:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def moved(self, d: int) -> Cell:
        return Cell(self.x + d, self.y - d)

    def swapped(self, d: int) -> Cell:
        a = self.x
        self = Cell(a + d, a)
        return Cell(self.x, self.y + d)

    def __del__(self) -> None:
        events.append(f"dies {type(self).__name__} {self.__dict__.get('x')}")


def walk(p: Cell, n: int) -> Cell:
    for _ in range(n):
        p = p.moved(1)
    return p


def fresh(n: int) -> int:
    total = 0
    for i in range(n):
        total = total + Cell(i, i).moved(1).x
    return total


def swaps(p: Cell, n: int) -> Cell:
    for _ in range(n):
        p = p.swapped(1)
    return p


# the benchmark's loop: each instance dies when the next is made and the loop's name lets it go
c = walk(Cell(0, 0), 3)
logged("walk", (c.x, c.y))
del c
logged("walk's last", None)

# a temporary receiver: the method's self is the instance's only reference
logged("fresh", fresh(3))

# self rebound between two reads: the receiver dies at the rebinding when nothing else holds it
c = swaps(Cell(5, 5), 2)
logged("swaps", (c.x, c.y))
del c
logged("swaps' last", None)


# a property's getter that drops every other reference to the instance while the method reads it
class Dropping(Cell):
    @property
    def x(self) -> int:
        events.append("getter")
        held.clear()
        value: int = self.__dict__["x"]
        return value

    @x.setter
    def x(self, value: int) -> None:
        self.__dict__["x"] = value


d = Dropping(1, 2)
held.append(d)
del d
logged("held only by the list and the method", walk(held[0], 2).y)
logged("after", len(held))


# __getattr__ after a deletion, dropping the list's reference
class Asked(Cell):
    def __getattr__(self, name: str) -> int:
        events.append(f"getattr {name}")
        held.clear()
        return 40


a = Asked(1, 2)
del a.x
held.append(a)
del a
logged("__getattr__", walk(held[0], 2).y)


# __setattr__ that drops the list's reference to the instance being stored into
class Storing(Cell):
    def moved(self, d: int) -> Cell:
        return Storing(self.x + d, self.y - d)

    def __setattr__(self, name: str, value: object) -> None:
        events.append(f"setattr {name} {value}")
        held.clear()
        object.__setattr__(self, name, value)


s = Storing(1, 2)
held.append(s)
del s
logged("__setattr__", walk(held[0], 2).y)
held.clear()
logged("__setattr__'s last", None)


# a getter that raises in the middle of the loop: the instances die as the exception leaves each frame
class Raising(Cell):
    def moved(self, d: int) -> Cell:
        return Raising(self.x + d, self.y - d)

    @property
    def x(self) -> int:
        value: int = self.__dict__["x"]
        if value >= 2:
            raise LookupError("x")
        return value

    @x.setter
    def x(self, value: int) -> None:
        self.__dict__["x"] = value


try:
    walk(Raising(0, 0), 5)
except LookupError as e:
    failed("raising getter", e)
logged("after the raise", None)
