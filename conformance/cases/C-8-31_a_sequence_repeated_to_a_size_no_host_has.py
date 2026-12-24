# clause: C-8-31
# spec: section 8 (allocation failure), section 6 (list, tuple, str, bytes, bytearray) (D-03)
# status: P1
# source: Objects/abstract.c (sequence_repeat), Objects/listobject.c (list_repeat, list_inplace_repeat), Objects/tupleobject.c (tuple_repeat),
#         Objects/unicodeobject.c (unicode_repeat, PyUnicode_New), Objects/bytesobject.c (bytes_repeat), Objects/bytearrayobject.c (bytearray_repeat, bytearray_irepeat)
"""A sequence repeated: to a size no host has, and as ever. Each of CPython's repeats checks the size by division before it
multiplies: a list, a tuple and a bytearray say MemoryError; a str says OverflowError where its characters times the count
pass `sys.maxsize` and MemoryError where they do not but no host has the memory, and bytes the same; an empty sequence is
empty whatever the count, at once. The counts stand around 2**62, where a size times a count wraps a machine word (review
A83: a compiled program had multiplied first, and walked an empty list count times). Then the same operators with counts
a program uses: the items in their order, a list repeated in place the same object and seen through its other names, a
count through `__index__`, counts of zero and below, a subclass's instance and what its repetition is, and an item's
references counted by its finaliser."""
import sys
from collections.abc import Callable


def outcome(run: Callable[[], object]) -> str:
    try:
        value = run()
    except (MemoryError, OverflowError, TypeError, ValueError) as e:
        return type(e).__name__ + (" " + repr(e.args) if isinstance(e, MemoryError) else "")
    return f"{type(value).__name__}:{len(value)}"   # type: ignore[arg-type]


def in_place(seq: object, count: object) -> object:
    seq *= count   # type: ignore[operator]
    return seq


class MyList(list[int]):
    pass


class MyTuple(tuple[int, ...]):
    pass


class MyStr(str):
    pass


class MyBytes(bytes):
    pass


class MyByteArray(bytearray):
    pass


COUNTS: list[tuple[str, int]] = [("2**60", 2**60), ("2**61", 2**61), ("2**62", 2**62), ("2**62+1", 2**62 + 1), ("maxsize", sys.maxsize),
                                 ("maxsize//2", sys.maxsize // 2), ("maxsize//4+1", sys.maxsize // 4 + 1), ("maxsize//8+1", sys.maxsize // 8 + 1)]
SOURCES: list[tuple[str, Callable[[], object]]] = [
    ("list0", lambda: []), ("list1", lambda: [7]), ("list4", lambda: [1, 2, 3, 4]), ("list8", lambda: [0] * 8),
    ("tuple0", lambda: ()), ("tuple1", lambda: (7,)), ("tuple4", lambda: (1, 2, 3, 4)),
    ("str0", lambda: ""), ("str1", lambda: "a"), ("str4", lambda: "abcd"), ("str1w", lambda: "\u0105"), ("str1x", lambda: "\U0001f600"),
    ("bytes0", lambda: b""), ("bytes1", lambda: b"a"), ("bytes4", lambda: b"abcd"),
    ("bytearray0", lambda: bytearray()), ("bytearray1", lambda: bytearray(b"a")), ("bytearray4", lambda: bytearray(b"abcd")),
    ("MyList0", lambda: MyList()), ("MyList2", lambda: MyList([1, 2])), ("MyTuple0", lambda: MyTuple()), ("MyTuple2", lambda: MyTuple((1, 2))),
    ("MyStr0", lambda: MyStr("")), ("MyStr2", lambda: MyStr("ab")), ("MyBytes0", lambda: MyBytes(b"")), ("MyBytes2", lambda: MyBytes(b"ab")),
    ("MyByteArray0", lambda: MyByteArray()), ("MyByteArray2", lambda: MyByteArray(b"ab")),
]
FORMS: list[tuple[str, Callable[[Callable[[], object], int], object]]] = [
    ("left", lambda make, count: make() * count),   # type: ignore[operator]
    ("right", lambda make, count: count * make()),   # type: ignore[operator]
    ("in place", lambda make, count: in_place(make(), count)),
]


def repeated(run: Callable[[Callable[[], object], int], object], make: Callable[[], object], count: int) -> str:
    return outcome(lambda: run(make, count))


def no_host_has() -> None:
    for name, make in SOURCES:
        for form, run in FORMS:
            row = [repeated(run, make, count) for _, count in COUNTS]
            if len(set(row)) == 1:
                print(name, form, "every count:", row[0])
            else:
                print(name, form, *(f"{label}={got}" for (label, _), got in zip(COUNTS, row, strict=True)))
    # a count past the index type is refused before the sequence is asked
    for name in ("list1", "list0", "str1", "bytes0", "tuple4"):
        make = dict(SOURCES)[name]
        print(name, "2**63", repeated(FORMS[0][1], make, 2**63), repeated(FORMS[1][1], make, 2**63), repeated(FORMS[2][1], make, 2**63),
              "-2**63-1", repeated(FORMS[0][1], make, -(2**63) - 1))
    # the list is as it was after a repetition in place that failed
    kept = [1, 2, 3]
    also = kept
    try:
        kept *= 2**62
    except MemoryError as e:
        print("in place failed", e.args, kept, also is kept)
    array = bytearray(b"xyz")
    try:
        array *= 2**62
    except MemoryError as e:
        print("bytearray in place failed", e.args, array)


def no_index(seq: object, count: object, swapped: bool) -> str:
    return outcome(lambda: count * seq if swapped else seq * count)   # type: ignore[operator]


class Count:
    def __init__(self, n: int) -> None:
        self.n = n

    def __index__(self) -> int:
        print("  index asked")
        return self.n


class Item:
    live = 0

    def __init__(self, name: str) -> None:
        self.name = name
        Item.live += 1

    def __del__(self) -> None:
        Item.live -= 1
        print("  gone", self.name)

    def __repr__(self) -> str:
        return self.name


def as_ever() -> None:
    for count in (-3, -1, 0, 1, 2, 3, 5):
        print(count, [1, 2, 3] * count, count * (1, 2), "ab" * count, count * b"xy", bytearray(b"z") * count,
              in_place([4, 5], count), in_place((6,), count), in_place("cd", count), in_place(b"e", count), in_place(bytearray(b"fg"), count))
    # in place: the same list, seen through its other name; a tuple, a str and bytes are new objects under the one name
    x = [1, 2]
    y = x
    x *= 3
    print(x, y is x, len(y))
    x *= 1
    print(x, y is x)
    x *= 0
    print(x, y is x, y)
    x *= 5
    print(x, y is x)
    t: tuple[int, ...] = (1, 2)
    u = t
    t *= 2
    print(t, u, u is t)
    b = bytearray(b"ab")
    c = b
    b *= 3
    print(b, c is b)
    b *= -1
    print(b, c is b, c)
    # a list that holds itself
    loop: list[object] = [0]
    loop[0] = loop
    loop *= 3
    print(len(loop), loop[0] is loop, loop[2] is loop)
    # the count through __index__, asked once; a count that is no index
    print([0] * Count(3), Count(2) * "ab", in_place([1], Count(0)), (1,) * Count(-1))
    bad: object
    for bad in (2.0, "2", None, [2]):
        print(type(bad).__name__, no_index([1], bad, False), no_index((1,), bad, True), outcome(lambda: in_place([1], bad)))  # noqa: B023
    # a subclass's instance: the result is the base type's, in place it is the instance
    for name, made in (("MyList", MyList([1, 2])), ("MyTuple", MyTuple((1, 2))), ("MyStr", MyStr("ab")), ("MyBytes", MyBytes(b"ab")),
                       ("MyByteArray", MyByteArray(b"ab"))):
        twice = made * 2
        once = made * 1
        none = made * 0
        same = in_place(made, 2)
        print(name, type(twice).__name__, twice, type(once).__name__, once, once is made, type(none).__name__, none,
              type(same).__name__, same, same is made)
    # each copy holds its item: an item goes when the last list that holds it does
    item = Item("item")
    many = [item] * 4
    more = many * 2
    del item
    print(len(many), len(more), Item.live)
    many *= 0
    print("emptied", Item.live)
    more.clear()
    print("cleared", Item.live)
    pair = [Item("a"), Item("b")]
    pair *= 2
    print(pair, Item.live)
    pair *= -1
    print(pair, Item.live)


no_host_has()
as_ever()
