# clause: C-6-46
# spec: section 6 (iteration by __getitem__), section 9 (finalisation)
# status: P1
# source: Objects/iterobject.c (iter_iternext), Objects/listobject.c (list_subscript)
"""What ends a sequence iterator, and what the last call leaves behind."""
import sys
from collections.abc import Iterable
from typing import cast


class Items:
    def __init__(self, data: list[int]) -> None:
        self.data = data

    def __getitem__(self, i: int) -> int:
        return self.data[i]


def values(obj: object) -> Iterable[int]:
    return cast(Iterable[int], obj)


items = Items([3, 5])
seq = values(items)
it = iter(seq)
print("steps", next(it), next(it), next(it, -1), next(it, -2))
a, b = seq
print("collect", a, b, list(seq), tuple(seq), 5 in seq, 7 in seq)
print("more", list(zip(seq, range(4), strict=False)), sum(seq), max(seq), [i * i for i in seq])
print("nested", [(i, j) for i in seq for j in seq])


class Finally(Items):
    def __getitem__(self, i: int) -> int:
        try:
            return self.data[i]
        finally:
            print("finally", i, isinstance(sys.exception(), IndexError))


class Handler(Items):
    def __getitem__(self, i: int) -> int:
        try:
            return self.data[i]
        except IndexError as e:
            print("caught", i, sys.exception() is e)
            raise


class Mark:
    def __init__(self, i: int) -> None:
        self.i = i

    def __del__(self) -> None:
        print("gone", self.i)


class Local(Items):
    def __getitem__(self, i: int) -> int:
        _mark = Mark(i)
        return self.data[i]


class Scope:
    def __enter__(self) -> None:
        print("enter")

    def __exit__(self, typ: object, value: object, tb: object) -> None:
        print("exit", typ is IndexError)


class Inside(Items):
    def __getitem__(self, i: int) -> int:
        with Scope():
            return self.data[i]


for cls in (Finally, Handler, Local, Inside):
    for n in values(cls([7])):
        print("body", n)
    else:
        print("else")
    print("after")


class Data(list[int]):
    def __getitem__(self, i: int) -> int:  # type: ignore[override]
        print("list subclass", i)
        return super().__getitem__(i)


class Other:
    def __init__(self, data: tuple[int, ...] | str | dict[int, int]) -> None:
        self.data = data

    def __getitem__(self, i: int) -> object:
        return self.data[i]


print(list(values(Items(Data([4])))))
for other in (Other((2,)), Other("ab"), Other({0: 6})):
    try:
        for x in values(other):
            print("other", x)
    except KeyError as key:
        print("key", key.args)


class Index:
    def __init__(self, i: int) -> None:
        self.i = i

    def __index__(self) -> int:
        print("index", self.i)
        return self.i


class Hook(Items):
    def __getitem__(self, i: int) -> int:
        return self.data[Index(i)]


class Override(Items):
    def __getitem__(self, i: int) -> int:
        if i == 1:
            raise IndexError(i)
        return 12


class Stop(Items):
    def __getitem__(self, i: int) -> int:
        raise StopIteration(i)


print("ends", list(values(Hook([9]))), list(values(Override([]))), list(values(Stop([]))))


class Rebound(Items):
    pass


def replacement(self: Items, i: int) -> int:
    print("replacement", i)
    return self.data[i] + 10


obj = Rebound([0, 1, 2])
for n in values(obj):
    print("rebound", n)
    if n == 0:
        setattr(obj, "__getitem__", replacement)  # noqa: B010
    else:
        setattr(Rebound, "__getitem__", replacement)  # noqa: B010


try:
    raise ArithmeticError(1)
except ArithmeticError as outer:
    print("handled", list(seq), sys.exception() is outer)
    try:
        raise RuntimeError(2)
    except RuntimeError as later:
        print("context", later.__context__ is outer)
print("outside", sys.exception() is None)


saved: list[ValueError] = []


class Kept(Items):
    def __getitem__(self, i: int) -> int:
        try:
            raise ValueError(i)
        except ValueError as earlier:
            saved.append(earlier)
        _last = Mark(i + 10)
        return self.data[i]


print("kept", list(values(Kept([]))))
trace = saved[0].__traceback__
assert trace is not None
saved.clear()
print("trace held", trace.tb_lineno)
del trace
print("trace released")
