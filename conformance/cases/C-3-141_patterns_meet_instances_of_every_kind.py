# clause: C-3-141
# spec: section 3
# status: P1
# source: sequence and mapping patterns stopped at typing.Generic and bound C methods
"""Ask all three questions independently, including for classes whose first C base is Generic."""
import io
from collections import deque
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Generic, NamedTuple, Protocol, TypeVar


class Plain:
    def method(self) -> None:
        pass


T = TypeVar("T")


class Box(Generic[T]):  # noqa: UP046  # exercise both spellings of a generic base
    pass


class Parcel[U]:
    pass


class HasMethod(Protocol):
    def method(self) -> None: ...


class Concrete(HasMethod):
    def method(self) -> None:
        pass


class Point(NamedTuple):
    x: int


@dataclass
class Record:
    x: int


class Color(Enum):
    RED = 1


class Items(list[int]):
    pass


class Pair(tuple[int, int]):
    pass


class Table(dict[str, int]):
    pass


class Text(str):
    pass


class Data(bytes):
    pass


class Buffer(bytearray):
    pass


class Queue(deque[int]):
    pass


class Row:
    def __len__(self) -> int:
        return 1

    def __getitem__(self, i: int) -> int:
        return (7,)[i]


class Index:
    def __len__(self) -> int:
        return 1

    def __iter__(self) -> Iterator[str]:
        return iter(("k",))

    def __getitem__(self, key: str) -> int:
        return {"k": 7}[key]

    def get(self, key: str, default: object = None) -> object:
        return {"k": 7}.get(key, default)


Sequence.register(Row)
Mapping.register(Index)


class InheritedRow(Sequence[int]):
    def __len__(self) -> int:
        return 1

    def __getitem__(self, i: int) -> int:  # type: ignore[override]  # only integer indices here
        return (7,)[i]


class InheritedIndex(Mapping[str, int]):
    def __len__(self) -> int:
        return 1

    def __iter__(self) -> Iterator[str]:
        return iter(("k",))

    def __getitem__(self, key: str) -> int:
        return {"k": 7}[key]


def sequence(x: object) -> str:
    match x:
        case []:
            return "empty"
        case [_, *_]:
            return "nonempty"
    return "-"


def mapping(x: object) -> bool:
    match x:
        case {}:
            return True
    return False


def check(x: object) -> None:
    cls = type(x)
    match x:
        case Box() | Parcel() | Concrete():
            label = "generic"
        case Point(7) | Record(7):
            label = "field"
        case cls():
            label = "own"
        case _:
            label = "miss"
    print(cls.__name__, sequence(x), mapping(x), label)


def generate() -> Iterator[int]:
    yield 7


async def compute() -> int:
    return 7


closed = compute()
closed.close()
# Neither range nor memoryview accepts subclasses.
for value in (Plain(), Box[int](), Parcel[int](), Concrete(), Point(7), Record(7), Color.RED,
              Items(), Pair((1, 2)), Table(k=7), Text("x"), Data(b"x"), Buffer(b"x"), Queue([7]),
              range(2), memoryview(b"x"), Row(), InheritedRow(), Index(), InheritedIndex(),
              ValueError(), generate, Plain().method, io.BytesIO().getbuffer, generate(), closed, io, Plain):
    check(value)

print("bound state", object.__getstate__(io.BytesIO().getbuffer))

