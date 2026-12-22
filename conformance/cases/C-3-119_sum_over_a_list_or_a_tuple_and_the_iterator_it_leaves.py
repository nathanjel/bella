# clause: C-3-119
# spec: section 3 (sum), section 6 (int, float, list, tuple)
# status: P1
# source: Python/bltinmodule.c (builtin_sum_impl), Objects/listobject.c (listiter_next, listiter_setstate, list_repeat), Objects/tupleobject.c (tupleiter_next)
"""`sum` over a list, a tuple and their iterators, and a list made by repeating one: the totals where the items change
kind on the way (immediate ints, bools, ints past a machine word, floats, objects with `__radd__`), where a total leaves
the machine word and comes back, and what `sum` leaves behind: the iterator it was given stands past the item that
failed unless that item's own code moved it, an exhausted one stays exhausted, and what an item's `__radd__` does to the
list or to the iterator is what the next fetch finds, since `sum` asks the iterator each time. A compiled program may add
the plain items of a list where they lie (phase 2.5); the rows are the results that must not change, not proof it did."""
# ruff: noqa: RUF005  # a start given as a list is what the row is about
from collections.abc import Callable, Iterable, Iterator, Sequence


def line(*parts: object) -> None:
    print(*parts)


def outcome(f: Callable[[], object]) -> str:
    try:
        return repr(f())
    except (TypeError, ValueError, OverflowError) as exc:
        return type(exc).__name__


def kind(value: object) -> str:
    return f"{type(value).__name__} {value!r}"


def total(values: Iterable[object], *start: object) -> object:
    """`sum` of items its annotations do not describe, given as they are."""
    return sum(values, *start)  # type: ignore[type-var]


BIG = 2 ** 62       # past an immediate int and inside a machine word
WORD = 2 ** 63      # past a machine word

line("-- totals of ints and bools")
line(kind(sum([])), kind(sum(())), kind(sum([1, 2, 3])), kind(sum((1, 2, 3))), kind(sum([True, True, False])), kind(sum((True,))))
line(kind(sum([], 5)), kind(sum([1, 2], 5)), kind(sum([1, 2], start=-3)), kind(sum([], True)), kind(sum([1], True)), kind(sum([True], True)))
line(kind(sum([1, True, 2, False, 3])), kind(sum([-1, -2, -3])), kind(sum([0] * 7)), kind(sum([True] * 1000)), kind(sum([False] * 1000)))
line(kind(sum(list(range(1000)))), kind(sum(tuple(range(-500, 500)))), kind(sum([7] * 100, 1)))

line("-- at the edges of the immediate int and of the machine word")
line(sum([BIG - 1, 1]), sum([BIG - 1, BIG - 1]), sum([BIG, BIG]), sum([-BIG, -BIG]), sum([-BIG - 1, -1, -BIG]))
line(sum([WORD - 1]), sum([WORD - 1, 1]), sum([WORD - 2, 1, 1]), sum([1, WORD - 2, 1]), sum([-WORD, -1]), sum([-WORD + 1, -1, -1]))
line(sum([WORD - 1, 1, -1, -1]), sum([WORD - 1, True, -WORD, 5]), sum([WORD, -WORD, 1, 2]), sum([2 ** 100, 1, 2, -(2 ** 100)]))
line(sum([BIG - 1] * 4), sum([-BIG] * 4), sum([BIG - 1, BIG - 1, 1, 1]), sum((BIG - 1, BIG - 1, 1, 1, -WORD)), sum([1, 2], WORD - 3), sum([1, 2], WORD - 2))
line(sum([1, 2, 3], BIG), sum([1, 2, 3], -WORD), sum([1, 2, 3], WORD), sum([1, 2, 3], 2 ** 200) == 2 ** 200 + 6)
edges: list[int] = [BIG - 1, -BIG, BIG, -BIG - 1, WORD - 1, -WORD, WORD, -WORD - 1, 0, 1, -1]
line([sum([a, b]) == a + b for a in edges for b in edges].count(True), [sum((a, b, a)) == a + b + a for a in edges for b in edges].count(True))
line([sum([1, a, True, b, 2]) == a + b + 4 for a in edges for b in edges].count(True), [sum([a, b], a) == a + b + a for a in edges for b in edges].count(True))

line("-- floats, and ints among them")
line(sum([0.5, 0.25]), sum([0.1] * 10), sum([0.1] * 10) == 1.0, sum([1e16, 1.0, -1e16]), sum([1e308, 1e308, -1e308]), sum([1.5], 2), sum([1.5, 2], 2.5))
line(sum([1, 2.5, 3]), sum([1, 2, 3, 0.5]), sum((1, 2, 3, 0.5, 4, True)), sum([0.5, True, False, 2]), sum([0.5, BIG, 1]), sum([0.5, WORD, -WORD]))
line(sum([-0.0]), sum([-0.0], -0.0), sum([-0.0, -0.0], -0.0), sum([0.0, -0.0], -0.0), sum([], -0.0), sum([1e-320, 1e-320]), sum([5e-324] * 4))
line(sum([float("inf"), 1.0]), sum([float("inf"), float("-inf")]), sum([float("nan"), 1.0]), sum([1.0, float("inf"), float("inf")]), sum([1e308] * 3))
line(outcome(lambda: sum([0.5, 2 ** 2000])), outcome(lambda: sum([2 ** 2000, 0.5])), outcome(lambda: sum([1, 2 ** 2000], 0.5)), sum([0.5, 2 ** 1000]) == 0.5 + 2 ** 1000)
line(sum([0.1, 0.2, 0.3]), sum((0.1, 0.2, 0.3)), sum([0.1, 0.2, 0.3], 0.0), sum([1, 0.1, 0.2, 0.3]), sum([0.1, 0.2, 0.3, 1]), sum([3, 0.1, -3, 0.2]))
line(sum([1.5, 2.5j]), sum([1, 2.5j, 0.5]), sum([0.5, 1, True], 1j), kind(sum([1.0, 2.0])), kind(sum([1, 2.0])), kind(sum([True, 2.0])), kind(sum([2.0], True)))


class Whole(int):
    """An int subclass that inherits its arithmetic: the total with it is int's own answer, an int."""


class Part(float):
    """A float subclass: no item of the float loop, so its `+` is asked."""

    def __radd__(self, other: object) -> Part:
        line("  Part.__radd__", other)
        return Part(float(self) + 100.0)


line("-- subclasses among the items")
line(kind(sum([Whole(3), 4])), kind(sum([4, Whole(3)])), kind(sum([Whole(3)])), kind(sum([], Whole(3))), kind(sum([1], Whole(3))), kind(sum([Whole(3), 0.5])))
line(kind(sum([1.5, Whole(3)])), kind(sum([1.5, Part(2.0)])), kind(sum([1, Part(2.0), 3])), kind(sum([Part(2.0)])), kind(sum([Part(2.0), 1.5])))


class Adds:
    """An item that says when it is added to the total and does something first."""

    def __init__(self, name: str, value: int, before: Callable[[], None] | None = None) -> None:
        self.name = name
        self.value = value
        self.before = before

    def __radd__(self, other: float) -> float:
        line(f"  {self.name}.__radd__ {other}")
        if self.before is not None:
            self.before()
        return other + self.value


def grows() -> None:
    values: list[object] = [1, 2]
    values.append(Adds("grow", 10, lambda: values.extend([100, 200])))
    values.append(3)
    line("grown during the sum:", total(values), len(values))


def shrinks() -> None:
    values: list[object] = [1, 2]
    values.append(Adds("shrink", 10, lambda: values.__delitem__(slice(1, None))))
    values.extend([3, 4, 5])
    line("shrunk during the sum:", total(values), values)


def clears() -> None:
    values: list[object] = [1, 2]
    values.append(Adds("clear", 10, values.clear))
    values.extend([3, 4, 5])
    line("cleared during the sum:", total(values), values)


def replaces() -> None:
    values: list[object] = [1, 2]

    def swap() -> None:
        values[3] = 1000
        values[0] = "never read again"

    values.append(Adds("replace", 10, swap))
    values.extend([3, 4])
    line("an item replaced during the sum:", total(values), values[3])


def steps() -> None:
    values: list[object] = [1, 2]
    walk = iter(values)
    values.append(Adds("step", 10, lambda: line("  skipped", next(walk))))
    values.extend([3, 4, 5])
    line("the iterator stepped during the sum:", total(walk), list(walk))


def twice() -> None:
    values: list[object] = [1]
    values.append(Adds("first", 10, lambda: values.append(Adds("second", 1000, lambda: values.append(7)))))
    line("an item that adds an item that adds an item:", total(values), len(values))


def after_floats() -> None:
    values: list[object] = [0.5, 1.5]
    values.append(Adds("grow", 10, lambda: values.extend([0.25, 2, True])))
    line("grown after floats:", total(values), len(values))


line("-- an item that changes the list or the iterator")
grows()
shrinks()
clears()
replaces()
steps()
twice()
after_floats()


def left(walk: Iterator[object]) -> list[object]:
    return [walk.__length_hint__(), list(walk), next(walk, "end")]  # type: ignore[attr-defined]


def partly() -> None:
    line("-- the iterator sum is given, and the one it leaves")
    makers: tuple[Callable[[list[object]], Sequence[object]], ...] = (list, tuple)
    for make in makers:
        name = type(make([])).__name__
        values = make([1, 2, 3, 4, 5])
        walk = iter(values)
        line(name, next(walk), next(walk), total(walk), left(walk))
        walk = iter(values)
        line(name, total(walk), total(walk), total(walk, 9), left(walk))
        rows: list[list[object]] = [[1, 2, "three", 4, 5], [0.5, 1.5, None, 2.5, 3], [0.5, 2 ** 2000, 1.5, 2], [1, 2 ** 2000, 0.5, None, 3]]
        for items in rows:
            walk = iter(make(items))
            line(name, outcome(lambda: total(walk)), left(walk))  # noqa: B023
            walk = iter(make(items))
            line(name, outcome(lambda: total(walk)), outcome(lambda: total(walk)), left(walk))  # noqa: B023
    grown = [1, 2, 3]
    walk = iter(grown)
    first = total(walk)
    grown.append(4)
    line("exhausted, then the list grows:", first, total(walk), next(walk, "end"), sum(grown))
    walk = iter(grown)
    first = next(walk)
    grown.append(5)
    line("not exhausted, then the list grows:", first, total(walk), next(walk, "end"))
    back = reversed(grown)
    line("reversed:", next(back), sum(back), next(back, "end"), sum(reversed((1, 2, 3))), sum(reversed([0.5, 1, True])))


def states() -> None:
    line("-- an iterator put where a program says")
    values = [10, 20, 30, 40]
    for state in (0, 2, 4, 9, -1, -7):
        walk = iter(values)
        walk.__setstate__(state)  # type: ignore[attr-defined]
        line("list at", state, sum(walk), next(walk, "end"), walk.__reduce__()[1:])
    pair = (10, 20, 30, 40)
    for state in (0, 2, 4, 9, -1, -7):
        walk = iter(pair)
        walk.__setstate__(state)  # type: ignore[attr-defined]
        line("tuple at", state, sum(walk), next(walk, "end"), walk.__reduce__()[1:])
    walk = iter(values)
    line("reduced before:", walk.__reduce__()[1:], next(walk), walk.__reduce__()[1:], sum(walk), walk.__reduce__()[1:])
    walk = iter(values)
    walk.__setstate__(-1)  # type: ignore[attr-defined]
    below = sum(walk)
    walk.__setstate__(1)  # type: ignore[attr-defined]
    line("below its start, then put back:", below, sum(walk), next(walk, "end"))


partly()
states()


class Renamed(list[int]):
    """A list subclass whose own methods `sum` does not ask: the iterator reads the items."""

    def __getitem__(self, index: object) -> int:  # type: ignore[override]
        line("  Renamed.__getitem__")
        return 99

    def __len__(self) -> int:
        line("  Renamed.__len__")
        return 0


class Own(list[int]):
    """A list subclass with an `__iter__` of its own, which `sum` does ask."""

    def __iter__(self) -> Iterator[int]:
        line("  Own.__iter__")
        return iter([100, 200])


class Pair(tuple[int, ...]):
    def __iter__(self) -> Iterator[int]:
        line("  Pair.__iter__")
        return iter([7])


def stream() -> Iterator[int]:
    yield 1
    yield BIG
    yield 2


line("-- other iterables")
line(sum(Renamed([1, 2, 3])), sum(Own([1, 2, 3])), sum(Pair((1, 2, 3))), sum(stream()), sum({1: "a", 2: "b"}), sum({5}), sum(range(5)), sum(x for x in [1, 2]))
line(sum([[1], [2, 3]], []), sum([(1,), (2,)], ()), sum([[1]], [0]), outcome(lambda: total(["a", "b"])), outcome(lambda: total([1, "b"])), outcome(lambda: total([1, None, 2])))
line(outcome(lambda: total([], "")), outcome(lambda: total([], b"")), outcome(lambda: total([], bytearray())), outcome(lambda: total([1], [2])))
line(outcome(lambda: total(5)))  # type: ignore[arg-type]


class Gone:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        line("  gone", self.name)

    def __repr__(self) -> str:
        return f"Gone({self.name})"

    def __radd__(self, other: object) -> str:
        line(f"  {self.name}.__radd__ {other!r}")
        return f"{other}+{self.name}"

    def __add__(self, other: object) -> str:
        line(f"  {self.name}.__add__ {other!r}")
        return f"{self.name}+{other}"


def lifetimes() -> None:
    line("-- when the items and the start die")
    line(total([1, 2, Gone("a")]))
    line(outcome(lambda: total([1, Gone("b"), 2])))
    line(outcome(lambda: total(iter([Gone("c")]), Gone("start"))))
    line(outcome(lambda: total((Gone(str(n)) for n in range(2)), 0)))
    held = [Gone("held")] * 3
    line(len(held), held[0] is held[2])
    del held[0]
    line("one of three let go of")
    del held
    line("all let go of")


lifetimes()


class Count:
    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        line("  __index__", self.value)
        return self.value


def repeats() -> None:
    line("-- a list made by repeating one")
    line([True] * 5, [1, 2] * 3, 3 * [1, 2], [None] * 2, [0.5] * 3, [BIG] * 2, [[]] * 3, [1] * 0, [1] * -4, [] * 5, [1] * True, [1, 2] * False)
    line([7] * Count(3), Count(2) * [7], [7] * Whole(2), outcome(lambda: [7] * 2.0), outcome(lambda: [7] * "2"), outcome(lambda: [7] * None))  # type: ignore[operator]
    one: list[list[int]] = [[]]
    three = one * 3
    three[0].append(1)
    line(three, three[0] is three[2], three[0] is one[0], len(one), type(Renamed([1]) * 2).__name__, type(Own([1]) * 2).__name__)
    flags = [True] * 30
    for i in range(2, 30):
        if flags[i]:
            for j in range(i * i, 30, i):
                flags[j] = False
    line(sum(flags), flags.count(True), sum(flags[2:]), sum(flags, 1000), sum(tuple(flags)), sum(iter(flags)), sum(reversed(flags)))
    grown = [1, 2]
    same = grown
    grown *= 3
    line(grown, same is grown, sum(grown), len([0] * 100000), sum([1] * 100000), sum([0.5] * 100000), sum([True] * 100000, 0.5))


repeats()
