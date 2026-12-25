# clause: C-3-129
# spec: section 3
# status: P1
# source: CPython Objects/genobject.c (_gen_throw, gen_close, gen_close_iter) and Python/bytecodes.c (SEND, CLEANUP_THROW)
import inspect
import sys
import types
import warnings
from collections.abc import Awaitable, Callable, Coroutine, Generator
from typing import NoReturn, cast

Coro = Coroutine[object, object, object]


def seen() -> str:
    return type(sys.exception()).__name__


def unraisable(report: sys.UnraisableHookArgs) -> None:
    print("  unraisable", type(report.exc_value).__name__, str(report.err_msg).partition(" <")[0])


sys.unraisablehook = unraisable


class Token:
    """An awaitable whose iterator is a generator: `how` says what it does with what is thrown in."""

    def __init__(self, how: str) -> None:
        self.how = how

    def __await__(self) -> Generator[str, object, object]:
        try:
            got = yield "token"
            return got
        except GeneratorExit:
            print("  token exit", self.how)
            if self.how == "yield":
                yield "ignored"
            if self.how == "return":
                return "left"
            if self.how == "other":
                raise ValueError  # noqa: B904
            raise
        except LookupError:
            print("  token lookup", self.how, seen())
            if self.how == "yield":
                got = yield "again"
                return got
            if self.how == "return":
                return "recovered"
            if self.how == "other":
                raise ValueError  # noqa: B904
            raise
        finally:
            print("  token finally", seen())


class Plain:
    """An awaitable that is its own iterator and has neither `throw` nor `close`."""

    def __init__(self, how: str) -> None:
        self.how = how
        self.turn = 0

    def __await__(self) -> Plain:
        return self

    def __next__(self) -> str:
        self.turn += 1
        if self.turn == 1:
            return "plain"
        raise StopIteration("done")

    def answer(self, kind: str, count: int, first: str) -> str:
        print("  plain", kind, self.how, count, first, seen())
        if self.how == "yield":
            return "again"
        if self.how == "return":
            raise StopIteration("recovered")
        if self.how == "other":
            raise ValueError
        raise LookupError


class Thrower(Plain):
    def throw(self, *args: object) -> str:
        return self.answer("throw", len(args), type(args[0]).__name__)


class Closer(Plain):
    def close(self) -> None:
        print("  plain close", self.how)
        if self.how == "other":
            raise ValueError


class Both(Thrower, Closer):
    pass


class Hidden(Plain):
    """Looking for `throw` or `close` fails."""

    @property
    def throw(self) -> NoReturn:
        print("  looked for throw")
        raise OSError

    @property
    def close(self) -> NoReturn:
        print("  looked for close")
        raise OSError


async def inner(x: object, label: str) -> object:
    try:
        value = await cast(Awaitable[object], x)
        print(" ", label, "value", value)
        return value
    finally:
        print(" ", label, "finally", seen())


async def outer(x: object, depth: int, keep: list[Coro]) -> object:
    child: Coro = inner(x, "inner")
    keep.append(child)
    for level in range(depth):
        child = inner(child, f"level {level}")
        keep.append(child)
    try:
        return await child
    except LookupError as caught:
        print("  outer caught", type(caught.__context__).__name__, caught.__traceback__ is not None)
        return "handled"
    finally:
        print("  outer finally", seen())


def act(c: Coro, action: str) -> object:
    if action == "close":
        close: Callable[[], object] = c.close
        return close()
    if action == "exit":
        return c.throw(GeneratorExit())
    if action == "three":
        with warnings.catch_warnings(record=True) as shown:
            warnings.simplefilter("always")
            try:
                return c.throw(LookupError, LookupError(), None)
            finally:
                print("  warned", [w.category.__name__ for w in shown])
    return c.throw(LookupError())


def drive(title: str, x: object, action: str, depth: int = 0) -> None:
    print(title, action)
    keep: list[Coro] = []
    c = outer(x, depth, keep)
    print("  first", c.send(None))
    try:
        print("  gave", act(c, action))
    except StopIteration as done:
        print("  returned", done.value)
    except BaseException as exc:
        print("  raised", type(exc).__name__, type(exc.__context__).__name__, type(exc.__cause__).__name__)
    assert isinstance(c, types.CoroutineType)
    print("  state", inspect.getcoroutinestate(c), type(c.cr_await).__name__)
    if inspect.getcoroutinestate(c) == inspect.CORO_SUSPENDED:
        try:
            print("  next", c.send("sent"))
        except StopIteration as done:
            print("  returned", done.value)
        except AttributeError:
            print("  no send")
        c.close()
    keep.clear()
    print("  cleared")


for how in ("pass", "yield", "return", "other"):
    for action in ("throw", "exit", "close"):
        drive("token " + how, Token(how), action)
    for kind in (Plain, Thrower, Closer, Both):
        for action in ("throw", "exit", "close"):
            drive(kind.__name__ + " " + how, kind(how), action)
for action in ("throw", "exit", "close"):
    drive("hidden", Hidden("pass"), action)
drive("three arguments", Token("pass"), "three")
drive("three arguments", Thrower("yield"), "three")
drive("nested", Token("pass"), "throw", 3)
drive("nested", Token("return"), "close", 3)
drive("nested", Thrower("return"), "throw", 2)


class Count:
    def __init__(self) -> None:
        self.finals = 0


async def deep(x: object, left: int, count: Count) -> object:
    try:
        if left:
            return await deep(x, left - 1, count)
        return await cast(Awaitable[object], x)
    finally:
        count.finals += 1


for how in ("pass", "return"):
    count = Count()
    chain = deep(Token(how), 60, count)
    print("deep", how, chain.send(None))
    try:
        chain.throw(LookupError())
    except StopIteration as done:
        print("  returned", done.value, count.finals)
    except LookupError:
        print("  raised", count.finals)
