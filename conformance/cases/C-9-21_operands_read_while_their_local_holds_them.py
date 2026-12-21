# clause: C-9-21
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""Operations whose operands are locals: an attribute and an item stored, read and deleted, an in-place operation, a
truth, a negation, an identity; a stored value whose displaced one has a finaliser and a weak reference's callback that
look at the new one; an operation during which a call deletes the variable through its cell; `+` and `+=` of lists,
strs, bytes and tuples that have another name; `sorted`, `sum`, `join` and `reduce` over a local; and the tuples `zip`,
`enumerate`, a dict's items and `product` give, kept in a local across the next step. Nothing is reused or ended because
an operand's local is its only holder: each row prints the results and the deaths, in order."""
from functools import reduce
from itertools import product
from collections.abc import Callable
from weakref import ref


class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        print("end", self.label)

    def __iadd__(self, other: int) -> Logged:
        self.label += str(other)
        return self

    def __neg__(self) -> Logged:
        return self


class Holding:
    field: Logged


def ownership() -> None:
    h = Holding()
    x = Logged("saved")
    r = ref(x)
    h.field = x
    a: list[object] = [None]
    i = 0
    a[i] = x
    d: dict[str, Logged] = {}
    key = "name"
    d[key] = x
    x += 2
    print(not x, -x is x, h.field.label)
    del x
    print(h.field is a[i], d[key] is r())
    del h.field
    del a[i]
    print(d[key].label)
    del d[key]
    print(r() is None)


class Watching:
    def __init__(self, look: Callable[[], str]) -> None:
        self.look = look

    def __del__(self) -> None:
        print("during del", self.look())


def callbacks() -> None:
    new = Logged("new")
    w = ref(new)

    def look() -> str:
        value = w()
        return value.label if value is not None else "gone"

    def see(old: ref[Watching]) -> None:
        print("during weak", look(), old() is None)

    old = Watching(look)
    probe = ref(old, see)
    items: list[object] = [old]
    del old
    items[0] = new
    print("after", probe() is None, items[0] is new)
    del new
    del items[0]


class Rebinding:
    def __init__(self, change: Callable[[], None]) -> None:
        object.__setattr__(self, "change", change)

    change: Callable[[], None]
    field: int

    def __del__(self) -> None:
        print("gone")

    def __add__(self, rhs: object) -> int:
        self.change()
        return 2

    def __getitem__(self, key: int) -> int:
        self.change()
        return 3

    def __eq__(self, other: object) -> bool:
        self.change()
        return True

    def __setattr__(self, name: str, value: object) -> None:
        self.change()
        print("stored", name, value)

    def __index__(self) -> int:
        self.change()
        return 0


def closing() -> None:
    x: Rebinding
    def clear() -> None:
        nonlocal x
        del x
        print("deleted")

    x = Rebinding(clear)
    print("add", x + 1)
    x = Rebinding(clear)
    print("get", x[1])
    x = Rebinding(clear)
    print("eq", x == 1)
    x = Rebinding(clear)
    x.field = 7
    x = Rebinding(clear)
    seq = [42]
    print("index", seq[x])


def sequences(n: int) -> None:
    a = [n]
    alias = a
    b = [n + 1]
    print(a + b, a)
    a += b
    print(alias is a, alias)
    s = str(n)
    t = s
    print(s + s)
    s += s
    print(s, t)
    data = s.encode()
    kept = data
    print(data + data)
    data += data
    print(data, kept)
    row: tuple[int, ...] = (n,)
    first = row
    print(row + row)
    row += row
    print(row, first)
    print(sorted(a), sum(a), "".join([t, s]), reduce(int.__add__, a))


def recycled() -> None:
    z = zip([1, 2], [3, 4], strict=True)
    a = next(z)
    print(a + next(z), a)
    en = enumerate(["a", "b"])
    b = next(en)
    print(b + next(en), b)
    it = iter({"a": 1, "b": 2}.items())
    c = next(it)
    print(c + next(it), c)
    p = product([1, 2], [3])
    d = next(p)
    print(d + next(p), d)


ownership()
callbacks()
closing()
sequences(7)
recycled()
