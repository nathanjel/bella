# clause: C-3-135
# spec: section 3
# status: P1
# source: CPython Python/symtable.c and Python/codegen.c
import types
from collections.abc import AsyncGenerator, Generator


class Token:
    def __init__(self, value: int) -> None:
        self.value = value

    def __await__(self) -> Generator[int, None, int]:
        yield self.value
        return self.value


async def items() -> AsyncGenerator[int]:
    for i in range(3):
        yield await Token(i)


async def rows() -> AsyncGenerator[list[int]]:
    yield [x async for x in items() if await Token(x)]


async def consume() -> None:
    x = 42
    seen = -1
    print("list", [(seen := x + y) async for x in items() for y in [1, 2]], x, seen)
    print("set", sorted({await Token(x + y) for y in (1, 2) async for x in items()}))
    print("dict", {await Token(x % 2): await Token(x + 10) for x in range(3)})
    print("nested", [[x + y async for y in items()] for x in (4, 5)])
    print("rows", [r async for r in rows()])
    try:
        print([10 // x async for x in items()])
    except ArithmeticError as exc:
        print("caught", type(exc).__name__, type(exc.__cause__).__name__, type(exc.__context__).__name__, x)


c = consume()
assert isinstance(c, types.CoroutineType)
try:
    while True:
        print("park", c.send(None), c.cr_running, c.cr_suspended, type(c.cr_await).__name__)
except StopIteration:
    print("done", c.cr_running, c.cr_suspended, type(c.cr_await).__name__)
