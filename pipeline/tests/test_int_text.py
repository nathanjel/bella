"""An int's text (the gate's strings and dicts rows, DECISIONS 2026-12-11): an immediate int's decimal digits and its digits in
base 2, 8 and 16 are made in a stack buffer as an ASCII str, and `str(x)` with one positional argument goes to PyObject_Str
directly, as CPython's CALL_STR_1 does. Compiled against CPython: signs, zero, one and two digits, the tagged immediate's
bounds and the big ints past them, bool, an int subclass with its own `__str__` and `__index__`, objects with `__str__`, a str
subclass, and the forms of `str()` that keep the constructor's own path (no argument, keywords, bytes with an encoding)."""
from __future__ import annotations

from pipeline.tests.test_review_2026_11_19 import same


def test_an_ints_text_and_str_of_one_argument_as_cpythons() -> None:
    same('''
def texts(v):
    return [str(v), repr(v), f"{v}", hex(v), oct(v), bin(v), len(str(v)), str(v).isascii(), str(v).isdigit()]
edge = 2 ** 62
for v in (0, 1, -1, 7, -7, 10, 99, -99, 255, -256, 1000, 12345678901234, edge - 1, -edge, edge, -edge - 1, 2 ** 64, -(2 ** 80)):
    print(texts(v))
print(texts(True), texts(False))
class I(int):
    def __str__(self):
        return "I" + int.__repr__(self)
    def __index__(self):
        return 3
print(str(I(5)), repr(I(5)), hex(I(5)), f"{I(5)}")
class W:
    def __index__(self):
        return -42
    def __str__(self):
        return "W!"
print(hex(W()), oct(W()), bin(W()), str(W()))
class S(str):
    pass
print(type(str(S("x"))).__name__, str(S("x")), str(), str(b"ab", "ascii"), str(object="kw"), str(b"\\xc3\\xa9", encoding="utf-8"))
d = {str(i): i for i in range(20)}
print(d["7"], d["19"], sorted(d)[:3], hash(str(12)) == hash("12"))
try:
    str(1, 2, 3, 4)
except TypeError as e:
    print("TypeError", type(e).__name__)
''')
