# clause: C-3-101
# spec: section 3
# status: P1
# source: Objects/dictobject.c (_PyDict_NewKeysForClass, _PyObject_InitInlineValues, make_dict_from_instance_attributes); Objects/typeobject.c (subtype_dealloc); Python/codegen.c (__static_attributes__)
"""A class statement's instance attributes, the names its methods store as `self.name`, are where any attribute of the
instance is, whatever the implementation keeps them in: the instance's `__dict__` shows them in the order the instance
set them, a delete and a second store move a name to the end, the dict is the same object at each asking and writes
through it are the instance's, and a replaced dict is the one read. The instance lets go of them in the class's key order
(the sorted static attributes first). A subclass that keeps a base's attribute
elsewhere (a slot of that name, an int's subclass whose dict has no values in the object, a property) reads and writes it
there, and a class with more static attributes than its keys hold keeps the rest as well. A copy and the state show the
same dict."""
# ruff: noqa: E501, E702, B009, B010
# (Wide's thirty-two stores on four lines; getattr and setattr with a name written out)
from __future__ import annotations

import copy

log: list[str] = []


class V:
    def __init__(self, n: str) -> None:
        self.n = n

    def __del__(self) -> None:
        log.append(self.n)

    def __repr__(self) -> str:
        return f"V({self.n})"


def took() -> str:
    s = " ".join(log) or "-"
    log.clear()
    return s


class Point:
    def __init__(self, x: object, y: object) -> None:
        self.y = y
        self.x = x

    def more(self, w: object) -> None:
        self.w = w


def show(label: str, o: object) -> None:
    print(f"{label}: {list(vars(o))}")


def row_order() -> None:
    print("the dict's order")
    p = Point(1, 2)
    show("  made", p)
    p.more(3)
    setattr(p, "q", 4)
    show("  more", p)
    del p.y
    show("  y deleted", p)
    p.y = 5
    show("  y again", p)
    print(f"  reads: {p.x} {p.y} {p.w} {getattr(p, 'q')}")
    print(f"  static: {vars(Point)["__static_attributes__"]}")


def row_the_dict() -> None:
    print("the dict itself")
    p = Point(1, 2)
    d = vars(p)
    print(f"  same each time: {d is p.__dict__ and d is vars(p)}")
    d["x"] = 10
    d["z"] = 11
    print(f"  written through it: {p.x} {getattr(p, 'z')}")
    p.y = 12
    print(f"  stored after: {d['y']} {list(d)}")
    p.__dict__ = {"w": 13}
    print(f"  replaced: {sorted(vars(p))} {p.w} {hasattr(p, 'x')}")
    p.x = 14
    print(f"  stored into the new one: {p.__dict__}")


def row_release() -> None:
    print("the order they go in")
    p = Point(V("x"), V("y"))
    p.more(V("w"))
    setattr(p, "a", V("a"))
    del p
    print(f"  unexposed: {took()}")
    p = Point(V("x"), V("y"))
    setattr(p, "a", V("a"))
    d = vars(p)
    del p
    print(f"  exposed, held: {took()}")
    del d
    print(f"  then the dict: {took()}")
    p = Point(V("x1"), V("y1"))
    p.x = V("x2")
    print(f"  replaced: {took()}")
    del p.y
    print(f"  deleted: {took()}")
    del p
    print(f"  rest: {took()}")


class Slotted(Point):
    __slots__ = ("x",)


class Mixin:
    def mark(self, v: object) -> None:
        self.m = v
        self.n = v


class Counted(Mixin, int):
    pass


class Watched(Point):
    @property
    def x(self) -> object:
        return ("prop", vars(self).get("x"))

    @x.setter
    def x(self, v: object) -> None:
        log.append(f"set {v}")


def row_subclasses() -> None:
    print("subclasses that keep it elsewhere")
    s = Slotted(1, 2)
    print(f"  slot: {s.x} {sorted(vars(s))} {'x' in vars(s)}")
    s.__dict__["x"] = 9
    print(f"  the dict's x under the slot: {s.x} {vars(s)['x']}")
    c = Counted(7)
    c.mark(V("m"))
    print(f"  int's subclass: {sorted(vars(c))} {c + 1}")
    del c
    print(f"  went: {took()}")
    w = Watched(1, 2)
    print(f"  property: {w.x} {list(vars(w))} {took()}")
    pt = Point(3, 4)
    print(f"  the base unchanged: {list(vars(pt))}")


class Wide:
    def __init__(self) -> None:
        self.a00: object = 0; self.a01 = 1; self.a02 = 2; self.a03 = 3; self.a04 = 4; self.a05 = 5; self.a06 = 6; self.a07 = 7
        self.a08 = 8; self.a09 = 9; self.a10 = 10; self.a11 = 11; self.a12 = 12; self.a13 = 13; self.a14 = 14; self.a15 = 15
        self.a16 = 16; self.a17 = 17; self.a18 = 18; self.a19 = 19; self.a20 = 20; self.a21 = 21; self.a22 = 22; self.a23 = 23
        self.a24 = 24; self.a25 = 25; self.a26 = 26; self.a27 = 27; self.a28 = 28; self.a29 = 29; self.a30: object = 30; self.a31: object = 31

    def tail(self, v: object) -> None:
        self.z = v
        self.a31 = v
        self.a00 = v


def row_wide() -> None:
    print("more static attributes than the keys hold")
    w = Wide()
    print(f"  {len(vars(Wide)["__static_attributes__"])} {list(vars(w))[-3:]} {w.a31}")
    w.tail(V("t"))
    print(f"  {list(vars(w))[-3:]} {w.a00 is w.z}")
    del w
    print(f"  went: {took()}")
    v = Wide()
    v.a30 = V("a30")
    v.a31 = V("a31")
    v.a00 = V("a00")
    del v
    print(f"  went: {took()}")


def row_copies() -> None:
    print("copies and state")
    p = Point(1, 2)
    p.more(3)
    del p.x
    p.x = 4
    q = copy.copy(p)
    print(f"  copy: {list(vars(q))} {vars(q) == vars(p)}")
    print(f"  state: {p.__getstate__()}")
    print(f"  reduce: {p.__reduce_ex__(2)[2]}")
    e = Point.__new__(Point)
    print(f"  none set: {e.__getstate__()} {vars(e)}")


row_order()
row_the_dict()
row_release()
row_subclasses()
row_wide()
row_copies()
