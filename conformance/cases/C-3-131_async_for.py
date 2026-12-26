# clause: C-3-131
# spec: section 3
# status: P1
# source: CPython Python/codegen.c codegen_async_for and Python/ceval.c _PyEval_GetANext
import sys
from collections.abc import AsyncIterable, Coroutine, Generator
from typing import cast


class Token:
    def __init__(self, label: str, index: int) -> None:
        self.label = label
        self.index = index

    def __await__(self) -> Generator[str, object, int]:
        try:
            yield self.label
        finally:
            print("finally", self.label, self.index, type(sys.exception()).__name__)
        if self.index == 3:
            raise StopAsyncIteration
        return self.index

    def __del__(self) -> None:
        print("drop", self.label, self.index)


class Items:
    def __init__(self) -> None:
        self.index = 0

    def __aiter__(self) -> Items:
        print("iterator")
        return self

    def __anext__(self) -> Token:
        self.index += 1
        return Token("turn", self.index)

    def __del__(self) -> None:
        print("drop iterator")


async def loop(mode: str) -> int:
    try:
        async for i in Items():
            print("item", i)
            await Token("body", i)
            if mode == "stop":
                raise StopAsyncIteration
            if mode == "break":
                break
            if mode == "continue":
                continue
            if mode == "return":
                return i
            print("bottom")
        else:
            print("else")
    finally:
        print("leave", type(sys.exception()).__name__)
    return 0


class BadIterator:
    def __aiter__(self) -> object:
        return 1


class Old:
    def __aiter__(self) -> Token:
        return Token("old", 0)


class BadNext:
    def __aiter__(self) -> BadNext:
        return self

    def __anext__(self) -> int:
        return 4


async def protocol(obj: object) -> int:
    async for x in cast(AsyncIterable[int], obj):
        return x
    return 0


def drive(c: Coroutine[object, object, int], mode: str, at: str) -> None:
    print("run", mode, at)
    try:
        token = c.send(None)
        while True:
            print("suspended", token)
            if token == at and mode == "throw":
                token = c.throw(ValueError())
            elif token == at and mode == "end":
                token = c.throw(StopAsyncIteration())
            elif token == at and mode == "close":
                c.close()
                print("closed")
                break
            else:
                token = c.send(None)
    except StopIteration as done:
        print("result", done.value)
    except BaseException as e:
        print("error", type(e).__name__, type(e.__cause__).__name__)


for obj in (object(), Old(), BadIterator(), BadNext()):
    drive(protocol(obj), "protocol", "")
for mode in ("plain", "continue", "break", "return", "stop"):
    drive(loop(mode), mode, "")
for mode in ("throw", "end", "close"):
    for at in ("turn", "body"):
        drive(loop(mode), mode, at)
