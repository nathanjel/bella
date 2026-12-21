# clause: C-9-26
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""A local that may be unbound read before an operand with an effect (the UnboundLocalError comes first, and the effect
never runs); a local read before a call with a starred argument, before a walrus that stores the same object, and
before one that stores another; a captured parameter a call rebinds; a local handed to a call that deletes its
parameter, and read again by the caller; a local read in a `finally` block left by `continue` and by `break`."""

class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __add__(self, other: object) -> str:
        return self.label

    def __del__(self) -> None:
        print("end", self.label)


def side(*args: int) -> int:
    print("side", args)
    return 3


def checked(flag: bool) -> None:
    if flag:
        x = Logged("ok")
    try:
        print(x + side(4))
    except UnboundLocalError:
        print("early")


def across() -> None:
    x = Logged("star")
    values = (2, 3)
    print(x + side(1, *values))
    print(x + (x := x))
    print(x + (x := Logged("replaced")))


def captured(x: Logged) -> None:
    def reset() -> int:
        nonlocal x
        x = Logged("second")
        return 2

    print(x + reset())
    print(x.label)


def taking(x: Logged) -> str:
    name = x.label
    del x
    print("callee")
    return name


def caller() -> None:
    x = Logged("owned")
    print(taking(x))
    print("caller", x.label)


def scope() -> None:
    x = Logged("guard")
    for i in range(3):
        try:
            if x.label == "guard" and i < 1:
                continue
            if i == 1:
                break
        finally:
            print("finally", x.label, i)
    print("exit")


checked(False)
checked(True)
across()
captured(Logged("first"))
caller()
scope()
