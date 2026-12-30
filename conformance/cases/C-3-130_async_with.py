# clause: C-3-130
# spec: section 3, D-78
# status: P1
# source: CPython Python/codegen.c codegen_async_with_inner and Python/bytecodes.c
import sys
from collections.abc import Coroutine, Generator
from contextlib import AbstractAsyncContextManager
from types import TracebackType
from typing import cast


class Token:
    def __init__(self, label: str) -> None:
        self.label = label

    def __await__(self) -> Generator[str, object, int]:
        try:
            yield self.label
        finally:
            print("finally", self.label, type(sys.exception()).__name__)
        return 17


class Manager:
    def __init__(self, name: str, mode: str) -> None:
        self.name = name
        self.mode = mode

    async def __aenter__(self) -> int:
        result = await Token("enter " + self.name)
        if self.mode == "fail":
            raise LookupError
        return result

    async def __aexit__(self, typ: type[BaseException] | None, exc: BaseException | None,
                        tb: TracebackType | None) -> bool:
        print("exit", self.name, typ is None if exc is None else typ is type(exc),
              sys.exception() is exc, tb is None if exc is None else tb is exc.__traceback__)
        await Token("exit " + self.name)
        print("handled", sys.exception() is exc)
        return self.mode == "suppress"


async def visit(mode: str) -> int:
    for i in range(2):
        async with Manager("a", mode) as x, Manager("b", "pass") as y:
            print("values", x, y, i)
            await Token("body")
            if mode == "continue":
                continue
            if mode == "break":
                break
            if mode == "return":
                return 42
            if mode == "suppress":
                raise ValueError
        print("after")
        break
    return 0


class Lookup:
    def __init__(self, name: str) -> None:
        self.name = name

    def __get__(self, obj: object, owner: object) -> object:
        # The observable lookup order is held in test_with_lookup_order.py.
        return self

    def __call__(self, *args: object) -> Token:
        print("call", self.name)
        return Token(self.name)


class Both:
    __aenter__ = Lookup("enter")
    __aexit__ = Lookup("exit")


class EnterOnly:
    __aenter__ = Lookup("enter")


class ExitOnly:
    __aexit__ = Lookup("exit")


class Sync:
    def __enter__(self) -> None:
        pass


async def protocol(obj: object) -> int:
    async with cast(AbstractAsyncContextManager[int], obj) as x:
        print("bound", x)
    return 1


def drive(c: Coroutine[object, object, int], action: str, at: str) -> None:
    print("run", action, at)
    try:
        token = c.send(None)
        while True:
            print("suspended", token)
            if token == at and action == "throw":
                token = c.throw(KeyError())
            elif token == at and action == "close":
                c.close()
                print("closed")
                break
            else:
                token = c.send(None)
    except StopIteration as done:
        print("result", done.value)
    except BaseException as e:
        print("error", type(e).__name__, type(e.__context__).__name__)
        try:
            c.close()
        except RuntimeError:
            print("closing again")
            c.close()


for obj in (Both(), EnterOnly(), ExitOnly(), Sync()):
    drive(protocol(obj), "protocol", "")
for mode in ("continue", "break", "return", "pass", "fail", "suppress"):
    drive(visit(mode), mode, "")
for action in ("throw", "close"):
    for at in ("enter a", "enter b", "body", "exit b", "exit a"):
        drive(visit("pass"), action, at)
