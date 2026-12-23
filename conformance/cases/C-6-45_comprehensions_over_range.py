# clause: C-6-45
# spec: section 6 (range), section 2 (comprehensions)
# status: P1
# source: Objects/rangeobject.c (range_from_array, range_iter), Python/codegen.c (codegen_comprehension, codegen_sync_comprehension_generator)
"""The first iterable and the later clauses of an inlined comprehension. The first call
sees the enclosing scope, each later one sees the current bindings. A temporary bound
can already be dead when the first element is evaluated."""
import weakref
from collections.abc import Iterator


print("module", [i * i for i in range(4)])


class Table:
    n = 4
    pairs = {i: -i for i in range(1, n)}


print("class", list(Table.pairs.items()))


def forms(n: int) -> None:
    print("list", [i for i in range(n)], [i for i in range(1, n)], [i for i in range(n, -1, -2)])
    print("set", sorted({i % 3 for i in range(n)}), sorted({i for i in range(1, n)}),
          sorted({i for i in range(n, -1, -2)}))
    print("dict", list({i: i + 1 for i in range(n)}.items()), list({i: i for i in range(1, n)}.items()),
          list({i: -i for i in range(n, -1, -2)}.items()))
    last = -1
    print("nested", [(i, last := j) for i in range(n) if i % 2 for j in range(i) if j != 1], last)
    print("lambda", (lambda m: [i + m for i in range(m)])(n))


def generated(n: int) -> Iterator[list[int]]:
    yield [i for i in range(n)]
    yield [j for i in range(n) for j in range(i)]


for size in (0, 4):
    forms(size)
    print("generator", list(generated(size)))


def element(i: int) -> int:
    print("element", i)
    if i == 2:
        raise LookupError
    return i


def failing(n: int) -> None:
    i = 81
    try:
        print([element(i) for i in range(n)])
    except LookupError as exc:
        print("caught", type(exc).__name__, i)


failing(5)


def other(n: int) -> list[int]:
    print("other", n)
    return [8, 9]


def replace() -> int:
    globals()["range"] = other
    return 2


def site(n: int) -> list[int]:
    return [i for i in range(n)]


print("before", site(3))
try:
    print("during", [(i, j) for i in range(replace()) for j in range(i)])
    print("after", site(3))
finally:
    del globals()["range"]
print("restored", site(3))


class Count(int):
    def __index__(self) -> int:
        print("overridden index")
        return 12


class Bound:
    def __init__(self, value: int) -> None:
        print("bound", value)
        self.value = value

    def __index__(self) -> int:
        print("index", self.value)
        if self.value < 0:
            raise LookupError
        return self.value


def arguments(a: object, b: object, c: object) -> None:
    try:
        print("values", [i for i in range(a, b, c)])  # type: ignore[call-overload]
    except (ValueError, TypeError, LookupError) as exc:
        print("error", type(exc).__name__)


arguments(False, True, True)
arguments(Count(1), Count(5), Count(2))
arguments(2**80, 2**80 + 4, 1)
arguments(0, 1, 0)
arguments(Bound(1), Bound(5), Bound(0))
arguments(Bound(0), Bound(-1), Bound(0))
arguments(None, Bound(3), Bound(0))


def lifetime() -> None:
    refs: list[weakref.ReferenceType[Bound]] = []

    def limit() -> Bound:
        bound = Bound(3)
        refs.append(weakref.ref(bound))
        return bound

    def observe(i: int) -> tuple[int, bool]:
        return i, refs[0]() is None

    print("bound gone", [observe(i) for i in range(limit())])


lifetime()
