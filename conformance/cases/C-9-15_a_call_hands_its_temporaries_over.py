# clause: C-9-15
# spec: section 9 (lifetimes: an object is finalised when its last reference goes away, as under CPython; Question 30: A)
# status: P1
# source: Python/ceval.c (_PyEvalFramePushAndInit: "Consumes references to func, locals and all the args"), Python/ceval.c
#         (initialize_locals, clear_thread_frame), Objects/call.c (_PyObject_VectorcallTstate: a C function takes nothing)
"""A call hands its temporaries over. An argument the caller made only for the call (`f(X())`) is the parameter's only
reference once the function runs, so a function that lets go of its parameter early (`del x`, `x = None`, a rebinding)
finalises it there, before the function goes on; the caller keeps nothing of it. A name of the caller's, an argument a
callable written in C is given (it takes nothing), and what an instance's `__call__` is given (CPython makes a tuple of
the arguments and keeps it until the return) live on through the call. When the binding fails, the arguments die with the
frame that was being made. Each row prints the events in the order they happen."""
import weakref
from collections.abc import Callable

log: list[str] = []


class X:
    def __init__(self, name: str) -> None:
        self.name = name
        self.n = 1

    def __del__(self) -> None:
        log.append("dies " + self.name)


def row(label: str, run: Callable[[], object]) -> None:
    log.clear()
    try:
        run()
        log.append("returned")
    except TypeError as e:
        log.append("TypeError " + type(e).__name__)
    print(label, log)


def deleted(x: X) -> None:
    log.append("in")
    del x
    log.append("after del")


def rebound(x: X | None) -> None:
    log.append("in")
    x = None
    log.append("after rebind " + str(x))


def transformed(x: X) -> None:
    x = X(x.name + "'")
    log.append("after transform")


def two(a: X, b: X) -> None:
    del a
    log.append("after a")
    del b
    log.append("after b")


def starred(*args: X) -> None:
    del args
    log.append("after args")


def keywords(**kwds: X) -> None:
    kwds.clear()
    log.append("after clear")


def keyword_parameter(*, x: X) -> None:
    del x
    log.append("after del")


def defaulted(x: X, y: int = 2) -> None:
    del x
    log.append("after del " + str(y))


def passes_on(x: X) -> X:
    return x


def watched(x: X) -> None:
    w = weakref.ref(x)
    del x
    log.append("alive " + str(w() is not None))


def generator(x: X):  # type: ignore[no-untyped-def]
    log.append("gen in")
    del x
    log.append("gen after del")
    yield 1


class Holder:
    def method(self, x: X) -> None:
        del x
        log.append("after del")

    def __call__(self, x: X) -> None:
        del x
        log.append("after del")


def caller_name() -> None:
    v = X("v")
    deleted(v)
    log.append("caller after call")
    del v


def nested() -> None:
    deleted(passes_on(X("n")))


def gen_row() -> None:
    g = generator(X("g"))
    log.append("made")
    next(g)
    log.append("after next")
    del g


def one(x: X) -> None:
    log.append("never")


def pair(a: X, b: X, *, c: X) -> None:
    log.append("never")


class Receiver(X):
    def method(self, x: X) -> None:
        log.append("in")
        del self
        log.append("after self")
        del x
        log.append("after x")


def wide(*args: object) -> None:
    del args
    log.append("after args")


row("del", lambda: deleted(X("a")))
row("rebind", lambda: rebound(X("a")))
row("transform", lambda: transformed(X("a")))
row("two", lambda: two(X("a"), X("b")))
row("starred", lambda: starred(X("a"), X("b")))
row("keywords", lambda: keywords(p=X("a"), q=X("b")))
row("keyword parameter", lambda: keyword_parameter(x=X("a")))
row("defaulted", lambda: defaulted(X("a")))
row("method", lambda: Holder().method(X("a")))
row("nested", nested)
row("weak", lambda: watched(X("a")))
row("generator", gen_row)
row("caller's name", caller_name)
row("__call__", lambda: Holder()(X("a")))
row("lambda passes on", lambda: (lambda x: deleted(x))(X("a")))
row("attribute", lambda: log.append(str(X("a").n)))
row("C function", lambda: log.append(str(isinstance(X("a"), int))))


def kept_tuple() -> None:
    held = (X("a"),)
    deleted(*held)
    log.append("caller after call")
    del held


row("starred tuple", lambda: deleted(*(X("a"),)))
row("starred list", lambda: deleted(*[X("a")]))
row("starred caller's tuple", kept_tuple)
row("starred keywords", lambda: keywords(**{"p": X("a"), "q": X("b")}))
row("starred both", lambda: two(*(X("a"),), **{"b": X("b")}))
row("starred too many", lambda: one(*(X("a"), X("b"))))  # type: ignore[call-arg]
row("starred to C", lambda: log.append(str(isinstance(*(X("a"), int)))))
row("receiver", lambda: Receiver("r").method(X("a")))
row("missing keyword-only", lambda: pair(X("a"), X("b")))  # type: ignore[call-arg]
row("duplicate", lambda: pair(X("a"), X("b"), a=X("d"), c=X("c")))  # type: ignore[misc]
row("surplus and keyword-only", lambda: pair(X("a"), X("b"), X("e"), c=X("c")))  # type: ignore[misc]
row("wide", lambda: wide(*range(30), X("a")))
row("wide spelled out", lambda: wide(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26,
                                     27, 28, 29, 30, X("a")))
row("too many", lambda: one(X("a"), X("b"), X("c")))  # type: ignore[call-arg]
row("unknown keyword", lambda: one(X("a"), y=X("b")))  # type: ignore[call-arg]
row("twice", lambda: one(X("a"), x=X("b")))  # type: ignore[misc]
