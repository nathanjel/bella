# clause: C-3-117
# spec: section 3
# status: P1
# source: Objects/typeobject.c (object_hash: PyObject_GenericHash), Python/pyhash.c (Py_HashPointer), Objects/methodobject.c
#         (meth_hash), Objects/classobject.c (method_hash); review A75, RL-1269
"""`object.__hash__` of a number is its identity's hash, not its value's: two numbers that are not equal are two objects, so
they never share it, and a key whose `__hash__` hands that hash on is never compared with another such key when a dict or a
set looks for its place. The same for a built-in's bound method and for a method object, whose hashes are made from the
identity of what they are bound to. The numbers themselves depend on addresses and are not printed; only whether two are the
same."""
import math
import types
from collections.abc import Callable

INTS: list[int] = [0, 1, 2, 3, 7, 8, 15, 16, 17, 255, 256, -1, -2, -3, -8, -9, -16, -17, 2**31, 2**40 + 5, -(2**40), 2**61,
                   2**62 - 1, 2**62, 2**63 - 1, 2**64, 2**70, 2**70 + 1, -(2**62), -(2**63), -(2**70)]
FLOATS: list[float] = [1.0, -1.0, 2.0, -2.0, 4.5, -4.5, 0.5, 0.25, 1.5, 1e10, 1e100, 1e300, 1e-300, 5e-324, 3.0, 0.1, 0.2, 0.3,
                       math.nextafter(1.0, math.inf), math.nextafter(2.0, math.inf), math.nextafter(4.5, math.inf), 0.0, -0.0,
                       math.inf, -math.inf, 2.0**-255, -(2.0**-255), 2.0**256, 2.0**257, 1.7976931348623157e308]


class Key:
    compared = 0

    def __init__(self, value: object) -> None:
        self.value = value

    def __hash__(self) -> int:
        return object.__hash__(self.value)

    def __eq__(self, other: object) -> bool:
        Key.compared += 1
        return self is other


def plain(self: object) -> None:
    pass


def shared(label: str, items: list[object], hash_of: Callable[[object], int]) -> None:
    """How many pairs of `items` share a hash, and whether each item's hash is the same when asked again."""
    hashes = [hash_of(item) for item in items]
    pairs = sum(1 for i in range(len(items)) for j in range(i) if hashes[i] == hashes[j])
    steady = all(hash_of(item) == h for item, h in zip(items, hashes, strict=True))
    print(" ", label, "items", len(items), "pairs sharing a hash", pairs, "steady", steady)


def main() -> None:
    numbers: list[object] = [*INTS, *FLOATS]
    print("object.__hash__:")
    shared("ints", list(INTS), object.__hash__)
    shared("floats", list(FLOATS), object.__hash__)
    shared("both", numbers, object.__hash__)
    print("  an int's is an int", all(type(object.__hash__(n)) is int for n in numbers))
    print("  never -1", all(object.__hash__(n) != -1 for n in numbers))

    print("keys that hand it on:")
    keys = [Key(n) for n in numbers]
    print("  hash() gives it", all(hash(k) == object.__hash__(k.value) for k in keys))
    table = {k: i for i, k in enumerate(keys)}
    members = set(keys)
    print("  dict", len(table), "set", len(members), "compared", Key.compared)
    print("  found", all(table[k] == i for i, k in enumerate(keys)), all(k in members for k in keys), "compared", Key.compared)
    for a, b in ((1.0, -1.0), (1.0, math.nextafter(1.0, math.inf)), (1, 2), (-1, -9), (-1, 0), (1, 1.5), (2**70, 2**70 + 1)):
        first, second = Key(a), Key(b)
        print("  pair", a, b, "same hash", hash(first) == hash(second), "length", len({first: 1, second: 2}),
              "compared", Key.compared)

    print("bound methods:")
    shared("int.bit_length", [n.bit_length for n in INTS], hash)
    shared("float.hex", [x.hex for x in FLOATS], hash)
    shared("method objects", [types.MethodType(plain, n) for n in numbers], hash)
    by_method = {n.bit_length: n for n in INTS}
    print("  dict of bound methods", len(by_method), all(by_method[n.bit_length] == n for n in INTS))


main()
