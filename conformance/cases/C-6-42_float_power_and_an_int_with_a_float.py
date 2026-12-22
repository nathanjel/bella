# clause: C-6-42
# spec: section 6 (float, int)
# status: P1
# source: Objects/floatobject.c (float_pow, float_add, float_sub, float_mul, float_div, CONVERT_TO_DOUBLE, convert_to_double), Objects/longobject.c (PyLong_AsDouble, _PyLong_Frexp, long_pow, long_true_divide), Objects/abstract.c (binary_op1, binary_iop1, ternary_op), Include/internal/pycore_pymath.h (_Py_ADJUST_ERANGE1), Modules/mathmodule.c (math_pow_impl), Python/bytecodes.c (BINARY_OP)
"""A float raised to a power, and an int with a float under `+ - * /`, written where they are computed: every pair of a
table of doubles (zeros of both signs, ones, negatives, halves, infinities, NaNs, subnormals, the largest and the smallest,
the ends of what a compiled program keeps in one word) and ints (small ones, 2**53 and its neighbours, the ends of 62, 63
and 64 bits, beyond the doubles). `float_pow`'s special cases come before C's `pow`: a zero exponent, NaNs, infinities, a
zero base (ZeroDivisionError for a negative power), a negative base (a complex for a fractional exponent), a base of one;
then `pow` itself, and OverflowError where its result is out of range. An int is converted as `PyLong_AsDouble` converts
it: exact to 2**53, then rounded half to even, OverflowError past the doubles; in both orders, and for bools. Subclasses
of int and float run their own methods, the reflected one first where the right operand's class is the subclass, the
in-place one where there is one.

A power's last bit is the C library's on the machine that runs the program, and differs between machines (the same
CPython gives `(2**53 - 1) ** -1.0` two ways with and without fused multiplication), so a power that C's `pow` answers
(the operands say which: no zero exponent, NaN, infinity, zero base, or base of one or minus one, which are `float_pow`'s
own) is printed as `=` where its bits are those of `math.pow` for the same operands, which is that library's `pow` asked
directly, and with its digits only where they are not, or where the power is exact (a whole exponent of modest size, and
a result a double holds: any `pow` gives that one). What is printed never depends on the answer alone: one that rounds
to one or to zero here may round the other way under another library. The sums, differences, products and quotients are
IEEE 754's and printed in full; a NaN an operand was with its sign and payload, and a NaN the operation made
(`inf - inf`, `inf * 0`) as `nan` alone, since its sign is the machine's."""
import math
import struct
from collections.abc import Callable

INF = float("inf")
NAN = float("nan")
TINY = 5e-324
SMALL = 2.2250738585072014e-308
HUGE = 1.7976931348623157e308
MARKED: float = struct.unpack(">d", bytes.fromhex("fff8000000000056"))[0]      # a NaN with a sign and a payload

FLOATS: tuple[float, ...] = (0.0, -0.0, 1.0, -1.0, 0.5, -0.5, 2.0, -2.0, 3.0, -3.0, 0.1, 1e-5, 1e10, 2.5, -2.5, 1.0000000000000002,
                             0.9999999999999999, 1e155, 1e-155, 1e200, 1e-200, 1024.0, -1024.0, 1074.0, -1074.0, 1075.0, -1075.0,
                             TINY, -TINY, SMALL, HUGE, -HUGE, INF, -INF, NAN, 9007199254740992.0, 4611686018427387904.0,
                             1.8311241649897032, 2.0 ** -256, 2.0 ** -255, 2.0 ** -254, 2.0 ** 255, 2.0 ** 256, 2.0 ** 257)
INTS: tuple[int, ...] = (0, 1, -1, 2, -2, 3, 7, -7, 10, 53, 1023, 1024, -1074, -1075, 2 ** 31, 2 ** 53 - 1, 2 ** 53, 2 ** 53 + 1,
                         2 ** 53 + 2, 2 ** 53 + 3, -(2 ** 53) - 1, 2 ** 54 + 2, 2 ** 54 + 6, 2 ** 61 - 1, 2 ** 61, -(2 ** 61),
                         -(2 ** 61) - 1, 2 ** 62 - 1, 2 ** 62, 2 ** 62 + 1, -(2 ** 62), -(2 ** 62) - 1, 2 ** 63 - 1, 2 ** 63,
                         2 ** 64 + 1, 2 ** 100, -(2 ** 100) + 1, 2 ** 1023, 2 ** 1024 - 2 ** 970, 2 ** 1024 - 2 ** 969, 2 ** 1024,
                         -(2 ** 1024), 10 ** 400)
FAILS = (ZeroDivisionError, OverflowError, TypeError, ValueError)


def bits(v: float) -> str:
    return struct.pack(">d", v).hex()


def shown(v: object) -> str:
    if type(v) is float:
        return "nan:" + bits(v) if v != v else v.hex()
    if type(v) is complex:                      # its parts are the C library's, whose last bits are the machine's
        return "complex"
    return type(v).__name__ + " " + repr(v)


def is_nan(v: object) -> bool:
    return isinstance(v, float) and math.isnan(v)


def made(v: object, *operands: object) -> str:
    """A result as it is printed: a NaN that no operand was is the machine's own (its sign is set on x86-64 and clear on
    AArch64), so only that it is one is printed; a NaN that an operand was comes through with its sign and payload."""
    if is_nan(v) and not any(is_nan(o) for o in operands):
        return "nan"
    return shown(v)


def its_own(x: object, y: object) -> bool:
    """Whether `float_pow` answers `x ** y` itself, before it asks C's `pow`: a zero exponent, a NaN, an infinity, a zero
    base, a base of one or of minus one. Told by the operands, never by the answer."""
    try:
        a, b = math.fabs(x), math.fabs(y)  # type: ignore[arg-type]
    except FAILS:
        return False
    return b == 0.0 or a != a or b != b or a == INF or b == INF or a == 0.0 or a == 1.0


def exactly(x: object, y: object) -> tuple[int, int] | None:
    """`x ** y` as a ratio in lowest terms, where `y` is a whole number of modest size and `x` a finite number: what any
    `pow` that is less than one unit in the last place off must return when a double holds it."""
    if isinstance(y, float) and abs(y) <= 64 and y == int(y) or isinstance(y, int) and abs(y) <= 64:
        n = int(y)
    else:
        return None
    if isinstance(x, float) and x == x and abs(x) != INF:
        num, den = x.as_integer_ratio()
    elif isinstance(x, int) and abs(x) < 2 ** 1024:
        num, den = int(x), 1
    else:
        return None
    if n >= 0:
        return (num ** n, den ** n)
    if num == 0:
        return None
    return (den ** -n if num > 0 or n % 2 == 0 else -(den ** -n), abs(num) ** -n)


def a_power(got: object, x: object, y: object) -> str:
    """How a power is printed: in full where it is no float, one of `float_pow`'s own answers or exact; else against `pow`."""
    if type(got) is not float or got != got or abs(got) == INF or its_own(x, y) or got.as_integer_ratio() == exactly(x, y):
        return made(got, x, y)
    try:
        asked = math.pow(x, y)  # type: ignore[arg-type]
    except FAILS:
        return shown(got)
    return "=" if bits(got) == bits(asked) else shown(got)


def power(x: object, y: object) -> str:
    try:
        return a_power(x ** y, x, y)  # type: ignore[operator]
    except FAILS as exc:
        return type(exc).__name__


def power_in_place(x: object, y: object) -> str:
    first = x
    try:
        x **= y  # type: ignore[operator]
        return a_power(x, first, y)
    except FAILS as exc:
        return type(exc).__name__


def add(x: object, y: object) -> str:
    try:
        return made(x + y, x, y)  # type: ignore[operator]
    except FAILS as exc:
        return type(exc).__name__


def sub(x: object, y: object) -> str:
    try:
        return made(x - y, x, y)  # type: ignore[operator]
    except FAILS as exc:
        return type(exc).__name__


def mul(x: object, y: object) -> str:
    try:
        return made(x * y, x, y)  # type: ignore[operator]
    except FAILS as exc:
        return type(exc).__name__


def div(x: object, y: object) -> str:
    try:
        return made(x / y, x, y)  # type: ignore[operator]
    except FAILS as exc:
        return type(exc).__name__


def add_in_place(x: object, y: object) -> str:
    first = x
    try:
        x += y  # type: ignore[operator]
        return made(x, first, y)
    except FAILS as exc:
        return type(exc).__name__


def sub_in_place(x: object, y: object) -> str:
    first = x
    try:
        x -= y  # type: ignore[operator]
        return made(x, first, y)
    except FAILS as exc:
        return type(exc).__name__


def mul_in_place(x: object, y: object) -> str:
    first = x
    try:
        x *= y  # type: ignore[operator]
        return made(x, first, y)
    except FAILS as exc:
        return type(exc).__name__


def div_in_place(x: object, y: object) -> str:
    first = x
    try:
        x /= y  # type: ignore[operator]
        return made(x, first, y)
    except FAILS as exc:
        return type(exc).__name__


def typed_power(x: float, y: float) -> str:
    """The same with the operands' types known to be float, as most programs write it."""
    try:
        return a_power(x ** y, x, y)
    except FAILS as exc:
        return type(exc).__name__


def literal_powers(x: float) -> str:
    """Powers whose other operand is written in the expression, each answered apart."""
    written: tuple[tuple[Callable[[], object], object, object], ...] = (
        (lambda: x ** 0.5, x, 0.5), (lambda: x ** 2, x, 2), (lambda: x ** -1, x, -1), (lambda: 2 ** x, 2, x),
        (lambda: x ** 2.0, x, 2.0), (lambda: x ** -1.0, x, -1.0), (lambda: x ** 3, x, 3), (lambda: x ** 0, x, 0),
        (lambda: x ** 1, x, 1), (lambda: 0.5 ** x, 0.5, x), (lambda: 10 ** x, 10, x), (lambda: x ** -0.5, x, -0.5),
        (lambda: x ** True, x, True), (lambda: x ** 1.5, x, 1.5))
    out: list[str] = []
    for f, base, exponent in written:
        try:
            out.append(a_power(f(), base, exponent))
        except FAILS as exc:
            out.append(type(exc).__name__)
    return " ".join(out)


def mixed(x: float, n: int) -> str:
    """An int with a float, the operation written between a float local and an int local, and between each and a literal."""
    out: list[str] = []
    written: tuple[Callable[[], float], ...] = (
        lambda: x + n, lambda: n + x, lambda: x - n, lambda: n - x, lambda: x * n, lambda: n * x, lambda: x / n, lambda: n / x,
        lambda: x + 1, lambda: 1 + x, lambda: 2 * x, lambda: x * 2, lambda: x / 2, lambda: 1 / x, lambda: x - 1, lambda: 1 - x,
        lambda: x * 0, lambda: 0 * x, lambda: 0 / x, lambda: x * -1, lambda: x + 0, lambda: 0 - x)
    for f in written:
        try:
            out.append(made(f(), x))
        except FAILS as exc:
            out.append(type(exc).__name__)
    return " ".join(out)


class Loud(float):
    def __pow__(self, other: object, mod: object = None) -> str:  # type: ignore[override]
        return f"Loud.__pow__({float(self)!r}, {other!r})"

    def __rpow__(self, other: object, mod: object = None) -> str:  # type: ignore[override]
        return f"Loud.__rpow__({float(self)!r}, {other!r})"

    def __add__(self, other: object) -> str:  # type: ignore[override]
        return f"Loud.__add__({float(self)!r}, {other!r})"

    def __radd__(self, other: object) -> str:  # type: ignore[override]
        return f"Loud.__radd__({float(self)!r}, {other!r})"

    def __rtruediv__(self, other: object) -> str:  # type: ignore[override]
        return f"Loud.__rtruediv__({float(self)!r}, {other!r})"


class Quiet(float):
    """A float subclass with no method of its own: the float's run, and the result is a float."""


class InPlace(float):
    """A float subclass whose in-place methods are not its plain ones."""

    def __pow__(self, other: object, mod: object = None) -> str:  # type: ignore[override]
        return f"InPlace.__pow__({other!r})"

    def __ipow__(self, other: object, mod: object = None) -> str:  # type: ignore[override]
        return f"InPlace.__ipow__({other!r})"

    def __isub__(self, other: object) -> str:  # type: ignore[override]
        return f"InPlace.__isub__({other!r})"

    def __imul__(self, other: object) -> str:  # type: ignore[override]
        return f"InPlace.__imul__({other!r})"


class Whole(int):
    def __rpow__(self, other: object, mod: object = None) -> str:
        return f"Whole.__rpow__({int(self)!r}, {other!r})"

    def __radd__(self, other: object) -> str:  # type: ignore[override]
        return f"Whole.__radd__({int(self)!r}, {other!r})"

    def __mul__(self, other: object) -> str:  # type: ignore[override]
        return f"Whole.__mul__({int(self)!r}, {other!r})"


class Plain(int):
    """An int subclass with no method of its own."""


def table(name: str, f: Callable[[object, object], str], left: tuple[object, ...], right: tuple[object, ...]) -> None:
    print(name)
    for x in left:
        print(" ", shown(x), "|", " ".join(f(x, y) for y in right))


table("float ** float", power, FLOATS, FLOATS)
table("float ** int", power, FLOATS, INTS[:34])
table("int ** float", power, INTS[:34], FLOATS)
table("float **= float", power_in_place, FLOATS[:16], FLOATS[:16])
table("float **= int", power_in_place, FLOATS[:16], INTS[:10])
table("int **= float", power_in_place, INTS[:10], FLOATS[:16])
table("int + float", add, INTS, FLOATS[:12])
table("float + int", add, FLOATS[:12], INTS)
table("int - float", sub, INTS, FLOATS[:12])
table("float - int", sub, FLOATS[:12], INTS)
table("int * float", mul, INTS, FLOATS[:12])
table("float * int", mul, FLOATS[:12], INTS)
table("int / float", div, INTS, FLOATS[:12])
table("float / int", div, FLOATS[:12], INTS)
for name, f in (("+=", add_in_place), ("-=", sub_in_place), ("*=", mul_in_place), ("/=", div_in_place)):
    table("int " + name + " float", f, INTS[:34], FLOATS[:8])
    table("float " + name + " int", f, FLOATS[:8], INTS[:34])

print("typed")
for x in FLOATS:
    print(" ", shown(x), "|", " ".join(typed_power(x, y) for y in (0.5, 2.0, -1.0, 0.0, 1e3, -1e3, 0.1, NAN, INF, -3.0, 1.0)))
print("literals")
for x in FLOATS:
    print(" ", shown(x), "|", literal_powers(x))
print("mixed")
for x in (0.0, -0.0, 0.5, 3.0, 1e16, 1e300, -2.5, INF, NAN, MARKED, TINY, 2.0 ** -255, 2.0 ** 256):
    for n in (0, 1, -3, 2 ** 53 + 1, 2 ** 61 - 1, 2 ** 62 - 1, -(2 ** 62), 2 ** 62 + 1, 2 ** 1024):
        print(" ", shown(x), n, "|", mixed(x, n))

print("bools")
booleans: tuple[object, ...] = (True, False)
table("bool ** float", power, booleans, FLOATS[:10])
table("float ** bool", power, FLOATS[:10], booleans)
table("bool + float", add, booleans, FLOATS[:6])
table("float / bool", div, FLOATS[:6], booleans)

print("subclasses")
operands: tuple[object, ...] = (2.0, 3, Loud(2.0), Quiet(2.0), InPlace(2.0), Whole(3), Plain(3), True)
for name, f in (("**", power), ("**=", power_in_place), ("+", add), ("+=", add_in_place), ("-=", sub_in_place), ("*", mul),
                ("*=", mul_in_place), ("/", div)):
    for left in operands:
        print(" ", name, shown(left), "|", " | ".join(f(left, right) for right in operands))

print("three arguments are no **")
THREE: tuple[Callable[[], object], ...] = (
    lambda: pow(2.0, 3.0, None), lambda: pow(2.0, 3, None), lambda: pow(2, 3.0, None),
    lambda: pow(2.0, 3.0, 5),  # type: ignore[misc]
    lambda: pow(2, 3, 5.0),  # type: ignore[misc]
)
for three in THREE:
    try:
        print(" ", shown(three()))
    except TypeError as exc:
        print(" ", type(exc).__name__)
