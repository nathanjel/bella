# clause: C-3-120
# spec: section 3 (binary operators, the reflected method of a subclass)
# status: P1
# source: Objects/typeobject.c (SLOT1BINFULL, method_is_overloaded, vectorcall_maybe, lookup_maybe_method, update_one_slot), Objects/abstract.c
#         (binary_op1, ternary_op), Objects/classobject.c (method_richcompare), Objects/funcobject.c (sm_descr_get, cm_descr_get)
"""Whose method a binary operator asks first when the right operand's class is a subclass of the left's: the reflected one
of the right, when it is not the left's. CPython decides "is not the left's" by asking each class for the method
(`getattr(type(right), '__radd__')`, then the left's) and comparing the two answers with `!=` (method_is_overloaded):
a function is what its class gives and equals only itself, so for functions it is whether the subclass wrote its own;
but a classmethod is bound to the class that is asked (the same entry gives two unequal answers), a staticmethod gives
its function (two entries give one answer), an object with `__get__` is called with no instance, and the answers' own
`__ne__` runs where they are not one object. Each row says what ran, in order, and the operator's value. Review A81: a
compiled program compared the two classes' entries as they stand."""
from collections.abc import Callable

LOG: list[str] = []


def flush(label: str, *values: object) -> None:
    print(label, *values, "|", " ".join(LOG) if LOG else "-")
    LOG.clear()


def tried(run: Callable[[], object]) -> object:
    try:
        return run()
    except TypeError:
        return "TypeError"


# ---- functions: the subclass's own, or the one it inherits ---------------------------------------------------------
class Base:
    def __init__(self, name: str) -> None:
        self.name = name

    def __add__(self, other: object) -> str:
        LOG.append(f"{self.name}.add")
        return "left"

    def __radd__(self, other: object) -> str:
        LOG.append(f"{self.name}.radd")
        return "right"

    def __pow__(self, other: object, mod: object = None) -> str:
        LOG.append(f"{self.name}.pow" + ("" if mod is None else "3"))
        return "left"

    def __rpow__(self, other: object, mod: object = None) -> str:
        LOG.append(f"{self.name}.rpow" + ("" if mod is None else "3"))
        return "right"

    def __or__(self, other: object) -> str:
        LOG.append(f"{self.name}.or")
        return "left"


class Inherits(Base):
    pass


class Overrides(Base):
    def __radd__(self, other: object) -> str:
        LOG.append(f"{self.name}.radd of the subclass")
        return "right"

    def __rpow__(self, other: object, mod: object = None) -> str:
        LOG.append(f"{self.name}.rpow of the subclass" + ("" if mod is None else "3"))
        return "right"

    def __ror__(self, other: object) -> str:
        LOG.append(f"{self.name}.ror of the subclass")
        return "right"


class Declines(Base):
    def __radd__(self, other: object) -> object:   # type: ignore[override]
        LOG.append(f"{self.name}.radd declines")
        return NotImplemented


def functions() -> None:
    a = Base("a")
    for b in (Inherits("b"), Overrides("b"), Declines("b"), Base("b")):
        flush(type(b).__name__, a + b, a ** b, pow(a, b, 5), a | b)
        x = a
        x += b   # type: ignore[assignment]
        y = a
        y **= b   # type: ignore[assignment]
        flush(type(b).__name__ + " in place", x, y)
        flush(type(b).__name__ + " the other way", tried(lambda b=b: b + a), tried(lambda b=b: b ** a))  # type: ignore[misc]


# ---- entries that are no functions -----------------------------------------------------------------------------------
def shared(*args: object) -> str:
    LOG.append("shared(" + ", ".join(type(a).__name__ for a in args) + ")")
    return "right"


def other(*args: object) -> str:
    LOG.append("other(" + ", ".join(type(a).__name__ for a in args) + ")")
    return "right"


class Left:
    def __add__(self, x: object) -> str:
        LOG.append("Left.add")
        return "left"

    def __pow__(self, x: object, mod: object = None) -> str:
        LOG.append("Left.pow" + ("" if mod is None else "3"))
        return "left"


class Reflect:
    """A descriptor that says how it is asked: by the class (no instance), or by the instance."""

    def __init__(self, label: str, answer: object) -> None:
        self.label = label
        self.answer = answer

    def __get__(self, obj: object, owner: type[object]) -> object:
        LOG.append(self.label + ("-class" if obj is None else "-instance"))
        return self.answer if obj is None else self.call

    def call(self, x: object, mod: object = None) -> str:
        LOG.append(self.label + "-called")
        return "right"


class Compared:
    """A callable whose `!=` says what it was asked; no descriptor, so its class gives the object itself."""

    def __init__(self, label: str, unequal: bool) -> None:
        self.label = label
        self.unequal = unequal

    def __call__(self, x: object, mod: object = None) -> str:
        LOG.append(self.label + "-called")
        return "right"

    def __ne__(self, x: object) -> bool:
        LOG.append(self.label + ".ne")
        return self.unequal

    def __eq__(self, x: object) -> bool:
        LOG.append(self.label + ".eq")
        return not self.unequal

    def __hash__(self) -> int:
        return 1


class Refuses:
    def __get__(self, obj: object, owner: type[object]) -> object:
        LOG.append("refuses" + ("-class" if obj is None else "-instance"))
        if obj is None:
            raise LookupError("asked by the class")
        return shared


ABSENT = object()


def row(label: str, left_entry: object, right_entry: object, same_entry: bool = False) -> None:
    """A fresh pair of classes for each row: Left's subclass P with `left_entry` under both reflected names (or none), and
    its subclass Q with `right_entry` (or none, or the very object P has)."""
    P = type("P", (Left,), {} if left_entry is ABSENT else {"__radd__": left_entry, "__rpow__": left_entry})
    Q = type("Q", (P,), {} if right_entry is ABSENT else {"__radd__": right_entry, "__rpow__": right_entry})
    assert not same_entry or left_entry is right_entry
    p, q = P(), Q()
    try:
        flush(label, p + q, p ** q, pow(p, q, 7))
    except (LookupError, TypeError) as e:
        flush(label + ": " + type(e).__name__)
    v = p
    try:
        v += q
        flush(label + " in place", v)
    except (LookupError, TypeError) as e:
        flush(label + " in place: " + type(e).__name__)


def no_functions() -> None:
    row("no reflected method anywhere", ABSENT, ABSENT)
    row("a function the subclass adds", ABSENT, shared)
    row("one function in both", shared, shared, True)
    row("two functions", shared, other)
    one = staticmethod(shared)
    row("one staticmethod inherited", one, ABSENT)
    row("one staticmethod in both", one, one, True)
    row("two staticmethods of one function", staticmethod(shared), staticmethod(shared))
    row("two staticmethods of two functions", staticmethod(shared), staticmethod(other))
    cm: object = classmethod(shared)
    row("one classmethod inherited", cm, ABSENT)
    row("one classmethod in both", cm, cm, True)
    row("two classmethods of one function", classmethod(shared), classmethod(shared))
    row("a function and a staticmethod of it", shared, staticmethod(shared))
    row("a staticmethod and its function", staticmethod(shared), shared)
    row("a descriptor inherited", Reflect("r", shared), ABSENT)
    row("two descriptors, one answer to the class", Reflect("p", shared), Reflect("q", shared))
    row("two descriptors, two answers", Reflect("p", shared), Reflect("q", other))
    row("a descriptor the subclass adds", ABSENT, Reflect("q", shared))
    row("a descriptor under a function", Reflect("p", shared), other)
    c = Compared("c", True)
    row("one callable inherited", c, ABSENT)
    row("one callable in both", c, c, True)
    row("two callables that say unequal", Compared("p", True), Compared("q", True))
    row("two callables that say equal", Compared("p", False), Compared("q", False))
    row("the left says equal, the right unequal", Compared("p", False), Compared("q", True))
    row("a callable and a function", Compared("p", False), shared)
    row("a function and a callable", shared, Compared("q", False))
    row("a property in both", property(lambda self: shared), property(lambda self: shared))
    prop = property(lambda self: other)
    row("one property in both", prop, prop, True)
    row("a descriptor that fails for the class", shared, Refuses())
    row("a descriptor that fails, inherited", Refuses(), ABSENT)
    row("None as the subclass's method", shared, None)
    row("None in both", None, None, True)
    row("None under a function", None, shared)


# ---- a built-in's subclasses: the left's slot is the built-in's until a class of the program's defines the method -----
class Whole(int):
    pass


class WholeAdds(Whole):
    __radd__ = Reflect("w", shared)   # type: ignore[assignment]


class Number(float):
    def __add__(self, x: object) -> float:
        LOG.append("Number.add")
        return 1.5


class NumberAdds(Number):
    __radd__ = Reflect("n", shared)   # type: ignore[assignment]


class NumberSame(Number):
    __radd__ = float.__radd__


def built_in_bases() -> None:
    flush("int subclass, slot of int", Whole(2) + WholeAdds(3), 2 + WholeAdds(3), WholeAdds(3) + Whole(2))
    flush("float subclass with its own add", Number(2) + NumberAdds(3), 2.0 + NumberAdds(3), Number(2) + Number(3))
    flush("the built-in's method written again", Number(2) + NumberSame(3), NumberSame(3) + Number(2))


class Bare:
    pass


class BareAdds(Bare):
    __radd__ = Reflect("b", shared)


class OnlyReflected:
    def __radd__(self, x: object) -> str:
        LOG.append("OnlyReflected.radd")
        return "right of the base"


class OnlyReflectedAdds(OnlyReflected):
    __radd__ = Reflect("o", shared)   # type: ignore[assignment]


def no_method_on_the_left() -> None:
    flush("a left class with neither method", Bare() + BareAdds(), tried(lambda: BareAdds() + Bare()))  # type: ignore[operator]
    flush("a left class with the reflected one alone", OnlyReflected() + OnlyReflectedAdds(),  # type: ignore[operator]
          tried(lambda: OnlyReflected() + OnlyReflected()), 1 + OnlyReflectedAdds())  # type: ignore[operator]


# ---- a metaclass that answers for the class --------------------------------------------------------------------------
class Meta(type):
    @property
    def __radd__(cls) -> object:   # type: ignore[misc]
        LOG.append(f"meta asked by {cls.__name__}")
        return shared


class MetaLeft(metaclass=Meta):
    def __add__(self, x: object) -> str:
        LOG.append("MetaLeft.add")
        return "left"


class MetaRight(MetaLeft):
    def __radd__(self, x: object) -> str:
        LOG.append("MetaRight.radd")
        return "right"


class MetaQuiet(MetaLeft):
    pass


def metaclasses() -> None:
    flush("a metaclass's property, a subclass's function", MetaLeft() + MetaRight())
    flush("a metaclass's property, nothing in the subclass", MetaLeft() + MetaQuiet())


functions()
no_functions()
built_in_bases()
no_method_on_the_left()
metaclasses()
