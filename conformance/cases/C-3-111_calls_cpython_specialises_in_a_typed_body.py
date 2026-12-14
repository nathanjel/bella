# clause: C-3-111
# spec: section 3
# status: P1
# source: Python/bytecodes.c (CALL_STR_1, CALL_BUILTIN_O, CALL_BUILTIN_FAST, CALL_LEN, CALL_LIST_APPEND); Objects/listobject.c (list_append)
"""The calls CPython specialises, inside functions and methods typed as a whole (typed bodies, not loop regions): `str`, `hex`
and `len` of one argument, `divmod` of two and a list's `append`. `str` shadowed in the globals before the call and from
inside the body, after the name was read and before; the list a subclass with an `append` of its own, one replaced while the
loop runs, one with none, another object with an `append`, or the receiver or the argument a conditional expression's;
an argument that raises, and arguments that die at the call, the call returning or raising. Each row prints what the body
made and what it saw happen, in order. C-3-112 replaces the names in builtins."""
# ruff: noqa: B010
# (setattr with a name written out: a class's method replaced while the program runs)
from __future__ import annotations

from typing import Protocol

events: list[str] = []


def logged(label: str, value: object) -> None:
    print(f"{label}: {value} {events}")
    events.clear()


class Appending(Protocol):
    def append(self, x: str, /) -> None: ...


def filled(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(i) + "-" + hex(i))
    return len(parts)


def through(n: int, parts: Appending) -> int:
    for i in range(n):
        parts.append(str(i))
    return n


def label(i: int) -> str:
    text = str(i)
    for k in range(2):
        text = text + "/" + hex(i + k)
    return text + "/" + str(divmod(i, 3))


def labelled(n: int, parts: list[str]) -> int:
    total = 0
    for i in range(n):
        parts.append(label(i))
        total += i
    return total


def made() -> list[str]:
    return []


parts = made()
logged("as built", (filled(3, parts), parts))
parts = made()
logged("directly entered", (labelled(4, parts), parts))
globals()["str"] = oct                     # a builtin that is not str, in the globals: the global wins
parts = made()
logged("str under another global", (filled(2, parts), parts))
parts = made()
try:
    labelled(2, parts)
except TypeError as exc:                   # oct of divmod's tuple
    logged("str under another global, directly entered", (type(exc).__name__, parts))
del globals()["str"]
parts = made()
logged("str again", (filled(2, parts), parts))


def shadow_str(i: int) -> int:
    if i == 1:
        globals()["str"] = oct
    if i == 3:
        del globals()["str"]
    return i


def stringing(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(shadow_str(i)) + "/" + str(i))
    return n


parts = made()
logged("str shadowed inside the body", (stringing(5, parts), parts))


class Logged(list[str]):
    def append(self, x: str, /) -> None:
        events.append(f"append {x}")
        super().append(x)


class Plain(list[str]):
    pass


class Collector:
    def __init__(self) -> None:
        self.items: list[str] = []

    def append(self, x: str, /) -> None:
        events.append(f"collect {x}")
        self.items.append(x)


def quiet_append(self: Logged, x: str, /) -> None:
    events.append(f"quiet {x}")
    list.append(self, x)


def relog(i: int) -> int:
    if i == 1:
        setattr(Logged, "append", quiet_append)
    return i


def relogging(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(relog(i)))
    return n


logged_parts = Logged()
logged("a subclass's own append", (filled(2, logged_parts), list(logged_parts)))
plain_parts = Plain()
logged("a subclass with none", (filled(2, plain_parts), list(plain_parts), type(plain_parts).__name__))
collector = Collector()
logged("another object's append", (through(3, collector), collector.items))
logged_parts = Logged()
logged("the subclass's append replaced in the loop", (relogging(3, logged_parts), list(logged_parts)))


def either(n: int, odd: list[str], even: list[str]) -> int:
    for i in range(n):
        (odd if i % 2 == 1 else even).append(str(i) if i > 1 else hex(i))
    return n


odd_parts = Logged()
even_parts = made()
logged("a receiver and an argument of conditional expressions", (either(4, odd_parts, even_parts), list(odd_parts), even_parts))


class Tally:
    def __init__(self) -> None:
        self.count = 0

    def add(self, n: int, parts: list[str]) -> int:
        for i in range(n):
            parts.append(str(self.count) + ":" + hex(i))
            self.count = self.count + 1
        return self.count


tally = Tally()
parts = made()
logged("a method's body", (tally.add(3, parts), parts))
parts = made()
logged("a method's body again", (tally.add(2, parts), parts))


class Refused:
    def __str__(self) -> str:
        events.append("refused")
        raise ValueError


class Noisy:
    def __init__(self, i: int) -> None:
        self.i = i

    def __str__(self) -> str:
        events.append(f"str {self.i}")
        return f"noisy {self.i}"

    def __len__(self) -> int:
        events.append(f"len {self.i}")
        return self.i

    def __divmod__(self, other: Noisy) -> tuple[int, int]:
        events.append(f"divmod {self.i} {other.i}")
        if other.i == 0:
            raise ZeroDivisionError
        return divmod(self.i, other.i)

    def __del__(self) -> None:
        events.append(f"del {self.i}")


def refusing(n: int, item: object, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(i))
        parts.append(str(item))
    return n


def noisy(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(Noisy(i)))
        parts.append(hex(len(Noisy(i + 10))))
    return n


def dividing(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(divmod(Noisy(20 + i), Noisy(2 - i))))
    return n


parts = made()
try:
    refusing(3, Refused(), parts)
except ValueError as exc:
    tb = exc.__traceback__
    lines: list[int] = []
    while tb is not None:
        lines.append(tb.tb_lineno)
        tb = tb.tb_next
    logged("an argument that raises", (parts, lines))
parts = made()
logged("arguments that die at the call", (noisy(2, parts), parts))
parts = made()
try:
    dividing(4, parts)
except ZeroDivisionError as exc:
    tb = exc.__traceback__
    lines = []
    while tb is not None:
        lines.append(tb.tb_lineno)
        tb = tb.tb_next
    logged("two arguments that die at a call that raises", (parts, lines))
logged("after the handler", parts)
