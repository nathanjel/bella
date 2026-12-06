"""min, max, sum, any and all, now the C's text in C++ (runtime/src/iterating.cpp; D13, the author's A of 2026-12-06), against CPython.

The rows hold what a program sees of them: the arguments' checks and their messages (an unexpected keyword's suggestion
among them, which the prelude did not give), each stage of sum (3.15's float and complex stages take an int of any size,
which the prelude, written from 3.12's rule, sent to the plain addition), what is consumed of an iterator, and the order in
which values are let go of, on the way out and on each error, as a finaliser sees it.
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
class D:
    def __init__(self, label, value=0):
        self.label, self.value = label, value
    def __lt__(self, other):
        print("lt", self.label, other.label)
        if self.value == "boom":
            raise ValueError("compare " + self.label)
        return self.value < other.value
    def __gt__(self, other):
        print("gt", self.label, other.label)
        return self.value > other.value
    def __add__(self, other):
        print("add", self.label, getattr(other, "label", other))
        if other == "boom":
            raise ValueError("add")
        return D(self.label + "+", self.value)
    def __radd__(self, other):
        print("radd", self.label, getattr(other, "label", other))
        return D("r" + self.label, self.value)
    def __bool__(self):
        print("bool", self.label)
        if self.value == "boom":
            raise ValueError("bool " + self.label)
        return bool(self.value)
    def __del__(self):
        print("del", self.label)

def show(label, f):
    try:
        r = f()
        print(label, "->", getattr(r, "label", r) if not isinstance(r, float) else repr(r))
    except Exception as e:
        print(label, "->", type(e).__name__, e)

def made(*specs):
    for label, value in specs:
        yield D(label, value)

def failing(n):
    for i in range(n):
        yield D("f" + str(i), i)
    raise KeyError("from the iterator")

for f in (min, max):
    n = f.__name__
    show(n + " two", lambda: f(3, 1))
    show(n + " three", lambda: f(2, 3, 1))
    show(n + " list", lambda: f([5, 2, 8]))
    show(n + " key", lambda: f(["bb", "a", "ccc"], key=len))
    show(n + " key None", lambda: f([2, 1], key=None))
    show(n + " default", lambda: f([], default="empty"))
    show(n + " default given", lambda: f([4], default="empty"))
    show(n + " default None", lambda: f([], default=None))
    show(n + " ties", lambda: f([(1, "a"), (0, "b"), (1, "c"), (0, "d")], key=lambda t: t[0]))
    show(n + " none", lambda: f())
    show(n + " empty", lambda: f([]))
    show(n + " not iterable", lambda: f(5))
    show(n + " default positional", lambda: f(1, 2, default=3))
    show(n + " suggestion", lambda: f([1], defualt=1))
    show(n + " no suggestion", lambda: f([1], kye=1))
    show(n + " two unknown", lambda: f([1], x=1, key=None, y=2))
    show(n + " one unknown of two", lambda: f([1], key=None, x=1))
    show(n + " three known", lambda: f([1], key=None, default=1, **{"key2": 1}))
    show(n + " key raises", lambda: f([1, 2], key=lambda v: 1 / (v - 2)))
    show(n + " objects", lambda: f(made(("a", 2), ("b", 1), ("c", 3))))
    show(n + " objects key", lambda: f(made(("a", 2), ("b", 1), ("c", 3)), key=lambda d: D("k" + d.label, d.value)))
    show(n + " positional objects", lambda: f(D("p", 1), D("q", 0)))
    show(n + " iterator fails", lambda: f(failing(3)))
    print("--")
show("min compare fails", lambda: min(made(("a", 1), ("b", "boom"), ("c", 0))))
show("min compare fails positional", lambda: min(D("x", 1), D("y", "boom")))
same = [1, 2]
print("min same object", min(same, same) is same, max([same, [1, 2]]) is same)

show("sum ints", lambda: sum([1, 2, 3]))
show("sum start", lambda: sum([1, 2], 10))
show("sum start keyword", lambda: sum([1, 2], start=10))
show("sum bools", lambda: sum([True, True, False, 5]))
show("sum overflow", lambda: sum([2**62, 2**62, 2**62, -5]))
show("sum start big", lambda: sum([1, 2], 2**70))
show("sum negative edge", lambda: sum([-2**63, -1]))
show("sum int to float", lambda: sum([1, 2.5, 0.1, 0.2]))
show("sum floats", lambda: sum([0.1] * 10))
show("sum float big ints", lambda: sum([0.1, 2**64, 0.1, -2**64, 0.1, 0.1]))
show("sum float big ints 2", lambda: sum([1e16, 2**63, 1.0, -2**63, 1.0, -1e16]))
show("sum float huge int", lambda: sum([0.1, 2**1100]))
show("sum negative zero", lambda: sum([-0.0, -0.0], -0.0))
show("sum infinity", lambda: sum([float("inf"), 1.0, 1e300]))
show("sum nan", lambda: repr(sum([float("nan"), 1.0])))
class I(int): pass
class F(float): pass
show("sum int subclass", lambda: sum([0.5, I(3), 0.25]))
show("sum float subclass in float stage", lambda: sum([0.5, F(0.25)]))
show("sum complex", lambda: sum([1j, 0.1, 2**64, 0.1, -2**64, F(0.5), True]))
show("sum complex start", lambda: sum([0.5, 1], 2j))
show("sum generic", lambda: sum([[1], [2]], []))
show("sum tuples", lambda: sum([(1,), (2,)], ()))
show("sum objects", lambda: sum(made(("a", 1), ("b", 2))))
show("sum objects start", lambda: sum(made(("a", 1), ("b", 2)), D("s", 0)))
show("sum float then object", lambda: sum([0.5, D("o", 1)]))
show("sum add fails", lambda: sum(["boom"], D("s", 0)))
show("sum iterator fails", lambda: sum(failing(2), D("s", 0)))
show("sum iterator fails ints", lambda: sum(x.value for x in failing(2)))
show("sum str", lambda: sum(["a"], ""))
show("sum bytes", lambda: sum([b"a"], b""))
show("sum bytearray", lambda: sum([], bytearray()))
show("sum str subclass", lambda: sum([], type("S", (str,), {})("x")))
show("sum not iterable", lambda: sum(5))
show("sum none", lambda: sum())
show("sum start only", lambda: sum(start=1))
show("sum three", lambda: sum([1], 2, 3))
show("sum twice", lambda: sum([1], 2, start=3))
show("sum suggestion", lambda: sum([1], strat=1))
show("sum unknown", lambda: sum([1], x=1))
show("sum by name", lambda: sum(iterable=[1]))
show("sum keywords only", lambda: sum(start=1, a=2, b=3))
show("sum empty keywords", lambda: sum([1, 2], **{}))

for f in (any, all):
    n = f.__name__
    show(n + " empty", lambda: f([]))
    show(n + " ints", lambda: f([0, 1, 2]))
    show(n + " zeros", lambda: f([0, 0]))
    show(n + " objects", lambda: f(made(("a", 0), ("b", 1), ("c", 0), ("d", 1))))
    it = iter([0, 1, 0, 1, 0])
    print(n, "stops", f(it), list(it))
    show(n + " bool fails", lambda: f(made(("a", 0), ("b", "boom"))))
    show(n + " iterator fails", lambda: f(failing(1)))
    show(n + " none", lambda: f())
    show(n + " two", lambda: f([], []))
    show(n + " keyword", lambda: f(iterable=[]))
    show(n + " not iterable", lambda: f(5))
    print("--")

import builtins
for name in ("min", "max", "sum", "any", "all"):
    v = getattr(builtins, name)
    print(name, type(v).__name__, repr(v), v.__qualname__, v.__module__, v.__self__ is builtins)   # __text_signature__ stops for every builtin
    print(v.__doc__)
'''


def test_the_iterating_builtins_answer_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_the_iterating_builtins_answer_as_cpython()
    print("ok")
