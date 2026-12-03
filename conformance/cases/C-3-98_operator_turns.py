# clause: C-3-98
# spec: section 3
# status: P1
# source: Objects/abstract.c (binary_op1, binary_iop1, ternary_op, PyNumber_InPlaceAdd), Objects/typeobject.c (SLOT1BINFULL,
#         method_is_overloaded, slot_nb_power, update_one_slot, resolve_slotdups), Objects/object.c (do_richcompare),
#         Objects/setobject.c (set_or, set_ior), Objects/dictobject.c (dict_or, dict_ior)
"""Review R51 (RL-1131 to RL-1134, RL-1148): whose turn an operator gives. A right operand whose class only inherits the left's
reflected method gets no first turn, whatever built-in the classes derive from. Three-argument `pow()` tries the right operand's
`__rpow__` with the modulus, a subclass on the right that overrides it first (3.14's slot_nb_power). `x += y` on a list or
bytearray subclass is the built-in's in-place concatenation before any `__add__` of the class's (and `*=` its repetition).
A set's or a dict's in-place method that the class overrode and that declined leaves the operator to the base type's binary
one, which makes a new object of the base type. Two operands whose own `__eq__` declines compare by identity."""
import builtins
import operator
from collections.abc import Callable

iadd, imul, ior, iand = (getattr(operator, name) for name in ("iadd", "imul", "ior", "iand"))


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


log: list[str] = []


class F(int):
    def __add__(self, other: object) -> str:  # type: ignore[override]
        log.append("F.__add__")
        return "F-add"


class F2(F):
    pass


class R(int):
    def __radd__(self, other: object) -> str:  # type: ignore[override]
        log.append("R.__radd__")
        return "R-radd"


class R2(R):
    pass


class SF(str):
    def __mul__(self, other: object) -> str:
        log.append("SF.__mul__")
        return "SF-mul"


class SF2(SF):
    pass


class LR(list[int]):
    def __radd__(self, other: object) -> str:
        log.append("LR.__radd__")
        return "LR-radd"


class LR2(LR):
    pass


def turn(f: Callable[[], object]) -> tuple[object, list[str]]:
    log.clear()
    value = f()
    return value, list(log)


show("int inherited forward", lambda: turn(lambda: F(1) + F2(2)))
show("int inherited reflected", lambda: turn(lambda: R(1) + R2(2)))
show("int own reflected", lambda: turn(lambda: 1 + R2(2)))
show("str inherited forward", lambda: turn(lambda: SF("a") * SF2("b")))
show("list inherited reflected", lambda: turn(lambda: LR([1]) + LR2([2])))
show("list own reflected", lambda: turn(lambda: [1] + LR2([2])))


class Rp:
    def __rpow__(self, other: object, mod: object = None) -> tuple[str, object, object]:
        return ("rpow", other, mod)


class P:
    def __pow__(self, other: object, mod: object = None) -> tuple[str, str, object]:
        return ("pow", type(other).__name__, mod)


class Q(P):
    def __rpow__(self, other: object, mod: object = None) -> tuple[str, str, object]:
        return ("Q.rpow", type(other).__name__, mod)


class IntSub(int):
    def __rpow__(self, other: object, mod: object = None) -> tuple[str, object, object]:
        return ("IS.rpow", other, mod)


class Declines:
    def __pow__(self, other: object, mod: object = None) -> object:
        return NotImplemented

    def __rpow__(self, other: object, mod: object = None) -> object:
        return NotImplemented


power = getattr(builtins, "pow")  # noqa: B009  # three arguments of any kind: the call the rows make, untyped
show("pow int rpow", lambda: power(2, Rp(), 5))
show("pow float rpow", lambda: power(2.5, Rp(), 5))
show("pow str rpow", lambda: power("a", Rp(), 5))
show("pow subclass first", lambda: power(P(), Q(), 7))
show("pow int subclass", lambda: power(5, IntSub(3), 7))
show("pow ints", lambda: power(3, 4, 5))
show("pow negative", lambda: power(3, -1, 7))
show("pow declined", lambda: power(Declines(), Declines(), 3))
show("pow modulus float", lambda: power(2, 3, 5.0))
show("pow modulus own", lambda: power(2, 3, Rp()))
show("pow two", lambda: (power(2, Rp()), operator.pow(2, Rp())))


class L(list[int]):
    def __add__(self, other: object) -> str:  # type: ignore[override]
        log.append("L.__add__")
        return "L-add"

    def __mul__(self, other: object) -> str:  # type: ignore[override]
        log.append("L.__mul__")
        return "L-mul"


class B(bytearray):
    def __add__(self, other: object) -> str:  # type: ignore[override]
        log.append("B.__add__")
        return "B-add"


class U(set[int]):
    def __ior__(self, other: object) -> object:  # type: ignore[override]
        return NotImplemented

    def __iand__(self, other: object) -> object:  # type: ignore[override]
        return NotImplemented


class D(dict[str, int]):
    def __ior__(self, other: object) -> object:  # type: ignore[override,misc]
        return NotImplemented


def inplace_list() -> object:
    log.clear()
    x: object = L([1])
    x = iadd(x, L([2]))
    x = imul(x, 2)
    return type(x).__name__, x, list(log)


def inplace_list_bad() -> object:
    return iadd(L([1]), 5)


def inplace_bytearray() -> object:
    log.clear()
    b = iadd(B(b"a"), B(b"b"))
    return type(b).__name__, bytes(b), list(log)


def inplace_set() -> object:
    u = ior(U({1}), {2})
    v = iand(U({1, 2}), {2})
    return type(u).__name__, sorted(u), type(v).__name__, sorted(v)


def inplace_dict() -> object:
    d = ior(D(a=1), {"b": 2})
    return type(d).__name__, sorted(d.items())


show("inplace list", inplace_list)
show("inplace list bad", inplace_list_bad)
show("inplace bytearray", inplace_bytearray)
show("inplace set", inplace_set)
show("inplace dict", inplace_dict)


class S(int):
    def __eq__(self, other: object) -> bool:
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        return NotImplemented

    __hash__ = int.__hash__


class T(str):
    def __eq__(self, other: object) -> bool:
        return NotImplemented

    __hash__ = str.__hash__


three = S(3)
show("eq declined", lambda: (three == three, S(3) == S(3), S(3) != S(3), T("a") == T("a")))
show("lt inherited", lambda: S(3) < S(4))
