# clause: C-6-30
# spec: section 6
# status: P1
# source: Objects/dictobject.c (dict_popitem_impl: "We can't dk_usable++ since there is DKIX_DUMMY in indices", insertdict,
#         insertion_resize; _PyDict_Next over a split table: get_index_from_order), Objects/bytearrayobject.c (bytearray_iconcat,
#         PyByteArray_Resize, _canresize)
"""Review R51 (RL-1139, RL-1135, RL-1125). A dict that has `popitem()` taken from it and keys put back, round after round, keeps
working: popitem leaves a dummy in the index table and does not give its room back, so the table grows when its usable room is
spent, as CPython's does (a stack or a LIFO cache in a dict, Counter's popitem, an instance's `__dict__`). `a += a` on a
bytearray is a resize under its own export, which CPython refuses (an empty one is no resize). The repr of an instance's
`__dict__` walks it by its order, which a value's `__repr__` that deletes an attribute compacts."""
import random
from collections import Counter
from collections.abc import Callable


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


def int_rounds(n: int) -> tuple[int, list[tuple[int, int]]]:
    d: dict[int, int] = {}
    popped = []
    for i in range(n):
        d[i] = i
        popped.append(d.popitem())
    return len(d), popped[-3:]


def str_rounds(n: int) -> tuple[int, str]:
    d: dict[str, int] = {}
    last = ""
    for i in range(n):
        d[f"key{i}"] = i
        last = d.popitem()[0]
    return len(d), last


def kept_rounds() -> list[int]:
    d = dict.fromkeys(range(100), 0)
    for i in range(400):
        d[1000 + i] = i
        d.popitem()
        if i % 3 == 0:
            d[2000 + i] = i
    return sorted(d)[-5:] + [len(d)]


def mixed_rounds(seed: int) -> list[object]:
    rng = random.Random(seed)
    d: dict[int, int] = {}
    for step in range(3000):
        kind = rng.randrange(4)
        if kind < 2:
            d[rng.randrange(-50, 50)] = step
        elif kind == 2 and d:
            d.popitem()
        elif d:
            d.pop(next(iter(d)))
    return [len(d), list(d.items())[:4]]


def counter_rounds() -> tuple[int, int]:
    c: Counter[str] = Counter()
    for i in range(50):
        c[f"k{i}"] += 1
        c.popitem()
    return len(c), c.total()


class Holder:
    pass


def instance_rounds() -> int:
    o = Holder()
    for i in range(30):
        o.__dict__[f"a{i}"] = i
        o.__dict__.popitem()
    o.after = 1  # type: ignore[attr-defined]
    return len(vars(o))


show("int keys", lambda: int_rounds(20))
show("str keys", lambda: str_rounds(3000))
show("kept", kept_rounds)
show("mixed 1", lambda: mixed_rounds(1))
show("mixed 6", lambda: mixed_rounds(6))
show("counter", counter_rounds)
show("instance", instance_rounds)


def self_concat(data: bytes) -> object:
    a = bytearray(data)
    a += a
    return a


def view_concat() -> object:
    a = bytearray(b"ab")
    return a.__iadd__(memoryview(a))


def copy_concat() -> object:
    a = bytearray(b"ab")
    a += bytes(a)
    a.extend(a)
    return a


show("self", lambda: self_concat(b"ab"))
show("self empty", lambda: self_concat(b""))
show("view", view_concat)
show("copy", copy_concat)


class Point:
    pass


p = Point()


class Deleting:
    def __repr__(self) -> str:
        del p.first  # type: ignore[attr-defined]
        return "deleting"


p.first = Deleting()  # type: ignore[attr-defined]
p.second = 2  # type: ignore[attr-defined]
p.third = 3  # type: ignore[attr-defined]
print("instance repr", p.__dict__)
print("instance after", p.__dict__)
plain: dict[str, object] = {}


class DeletingPlain:
    def __repr__(self) -> str:
        del plain["first"]
        return "deleting"


plain["first"] = DeletingPlain()
plain["second"] = 2
plain["third"] = 3
print("plain repr", plain)
print("plain after", plain)
