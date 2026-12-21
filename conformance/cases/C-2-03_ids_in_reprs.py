# clause: C-2-03
# spec: section 2 (id() values and the addresses inside default reprs, D-01 and D-02)
# status: P1
# source: Objects/typeobject.c (object_repr), Objects/funcobject.c (func_repr), Objects/descrobject.c (wrapper_repr),
#         Objects/methodobject.c (meth_repr), Objects/genobject.c (gen_repr), Objects/cellobject.c (cell_repr)
# ruff: noqa: E731
"""An address a default repr shows is the object's id(): hex(id(o)) is in the repr, for an object of the program's, a
function, a generator, a cell and what it holds, a method bound to a float, an int, a list or a type, and object's own
repr of a float and an int. Which number it is may differ; that it is the id is what CPython shows."""
import datetime
import unicodedata
import weakref
from collections.abc import Callable, Iterator


class C:
    def m(self) -> int:
        return 1


def f() -> None:
    pass


def g() -> Iterator[int]:
    yield 1


def outer() -> Callable[[], list[int]]:
    held = [1, 2]

    def inner() -> list[int]:
        return held

    return inner


c = C()
x = 2.5
y = 2.0**600
n = 7
neg = -5
items = [1]
gen = g()
inner = outer()
cell = inner.__closure__[0] if inner.__closure__ is not None else None
lam: Callable[[int], int] = lambda v: v + 1
it = iter(items)
r = weakref.ref(c)


def shows(o: object, text: str) -> bool:
    return hex(id(o)) in text


print(shows(c, repr(c)), shows(f, repr(f)), shows(lam, repr(lam)), shows(gen, repr(gen)), shows(it, repr(it)))
print(shows(x, repr(x.__add__)), shows(y, repr(y.__add__)), shows(n, repr(n.__add__)), shows(neg, repr(neg.__add__)), shows(items, repr(items.append)))
print(shows(dict, repr(dict.fromkeys)), shows(c, repr(c.m)), shows(c, repr(r)), shows(r, repr(r)))
print(shows(x, object.__repr__(x)), shows(y, object.__repr__(y)), shows(n, object.__repr__(n)), shows(c, object.__repr__(c)))
print(cell is not None and shows(cell, repr(cell)), cell is not None and shows(cell.cell_contents, repr(cell)))
capsules: list[object] = [getattr(datetime, "datetime_CAPI"), getattr(unicodedata, "_ucnhash_CAPI")]  # noqa: B009
print([shows(cap, repr(cap)) for cap in capsules], [shows(cap, object.__repr__(cap)) for cap in capsules])
print(shows(c, repr(f)), shows(x, repr(y.__add__)), repr(c).count("0x"), repr(cell).count("0x"), repr(r).count("0x"))
