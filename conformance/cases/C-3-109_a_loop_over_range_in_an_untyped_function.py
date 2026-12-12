# clause: C-3-109
# spec: section 3
# status: P1
# source: Python/bytecodes.c (FOR_ITER_RANGE, LOAD_GLOBAL_BUILTIN, CALL_STR_1, CALL_LIST_APPEND, CALL_METHOD_DESCRIPTOR_FAST, STORE_SUBSCR_DICT, BINARY_OP_ADD_UNICODE); Python/ceval.c (exception_unwind); Objects/rangeobject.c (range_new); Objects/unicodeobject.c (PyUnicode_Concat); Objects/longobject.c (long_to_decimal_string, PyNumber_ToBase)
"""A loop over range in a function the compiler does not type as a whole, as the strings and dicts benchmarks run one: the
loop's body makes strs from the loop's int (`str`, `hex`), joins them with constants, appends them to a list and stores
them in a dict, through one place many times, while things change between the turns: `str` shadowed in the module's
globals, before the loop and from inside it, after the name was read and before (C-3-110 replaces names in builtins, which
the evaluators do not see); the list a subclass with its own `append`, or rebound to another object inside the loop; the
dict a subclass with its own `__setitem__`; `range` rebound before the loop and inside it; bounds past 63 bits, an int subclass and bools; the loop
variable rebound and deleted in the body, read after the loop, after an empty loop and after an exception in the body; break,
continue and `else`; a nested loop, a generator's loop and a closure over the loop variable; a str constant's identity across
turns; the line an exception in the body reports; a method removed from its class while its own call's arguments are
evaluated, in three kinds of function (the order its function and its object die in, RL-1208). Each row prints what the
loop made, or what was raised (its type), and what it saw happen, in order."""
# ruff: noqa: B023
# (closures over a loop variable)
from __future__ import annotations

from collections.abc import Callable, Iterator

events: list[str] = []


def logged(label: str, value: object) -> None:
    print(f"{label}: {value} {events}")
    events.clear()


def failed(label: str, error: BaseException) -> None:
    print(f"{label}: {type(error).__name__} {events}")
    events.clear()


def strings(n: int) -> int:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(i) + "-" + hex(i))
    return len("".join(parts))


def joined(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(i) + "-" + hex(i))
    return ",".join(parts)


def dicts(n: int) -> list[tuple[str, int]]:
    d: dict[str, int] = {}
    for i in range(n):
        d["k" + str(i % 5)] = d.get("k" + str(i % 3), 0) + i
    return sorted(d.items())


def spans(a: int, b: int, step: int) -> str:
    parts: list[str] = []
    for i in range(a, b, step):
        parts.append(str(i) + ":" + hex(i))
    return " ".join(parts)


class Wide(int):
    pass


print("strings:", strings(0), strings(1), strings(1000), joined(12))
print("dicts:", dicts(0), dicts(20))
print("spans:", spans(0, 5, 1), "|", spans(5, -5, -3), "|", spans(3, 3, 1))
print("past 63 bits:", spans(2 ** 63 - 2, 2 ** 63 + 2, 1), "|", spans(-(2 ** 63) - 1, -(2 ** 63) + 2, 1))
print("past 63 bits, the step:", spans(0, 2 ** 64, 2 ** 63 - 1), "|", spans(1, 2, 2 ** 70))
print("bools and a subclass:", spans(True, 4, True), "|", spans(False, Wide(3), 1), "|", joined(Wide(2)), joined(True))


def fake_str(x: object) -> str:
    events.append("fake str")
    return "s"


globals()["str"] = fake_str
logged("str in globals", joined(3))
del globals()["str"]
logged("str restored", joined(3))


def switch(i: int) -> int:
    if i == 2:
        globals()["str"] = fake_str
    if i == 4:
        del globals()["str"]
    return i


def switching(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(switch(i)) + "-" + hex(i))
    return ",".join(parts)


logged("str shadowed inside the loop", switching(6))


class Noisy(list[str]):
    def append(self, item: str) -> None:
        events.append("append " + item)
        super().append(item)


def into(parts: list[str], n: int) -> int:
    for i in range(n):
        parts.append(str(i) + "-" + hex(i))
    return len(parts)


def rebinding(n: int) -> str:
    parts: list[str] = []
    kept = parts
    for i in range(n):
        parts.append(str(i))
        if i == 1:
            parts = Noisy()
    return ",".join(kept) + " | " + ",".join(parts)


class LoudDict(dict[str, int]):
    def __setitem__(self, key: str, value: int) -> None:
        events.append("set " + key)
        super().__setitem__(key, value)


def filling(d: dict[str, int], n: int) -> list[tuple[str, int]]:
    for i in range(n):
        d["k" + str(i % 3)] = d.get("k" + str(i % 2), 0) + i
    return sorted(d.items())


logged("a list", into([], 3))
logged("a list subclass", into(Noisy(), 3))
logged("the list rebound inside the loop", rebinding(4))
logged("a dict", filling({}, 6))
logged("a dict subclass", filling(LoudDict(), 4))


def fake_range(n: int) -> Iterator[int]:
    events.append(f"fake range {n}")
    yield 7
    yield 8


def unrange(i: int) -> int:
    if i == 1:
        globals()["range"] = fake_range
    return i


def ranging(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(unrange(i)))
    return ",".join(parts)


globals()["range"] = fake_range
logged("range in globals", joined(5))
del globals()["range"]
logged("range restored", joined(3))
logged("range rebound inside the loop", ranging(4))
logged("and at the next call", ranging(4))
del globals()["range"]
logged("range restored again", ranging(3))
del globals()["range"]           # ranging rebinds it at its second turn


def rebound_variable(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(i))
        i = i * 10 + 1
        parts.append(hex(i))
    return ",".join(parts) + " " + str(i)


def deleted_variable(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(i))
        del i
    return ",".join(parts) + " " + str("i" in locals())


def after(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(hex(i))
    try:
        return str(i) + " " + ",".join(parts)
    except UnboundLocalError:
        return "unbound " + ",".join(parts)


readers: list[Callable[[], int]] = []


def failing(n: int, bad: int) -> str:
    parts: list[str] = []
    readers.append(lambda: i)
    for i in range(n):
        parts.append(str(100 // (i - bad)) + "-" + hex(i))
    return ",".join(parts)


def controlled(n: int, stop: int) -> str:
    parts: list[str] = []
    i = -1
    for i in range(n):
        if i % 2 == 1:
            continue
        if i == stop:
            break
        parts.append(hex(i))
    else:
        parts.append("else")
    return ",".join(parts) + " " + str(i)


logged("the variable rebound in the body", rebound_variable(3))
logged("the variable deleted in the body", deleted_variable(3))
logged("the variable after the loop", after(4) + " / " + after(0))
logged("failing at the end", failing(3, 9))
try:
    failing(6, 3)
except ZeroDivisionError as e:
    tb = e.__traceback__
    assert tb is not None and tb.tb_next is not None
    failed(f"failing at turn {readers[-1]()}, line {tb.tb_next.tb_lineno}", e)
logged("continue, break, else", controlled(7, 4) + " / " + controlled(5, 99) + " / " + controlled(0, 0))


def nested(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        for j in range(i):
            parts.append(str(i) + str(j))
    return ",".join(parts)


def generated(n: int) -> Iterator[str]:
    for i in range(n):
        yield str(i) + "-" + hex(i)


def captured(n: int) -> list[int]:
    fns: list[Callable[[], int]] = []
    for i in range(n):
        fns.append(lambda: i)
    return [f() for f in fns]


def constants(n: int) -> list[bool]:
    seen: list[str] = []
    for i in range(n):
        seen.append("-")
        seen.append("k" + str(i % 1))
    return [s is seen[i % 2] for i, s in enumerate(seen)]


logged("nested", nested(4))
logged("a generator", list(generated(3)))
logged("a closure over the variable", captured(3))
logged("constants", constants(3))


class LoggedDefault:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        events.append(self.label + " function released")


class Receiver1:
    def consume(self, value: object = LoggedDefault("1")) -> None:
        pass

    def __del__(self) -> None:
        events.append("receiver 1 released")


class Receiver2:
    def consume(self, value: object = LoggedDefault("2")) -> None:
        pass

    def __del__(self) -> None:
        events.append("receiver 2 released")


class Receiver3:
    def consume(self, value: object = LoggedDefault("3")) -> None:
        pass

    def __del__(self) -> None:
        events.append("receiver 3 released")


def argument(owner: type, turn: int) -> int:
    if turn:
        delattr(owner, "consume")
        raise ValueError
    return 0


def call_twice_plain() -> None:
    for turn in range(2):
        Receiver1().consume(argument(Receiver1, turn))


def call_twice_listed() -> None:
    log: list[str] = []
    for turn in range(2):
        log.append("turn")
        Receiver2().consume(argument(Receiver2, turn))


def call_twice_guarded() -> None:
    try:
        for turn in range(2):
            Receiver3().consume(argument(Receiver3, turn))
    finally:
        events.append("finally")


for each in (call_twice_plain, call_twice_listed, call_twice_guarded):
    try:
        each()
    except ValueError as e:
        failed(f"a method removed while its arguments are evaluated ({each.__name__})", e)
