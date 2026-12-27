# clause: C-9-29
# spec: section 9
# status: P1
# source: Python/sysmodule.c and Objects/genobject.c (async_gen_init_hooks, gen_finalize)
import sys
import types
from collections.abc import AsyncGenerator, Coroutine, Generator


class Pause:
    def __await__(self) -> Generator[str, object]:
        reply = yield "pause"
        print("reply", reply)


async def stream(label: str) -> AsyncGenerator[int]:
    try:
        yield 1
        yield 2
    finally:
        print("closing", label)
        await Pause()
        print("closed", label)


def drive(driver: Coroutine[object, object, object]) -> None:
    reply: object = None
    try:
        while True:
            print("token", driver.send(reply))
            reply = "go"
    except StopIteration as stop:
        print("done", stop.value)
    except ValueError:
        print("thrown")
    finally:
        driver.close()


def first(g: AsyncGenerator[int]) -> None:
    print("first", type(g).__name__)


def fail(g: AsyncGenerator[int]) -> None:
    print("fail")
    raise LookupError


def finish(g: AsyncGenerator[int]) -> None:
    print("finish")
    drive(g.aclose())


saved: list[AsyncGenerator[int]] = []


def keep(g: AsyncGenerator[int]) -> None:
    print("keep")
    saved.append(g)


def broken(g: AsyncGenerator[int]) -> None:
    raise ArithmeticError


def report(u: sys.UnraisableHookArgs) -> None:
    print("unraisable", type(u).__name__, u.exc_type.__name__, type(u.exc_value).__name__,
          type(u.exc_traceback).__name__, u.object is None)


def run() -> None:
    sys.set_asyncgen_hooks(first, finish)
    sys.set_asyncgen_hooks(finalizer=keep)
    hooks = sys.get_asyncgen_hooks()
    a, b = hooks
    print(type(hooks).__name__, a is first, b is keep, hooks.firstiter is a,
          hooks.finalizer is b, hooks[0] is a, hooks == (first, keep))
    sys.set_asyncgen_hooks(finalizer=finish)
    for method in ("next", "send", "throw", "close"):
        g = stream(method)
        assert isinstance(g, types.AsyncGeneratorType)
        print("calling", method)
        driver: Coroutine[object, object, object]
        if method == "next":
            driver = g.__anext__()
        elif method == "send":
            driver = g.asend(None)
        elif method == "throw":
            driver = g.athrow(ValueError)
        else:
            driver = g.aclose()
        print("made")
        drive(driver)
        del driver
        del g
        print("dropped")

    sys.set_asyncgen_hooks(firstiter=fail)
    g = stream("retry")
    try:
        drive(g.__anext__())
    except LookupError:
        print("caught")
    drive(g.__anext__())
    sys.set_asyncgen_hooks(None, finalizer=keep)
    del g
    print("saved", len(saved))
    g = stream("saved")
    drive(g.__anext__())
    sys.set_asyncgen_hooks(finalizer=broken)
    del g
    print("saved", len(saved))
    g = saved.pop()
    drive(g.asend(None))
    drive(g.aclose())
    del g
    g = stream("broken")
    drive(g.__anext__())
    sys.set_asyncgen_hooks(None, None)
    del g
    print("reset", sys.get_asyncgen_hooks() == (None, None))


old = sys.get_asyncgen_hooks()
previous = sys.unraisablehook
try:
    sys.unraisablehook = report
    run()
finally:
    sys.set_asyncgen_hooks(*old)
    sys.unraisablehook = previous
