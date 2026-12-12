# clause: C-3-110
# spec: section 3
# status: P1
# source: Python/bytecodes.c (FOR_ITER_RANGE, LOAD_GLOBAL_BUILTIN, CALL_STR_1, CALL_BUILTIN_O, CALL_LIST_APPEND); Objects/rangeobject.c (range_new); Objects/longobject.c (PyNumber_ToBase)
"""C-3-109's loop over range with the builtins its body and its header name replaced in the builtins module, which the
evaluators do not see (as C-6-26): `hex` replaced before the loop and from inside it, after the name was read and before;
`str` replaced in builtins under a module global that is another builtin, which wins; `range` replaced in builtins before
the loop and from inside it. Each row prints what the loop made and what it saw happen, in order."""
# ruff: noqa: B010
# (setattr with a name written out: builtins replaced while the program runs)
from __future__ import annotations

import builtins
from collections.abc import Iterator

events: list[str] = []
real_hex = builtins.hex
real_str = builtins.str
real_range = builtins.range


def logged(label: str, value: object) -> None:
    print(f"{label}: {value} {events}")
    events.clear()


def joined(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(i) + "-" + hex(i))
    return ",".join(parts)


def fake_str(x: object) -> str:
    events.append("fake str")
    return "s"


def fake_hex(x: int) -> str:
    events.append("fake hex")
    return "h"


def fake_range(n: int) -> Iterator[int]:
    events.append(f"fake range {n}")
    yield 7
    yield 8


logged("as built", joined(3))
setattr(builtins, "hex", fake_hex)
logged("hex in builtins", joined(3))
setattr(builtins, "hex", real_hex)
logged("hex restored", joined(3))
setattr(builtins, "str", fake_str)
logged("str in builtins", joined(2))
globals()["str"] = oct                     # a builtin that is not str, in the globals: the global wins
logged("str in builtins under another global", joined(2))
del globals()["str"]
setattr(builtins, "str", real_str)
logged("str restored", joined(2))


def swap_hex(i: int) -> int:
    if i == 1:
        setattr(builtins, "hex", fake_hex)
    if i == 3:
        setattr(builtins, "hex", real_hex)
    return i


def hexing(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(hex(swap_hex(i)) + "/" + hex(i))
    return ",".join(parts)


def unrange(i: int) -> int:
    if i == 1:
        setattr(builtins, "range", fake_range)
    return i


def ranging(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(unrange(i)) + "-" + hex(i))
    return ",".join(parts)


logged("hex replaced inside the loop", hexing(5))
setattr(builtins, "range", fake_range)
logged("range in builtins", joined(5))
setattr(builtins, "range", real_range)
logged("range restored", joined(3))
logged("range replaced inside the loop", ranging(4))
logged("and at the next call", ranging(4))
setattr(builtins, "range", real_range)
logged("range restored again", joined(3))
