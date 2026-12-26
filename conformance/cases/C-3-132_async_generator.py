# clause: C-3-132
# spec: section 3
# status: P1
# source: CPython Objects/genobject.c and Python/intrinsics.c
import types
from collections.abc import AsyncGenerator, Generator


class Token:
    def __await__(self) -> Generator[str, int, int]:
        reply = yield "park"
        return reply


async def stream(end: int) -> AsyncGenerator[int, int]:
    try:
        sent = yield await Token()
        print("received", sent)
        yield 10 + await Token()
        if end == 1:
            return
        if end == 2:
            raise ValueError
        if end == 3:
            raise StopIteration
        if end == 4:
            raise StopAsyncIteration
    finally:
        print("leaving", end)


def state(g: AsyncGenerator[int, int]) -> None:
    assert isinstance(g, types.AsyncGeneratorType)
    print(g.ag_running, g.ag_suspended, type(g.ag_await).__name__,
          g.ag_code is stream.__code__)


async def take(g: AsyncGenerator[int, int]) -> None:
    first = g.__anext__()
    print(type(first).__name__, await first)
    state(g)
    print("next", await g.asend(9))
    async for item in g:
        print("extra", item)
    else:
        print("end")


for end in range(5):
    g = stream(end)
    print(type(g).__name__, g.__aiter__() is g)
    state(g)
    c = take(g)
    print(c.send(None))
    state(g)
    try:
        g.__anext__().send(None)
    except RuntimeError:
        print("busy")
    print(c.send(4))
    state(g)
    try:
        c.send(6)
    except Exception as exc:
        print("exit", type(exc).__name__, type(exc.__cause__).__name__, type(exc.__context__).__name__)
    state(g)
    try:
        g.__anext__().send(None)
    except StopAsyncIteration:
        print("empty")
