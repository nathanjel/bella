# clause: C-7-107
# spec: section 7 (traceback, formatting from source maps), section 8 (the recursion limit, D-17), section 9 (lifetimes) (D-06)
# status: P1
# source: Python/ceval.c (clear_thread_frame, the exception's unwinding: PyTraceBack_Here per frame left), Lib/traceback.py
#         (extract_tb, extract_stack), Python/_warnings.c (the frame a stacklevel names)
"""A function's frame ends in one of two ways: the function returns, or an exception leaves it. Only the second adds an
entry to the exception's traceback, and the frame's locals then live as long as the traceback does. Most functions here
have no `try` and no `with` of their own (most functions have none), and return in every way a function can: from its
last statement, from inside loops, from one branch, by a bare `return`, by falling off its end, with a value whose making
raises, with a closure or a generator that fails later. Each row prints the entries of the traceback an exception gathered
on its way out (function and line), or the running stack's functions, or the order in which locals die and the function
and line that were running then: a temporary and a loop's iterator die while the function is still the running one, a
local when its frame is cleared, by which time the caller is."""
import sys
import traceback
import warnings
from collections.abc import Callable, Iterator

log: list[str] = []


class X:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append("dies " + self.name)


class Spiteful:
    """Its finaliser raises: reported to sys.unraisablehook, never raised into the function that let go of it."""

    def __del__(self) -> None:
        raise KeyError("from a finaliser")


def entries(run: Callable[[], object]) -> str:
    """The traceback's entries below this function, as `name:line`, or what `run` returned."""
    try:
        return f"returned {run()!r}"
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)
        return f"{type(e).__name__} through " + " ".join(f"{f.name}:{f.lineno}" for f in tb[1:])


def unraisable(args: sys.UnraisableHookArgs) -> None:
    log.append("unraisable " + (args.exc_type.__name__ if args.exc_type is not None else "?"))


sys.unraisablehook = unraisable


def fails(n: int) -> int:
    return 10 // n


def middle(n: int) -> int:
    return fails(n) + 1


def outer(n: int) -> int:
    value = middle(n)
    return value * 2


def in_loops(stop: int) -> int:
    total = 0
    for i in range(5):
        j = 0
        while j < 3:
            if i * 3 + j == stop:
                return total
            total += fails(4 - i - j)
            j += 1
    return -1


def falls_off(n: int) -> None:
    if n:
        fails(n - 1)


def by_branch(n: int) -> str:
    if n > 1:
        return "many"
    elif n == 1:
        return "one"
    return "none" + str(fails(n))


def catches(n: int) -> int:
    try:
        return fails(n)
    except ZeroDivisionError:
        return -1


def over_a_catcher(n: int) -> int:
    first = catches(0)
    return first + fails(n)


def down(n: int) -> int:
    if n == 0:
        return fails(0)
    return down(n - 1) + 1


def raises_from(n: int) -> int:
    if n == 0:
        raise ValueError("no")
    return n


def chained(n: int) -> int:
    return raises_from(n) + raises_from(n - 1)


def exhausts(n: int) -> int:
    total = 0
    for i in range(n):
        for j in range(i):
            total += fails(i + j)
    return total


def bare(n: int) -> None:
    if n:
        return
    fails(n)


def returns_deleted(n: int) -> int:
    value = n
    if n > 1:
        del value
    return value


def makes_closure(n: int) -> Callable[[], int]:
    def read() -> int:
        return fails(n)
    return read


def counts_down(n: int) -> Iterator[int]:
    while True:
        yield fails(n)
        n -= 1


def makes_generator(n: int) -> Iterator[int]:
    return counts_down(n)


class Shape:
    def __init__(self, side: int) -> None:
        self.side = fails(side)

    @property
    def area(self) -> int:
        return fails(self.side - 5)

    def scaled(self, by: int) -> int:
        return self.side * fails(by)

    def __len__(self) -> int:
        return fails(0)


print("-- the entries an exception gathers")
print("outer(5):", entries(lambda: outer(5)))
print("outer(0):", entries(lambda: outer(0)))
print("outer(0) again:", entries(lambda: outer(0)))
print("outer(2) after:", entries(lambda: outer(2)))
print("in_loops(2):", entries(lambda: in_loops(2)))
print("in_loops(7):", entries(lambda: in_loops(7)))
print("in_loops(99):", entries(lambda: in_loops(99)))
print("falls_off(0):", entries(lambda: falls_off(0)))
print("falls_off(2):", entries(lambda: falls_off(2)))
print("falls_off(1):", entries(lambda: falls_off(1)))
print("by_branch(2):", entries(lambda: by_branch(2)))
print("by_branch(1):", entries(lambda: by_branch(1)))
print("by_branch(0):", entries(lambda: by_branch(0)))
print("over_a_catcher(5):", entries(lambda: over_a_catcher(5)))
print("over_a_catcher(0):", entries(lambda: over_a_catcher(0)))
print("down(3):", entries(lambda: down(3)))
print("chained(1):", entries(lambda: chained(1)))
print("chained(2):", entries(lambda: chained(2)))
print("exhausts(4):", entries(lambda: exhausts(4)))
print("exhausts(0):", entries(lambda: exhausts(0)))
print("bare(1):", entries(lambda: bare(1)))
print("bare(0):", entries(lambda: bare(0)))
print("returns_deleted(1):", entries(lambda: returns_deleted(1)))
print("returns_deleted(2):", entries(lambda: returns_deleted(2)))
print("makes_closure(0)():", entries(lambda: makes_closure(0)()))
print("makes_closure(5)():", entries(lambda: makes_closure(5)()))
print("list(makes_generator(1)):", entries(lambda: list(makes_generator(1))))
print("lambda:", entries(lambda: (lambda n: fails(n))(0)))
print("Shape(0):", entries(lambda: Shape(0)))
print("Shape(2).area:", entries(lambda: Shape(2).area))
print("Shape(1).area:", entries(lambda: Shape(1).area))
print("Shape(2).scaled(0):", entries(lambda: Shape(2).scaled(0)))
print("len(Shape(2)):", entries(lambda: len(Shape(2))))
print("sorted(key=fails):", entries(lambda: sorted([2, 1, 0], key=fails)))
print("map(middle):", entries(lambda: list(map(middle, [5, 0]))))


def stack_here() -> list[str]:
    return [f.name for f in traceback.extract_stack()]


def stack_middle(n: int) -> list[str]:
    if n:
        return stack_middle(n - 1)
    return stack_here()


def stack_outer() -> list[str]:
    names = stack_middle(2)
    return names + ["|"] + stack_here()


def warns() -> None:
    warnings.warn("from warns", UserWarning, stacklevel=2)


def calls_warns() -> None:
    warns()


def warned(run: Callable[[], None]) -> str:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        run()
    return ", ".join(f"{w.category.__name__} at line {w.lineno}" for w in caught)


print("-- the running stack")
print("stack_outer():", " ".join(stack_outer()))
print("stack_outer() again:", " ".join(stack_outer()))
print("after a failure:", entries(lambda: outer(0)), "|", " ".join(stack_outer()))
print("a warning's line:", warned(calls_warns))


def keeps_local(n: int) -> int:
    held = X("held")
    return fails(n) + len(held.name)


def lets_go(n: int) -> int:
    first = X("first")
    second = X("second")
    log.append("made " + second.name)
    if n:
        del first
        log.append("after first")
    return n


def spiteful(n: int) -> int:
    thing = Spiteful()
    if n:
        del thing
        log.append("let go")
    return fails(n)


def under() -> str:
    """The function and line that were running when a finaliser was called: the entry before the finaliser's own."""
    f = traceback.extract_stack()[-3]
    return f"{f.name}:{f.lineno}"


class Sees:
    """Its finaliser says what was running, and then raises."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append(f"{self.name} dies under {under()}")
        raise KeyError(self.name)


class Walk:
    """An iterator of its own, which says what was running when it died."""

    def __init__(self, n: int) -> None:
        self.n = n

    def __iter__(self) -> Walk:
        return self

    def __next__(self) -> int:
        if self.n == 0:
            raise StopIteration
        self.n -= 1
        return self.n

    def __del__(self) -> None:
        log.append(f"walk dies under {under()}")


def local_at_return(n: int) -> int:
    seen = Sees("local")
    log.append("made " + seen.name)
    return n + 17


def temporary_at_return(n: int) -> int:
    return (Sees("temporary"), n + 17)[1]


def parameter_at_return(seen: object, n: int) -> int:
    return n + 17


def deleted_before_return(n: int) -> int:
    seen = Sees("deleted")
    log.append("made " + seen.name)
    del seen
    return n + 17


def local_at_failure(n: int) -> int:
    seen = Sees("kept")
    log.append("made " + seen.name)
    return fails(n)


def leaves_a_loop(n: int, at: int) -> int:
    for i in Walk(n):
        if i == at:
            return i
    return -1


def events(label: str, run: Callable[[], object]) -> None:
    log.clear()
    kept: list[BaseException] = []
    try:
        log.append(f"returned {run()!r}")
    except Exception as e:
        log.append(type(e).__name__)
        kept.append(e)
    log.append("handled")
    kept.clear()
    log.append("dropped")
    print(f"{label}: {', '.join(log)}")
    log.clear()


print("-- when the locals die")
events("keeps_local(2)", lambda: keeps_local(2))
events("keeps_local(0)", lambda: keeps_local(0))
events("lets_go(0)", lambda: lets_go(0))
events("lets_go(1)", lambda: lets_go(1))
events("spiteful(1)", lambda: spiteful(1))
events("spiteful(0)", lambda: spiteful(0))
events("local_at_return(0)", lambda: local_at_return(0))
events("temporary_at_return(0)", lambda: temporary_at_return(0))
events("parameter_at_return(Sees, 0)", lambda: parameter_at_return(Sees("parameter"), 0))
events("deleted_before_return(0)", lambda: deleted_before_return(0))
events("local_at_failure(0)", lambda: local_at_failure(0))
events("leaves_a_loop(3, 1)", lambda: leaves_a_loop(3, 1))
events("leaves_a_loop(3, 9)", lambda: leaves_a_loop(3, 9))
print("after them:", entries(lambda: outer(0)))

reached = [0]


def plain_depth(n: int) -> int:
    reached[0] = n
    return plain_depth(n + 1)


def nest(n: int) -> int:
    return nest(n - 1) + 1 if n else 0


def limit_row(limit: int) -> str:
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(limit)
    try:
        plain_depth(0)
        return "no error"
    except RecursionError as e:
        tb = traceback.extract_tb(e.__traceback__)
        return f"RecursionError at {reached[0]}, {len(tb)} entries, the last in {tb[-1].name}"
    finally:
        sys.setrecursionlimit(old)


print("-- the recursion limit")
print("limit 120:", limit_row(120))
print("limit 120 again:", limit_row(120))
print("limit 300:", limit_row(300))
print("and after:", nest(200), entries(lambda: down(40)).count("down:"))
