# clause: C-9-18
# spec: sections 3 and 9 (an instance's __dict__ keeps insertion order; its values go in the order CPython lets them go)
# status: P1
# source: Objects/dictobject.c (_PyObject_StoreInstanceAttribute, _PyObject_MaterializeManagedDict, _PyDictValues' insertion order, PyObject_ClearManagedDict); Objects/typeobject.c (subtype_dealloc, subtype_setdict)
"""The order of an instance's attributes, read through `vars` and through the deaths of their values, after every short run of
stores and deletions of names its class's methods store (kept in the object) and names they do not; with more names than a
class shares; in a subclass; beside a slot; with a finaliser that changes the object while a store or a deletion lets go of
its value; with `__dict__` asked for, replaced and deleted on the way; and in a ring the collector takes.
"""
import gc
import itertools
from collections.abc import Callable

log: list[str] = []


class Mark:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append(self.name)


def taken() -> str:
    said = " ".join(log)
    log.clear()
    return said or "-"


class Box:
    """Its methods store a, b and c; x and y come from outside."""

    a: Mark | Hook | None
    b: Mark | None
    c: Mark | None

    def put(self, name: str) -> None:
        if name == "a":
            self.a = Mark("a")
        elif name == "b":
            self.b = Mark("b")
        elif name == "c":
            self.c = Mark("c")
        else:
            setattr(self, name, Mark(name))


class Slotted(Box):
    __slots__ = ("s", "t")


def again(base: type[Box]) -> type[Box]:
    """A class of its own for each group, whose shared names start empty."""

    class Fresh(base):  # type: ignore[valid-type, misc]
        def more(self) -> None:
            self.c = None
            self.d = None

    return Fresh


def run(o: Box, steps: tuple[str, ...]) -> None:
    for step in steps:
        if step[0] == "+":
            o.put(step[1:])
        elif hasattr(o, step[1:]):
            delattr(o, step[1:])


def names(o: object) -> str:
    return "".join(vars(o))


# ---- every run of four steps: the order vars gives, then the order the values go in (an object of its own each) ----
STEPS = ("+a", "+b", "+x", "-a", "-x", "+c")
for kind in (Box, Slotted):
    for first in itertools.product(STEPS, repeat=2):
        cls = again(kind)
        row = []
        for rest in itertools.product(STEPS, repeat=2):
            seen, unseen = cls(), cls()
            run(seen, first + rest)
            run(unseen, first + rest)
            log.clear()
            shown = names(seen)
            del unseen
            gone = "".join(log)
            log.clear()
            del seen
            row.append(f"{shown or '-'}/{gone or '-'}/{''.join(log) or '-'}")
            log.clear()
        print(kind.__name__, *first, " ".join(row))


# ---- more names than a class shares ----
class Many:
    def fill(self, marks: list[Mark]) -> None:
        (self.m00, self.m01, self.m02, self.m03, self.m04, self.m05, self.m06, self.m07, self.m08, self.m09) = marks[:10]
        (self.m10, self.m11, self.m12, self.m13, self.m14, self.m15, self.m16, self.m17, self.m18, self.m19) = marks[10:20]
        (self.m20, self.m21, self.m22, self.m23, self.m24, self.m25, self.m26, self.m27, self.m28, self.m29) = marks[20:30]
        (self.m30, self.m31, self.m32, self.m33) = marks[30:]


def marks() -> list[Mark]:
    return [Mark(f"{i:02}") for i in range(34)]


def many(title: str, before: Callable[[Many], None], after: Callable[[Many], None]) -> None:
    kind = type("Own", (Many,), {})
    for way in ("seen", "unseen"):
        o: Many = kind()
        before(o)
        o.fill(marks())
        after(o)
        taken()
        if way == "seen":
            print(title, "vars", " ".join(vars(o)))
        del o
        print(title, way, taken())


def out_of_order(o: Many) -> None:
    for i in (33, 5, 31, 0):
        setattr(o, f"m{i:02}", Mark(f"early{i:02}"))


def outside(o: Many) -> None:
    for i in range(20):
        setattr(o, f"n{i:02}", Mark(f"n{i:02}"))


def without_some(o: Many) -> None:
    for i in (0, 12, 33):
        delattr(o, f"m{i:02}")
    o.m12 = Mark("12 again")


many("as written", lambda o: None, lambda o: None)
many("some first", out_of_order, lambda o: None)
many("others first", outside, lambda o: None)
many("others last", lambda o: None, outside)
many("some gone", lambda o: None, without_some)
many("others first, some gone", outside, without_some)


# ---- a deletion that finds nothing, where the class has room for one more shared name and where it has none (RL-1244) ----
def missing(o: Box, count: int) -> None:
    for i in range(count):
        try:
            delattr(o, f"none{i}")
        except AttributeError as e:
            log.append(type(e).__name__)


for width in (0, 25, 26, 27, 33):
    for look_first in (False, True):
        row = []
        for count in (0, 1, 3):
            cls = again(Box)
            sibling, box = cls(), cls()
            for name in ("a", "b", *(f"w{i}" for i in range(width))):
                sibling.put(name)
            run(box, ("+b", "+a"))
            if look_first:
                vars(box)
            missing(box, count)
            log.clear()
            del box
            row.append("".join(log))
            log.clear()
        print("missing", width, look_first, *row)


# ---- a finaliser that changes the object while a store or a deletion lets go of its value ----
class Hook:
    def __init__(self, o: Box, act: Callable[[Box], None]) -> None:
        self.o = o
        self.act = act

    def __del__(self) -> None:
        log.append("hook")
        self.act(self.o)


def put_b(o: Box) -> None:
    o.put("b")


def put_a(o: Box) -> None:
    o.put("a")


def put_y(o: Box) -> None:
    o.put("y")


def drop_a(o: Box) -> None:
    if hasattr(o, "a"):
        del o.a


def drop_all(o: Box) -> None:
    for name in list(vars(o)):
        delattr(o, name)


def look(o: Box) -> None:
    log.append("sees:" + names(o))


ACTS: tuple[Callable[[Box], None], ...] = (put_b, put_a, put_y, drop_a, drop_all, look)
BEFORE: tuple[tuple[str, ...], ...] = (("+c",), ("+c", "+x"), ("+x", "+c"))
for act in ACTS:
    for start in BEFORE:
        for way in ("store", "delete"):
            box = again(Box)()
            run(box, start)
            box.a = Hook(box, act)
            if way == "store":
                box.a = None
            else:
                del box.a
            said = taken()
            shown = names(box)
            del box
            print(act.__name__, *start, way, "|", said, "|", shown or "-", "|", taken())


# ---- __dict__ asked for, replaced and deleted on the way ----
def replaced(o: Box) -> None:
    o.__dict__ = {"z": Mark("z"), "a": Mark("a2")}


def deleted(o: Box) -> None:
    del o.__dict__


def asked(o: Box) -> None:
    log.append("sees:" + names(o))


AROUND: tuple[tuple[str, ...], ...] = ((), ("+b", "+a"), ("+x", "+a"), ("+a", "+x", "-a"))
for turn in (replaced, deleted, asked):
    for start in AROUND:
        for end in (("+c", "+a"), ("+y", "+b"), ("-a", "+a")):
            box = again(Box)()
            run(box, start)
            turn(box)
            said = taken()
            run(box, end)
            later = taken()
            shown = names(box)
            del box
            print(turn.__name__, *start, "then", *end, "|", said, "|", later, "|", shown or "-", "|", taken())


# ---- in a ring ----
class Ringed(Box):
    def join(self, other: Box) -> None:
        self.next = other


LINKS: tuple[tuple[str, ...], ...] = (("+a", "+b"), ("+b", "+a"), ("+x", "+a"), ("+a", "+x", "-a", "+a"))
for start in LINKS:
    for size in (1, 2, 3):
        ring = [type("Link", (Ringed,), {})() for _ in range(size)]
        for i, one in enumerate(ring):
            run(one, start)
            one.join(ring[(i + 1) % size])
        del one
        ring.clear()
        taken()
        gc.collect()
        print("ring", size, *start, "|", *sorted(taken().split()))     # in what order among themselves is D-04's
