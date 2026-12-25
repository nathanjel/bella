# clause: C-2-11
# spec: section 2 (evaluation order, release at exceptional exit and entry to a local handler)
# status: P1
# source: Python/bytecodes.c (RAISE_VARARGS, PUSH_EXC_INFO, CHECK_EXC_MATCH, exception_unwind)
"""Which values reach a local handler, and which have died before it starts."""
import sys
from collections.abc import Iterator
from contextlib import nullcontext

class Token:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        print("drop", self.name, type(sys.exception()).__name__)

    def __enter__(self) -> None:
        print("enter")

    def __exit__(self, *args: object) -> bool:
        print("exit", type(sys.exception()).__name__)
        return True

def report(tag: str, err: BaseException) -> None:
    tb = err.__traceback__
    lines: list[int] = []
    while tb is not None:
        lines.append(tb.tb_lineno)
        tb = tb.tb_next
    print(tag, type(err).__name__, lines, type(err.__context__).__name__,
          type(err.__cause__).__name__, err is sys.exception())


def matches() -> type[Exception]:
    print("match", type(sys.exception()).__name__)
    return TypeError


def local(keys: dict[str, int], text: str) -> None:
    try:
        raise LookupError
    except LookupError as outer:
        report("class", outer)
        try:
            try:
                print(Token("first"), Token("last"), keys["absent"])
            except matches():
                print("wrong")
            except (KeyError, IndexError) as caught:
                report("tuple", caught)
                raise
            else:
                print("wrong else")
        except KeyError as again:
            report("again", again)
        try:
            raise OSError("payload") from ValueError
        except BaseException as caused:
            report("cause", caused)
        print("restored", sys.exception() is outer)
    print("after", type(sys.exception()).__name__)
    for index in (0, 1, 2, 3):
        try:
            print("item", text[index])
        except IndexError as item:
            report("loop", item)
            if index == 1:
                continue
            break
        else:
            print("else", index)


def rebound(KeyError: type[Exception], keys: dict[str, int]) -> None:
    try:
        try:
            print(keys["other"])
        except KeyError:
            print("wrong rebound")
    except LookupError as other:
        report("mismatch", other)


def excluded(keys: dict[str, int]) -> Iterator[int]:
    try:
        yield keys["missing"]
    except KeyError as err:
        report("generator", err)
        yield 1

def boundaries(keys: dict[str, int]) -> None:
    try:
        for suppress in (True, False):
            with Token("manager") if suppress else nullcontext():
                print(keys["item"])
    except KeyError as context:
        report("with", context)
    try:
        try:
            raise ValueError
        finally:
            print("finally", type(sys.exception()).__name__)
    except ValueError as pending:
        report("outside", pending)
    print(list(excluded(keys)))


local({}, "x")
rebound(TypeError, {})
boundaries({})
print("done", type(sys.exception()).__name__)
