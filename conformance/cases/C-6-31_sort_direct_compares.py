# clause: C-6-31
# spec: section 6 (list.sort, sorted)
# status: P1
# source: Objects/listobject.c (list_sort_impl's pre-sort check; unsafe_latin_compare, unsafe_long_compare, unsafe_float_compare, unsafe_tuple_compare)
"""list.sort and sorted over keys all of one exact type, int, float or str, alone or first in tuples, as CPython compares them
directly: the same order and, where a tuple's later items are compared, the same pairs in the same order, as counted by those
items' own comparisons. Ints across the machine word's width, floats with signed zeros, infinities and NaNs, strs of one
byte, two and four a character, with lone surrogates and prefixes; the list long enough to merge and gallop, reversed, with a
key; and beside them keys that are not all one type (an int and a bool, an int and a float, an int subclass), which CPython
compares in full."""
from collections.abc import Sequence

calls: list[str] = []


class Tag:
    def __init__(self, name: str) -> None:
        self.name = name

    def __eq__(self, other: object) -> bool:
        calls.append("eq")
        return isinstance(other, Tag) and self.name == other.name

    def __lt__(self, other: Tag) -> bool:
        calls.append("lt")
        return self.name < other.name

    def __repr__(self) -> str:
        return self.name


class Small(int):
    def __lt__(self, other: object) -> bool:
        calls.append("Small lt")
        return int(self) < int(other) if isinstance(other, int) else NotImplemented


def numbers(n: int, seed: int, spread: int) -> list[int]:
    out: list[int] = []
    x = seed
    for _ in range(n):
        x = (x * 6364136223846793005 + 1442695040888963407) % 2**64
        out.append(x % spread - spread // 2)
    return out


def digest(values: Sequence[object]) -> int:
    """The values in their order, by their reprs (a str's hash would change with the hash seed)."""
    total = 0
    for v in values:
        for c in repr(v) + ",":
            total = (total * 131 + ord(c)) % 1000000007
    return total


ints = numbers(3000, 7, 1000) + [2**62 - 1, -2**62, 2**62, 2**63, -2**63 - 1, 2**64, 10**30, -10**30, 0, -1]
print("ints:", digest(sorted(ints)), sorted(ints)[:3], sorted(ints)[-3:], sorted(ints, reverse=True)[:2])
runs = list(range(500)) + list(range(400, 0, -1)) + list(range(300)) * 2
print("runs:", digest(sorted(runs)), sorted(runs) == sorted(runs, key=lambda v: v))
wide = [v * 2**40 for v in numbers(500, 3, 1 << 30)]
print("wide:", digest(sorted(wide)), sorted(wide)[0] < sorted(wide)[-1])

zeros = [0.0, -0.0, 1.5, -0.0, 0.0, float("inf"), -float("inf"), 2.5, -1e308, 5e-324]
print("floats:", sorted(zeros), sorted(zeros, reverse=True))
nans = [3.0, float("nan"), 1.0, 2.0, float("nan"), 0.5, -1.0]
print("nans:", sorted(nans))
floats = [v / 7.0 for v in numbers(2000, 11, 100000)]
print("many floats:", digest(sorted(floats)), sorted(floats)[:2])

texts = ["b", "a", "", "ab", "abc", "aB", "é", "e", "ÿ", "Ā", "ā", "€", "\U0001f600", "\ud800", "\udfff", "￿", "a\x00",
         "\x00", "zz", "zĀ", "z\xff"]
print("strs:", [ord(s[0]) if s else -1 for s in sorted(texts)], [len(s) for s in sorted(texts)])
latin = ["".join(chr(97 + (v % 26)) for v in numbers(4, i, 1000)) for i in range(800)]
print("latin:", digest(sorted(latin)), sorted(latin)[:3])
wide_texts = [w + chr(0x400 + i % 50) for i, w in enumerate(latin)]
print("two-byte:", digest(sorted(wide_texts)), sorted(wide_texts)[-1])

pairs = [(v % 13, Tag(f"t{i % 17}")) for i, v in enumerate(numbers(120, 5, 1000))]
pairs.sort()
print("int pairs:", digest([(k, t.name) for k, t in pairs]), len(calls), calls.count("lt"), calls.count("eq"))
calls.clear()
named = [(f"k{v % 9}", Tag(f"t{i % 11}")) for i, v in enumerate(numbers(90, 9, 1000))]
named.sort(reverse=True)
print("str pairs:", digest([(k, t.name) for k, t in named]), len(calls), calls.count("lt"))
calls.clear()
measured = [(float(v % 5), Tag(f"t{i % 7}")) for i, v in enumerate(numbers(60, 2, 1000))]
measured.sort()
print("float pairs:", digest([(k, t.name) for k, t in measured]), len(calls), calls.count("lt"))
calls.clear()
nested = [((v % 3,), Tag(f"t{i}")) for i, v in enumerate(numbers(40, 4, 1000))]
nested.sort(key=lambda p: (p[0], p[1]))
print("nested tuples:", [p[0][0] for p in nested][:10], len(calls), calls.count("lt"))
calls.clear()

keyed = sorted(range(1000), key=lambda i: numbers(1, i, 50)[0])
print("key:", digest(list(keyed)), keyed[:5])
mixed = [3, True, 1, False, 2]
print("int and bool:", sorted(mixed), [type(v).__name__ for v in sorted(mixed)])
print("int and float:", sorted([3, 1.5, 2, 0.5, -0.0, 0]), sorted([2**70, 1.5e21, -2**70, -1e21]))
smalls = [Small(v) for v in (5, 3, 9, 1, 3)]
print("int subclass:", sorted(smalls), len(calls), calls.count("Small lt"))
calls.clear()
print("one and none:", sorted([1]), sorted([]), sorted(["x"]), sorted([(1.0,)]))
