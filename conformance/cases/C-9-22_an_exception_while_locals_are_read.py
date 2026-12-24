# clause: C-9-22
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython) (D-06)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""An operation that raises while its operands are locals: caught in the caller, caught in the function with the local
deleted in the handler, leaving through a `finally` that keeps the exception and its traceback, inside a loop that goes
on, and inside a call whose own operation raises while the caller's operand waits. Each object ends when the frame, the
exception and the traceback that held it are gone, and a weak reference says so right after: each row prints the
order of the handlers' lines and the deaths."""
import traceback
from weakref import ref


class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        print("end", self.label)

    def __add__(self, other: Logged) -> int:
        print("raise", self.label, other.label)
        raise ValueError("boom")


watching: list[ref[Logged]] = []


def watching_log(name: str) -> Logged:
    def weak(gone: ref[Logged]) -> None:
        print("weak", name, gone() is None)

    x = Logged(name)
    watching.append(ref(x, weak))
    return x


def plain() -> None:
    a = watching_log("a")
    b = watching_log("b")
    c = watching_log("c")
    print([a][0] is a)
    print(c + b)


def catch_plain() -> None:
    try:
        plain()
    except ValueError:
        print("caught")
    print("outside")


def local_handler() -> None:
    a = watching_log("local-a")
    b = watching_log("local-b")
    try:
        print(a + b)
    except ValueError:
        print("handler", b.label)
        del b
        print("deleted b")
    finally:
        print("finally", a.label)
    print("past")


def unwinding() -> None:
    x = watching_log("held")
    y = watching_log("other")
    try:
        print(x + y)
    finally:
        print("leaving", x.label)
        del x


def keep() -> None:
    try:
        unwinding()
    except ValueError as err:
        saved = err
    print("saved")
    text = "".join(traceback.format_exception(saved))
    print("formatted", "in unwinding" in text, "in __add__" in text, text.endswith("ValueError: boom\n"))
    print("drop")
    saved.__traceback__ = None
    del saved
    print("dropped")


def indexing() -> None:
    for i in range(3):
        a = watching_log("loop" + str(i))
        b: list[int] = []
        try:
            print(a.label, b[i])
        except IndexError:
            print("continue", i)
            continue
        finally:
            print("turn", a.label)
    print("done")


def inner_failure() -> None:
    x = watching_log("outer")
    y = watching_log("inner")
    try:
        print(x + (watching_log("temp") + y))  # type: ignore[operator]
    except ValueError:
        print("inner caught")
    print("inner done")


catch_plain()
local_handler()
keep()
indexing()
inner_failure()
print("alive", sum(r() is not None for r in watching))
