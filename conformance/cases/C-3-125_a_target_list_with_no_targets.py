# clause: C-3-125
# spec: section 3 (assignment to a target list: one with no targets takes an iterable of no items)
# status: P1
# source: Python/codegen.c (codegen_assign and codegen_for: UNPACK_SEQUENCE with a count of 0), Python/bytecodes.c
#         (UNPACK_SEQUENCE and its forms for an exact tuple and an exact list), Python/ceval.c
#         (_PyEval_UnpackIterableStackRef: the iterator is asked for one item more, to tell "too many")
"""A target list with no targets. `[] = xs` and `() = xs` take an iterable of no items: an exact list or tuple by its
length, anything else by asking its iterator once. One item is a ValueError, a value that cannot be iterated a
TypeError, and the right-hand side is evaluated once either way. The same holds where a target list stands inside
another, and for the target of a `for` statement."""
from collections.abc import Iterator


class Counting:
    """An iterable that says how often its iterator was made and asked."""

    def __init__(self, items: list[int]) -> None:
        self.items = items
        self.made = 0
        self.asked = 0

    def __iter__(self) -> Iterator[int]:
        self.made += 1
        return self

    def __next__(self) -> int:
        self.asked += 1
        if self.items:
            return self.items.pop(0)
        raise StopIteration


def steps(count: int) -> Iterator[int]:
    try:
        yield from range(count)
    finally:
        print("  the generator is closed or ended")


def assigned() -> None:
    none: list[int] = []
    one: list[int] = [1]
    pair: tuple[int, ...] = (1, 2)
    [] = none
    () = none
    [] = ()
    () = iter(none)
    [] = steps(0)
    print("an empty list, an empty tuple, an empty iterator and an ended generator: taken")
    for label, value in (("a list of one", one), ("a tuple of two", pair), ("an iterator of one", iter(one))):
        try:
            [] = value
        except ValueError as e:
            print(label, type(e).__name__)
    counted = Counting([])
    () = counted
    print("an iterable of none: made", counted.made, "asked", counted.asked)
    counted = Counting([5, 6, 7])
    try:
        [] = counted
    except ValueError as e:
        print("an iterable of three:", type(e).__name__, "made", counted.made, "asked", counted.asked, "left", counted.items)
    number: object = 3
    try:
        [] = number  # type: ignore[misc]
    except TypeError as e:
        print("an int:", type(e).__name__)


def nested() -> None:
    row: list[list[int]] = [[], []]
    [[], []] = row
    a: int
    [a, []] = (1, [])
    print("inside another target list:", a)
    wrong: list[list[int]] = [[], [2]]
    try:
        [[], []] = wrong
    except ValueError as e:
        print("the second of two holds one:", type(e).__name__)
    turns = 0
    rows: list[list[int]] = [[], [], []]
    for [] in rows:
        turns += 1
    print("a for statement's target:", turns)
    try:
        for () in [[], [1]]:
            turns += 1
    except ValueError as e:
        print("its second item holds one:", type(e).__name__, turns)


assigned()
nested()
