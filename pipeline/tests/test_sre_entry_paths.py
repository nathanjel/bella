"""The paths into `_sre` that D11 shortened, against CPython (D11, the author's A, 2026-12-06).

`Pattern.match`, `fullmatch` and `search` take the clinic's fast path when no keyword is given and the count is in range (as
`_PyArg_UnpackKeywords`'s macro does), a str's match holds no buffer (`getstring` takes none from a str), and
`Match.group` clamps its marks to the subject's length by a comparison (`Py_MIN`). Each row shows what a program sees: the
arguments' conversion order, the errors, the subjects of every kind, a bytearray shrunk after its match, an index too large
for a Py_ssize_t.
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import re

class Index:
    def __init__(self, label, value):
        self.label, self.value = label, value
    def __index__(self):
        print("index", self.label)
        return self.value

class Sub(str):
    pass

def show(label, f):
    try:
        r = f()
        if isinstance(r, re.Match):
            r = ("match", r.span(), r.group())
        print(label, "->", r)
    except Exception as e:
        print(label, "->", type(e).__name__, e)

p = re.compile(r"b+")
for name in ("match", "fullmatch", "search"):
    f = getattr(p, name)
    show(name + " one", lambda: f("bbb"))
    show(name + " pos", lambda: f("abbb", 1))
    show(name + " pos endpos", lambda: f("abbbc", 1, 3))
    show(name + " negative", lambda: f("bbb", -5, -1))
    show(name + " past the end", lambda: f("bbb", 10, 99))
    show(name + " bool", lambda: f("bbb", True, False))
    show(name + " indexes", lambda: f("abbb", Index("pos", 1), Index("endpos", 3)))
    show(name + " pos too big", lambda: f("bbb", 2**63))
    show(name + " endpos too big", lambda: f("bbb", Index("pos", 0), 2**70))
    show(name + " float", lambda: f("bbb", 1.0))
    show(name + " none", lambda: f())
    show(name + " four", lambda: f("bbb", 0, 3, 4))
    show(name + " keywords", lambda: f(string="bbb", pos=1))
    show(name + " mixed", lambda: f("abbb", endpos=3))
    show(name + " empty keywords", lambda: f("bbb", **{}))
    show(name + " twice", lambda: f("bbb", string="b"))
    show(name + " unknown", lambda: f("bbb", posx=1))
    show(name + " str subclass", lambda: f(Sub("bbb")))
    show(name + " bytes", lambda: f(b"bbb"))
    show(name + " bytearray", lambda: f(bytearray(b"bbb")))
    show(name + " memoryview", lambda: f(memoryview(b"abbb"), 1))
    show(name + " not a string", lambda: f(1))

pb = re.compile(rb"b+")
for subject in (b"abbb", bytearray(b"abbb"), memoryview(b"abbb"), "abbb"):
    show(type(subject).__name__ + " bytes pattern", lambda: pb.search(subject, 1))
    show(type(subject).__name__ + " bytes pattern endpos", lambda: pb.match(subject, 1, 3))

b = re.compile(rb"(b+)(c*)")
ba = bytearray(b"abbbcc")
m = b.search(ba)
print("held", m.span(), m.group(), m.group(1), m.group(2))
del ba[3:]
print("shrunk", m.span(), m.group(), m.group(1), m.group(2), m.groups(), m.span(2))
ba.extend(b"zz")
print("grown", m.group(), m.group(1), m.group(2))

s = re.compile(r"(a)(b)?").match("a")
for g in (0, 1, 2, True, Index("g", 1), 2**70, -2**70, -1, 3):
    show("group " + repr(g if not isinstance(g, Index) else "Index"), lambda: s.group(g))
show("start huge", lambda: s.start(2**70))
show("span negative huge", lambda: s.span(-2**70))
'''


def test_the_entry_paths_answer_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_the_entry_paths_answer_as_cpython()
    print("ok")
