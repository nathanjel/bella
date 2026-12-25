# clause: C-3-128
# spec: section 3
# status: P1
# source: CPython Objects/genobject.c, Python/bytecodes.c and Python/ceval.c
import inspect
import sys
import types
from collections.abc import Awaitable, Coroutine, Generator
from typing import cast


class Mark:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        print("drop", self.label)


class Token:
    def __init__(self, watch: bool = False) -> None:
        self.watch = watch

    def __await__(self) -> Generator[str, object, int]:
        if self.watch:
            _local = Mark("iterator local")
        print("enter", type(sys.exception()).__name__)
        try:
            answer = yield "token"
            print("sent", answer == 12, type(sys.exception()).__name__)
            return 42
        except GeneratorExit:
            print("exit")
            raise
        finally:
            print("token finally", type(sys.exception()).__name__)

    def __del__(self) -> None:
        if self.watch:
            print("drop token")


class Saved:
    def __init__(self) -> None:
        self.iterator = Token().__await__()

    def __await__(self) -> Generator[str, object, int]:
        return self.iterator


async def take(x: Awaitable[int]) -> int:
    return await x


async def recover() -> int:
    try:
        return await Token()
    except LookupError as caught:
        held = caught
        trace = held.__traceback__
        print("caught", sys.exception() is held, trace is not None)
        value = await Token()
        print("held", sys.exception() is held, held.__traceback__ is trace)
        held.__traceback__ = None
        return value + 1
    finally:
        print("finally", type(sys.exception()).__name__)


async def closing() -> int:
    _first = Mark("first")
    _last = Mark("last")
    try:
        return await Token(True)
    finally:
        print("closing", type(sys.exception()).__name__)


def state(c: Coroutine[object, object, int], expected: object = None) -> None:
    assert isinstance(c, types.CoroutineType)
    print(inspect.getcoroutinestate(c), c.cr_running, c.cr_suspended,
          c.cr_await is expected, type(c.cr_await).__name__, type(sys.exception()).__name__)


def finish(c: Coroutine[object, object, int]) -> None:
    try:
        c.send(12)
    except StopIteration as done:
        print("result", done.value)
    state(c)


def error(x: object) -> None:
    c = take(cast(Awaitable[int], x))
    try:
        c.send(None)
    except Exception as exc:
        print("error", type(exc).__name__)
    state(c)


class Bad:
    def __await__(self) -> int:
        return 0


saved = Saved()
straight = take(saved)
state(straight)
print(straight.send(None))
state(straight, saved.iterator)
error(straight)
finish(straight)
error(straight)
error(1)
error(Bad())

for nested in (False, True):
    try:
        raise ArithmeticError
    except ArithmeticError:
        child = recover()
        outer = take(child) if nested else child
        print(outer.send(None))
        state(outer, child)
        print(outer.throw(LookupError()))
        state(outer, child)
        state(child)
        finish(outer)
    child = closing()
    outer = take(child) if nested else child
    print(outer.send(None))
    state(outer, child)
    outer.close()
    state(child)
    state(outer)
