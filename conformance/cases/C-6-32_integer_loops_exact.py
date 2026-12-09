# clause: C-6-32
# spec: section 6 (int)
# status: P1
# source: Objects/longobject.c (long_add, long_mod: l_mod's floor division, the result with the divisor's sign), Objects/rangeobject.c (range_new, range_iter), Python/bytecodes.c (FOR_ITER_RANGE, LOAD_GLOBAL)
"""A loop over range that adds up ints, as a compiled program's typed body runs it (phase 2, docs/typed-slice.md) and as its
boxed body does when the typed body's guards do not hold: the sum past the 63 bits of the runtime's tagged immediate and back,
big ints given as the start, negative starts, stops and steps with a positive and a negative divisor (Python's floor modulo),
empty ranges, `True` and an int subclass given where the annotation says int (the subclass's own operator runs), and the name
`range` rebound in the module's globals while the program runs, then deleted again."""
from collections.abc import Iterator


class Loud(int):
    def __add__(self, other: int) -> int:
        print("Loud.__add__", int(self), other)
        return int(self) + other


def run(start: int, n: int) -> int:
    total = start
    for i in range(n):
        total += i % 7
    return total


def between(start: int, a: int, b: int) -> int:
    total = start
    for i in range(a, b, -3):
        total += i % -7
    return total


def fixed() -> int:
    total = 0
    for i in range(10_000):
        total += i % 7
    return total


def fake(n: int) -> Iterator[int]:
    print("fake range", n)
    yield 100
    yield 200


edge = 2 ** 62 - 4
print("sums:", run(0, 0), run(0, 1), run(0, 10), run(0, 1000), run(5, -3), fixed())
print("past 63 bits:", [run(edge, n) - edge for n in (0, 3, 4, 5, 20)], run(edge, 5) > 2 ** 62 - 1, type(run(edge, 5)).__name__)
print("big starts:", run(2 ** 70, 9) - 2 ** 70, run(-(2 ** 70), 2) + 2 ** 70, run(-(2 ** 62), 3), run(-(2 ** 62) - 1, 3))
print("negative steps:", between(0, 10, -10), between(0, -1, -30), between(0, 5, 5), between(0, 0, 1), between(edge, 100, 0) - edge)
print("bool and a subclass:", run(True, 3), run(0, True), run(False, False), type(run(True, 0)).__name__)
print("a subclass's operator:", run(Loud(1), 3), type(run(Loud(5), 0)).__name__)
print("range rebound:", fixed())
globals()["range"] = fake
print("range rebound:", fixed(), run(0, 7))
del globals()["range"]
print("range restored:", fixed(), run(0, 7))
