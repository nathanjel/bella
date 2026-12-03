# clause: C-7-106
# spec: section 7
# status: P1
# source: Objects/abstract.c (ternary_op: the modulus's nb_power last), Objects/typeobject.c (update_one_slot: a subclass
#         keeps the C type's own nb_power unless it defines __pow__ or __rpow__; slot_nb_power), Modules/_decimal/_decimal.c
#         (nm_mpd_qpow, which converts all three operands)
"""A three-argument pow reaches the modulus's type last (ternary_op), and a C type's nb_power takes its instance in any of
the three places: pow(10, 2, Decimal(7)) is decimal's power (found with CPython's test_decimal, CCoverage's
test_implicit_context, 2026-12-03). A subclass that defines neither __pow__ nor __rpow__ keeps the C's function; one that
defines either has slot_nb_power, which a modulus alone does not reach."""
from collections.abc import Callable
from decimal import Decimal
from typing import cast

# pow as ternary_op sees it: the stubs give no overload a modulus of another type than the base's
power = cast(Callable[[object, object, object], object], pow)


class Plain(Decimal):
    pass


class OwnRpow(Decimal):
    def __rpow__(self, other: object, mod: object = None) -> object:  # type: ignore[override]
        return "own rpow"


class OwnPow(Decimal):
    def __pow__(self, other: object, mod: object = None) -> object:  # type: ignore[override]
        return "own pow"


def show(label: str, f: Callable[[], object]) -> None:
    try:
        result = f()
        print(label, type(result).__name__, result)
    except (TypeError, ValueError, ArithmeticError) as e:
        print(label, type(e).__name__, e)


show("int int D", lambda: power(10, 2, Decimal(7)))
show("D int int", lambda: power(Decimal(10), 2, 7))
show("int D int", lambda: power(10, Decimal(2), 7))
show("D D D", lambda: power(Decimal(10), Decimal(2), Decimal(7)))
show("int D D", lambda: power(10, Decimal(2), Decimal(7)))
show("float int D", lambda: power(1.5, 2, Decimal(7)))
show("int int Plain", lambda: power(10, 2, Plain(7)))
show("int int OwnRpow", lambda: power(10, 2, OwnRpow(7)))
show("int int OwnPow", lambda: power(10, 2, OwnPow(7)))
show("OwnPow int int", lambda: power(OwnPow(10), 2, 7))
show("int OwnRpow int", lambda: power(10, OwnRpow(2), 7))
show("Plain D int", lambda: power(Plain(10), Decimal(2), 7))
show("D int str", lambda: power(Decimal(10), 2, "7"))
show("D int 0", lambda: power(Decimal(10), 2, 0))
show("D frac int", lambda: power(Decimal(10), Decimal("2.5"), 7))
show("two args", lambda: (pow(10, Decimal(2)), 10 ** Decimal(2), Decimal(10) ** 2))
