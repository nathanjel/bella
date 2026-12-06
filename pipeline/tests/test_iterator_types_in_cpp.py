"""enumerate, zip, map and filter as native types, against CPython (D14, the author's B with layout A, 2026-12-06).

What a program sees of the four types beyond their messages (test_iteration_builtins has those): how each ends (an inner
iterator's own StopIteration passed on as it was raised, a clean end otherwise; `next()` with and without a default), strict
mode's checks, a subclass of each (its own `__dict__`, `__slots__`, `__del__`, a `__next__` of its own and `super().__next__()`),
the order in which each lets go of what it holds when it dies and when its step fails, a cycle through a subclass's
instance, `__reduce__` and `__setstate__` as pickle uses them, and copy, the result tuple given again when nothing else holds it, the
sizes, weak references refused, and the types' own attributes.
"""

from __future__ import annotations

from pipeline.tests.test_compiled import same

ROWS = r'''
import copy
import gc
import sys

class D:
    def __init__(self, label):
        self.label = label
    def __del__(self):
        print("del", self.label)
    def __repr__(self):
        return self.label

class Own:
    """An iterator of the program's: its StopIteration carries a value."""
    def __init__(self, label, items, value="done"):
        self.label, self.items, self.value = label, list(items), value
    def __iter__(self):
        return self
    def __next__(self):
        if not self.items:
            raise StopIteration(self.label + " " + self.value)
        return self.items.pop(0)

class Fails:
    def __init__(self, n):
        self.n = n
    def __iter__(self):
        return self
    def __next__(self):
        if self.n == 0:
            raise KeyError("fails")
        self.n -= 1
        return self.n

def show(label, f):
    try:
        print(label, "->", f())
    except StopIteration as e:
        print(label, "-> StopIteration", e.args)
    except Exception as e:
        print(label, "->", type(e).__name__, e)

# how each ends
for name, make in (("enumerate", lambda it: enumerate(it)), ("zip", lambda it: zip(it)), ("zip2", lambda it: zip([1], it)),
                   ("map", lambda it: map(str, it)), ("filter", lambda it: filter(None, it))):
    show(name + " own end", lambda: next(make(Own("o", []))))
    show(name + " own end default", lambda: next(make(Own("o", [])), "dflt"))
    show(name + " list end", lambda: next(make([])))
    show(name + " list end default", lambda: next(make([]), "dflt"))
    show(name + " own end by name", lambda: make(Own("o", [])).__next__())
    show(name + " list end by name", lambda: make([]).__next__())
    show(name + " inner fails", lambda: next(make(Fails(0))))
    show(name + " list", lambda: list(make(Own("o", [1, 0, 2]))))
    g = make(Own("o", [1]))
    print(name, "after the end", list(g), list(g))
show("zip none", lambda: next(zip()))
show("zip first shorter", lambda: list(zip(Own("a", [1]), Own("b", [1, 2]))))
show("zip second shorter", lambda: list(zip(Own("a", [1, 2]), Own("b", [1]))))
show("map first shorter", lambda: list(map(max, Own("a", [1]), Own("b", [1, 2]))))

# strict
for name, make in (("zip", lambda *its: zip(*its, strict=True)), ("map", lambda *its: map(lambda *a: a, *its, strict=True))):
    show(name + " strict equal", lambda: list(make([1, 2], [3, 4])))
    show(name + " strict 2 shorter", lambda: list(make([1, 2], [3])))
    show(name + " strict 3 shorter", lambda: list(make([1, 2], [3, 4], [5])))
    show(name + " strict 2 longer", lambda: list(make([1], [3, 4])))
    show(name + " strict 3 longer", lambda: list(make([1], [3], [5, 6])))
    show(name + " strict own end", lambda: list(make(Own("a", [1]), Own("b", [2]))))
    show(name + " strict inner fails", lambda: list(make([1, 2], Fails(1))))
    show(name + " strict fails in check", lambda: list(make([1], Fails(1))))
show("zip strict false", lambda: list(zip([1, 2], [3], strict=False)))
show("zip strict object", lambda: list(zip([1, 2], [3], strict=[])))

# subclasses
class E(enumerate):
    def __init__(self, it, start=0):
        self.note = "made"
class Z(zip):
    __slots__ = ("extra",)
class M(map):
    def __next__(self):
        v = super().__next__()
        return "M" + v
class F(filter):
    pass
e = E("ab", 5)
print("E", list(e), e.note, e.__dict__, type(e).__name__, isinstance(e, enumerate))
z = Z("ab", "cd")
z.extra = 1
print("Z", next(z), z.extra, hasattr(z, "__dict__"))
print("M", list(M(str, [1, 2])))
show("M end", lambda: next(M(str, [])))
f = F(None, [0, 1, 2])
f.x = 3
print("F", list(f), f.x, vars(f))
show("E bad start", lambda: E("ab", "x"))
show("E keywords", lambda: list(E(iterable="ab", start=1)))
class E2(enumerate):
    pass
show("E2 none", lambda: E2())                    # tp_new's clinic, not the vectorcall: "(pos 1)", a suggestion
show("E2 three", lambda: E2(1, 2, 3))
show("E2 unknown", lambda: E2([], x=1))
show("E2 near", lambda: E2([], stat=1))
show("enumerate near", lambda: enumerate([], stat=1))
show("enumerate new", lambda: list(enumerate.__new__(enumerate, "ab", 3)))
show("enumerate new not a subtype", lambda: enumerate.__new__(int, "ab"))
class FI(filter):
    def __init__(self, *a, **k):
        pass
show("FI keywords", lambda: list(FI(None, [0, 1], x=1)))   # a class with an __init__ of its own takes them there
show("F keywords", lambda: F(None, [], x=1))
class B:
    def __bool__(self):
        raise KeyError("bool")
show("zip near", lambda: zip([], stric=1))
show("zip two keywords", lambda: zip([], strict=1, x=2))
show("zip strict fails", lambda: zip(1, strict=B()))   # the keyword before the iterables
show("map near", lambda: map(str, [], stric=1))
show("map strict fails", lambda: map(str, 1, strict=B()))
show("map one with keyword", lambda: map(str, strict=True))
show("filter not iterable", lambda: filter(None, 1))
show("zip next of another", lambda: zip.__next__(enumerate([])))
show("big start", lambda: list(enumerate("ab", 2**63 - 1)))
show("big start reduce", lambda: enumerate("ab", 2**63 - 1).__reduce__()[1][1])
ec = enumerate("abc", 2**63 - 2)
next(ec)
next(ec)
show("crossing reduce", lambda: ec.__reduce__()[1][1])
show("crossing", lambda: next(ec))
show("negative start", lambda: list(enumerate("ab", -2**70)))
class I(int):
    pass
show("int subclass start", lambda: type(enumerate("a", I(5)).__reduce__()[1][1]).__name__)
show("bool start", lambda: list(enumerate("ab", True)))

# what each lets go of, and in which order
def gone(label, obj):
    print("drop", label)
    del obj

it = iter([D("i1"), D("i2")])
en = enumerate(it)
del it
first = next(en)
print("enumerate got", first)
del first
gone("enumerate", en)
del en
zi = zip(iter([D("z1")]), iter([D("z2")]))
step = next(zi)
del step
print("drop zip")
del zi
ma = map(lambda a, b: D("r" + a.label), iter([D("m1")]), iter([D("m2")]))
print("map got", next(ma))
print("drop map")
del ma
fi = filter(lambda d: D("t"), iter([D("f1"), D("f2")]))
print("filter got", next(fi))
print("drop filter")
del fi
print("failing step")
ma = map(lambda a: 1 / 0, iter([D("x1")]))
show("map step fails", lambda: next(ma))
del ma

# a cycle through a subclass's instance
class Cyc(zip):
    pass
c = Cyc([D("c1")])
c.me = c
del c
print("collected", gc.collect() > 0)

# reduce and setstate (as pickle uses them: the call, then __setstate__), copy
def rebuilt(obj):
    r = obj.__reduce__()
    made = r[0](*r[1])
    if len(r) > 2:
        made.__setstate__(r[2])
    return made

en = enumerate("abc", 7)
next(en)
print("enumerate reduce", en.__reduce__()[0].__name__, en.__reduce__()[1][1])
print("enumerate rebuilt", list(rebuilt(en)))
zs = zip("ab", "cd", strict=True)
print("zip reduce", zs.__reduce__()[0].__name__, len(zs.__reduce__()[1]), zs.__reduce__()[2:])
zs2 = rebuilt(zip("ab", "c", strict=True))
show("zip rebuilt strict", lambda: list(zs2))
show("map rebuilt strict", lambda: list(rebuilt(map(max, "ab", "c", strict=True))))
print("filter rebuilt", list(rebuilt(filter(None, [0, 1, 2]))))
z3 = zip("ab", "c")
z3.__setstate__(True)
show("zip setstate", lambda: list(z3))
m = map(str, [1, 2], strict=True)
print("map reduce", m.__reduce__()[0].__name__, m.__reduce__()[1][0].__name__, m.__reduce__()[2:])
m.__setstate__(False)
print("map setstate", m.__reduce__()[2:])
fl = filter(None, [0, 1])
print("filter copied", list(copy.copy(fl)), list(fl))
show("zip setstate two", lambda: zip().__setstate__(1, 2))
show("enumerate reduce argument", lambda: enumerate([]).__reduce__(1))

# the result tuple given again when nothing else holds it
zz = zip([1, 2, 3], [4, 5, 6])
t = next(zz)
first_id = id(t)
del t
print("zip same tuple", id(next(zz)) == first_id)
kept = next(zz)
ee = enumerate("abc")
t = next(ee)
first_id = id(t)
del t
print("enumerate same tuple", id(next(ee)) == first_id)

# sizes, weak references, attributes
import weakref
for obj in (enumerate([]), zip(), zip([], []), map(str, []), filter(None, [])):
    try:
        weakref.ref(obj)
        print(type(obj).__name__, "weak ok")
    except TypeError as ex:
        print(type(obj).__name__, "TypeError", ex)
print("sizes", sys.getsizeof(enumerate([])) == sys.getsizeof(enumerate([1])), sys.getsizeof(zip()) <= sys.getsizeof(zip([], [])))
for t in (enumerate, zip, map, filter):
    print(t.__name__, t.__module__, t.__qualname__, type(t.__next__).__name__, type(t.__iter__).__name__,
          type(t.__reduce__).__name__, type(t.__new__).__name__, t.__doc__.splitlines()[0], t.__base__.__name__,
          t.__flags__ & (1 << 10) != 0, sorted(k for k in vars(t) if not k.startswith("__")))
print(enumerate[int], "__class_getitem__" in vars(enumerate), "__setstate__" in vars(zip), "__setstate__" in vars(map))
print(sys.getsizeof(Z()) > sys.getsizeof(zip()), Z.__basicsize__ > zip.__basicsize__)
'''


def test_the_iterator_types_answer_as_cpython() -> None:
    same(ROWS)


if __name__ == "__main__":
    test_the_iterator_types_answer_as_cpython()
    print("ok")
