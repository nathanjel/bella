# clause: C-3-112
# spec: section 3
# status: P1
# source: Python/bytecodes.c (LOAD_GLOBAL_BUILTIN, CALL_STR_1, CALL_BUILTIN_O, CALL_BUILTIN_FAST, CALL_LEN); Objects/longobject.c (PyNumber_ToBase)
"""C-3-111's typed bodies with the builtins they call replaced in the builtins module, which the evaluators do not see (as
C-6-26 and C-3-110): `hex`, `len` and `str` replaced before the call, in a function, in one a typed body enters directly
and in a method; `str` replaced in builtins under a module global that is another builtin, which wins; `hex` replaced from
inside the body, after the name was read and before. Each row prints what the body made and what it saw happen, in order."""
# ruff: noqa: B010
# (setattr with a name written out: builtins replaced while the program runs)
from __future__ import annotations

import builtins

events: list[str] = []
real_hex = builtins.hex
real_str = builtins.str
real_len = builtins.len


def logged(label: str, value: object) -> None:
    print(f"{label}: {value} {events}")
    events.clear()


def filled(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(str(i) + "-" + hex(i))
    return len(parts)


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


class Tally:
    def __init__(self) -> None:
        self.count = 0

    def add(self, n: int, parts: list[str]) -> int:
        for i in range(n):
            parts.append(str(self.count) + ":" + hex(i))
            self.count = self.count + 1
        return self.count


def fake_str(x: object) -> str:
    events.append("fake str")
    return "s"


def fake_hex(x: int) -> str:
    events.append("fake hex")
    return "h"


def fake_len(x: object) -> int:
    events.append("fake len")
    return -1


def made() -> list[str]:
    return []


tally = Tally()
parts = made()
logged("as built", (filled(3, parts), labelled(2, parts), tally.add(2, parts), parts))
setattr(builtins, "hex", fake_hex)
parts = made()
logged("hex in builtins", (filled(2, parts), parts))
parts = made()
logged("hex in builtins, directly entered", (labelled(2, parts), parts))
parts = made()
logged("hex in builtins, a method's body", (tally.add(2, parts), parts))
setattr(builtins, "hex", real_hex)
setattr(builtins, "len", fake_len)
parts = made()
logged("len in builtins", (filled(2, parts), parts))
setattr(builtins, "len", real_len)
setattr(builtins, "str", fake_str)
parts = made()
logged("str in builtins", (filled(2, parts), labelled(1, parts), parts))
globals()["str"] = oct                     # a builtin that is not str, in the globals: the global wins
parts = made()
logged("str in builtins under another global", (filled(2, parts), parts))
del globals()["str"]
setattr(builtins, "str", real_str)
parts = made()
logged("str restored", (filled(2, parts), tally.add(1, parts), parts))


def swap_hex(i: int) -> int:
    if i == 1:
        setattr(builtins, "hex", fake_hex)
    if i == 3:
        setattr(builtins, "hex", real_hex)
    return i


def hexing(n: int, parts: list[str]) -> int:
    for i in range(n):
        parts.append(hex(swap_hex(i)) + "/" + hex(i))
    return n


parts = made()
logged("hex replaced inside the body", (hexing(5, parts), parts))
parts = made()
logged("and after it", (filled(2, parts), parts))
