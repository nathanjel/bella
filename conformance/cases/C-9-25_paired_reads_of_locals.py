# clause: C-9-25
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""Two locals read side by side where one outlives the other: a chained comparison's links, a walrus in the last link, a
conditional operand, an augmented assignment, and a handler and a `finally` that read them after a division by zero; a
local bound on one path only, read where it is bound and where it is not (an UnboundLocalError, by its type); and two
generators that add to a local and to a global."""
from collections.abc import Iterator


number = 10


def local_operand(x: int) -> Iterator[int]:
    yield x + 1


def global_operand(x: int) -> Iterator[int]:
    yield number + 1


def pairs(a: int, b: int, c: int) -> None:
    print(a < b < c)
    print(a < b < (b := c))
    print(a + (b if c else a))
    d = a + b
    c += d
    print(c)
    try:
        print(a / (b - b))
    except ZeroDivisionError:
        print(a + c)
    finally:
        print(b + c)


def checked(flag: bool) -> None:
    if flag:
        x = [1]
    try:
        print(x[0])
    except UnboundLocalError:
        print("missing")


def compare_sizes() -> None:
    a = local_operand(10)
    b = global_operand(10)
    print(next(a), next(b))


pairs(1, 2, 3)
checked(True)
checked(False)
compare_sizes()
