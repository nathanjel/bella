# clause: C-7-105
# spec: section 7 (D-66)
# status: P1
# source: Modules/_decimal/_decimal.c (PyDec_FromObject and the conversions, dec_addstatus and flags_as_list, getround,
#         the context's setters, dec_hash, pydec_format, dec_as_long, as_tuple, as_integer_ratio, dec_richcompare and
#         convert_op_cmp), libmpdec 4.0.0 (mpdecimal.c, io.c: mpd_qformat_spec, the "z" option)
"""Phase 2's first step (B1; review R51, RL-1137, the author's C of 2026-12-03): decimal is CPython's C module, _decimal over
libmpdec, where phase 1 compiled the Python version. A signal's argument is the list of the conditions that raised it; a
rounding that names no mode is a TypeError, a context's fields check their types as the C does; an int or a Decimal of more
than 4,300 digits converts, since neither path goes through int's text; the hash, the formatting (the "z" option among it),
the rounding of a float and the comparisons with floats and fractions are the C module's."""
import copy
import decimal
import math
import sys
from collections.abc import Callable
from decimal import (ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP, Context, Decimal, DivisionByZero, FloatOperation,
                     Inexact, InvalidOperation, Overflow, Rounded, localcontext)
from fractions import Fraction

D = Decimal


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except decimal.DecimalException as e:
        print(label, type(e).__name__, e.args)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError, ZeroDivisionError) as e:
        print(label, type(e).__name__)


print("version", decimal.__libmpdec_version__, decimal.MAX_PREC, decimal.MAX_EMAX, decimal.MIN_EMIN, decimal.MIN_ETINY)
print("module", decimal.__spec__.name, Decimal.__module__, Context.__module__, InvalidOperation.__module__)
print("context", repr(decimal.getcontext()))
print("mro", [c.__name__ for c in FloatOperation.__mro__], [c.__name__ for c in decimal.DivisionUndefined.__mro__])

# construction
for text in ["1.10", "-0", "1e-7", "  3.14 \n", "nan", "-sNaN123", "Infinity", "-inf", "1_000.5", "0e+5", "12345678901234567890.1",
             "١٢٣", "1e999999999999999999", ".5", "5.", "1e", "abc", "1__0", " ", "1.2.3"]:
    show("str " + repr(text), lambda text=text: repr(D(text)))  # type: ignore[misc]
show("int", lambda: [repr(D(n)) for n in (0, -7, 2**64, -(10**30), True)])
show("float", lambda: [repr(D(x)) for x in (0.1, -0.0, 1e300, float("inf"), float("nan"), 2.5)])
show("tuple", lambda: [repr(D(t)) for t in ((0, (1, 2), -1), (1, (0,), 0), (0, (), "F"), (1, (5,), "n"), (0, (1, 2), "N"))])  # type: ignore[arg-type]
show("bad tuple", lambda: D((0, (1, 10), 0)))
show("bad tuple sign", lambda: D((2, (1,), 0)))
show("bad tuple exponent", lambda: D((0, (1,), 1.5)))  # type: ignore[arg-type]
show("list", lambda: repr(D([1, [3, 4], -1])))  # type: ignore[arg-type]
show("bad type", lambda: D(object()))  # type: ignore[arg-type]
show("complex", lambda: D(1j))  # type: ignore[arg-type]
show("from_float", lambda: [repr(Decimal.from_float(x)) for x in (0.1, 5, -0.0)])
show("from_number", lambda: [repr(Decimal.from_number(x)) for x in (3, 0.5, D("2.5"))])
show("from_number str", lambda: Decimal.from_number("1"))  # type: ignore[arg-type]
show("create_decimal", lambda: repr(Context(prec=3).create_decimal("1.23456")))
show("create_decimal_from_float", lambda: repr(Context(prec=3).create_decimal_from_float(0.1)))
show("subclass", lambda: type(type("MyDecimal", (Decimal,), {})("1.5")).__name__)

# the signals' arguments
show("invalid literal", lambda: D("x"))
show("sqrt of minus one", lambda: Context(traps=[InvalidOperation]).sqrt(D(-1)))
show("one over zero", lambda: D(1) / D(0))
show("zero over zero", lambda: D(0) / D(0))
show("overflow", lambda: Context(Emax=10, traps=[Overflow]).multiply(D("9e10"), D(10)))
show("inexact", lambda: Context(prec=2, traps=[Inexact]).divide(D(1), D(3)))
show("rounded", lambda: Context(prec=2, traps=[Rounded]).plus(D("1.23")))
show("float trap", lambda: Context(traps=[FloatOperation]).create_decimal(0.5))
show("float compare trap", lambda: Context(traps=[FloatOperation]).compare(D(1), 1.0))  # type: ignore[arg-type]


def float_operation_compare() -> object:
    with localcontext() as c:
        c.traps[FloatOperation] = True
        out: list[object] = [D(1) == 1.0]
        try:
            out.append(D(1) < 1.0)
        except FloatOperation as e:
            out.append(("raised", e.args))
        return out, c.flags[FloatOperation]


show("float equality and order", float_operation_compare)

# the context
show("bad prec", lambda: Context(prec=0))
show("prec type", lambda: Context(prec=1.5))  # type: ignore[arg-type]
show("rounding name", lambda: Context(rounding="up"))
show("rounding type", lambda: Context(rounding=1))  # type: ignore[arg-type]
show("Emin", lambda: Context(Emin=1))
show("Emax", lambda: Context(Emax=-1))
show("capitals", lambda: Context(capitals=2))
show("clamp", lambda: Context(clamp=-1))
held = Context(flags=[Inexact, Rounded])
show("flags list", lambda: (held.flags[Inexact], held.flags[DivisionByZero], len(held.flags)))
show("flags of a context let go", lambda: Context(flags=[Inexact]).flags[Inexact])
show("flags dict", lambda: Context(flags={Inexact: 1}))
show("traps bad", lambda: Context(traps=[ValueError]))  # type: ignore[list-item]
show("unknown keyword", lambda: Context(precision=3))  # type: ignore[call-arg]


def context_fields() -> object:
    c = Context(prec=5, rounding=ROUND_DOWN, Emin=-9, Emax=9, capitals=0, clamp=1, flags=[], traps=[DivisionByZero])
    out: list[object] = [c.prec, c.rounding, c.Emin, c.Emax, c.capitals, c.clamp, c.Etiny(), c.Etop(), repr(c)]
    c.prec = 7
    try:
        c.prec = "8"  # type: ignore[assignment]
    except TypeError as e:
        out.append(type(e).__name__)
    try:
        c.rounding = "sideways"
    except TypeError as e:
        out.append(type(e).__name__)
    try:
        del c.prec
    except AttributeError as e:
        out.append(type(e).__name__)
    c.plus(D("1.123456789"))
    out.append(sorted(k.__name__ for k, v in c.flags.items() if v))
    c.clear_flags()
    out.append(any(c.flags.values()))
    out.append(len(c.traps))
    out.append(repr(c.copy()) == repr(c))
    out.append(repr(copy.copy(c)) == repr(c))
    return out


show("context fields", context_fields)
show("ieee", lambda: repr(decimal.IEEEContext(64)))
show("ieee bad", lambda: decimal.IEEEContext(33))
show("basic", lambda: repr(decimal.BasicContext))
show("extended", lambda: repr(decimal.ExtendedContext))


def local_contexts() -> object:
    out: list[object] = []
    with localcontext(prec=3, rounding=ROUND_UP) as c:
        out.append((c.prec, str(D(1) / D(7))))
    out.append(decimal.getcontext().prec)
    try:
        with localcontext(precision=3):  # type: ignore[call-arg]
            pass
    except TypeError as e:
        out.append(type(e).__name__)
    try:
        with localcontext(prec="3"):  # type: ignore[arg-type]
            pass
    except TypeError as e:
        out.append(type(e).__name__)
    old = decimal.getcontext()
    decimal.setcontext(Context(prec=4))
    out.append(str(D(2).sqrt()))
    try:
        decimal.setcontext("x")  # type: ignore[arg-type]
    except TypeError as e:
        out.append(type(e).__name__)
    decimal.setcontext(old)
    return out


show("local contexts", local_contexts)

# arithmetic and comparisons
a, b = D("7.25"), D("-2")
show("ops", lambda: [str(x) for x in (a + b, a - b, a * b, a / b, a // b, a % b, -a, +a, abs(b), a ** 2, b ** -2, divmod(a, b)[0])])
show("int ops", lambda: [str(x) for x in (a + 1, 1 + a, a * 3, 3 - a, 2 ** D("0.5"), pow(D(3), 4, 5))])
show("float op", lambda: a + 1.5)  # type: ignore[operator]
show("fraction op", lambda: a + Fraction(1, 2))  # type: ignore[operator]
show("pow mod", lambda: pow(D("3.5"), 2, 5))
show("compare", lambda: [a > b, a == 7.25, D("0.1") == 0.1, D("0.5") == Fraction(1, 2), D(1) < Fraction(3, 2), D(2) == 2 + 0j,
                         D("nan") == D("nan"), D(1) == "1"])
show("nan order", lambda: D("nan") < D(1))
show("snan equality", lambda: D("snan") == D(1))
show("float order", lambda: [D("0.1") < 0.1, D("0.1") > 0.1, D(2) >= 2.0])
show("sorting", lambda: [str(x) for x in sorted([D("1.5"), D("-0"), D("1.50"), D("0"), D("-1e3")])])
show("divmod by zero", lambda: divmod(D(1), D(0)))
show("int division by zero", lambda: D(1) // D(0))

# the methods
x = D("123.4560")
show("predicates", lambda: [x.is_finite(), x.is_zero(), D("-0").is_signed(), D("snan").is_snan(), D("nan").is_qnan(),
                            D("1e-1000").is_subnormal(), x.is_normal(), x.is_canonical(), D("inf").is_infinite()])
show("tuple", lambda: [x.as_tuple(), D("-inf").as_tuple(), D("nan12").as_tuple(), D("-0e-3").as_tuple()])
show("ratio", lambda: [x.as_integer_ratio(), D("-1e3").as_integer_ratio(), D("0").as_integer_ratio()])
show("ratio of infinity", lambda: D("inf").as_integer_ratio())
show("ratio of nan", lambda: D("nan").as_integer_ratio())
show("unary", lambda: [str(v) for v in (x.sqrt(), x.exp(), x.ln(), x.log10(), x.logb(), x.normalize(), x.next_plus(),
                                         x.next_minus(), x.to_integral_value(), x.to_integral_exact(), x.copy_negate(),
                                         x.copy_abs(), x.canonical(), x.conjugate(), x.radix())])
show("adjusted", lambda: [x.adjusted(), D("0.001").adjusted(), D("inf").adjusted()])
show("class", lambda: [v.number_class() for v in (x, -x, D(0), D("-0"), D("inf"), D("-inf"), D("nan"), D("snan"), D("1e-1000"))])
show("binary", lambda: [str(v) for v in (x.compare(1), x.compare_total(D("123.456")), x.max(200), x.min_mag(-1), x.copy_sign(-1),
                                          x.quantize(D("0.1")), x.remainder_near(10), x.scaleb(2), x.next_toward(0),
                                          D(1010).logical_and(D(110)), D(1010).logical_or(D(1)), D(1010).logical_xor(D(1111)),
                                          D(12345).rotate(2), D(12345).shift(-2), D(1).logical_invert())])
show("fma", lambda: str(D(2).fma(3, 4)))
show("same quantum", lambda: [D("1.00").same_quantum(D("2.00")), D("1.0").same_quantum(1)])
show("quantize rounding", lambda: [str(D("2.675").quantize(D("0.01"), rounding=r)) for r in (ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_DOWN)])
show("quantize bad rounding", lambda: D("1.5").quantize(D(1), rounding="up"))
show("quantize unused rounding", lambda: D("1").quantize(D(1), rounding="up"))
show("to_integral bad rounding", lambda: D("1.5").to_integral_value(rounding="up"))
show("quantize too long", lambda: D("1e20").quantize(D("1e-20")))
show("logical not digits", lambda: D(12).logical_and(D(3)))
show("eng", lambda: [v.to_eng_string() for v in (D("123e5"), D("1e-7"), D("-0.00e3"), D("inf"))])
show("str and repr", lambda: [str(v) for v in (D("1e-7"), D("1E+3"), D("-0.000"), D("123456789e-20"), D("nan123"), D("-snan"))])
show("capitals", lambda: str(Context(capitals=0).create_decimal("1e10")))

# the conversions to other numbers
show("int", lambda: [int(D(v)) for v in ("1.9", "-1.9", "-0", "1e3")])
show("int of nan", lambda: int(D("nan")))
show("int of infinity", lambda: int(D("-inf")))
show("float", lambda: [float(D(v)) for v in ("0.1", "-0", "1e400", "-1e-400", "nan", "-inf")])
show("float of snan", lambda: float(D("snan")))
show("complex of it", lambda: complex(D("1.5")))
show("round", lambda: [round(D("2.5")), round(D("3.5")), round(D("2.567"), 2), round(D("-2.5")), round(D("1e5"), -2)])
show("round of nan", lambda: round(D("nan")))
show("round of infinity", lambda: round(D("inf"), 1))
show("math", lambda: [math.floor(D("-1.5")), math.ceil(D("1.2")), math.trunc(D("-1.7"))])
show("bool", lambda: [bool(D(0)), bool(D("0e5")), bool(D("nan")), bool(D("-0.1"))])
show("real and imag", lambda: (D("1.5").real, D("1.5").imag))

# more than 4,300 digits
big = 10**5000 + 1
show("big int in", lambda: len(str(D(big))))
show("big int out", lambda: int(D(big)) == big)
show("big text out", lambda: int(D("1e5000")) == 10**5000)
show("big ratio", lambda: D("1e-5000").as_integer_ratio()[1] == 10**5000)
show("digits limit", lambda: sys.get_int_max_str_digits())

# hashing
show("hash", lambda: [hash(D(v)) for v in ("0", "-0", "1", "-1", "1.5", "0.1", "1e100", "-2.5e-30", "inf", "-inf", "123456789.987654321")])
nan = D("nan")
show("hash of nan", lambda: (hash(nan) == hash(nan), hash(nan) == hash(D("nan")) or "an address"))
show("hash of snan", lambda: hash(D("snan")))
show("hash agrees", lambda: [hash(D(2)) == hash(2), hash(D("0.5")) == hash(0.5), hash(D("0.1")) == hash(Fraction(1, 10)),
                             hash(D(10**30)) == hash(10**30)])

# formatting
for spec in ["", "f", ".2f", "10.3f", "<10", "^10", "*>10", "+", " ", ",", "_", ",.2f", "e", ".3e", "E", "g", ".3g", "G", "%",
             ".1%", "n", "z.1f", "z", "015.2f", "=+10", "#.0f", ".0e", ".30f", "0<5", "é^9"]:
    show("format " + repr(spec), lambda spec=spec: [format(D(v), spec) for v in ("1234.5678", "-0.00001", "0", "inf", "-0", "nan")])  # type: ignore[misc]
show("format bad", lambda: format(D(1), "x"))
show("format bad grouping", lambda: format(D(1), ",n"))
show("format width", lambda: format(D(1), "1000000000000000000000d"))

# copies and other surfaces
show("copy", lambda: [copy.copy(x) is x, copy.deepcopy(x) is x])
show("reduce", lambda: x.__reduce__())
show("sizeof", lambda: D(1).__sizeof__() == D(2).__sizeof__())
show("immutable", lambda: setattr(x, "_exp", 1))
show("signals", lambda: [c.__name__ for c in held.flags])
show("signal dict", lambda: (repr(held.traps)[:40], held.flags == held.flags.copy(), type(held.flags.copy()).__name__))
