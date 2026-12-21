# clause: C-9-24
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython)
# status: P1
# source: Python/flowgraph.c (optimize_load_fast: LOAD_FAST_BORROW where the local outlives the reference on the stack),
#         Python/bytecodes.c (LOAD_FAST_BORROW, LOAD_FAST_CHECK), Objects/frameobject.c (framelocalsproxy_setitem); phase 2.5
#         (the pass `views`); the programs of review A76 (docs/reviews/2026-12-21-codex-astra-76-plan.md)
"""The same name in a module, a class body, a lambda, a comprehension inside each and a function: each scope reads its
own. A variable shared with an inner function and changed by a walrus that leaves a comprehension. And what `locals`,
`vars`, `dir`, a changed snapshot, and `exec` and `eval` given dicts can do to a local between its read and its use:
nothing. Each row prints which object answered and the deaths, in order."""
from collections.abc import Callable


class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __add__(self, value: object) -> str:
        return self.label

    def __del__(self) -> None:
        print("end", self.label)


x = Logged("module")
print(x.label, [x + 1 for x in [Logged("modcomp")]])
del x


class Body:
    x = Logged("body")
    print(x.label, [x + 2 for x in [Logged("classcomp")]])
    del x


def snapshots() -> None:
    x = Logged("fast")
    print(x + locals(), x + vars(), x + dir())
    print(x + locals().__setitem__("x", None))  # type: ignore[func-returns-value]
    print(x + vars().pop("x"))
    d = locals()
    print(x + exec("del x", globals(), d))  # type: ignore[func-returns-value]  # noqa: S102
    print("still", x.label, "x" in d)
    print(x + eval("x", {}, locals()))  # noqa: S307  # a snapshot read by eval between the read and the use
    del x
    print("after")


def shadow() -> None:
    x = Logged("outer")
    fn: Callable[[Logged], str] = lambda x: x + 1  # noqa: E731  # a lambda's own scope
    print(fn(Logged("lambda")))
    print([x + 2 for x in [Logged("inner")]])
    print(x + 3)


def sharing() -> None:
    x = Logged("sharing")
    print([x + i for i in [1, 2]])
    print([i + x.label for i in ["a", "b"]])
    print([(x := item).label for item in [Logged("escaped")]])
    print(x.label)
    print(list(i + x.label for i in ["e", "f"]))


def args(*rest: int) -> int:
    return len(rest)


def extended() -> None:
    x = Logged("star")
    values = (2, 3)
    print(x + args(*values))


snapshots()
shadow()
sharing()
extended()
