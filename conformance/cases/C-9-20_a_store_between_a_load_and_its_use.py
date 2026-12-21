# clause: C-9-20
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""A local read as an operand, and the same local stored, deleted or bound again before the operation runs: a walrus in the
other operand, in a subscript's key, in a chained comparison's first and middle links, in an augmented assignment and its
target, in one arm of a conditional expression and in a default; a comprehension's variable of the same name and a walrus
that leaves a comprehension; `del`; `for`, `with ... as`, `match`, `except ... as` (and its clearing) and `import ... as`
binding the name; `global` and `nonlocal` names changed by a call between two reads; a snapshot of the locals changed
and handed to `exec`; a class body. The operation is given what the name held when it was read, and each object ends
where its last reference goes: each row prints which object answered and the deaths, in order."""
from contextlib import nullcontext


class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        print("end", self.label)

    def __add__(self, other: object) -> Logged:
        print("add", self.label)
        return self

    def __getitem__(self, key: object) -> Logged:
        print("get", self.label)
        return self

    def __setitem__(self, key: object, value: Logged) -> None:
        print("set", self.label, value.label)

    def __lt__(self, other: object) -> bool:
        print("lt", self.label)
        return True


def operands(flag: bool) -> None:
    x = Logged("left")
    y = Logged("right")
    print((x + (x := y)).label)
    x = Logged("sub")
    print(x[x := y].label)
    x = Logged("first")
    print(x < (x := y) < y)
    x = Logged("middle")
    print(y < x < (x := y))
    x = Logged("aug")
    x += (x := y)
    print(x.label)
    x = Logged("target")
    x[0] += (x := y)
    x = Logged("key")
    x[x := y] += y
    x = Logged("if")
    print((x + ((x := y) if flag else y)).label)
    x = Logged("default")
    print((x + (lambda a=(x := y): a)).label)
    x = Logged("shadow")
    print((x + [x.label for x in [y]]).label, x.label)
    x = Logged("delete")
    print(x.label)
    del x
    try:
        print(x.label)  # type: ignore[misc]  # noqa: F821  # the read of a deleted local is the point
    except UnboundLocalError:
        print("unbound")


def statements() -> None:
    x = Logged("for")
    for x in [Logged(x.label + "!")]:  # noqa: B020  # the loop binds the name its iterable read
        print(x.label)
    with nullcontext(Logged(x.label + "with")) as x:
        print(x.label)
    match [Logged(x.label + "match")]:
        case [x]:
            print(x.label)
    e = ValueError("before")
    try:
        raise ValueError(e.args[0] + "!")
    except ValueError as e:
        print(e.args[0])
    try:
        print(e.args[0])  # type: ignore[misc]
    except UnboundLocalError:
        print("cleared")


def importing() -> None:
    import math as x
    print(x.pi)
    import math as x
    print(x.e)


g = Logged("global")


def declarations() -> None:
    global g
    x = Logged("cell")

    def change() -> Logged:
        nonlocal x
        global g
        del x
        g = Logged("replacement")
        return g

    print((g + (x + change())).label)


def captured() -> None:
    x = Logged("comprehension")
    y = Logged("inside")
    print((x + [(x := item) for item in [y]]).label, x.label)


def snapshots() -> None:
    x = Logged("fast")
    d = locals()
    print((x + exec("del x", globals(), d)).label)  # type: ignore[func-returns-value]  # noqa: S102
    print((x + locals().__setitem__("x", None)).label)  # type: ignore[func-returns-value]
    print(x.label)


class Namespace:
    x = Logged("class")
    print((x + (x := Logged("body"))).label)
    del x


operands(True)
statements()
importing()
declarations()
del g
captured()
snapshots()
