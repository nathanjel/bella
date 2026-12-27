# clause: C-3-134
# spec: section 3
# status: P1
# source: CPython Python/symtable.c, Python/codegen.c and Objects/genobject.c
import types
from collections.abc import AsyncGenerator, Generator


class Source:
    def __aiter__(self) -> AsyncGenerator[int]:
        print("acquire")
        return items()


async def items() -> AsyncGenerator[int]:
    print("start")
    yield 2 + await Token()
    yield 3 + await Token()


class Token:
    def __await__(self) -> Generator[str, int, int]:
        reply = yield "park"
        return reply


def state(g: AsyncGenerator[int]) -> None:
    assert isinstance(g, types.AsyncGeneratorType)
    print(type(g).__name__, g.__name__, g.__qualname__, g.ag_code.co_name)
    print(g.ag_running, g.ag_suspended, type(g.ag_await).__name__)


async def consume(g: AsyncGenerator[int]) -> None:
    print("identity", aiter(g) is g)
    print("next", await anext(g))
    state(g)
    print("send", await g.asend(None))
    async for n in g:
        print("more", n)
    print("default", await anext(g, -1))
    seen = 0
    mixed = ((seen := x + y) for x in [1] async for y in Source())
    state(mixed)
    print("walrus", seen, await mixed.__anext__(), seen)
    try:
        await mixed.athrow(ValueError())
    except ValueError as exc:
        print("throw", type(exc).__name__, type(exc.__cause__).__name__, type(exc.__context__).__name__)
    state(mixed)
    cold = (await Token() for _ in [0])
    await cold.aclose()
    print("cold", await anext(cold, -1))


g = (x + y async for x in Source() for y in (0, 1))
state(g)
c = consume(g)
try:
    print(c.send(None))
    state(g)
    for reply in range(3):
        print(c.send(reply))
except StopIteration:
    print("done")
state(g)
