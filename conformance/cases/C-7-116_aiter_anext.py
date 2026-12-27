# clause: C-7-116
# spec: sections 3 and 7 (asynchronous iteration)
# status: P1
# source: Python/bltinmodule.c, Objects/abstract.c and Objects/iterobject.c
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Generator, Iterator
from typing import Protocol, cast


class Token:
    def __await__(self) -> Generator[str, int, int]:
        return (yield "ready")


async def stream() -> AsyncGenerator[int]:
    yield await Token()


class Source:
    def __aiter__(self) -> AsyncIterator[int]:
        return self

    async def __anext__(self) -> int:
        raise StopAsyncIteration


class Raw:
    def __aiter__(self) -> int:
        return 2

    def __anext__(self) -> int:
        return 3


def error(label: str, exc: BaseException) -> None:
    print(label, type(exc).__name__, type(exc.__cause__).__name__, type(exc.__context__).__name__)


async def take() -> None:
    g = stream()
    print("stream", aiter(g) is g)
    print("item", await anext(g, -1))
    print("end", await anext(g, -2))
    it = Source()
    print("class", aiter(it) is it)
    first = anext(it)
    print("raw", type(first).__name__)
    try:
        await first
    except StopAsyncIteration as exc:
        error("empty", exc)
    print("default", await anext(it, "done"))


c = take()
print("pause", c.send(None))
try:
    c.send(41)
except StopIteration as done:
    error("return", done)

raw = cast(AsyncIterator[int], Raw())
print("unchecked", cast(object, anext(raw)))
wrapper = anext(raw, 0)
identity: object = cast(object, wrapper)
print("wrapper", type(wrapper).__name__, wrapper.__await__() is identity, iter(cast(Iterator[object], wrapper)) is identity)
try:
    next(cast(Iterator[object], wrapper))
except TypeError as exc:
    error("step", exc)
try:
    aiter(cast(AsyncIterable[int], Raw()))
except TypeError as exc:
    error("bad result", exc)


class Op(Protocol):
    def __call__(self, *args: int, **kwargs: int) -> object: ...


for op in (cast(Op, aiter), cast(Op, anext)):
    for args in ((), (1,), (1, 2, 3)):
        try:
            op(*args)
        except TypeError as exc:
            error("arguments", exc)
    try:
        op(x=1)
    except TypeError as exc:
        error("keyword", exc)
