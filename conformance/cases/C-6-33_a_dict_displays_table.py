# clause: C-6-33
# spec: section 6 (dict)
# status: P1
# source: Python/codegen.c (codegen_subdict: up to 15 pairs one BUILD_MAP, more BUILD_MAP 0 and MAP_ADD); Python/ceval.c (_Py_BuildMap_StackRefSteal); Objects/dictobject.c (_PyDict_FromItems, dict_new_presized, estimate_log2_keysize, insertdict, find_empty_slot, delitem_common)
"""A dict display's table: up to 15 pairs CPython makes the dict at once, presized for the number of pairs (more than five:
a table for that many entries), and a display of more pairs grows as it is filled. A display that names one key many times
holds one entry either way, but its table's size is the pairs', so where a later key lands after a deletion, and with it
the order in which a key's `__eq__` runs on a full-hash collision, follow that size. Each row makes a display of one key
repeated, stores a key, deletes the first, stores another, and looks up a third, the three colliding in full; it prints the
`__eq__` calls in order. One display has a str key first: its table is presized as the others'. The last row's keys are
all different: a table filled by growing and one presized hold them in the same slots."""
# ruff: noqa: F601, F602
# (a display that names one key many times, on purpose)
from __future__ import annotations

calls: list[str] = []


class K:
    def __init__(self, name: str, h: int) -> None:
        self.name = name
        self.h = h

    def __hash__(self) -> int:
        return self.h

    def __eq__(self, other: object) -> bool:
        assert isinstance(other, K)
        calls.append(f"{self.name}=={other.name}")
        return self is other


X, A, B, C = K("X", 8), K("A", 0), K("B", 0), K("C", 0)


def after(label: str, d: dict[object, int]) -> None:
    calls.clear()
    last = d[X]
    d[A] = 1
    del d[X]
    d[B] = 2
    found = C in d
    print(f"{label}: last value {last}, {len(d)} entries, C found {found}, {calls}")


after("1 pair", {X: 0})
after("5 pairs", {X: 0, X: 1, X: 2, X: 3, X: 4})
after("6 pairs", {X: 0, X: 1, X: 2, X: 3, X: 4, X: 5})
after("10 pairs", {X: 0, X: 1, X: 2, X: 3, X: 4, X: 5, X: 6, X: 7, X: 8, X: 9})
after("15 pairs", {X: 0, X: 1, X: 2, X: 3, X: 4, X: 5, X: 6, X: 7, X: 8, X: 9, X: 10, X: 11, X: 12, X: 13, X: 14})
after("16 pairs", {X: 0, X: 1, X: 2, X: 3, X: 4, X: 5, X: 6, X: 7, X: 8, X: 9, X: 10, X: 11, X: 12, X: 13, X: 14, X: 15})
after("a str, then 5 pairs", {"s": 0, X: 1, X: 2, X: 3, X: 4, X: 5})
stored: dict[object, int] = {}
for i in range(6):
    stored[X] = i
after("6 stores", stored)

D, E, F, G, H = (K(name, 8 * k) for k, name in enumerate("DEFGH", start=2))
calls.clear()
mixed = {X: 0, D: 1, E: 2, F: 3, G: 4, H: 5}
del mixed[F]
mixed[A] = 6
found = C in mixed
print(f"6 different keys: {len(mixed)} entries, C found {found}, {calls}")
