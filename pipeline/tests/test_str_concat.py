"""`+` and `+=` of two exact strs (the gate's strings and dicts rows, DECISIONS 2026-12-11): the runtime goes to str's
concatenation directly, as CPython's BINARY_OP_ADD_UNICODE does, and builds the text once; two ASCII texts give an ASCII str
whose index is not scanned. Compiled against CPython: an empty operand gives the other one itself when it is an exact str;
a str subclass on either side takes the protocol's path (its reflected method first, its own `__add__`); `+=`; texts of one,
two and four bytes a code point and their lengths, indexes, slices and hashes; a concatenation as a dict key and under str's
predicates."""
from __future__ import annotations

from pipeline.tests.test_review_2026_11_19 import same


def test_two_exact_strs_concatenate_as_cpythons() -> None:
    same('''
def cat(x, y):
    return x + y
def icat(x, y):
    x += y
    return x
class R(str):
    def __radd__(self, other):
        return "radd " + str(other) + "|" + str(self)
class L(str):
    def __add__(self, other):
        return "add " + str(self) + "|" + str(other)
class P(str):
    pass
e, a = "", "abc"
print(cat(e, a) is a, cat(a, e) is a, cat(e, e) is e, icat(a, e) is a, icat(e, a) is a)
print(cat("x", R("y")), cat(L("x"), "y"), type(cat("x", P("y"))).__name__, type(cat(P("x"), "y")).__name__)
print(type(cat(e, P("q"))).__name__, cat(P("q"), e) == "q", type(cat(P("q"), e)).__name__)
s = icat("x", "yz")
print(s, len(s), s[1], s[-1:], s.isascii())
for x, y in (("\\u00e9", "ab"), ("ab", "\\U0001F600"), ("\\u4e2d", "\\u00e9"), ("a" * 40, "b" * 40), ("\\ud83d", "\\ude00")):
    v = cat(x, y)
    print(len(v), v.isascii(), [hex(ord(c)) for c in v[:3]], v[-1] == y[-1], hash(v) == hash(x + y), v == x + y)
k = cat("k", str(12))
d = {k: 1, cat("k", "13"): 2}
print(d["k12"], d["k" + "13"], k == "k12", k.isidentifier(), cat("a", "b").upper(), cat("A", "\\u0301").isalpha())
try:
    cat("a", 1)
except TypeError as exc:
    print("TypeError", type(exc).__name__)
print(icat("p", "q") + icat("r", "s"))
''')
