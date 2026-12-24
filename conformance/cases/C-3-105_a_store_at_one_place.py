# clause: C-3-105
# spec: section 3 (D-49)
# status: P1
# source: Objects/object.c (_PyObject_GenericSetAttrWithDict); Python/bytecodes.c (STORE_ATTR, STORE_ATTR_INSTANCE_VALUE); Objects/typeobject.c (PyType_Modified)
"""A store `o.x = v` at one place, run many times, does what the first did only while nothing it depended on has changed:
a data descriptor of that name added to the class, to a base, or to a class the metaclass put into the MRO, takes the next
store (a property's setter runs; one with only `__delete__` makes the store fail), and its removal gives the store back to
the instance; a class attribute's own class gaining `__set__` makes it a data descriptor; a `__setattr__` of the class or a
base takes the store; another class's object and more than four classes through one place each get their own
class's store. The instance's dict, read, replaced or deleted, holds what was stored. A store
keeps the new value before the old one dies, and a fresh object's attributes are listed in the order they were stored
and die in the order its dict keeps them, also once the class's shared keys are full. Each row prints what the store did,
the attribute, and `vars()`."""
# ruff: noqa: B009, B010
# (getattr and setattr with a name written out: descriptors and __setattr__ added to classes after they are made)
from __future__ import annotations

from collections.abc import Callable

events: list[str] = []


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


class Base:
    pass


class Derived(Base):
    def __init__(self) -> None:
        self.x = 0


def put(p: Point, v: int) -> None:
    p.x = v


def put_any(o: object, v: int) -> None:
    o.x = v  # type: ignore[attr-defined]


def get_x(self: object) -> int:
    events.append("get")
    return -1


def set_x(self: object, value: int) -> None:
    events.append(f"set {value}")


def show(label: str, o: object) -> None:
    print(f"{label}: {getattr(o, 'x', 'none')} {vars(o) if hasattr(o, '__dict__') else 'no dict'} {events}")
    events.clear()


# a warm place, then a property on the class, then none
p = Point(1, 2)
for i in range(5):
    put(p, i)
show("warm", p)
setattr(Point, "x", property(get_x, set_x))
put(p, 9)
put(p, 10)
show("a property on the class", p)
delattr(Point, "x")
put(p, 11)
show("the property gone", p)

# a property on a base
d = Derived()
for i in range(3):
    put_any(d, i)
setattr(Base, "x", property(get_x, set_x))
put_any(d, 7)
show("a property on a base", d)
delattr(Base, "x")
put_any(d, 8)
show("the base's property gone", d)


# a class attribute whose own class gains __set__
class Plain:
    pass


def plain_set(self: object, obj: object, value: int) -> None:
    events.append(f"Plain.__set__ {value}")


q = Point(0, 0)
setattr(Point, "x", Plain())
for i in range(3):
    put(q, 20 + i)
show("a plain class attribute", q)
setattr(Plain, "__set__", plain_set)
put(q, 30)
show("its class gained __set__", q)
delattr(Plain, "__set__")
put(q, 31)
show("its class lost __set__", q)
delattr(Point, "x")


# a descriptor with only __delete__
class OnlyDelete:
    def __delete__(self, obj: object) -> None:
        events.append("delete")


setattr(Point, "x", OnlyDelete())
try:
    put(q, 40)
except AttributeError:
    events.append("AttributeError")
show("a descriptor with only __delete__", q)
delattr(Point, "x")
put(q, 41)
show("it is gone", q)


# __setattr__ on the class, then on a base
def logging_setattr(self: object, name: str, value: object) -> None:
    events.append(f"__setattr__ {name} {value}")
    object.__setattr__(self, name, value)


setattr(Point, "__setattr__", logging_setattr)
put(q, 50)
show("__setattr__ on the class", q)
delattr(Point, "__setattr__")
put(q, 51)
show("__setattr__ gone", q)
for i in range(3):
    put_any(d, 60 + i)
setattr(Base, "__setattr__", logging_setattr)
put_any(d, 63)
show("__setattr__ on a base", d)
delattr(Base, "__setattr__")
put_any(d, 64)
show("the base's __setattr__ gone", d)


# six classes through one place, then one of them changes
def make(n: int) -> type:
    def init(self: object) -> None:
        setattr(self, "x", -n)
    return type(f"K{n}", (), {"__init__": init})


kinds = [make(n) for n in range(6)]
objs = [k() for k in kinds]
for _ in range(3):
    for n, o in enumerate(objs):
        put_any(o, n)
setattr(kinds[3], "x", property(get_x, set_x))
for o in objs:
    put_any(o, 70)
print("six classes:", [vars(o) for o in objs], events)
events.clear()


# the instance's dict: read, replaced, deleted
s = Point(0, 0)
for i in range(3):
    put(s, i)
seen = s.__dict__
put(s, 90)
print("the dict read:", seen, seen is s.__dict__)
s.__dict__ = {"y": 5}
put(s, 91)
show("the dict replaced", s)
del s.__dict__
put(s, 92)
show("the dict deleted", s)


# a store keeps the new value before the old one dies
class Tracked:
    def __init__(self, label: str, holder: Point) -> None:
        self.label = label
        self.holder = holder

    def __del__(self) -> None:
        events.append(f"{self.label} dies, the holder's x is {getattr(self.holder.x, 'label', self.holder.x)}")


t = Point(0, 0)
for i in range(3):
    put(t, i)
put_any(t, 0)
t.x = Tracked("first", t)  # type: ignore[assignment]
put_any(t, 0)
setattr(t, "x", Tracked("second", t))
setattr(t, "x", Tracked("third", t))
put(t, 100)
print("deaths:", events)
events.clear()


# a fresh object's attributes, in the order they were stored, also once the shared keys are full
class Fresh:
    def fill(self, a: Value, b: Value) -> None:
        self.a = a
        self.b = b


class Value:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        events.append(self.label)


def put_a(o: Fresh, v: Value) -> None:
    o.a = v


def put_b(o: Fresh, v: Value) -> None:
    o.b = v


for i in range(3):
    f = Fresh()
    put_a(f, Value(f"a{i}"))
    put_b(f, Value(f"b{i}"))
    del f
g = Fresh()
put_b(g, Value("b"))
put_a(g, Value("a"))
print("stored b then a:", list(vars(g)), events)
events.clear()
del g
print("deaths:", events)
events.clear()
crowd = Fresh()
for n in range(40):
    setattr(crowd, f"n{n}", n)
h = Fresh()
put_b(h, Value("b2"))
put_a(h, Value("a2"))
setattr(h, "n39", 0)
print("the keys full:", list(vars(h)), events)
del h
print("deaths:", events)
events.clear()


# a class whose metaclass puts another class into its MRO
class Hidden:
    pass


class Meta(type):
    def mro(cls) -> list[type]:
        return [cls, Hidden, object]


class Shown(metaclass=Meta):
    def __init__(self) -> None:
        self.x = 0


u = Shown()
for i in range(3):
    put_any(u, i)
setattr(Hidden, "x", property(get_x, set_x))
put_any(u, 110)
show("a property on the MRO's other class", u)
delattr(Hidden, "x")
put_any(u, 111)
show("gone", u)


# a class with __slots__ through the same place
class Slotted:
    __slots__ = ("x",)

    def __init__(self) -> None:
        self.x = 0


w = Slotted()
for o2 in (w, p, w, d, w):
    put_any(o2, 120)
print("slots:", w.x, p.x, getattr(d, "x"))
check: Callable[[object, int], None] = put_any
check(w, 121)
print("end", w.x)
