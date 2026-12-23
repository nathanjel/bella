# clause: C-3-124
# spec: section 3
# status: P1
# source: review S22, RL-466 to RL-469; Objects/abstract.c, Objects/floatobject.c, Modules/_struct.c
"""An integer taken through __index__ by struct, float and the sequence slots."""
import re
import struct
import warnings
from collections import deque
from typing import Protocol, cast


class Answer(int):
    pass


class Key:
    def __init__(self, answer: int | None) -> None:
        self.answer = answer
        self.calls = 0

    def __index__(self) -> int:
        self.calls += 1
        if self.answer is None:
            raise OverflowError
        return self.answer


class Text(str):
    calls: int = 0

    def __index__(self) -> int:
        self.calls += 1
        return 4


class Setter(Protocol):
    def __setitem__(self, key: Key, value: int) -> None: ...


for code in ("i", "Q", ">q", "P"):
    for n in (None, 2**70, -(2**70)):
        key = Key(n)
        try:
            print(code, n, struct.pack(code, key).hex(), key.calls)
        except Exception as exc:
            print(code, n, type(exc).__name__, key.calls)

text = Text("12")
print(float(text), text.calls)


def operation(label: str, target: object, key: Key) -> int | None:
    if isinstance(target, deque):
        seq = cast(deque[int], target)
        if label == "read":
            return seq[key]
        if label == "delete":
            del seq[key]
            return None
    cast(Setter, target)[key] = 7
    return None


def attempt(label: str, target: object, action: str) -> None:
    key = Key(Answer(1))
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("error" if action == "error" else "always", DeprecationWarning)
        result: int | str | None
        try:
            result = operation(label, target, key)
        except Exception as exc:
            result = type(exc).__name__
    print(label, action, result, key.calls, [w.category.__name__ for w in seen])


targets: list[tuple[str, object]] = [
    ("tuple", (1, 2)), ("str", "ab"), ("bytes", b"ab"), ("range", range(2)), ("match", re.match("(a)", "ab")),
]
for mode in ("always", "error"):
    items: deque[int] = deque([3, 4])
    for name in ("read", "store", "delete"):
        attempt(name, items, mode)
        print(list(items))
    for label, obj in targets:
        attempt(label, obj, mode)
