# clause: C-9-23
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""A generator's locals read as operands before a `yield`, across one and in its handler and `finally`: resumed by `send`,
by `throw`, closed, and dropped unfinished; a `yield from` between a read and its use, a local replaced by what was
sent, an expression that raises before its first `yield`, and two generator expressions. What an operation is given
is what the local held when it was read; each row prints the answers and the deaths, in order."""
from collections.abc import Generator


class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        print("end", self.label)

    def __add__(self, other: object) -> str:
        print("add", self.label, other)
        return self.label


def waiting(name: str) -> Generator[str, str]:
    x = Logged(name)
    try:
        yield x + (yield x.label)
    except ValueError:
        print("caught", x.label)
        yield x + "retry"
    finally:
        print("finish", x.label)


def delegate() -> Generator[str, str, str]:
    got = yield "delegate"
    return got


def delegated() -> Generator[str, str]:
    x = Logged("parent")
    yield x + (yield from delegate())


def replaced() -> Generator[str, Logged]:
    x = Logged("old")
    yield x + (x := (yield "switch")).label
    print("new", x.label)


def interrupted() -> Generator[str, str]:
    x = Logged("index")
    a: list[str] = []
    try:
        yield x + a[0]
    except IndexError:
        yield x + "caught"
    print("after", x.label)


def run() -> None:
    g = waiting("send")
    print(next(g))
    print(g.send("value"))
    print(next(g, "stop"))
    g = waiting("throw")
    print(next(g))
    print(g.throw(ValueError("wrong")))
    g.close()
    g = waiting("close")
    print(next(g))
    g.close()
    g = waiting("abandoned")
    print(next(g))
    del g
    print("gone")
    h = delegated()
    print(next(h))
    print(h.send("back"))
    h.close()
    r = replaced()
    print(next(r))
    print(r.send(Logged("sent")))
    print(next(r, "over"))
    print(list(interrupted()))
    source = (Logged(str(i)) for i in range(3))
    values = (v + "expr" for v in source)
    print(next(values))
    values.close()
    print("closed")


run()
