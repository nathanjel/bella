# clause: C-6-43
# spec: section 4 (E-06), section 6 (Builtins, range)
# status: P1
# source: Python/bytecodes.c (LOAD_GLOBAL, _LOAD_GLOBAL_BUILTINS and its guard on the builtins' keys version), Python/ceval.c (_PyEval_LoadGlobalStackRef), Objects/rangeobject.c (range_new)
"""A `for` over a call of `range` where the module has no such name of its own and the builtins' is given another object,
or deleted, while the program runs: the name is looked up each time the statement starts, in the module and then in the
builtins as they are then, so the loop calls the object that is there, raises NameError where there is none, and is
CPython's range loop again once the name is back. A loop that is running is not touched by any of it. A compiled program
may count a range loop in a register (phase 2.5; C-6-41 has the forms of the loop itself); what it must not do is take
the name for the built-in type because it was that the last time. Compiled only, as C-6-26 is: eval1 and eval2 run in the
host interpreter, whose own code a write to its builtins reaches."""
import builtins
from collections.abc import Iterator


def other(*args: int) -> list[str]:
    print("  the other range is called with", args)
    return ["x", "y"]


def counting(*args: int) -> Iterator[int]:
    print("  a generator stands for range", args)
    yield 10
    yield 20


def plain() -> list[object]:
    seen: list[object] = []
    for i in range(3):
        seen.append(i)
    return seen


def nested(n: int) -> list[object]:
    seen: list[object] = []
    for i in range(n):
        for j in range(i, n):
            seen.append((i, j))
    return seen


def swapped_inside(n: int) -> list[object]:
    """The builtins' name is given another object by the body: the loop that runs goes on, the next one calls the other."""
    seen: list[object] = []
    for i in range(n):
        if i == 1:
            builtins.range = other  # type: ignore[assignment, misc]
        seen.append(i)
        for j in range(2):
            seen.append(("inner", j))
    return seen


def swapped_by_an_argument() -> list[object]:
    seen: list[object] = []
    for i in range(put(counting)):              # the name was looked up before the argument ran
        seen.append(i)
    return seen


def put(value: object) -> int:
    builtins.range = value  # type: ignore[assignment, misc]
    return 2


kept = builtins.range
print("the builtins' own")
print(" ", plain(), nested(3))
print("another object in the builtins")
builtins.range = other  # type: ignore[assignment, misc]
try:
    print(" ", plain())
    print(" ", nested(2))
finally:
    builtins.range = kept  # type: ignore[misc]
print(" ", plain(), nested(3))
print("a generator in the builtins")
builtins.range = counting  # type: ignore[assignment, misc]
try:
    print(" ", plain())
finally:
    builtins.range = kept  # type: ignore[misc]
print(" ", plain())
print("no such name in the builtins")
del builtins.range
try:
    print(" ", plain())
except NameError as exc:
    print(" ", type(exc).__name__, exc.name)
finally:
    builtins.range = kept  # type: ignore[misc]
print(" ", plain())
print("given another object while a loop runs")
try:
    print(" ", swapped_inside(3))
finally:
    builtins.range = kept  # type: ignore[misc]
print(" ", plain())
try:
    print(" ", swapped_by_an_argument())
    print(" ", plain())
finally:
    builtins.range = kept  # type: ignore[misc]
print(" ", plain())
print("the module's own name hides the builtins'")
globals()["range"] = other
builtins.range = counting  # type: ignore[assignment, misc]
try:
    print(" ", plain())
    del globals()["range"]
    print(" ", plain())
finally:
    builtins.range = kept  # type: ignore[misc]
print(" ", plain(), nested(2))
