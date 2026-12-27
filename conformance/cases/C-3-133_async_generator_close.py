# clause: C-3-133
# spec: section 3
# status: P1
# source: CPython Objects/genobject.c (async_gen_athrow_send, async_gen_athrow_throw)
import types
from collections.abc import AsyncGenerator, Generator


class Token:
    def __await__(self) -> Generator[str]:
        yield "park"


async def stream(mode: int) -> AsyncGenerator[int]:
    try:
        yield 1
    except ValueError as caught:
        print("caught", caught.args)
        if mode == 1:
            await Token()
        yield 2
        yield 3
    finally:
        print("cleanup", mode)
        if mode == 2:
            await Token()
        if mode == 3:
            yield 4


def state(g: AsyncGenerator[int]) -> None:
    assert isinstance(g, types.AsyncGeneratorType)
    print(g.ag_running, g.ag_suspended, type(g.ag_await).__name__)


async def consume(g: AsyncGenerator[int], mode: int) -> None:
    print("first", await g.__anext__())
    if mode < 2:
        print("caught item", await g.athrow(ValueError(9)))
    await g.aclose()
    print("closed")


def error(exc: BaseException) -> None:
    print(type(exc).__name__, type(exc.__cause__).__name__, type(exc.__context__).__name__)


for mode in range(4):
    print("mode", mode)
    g = stream(mode)
    c = consume(g, mode)
    try:
        print("token", c.send(None))
        state(g)
        try:
            g.aclose().send(None)
        except RuntimeError as busy:
            error(busy)
        c.send(None)
    except BaseException as exc:
        error(exc)
    state(g)
    try:
        g.athrow(KeyError).send(None)
    except BaseException as exc:
        error(exc)
    state(g)


g = stream(1)
try:
    g.__anext__().send(None)
except StopIteration as item:
    print("start", item.value)
driver = g.athrow(ValueError)
print(type(driver).__name__)
for _step in range(6):
    try:
        print("out", driver.send(None))
    except StopIteration as item:
        print("item", item.value)
    except BaseException as exc:
        error(exc)
    state(g)
