# clause: C-7-38
# spec: section 7 (D-08)
# status: P1
# source: dialect specification section 7, Modules/mathmodule.c, Modules/mathintegermodule.c
"""math and math.integer: the constants; every libm wrapper with its domain and range rules and 3.15's messages; CPython's own gamma,
lgamma, remainder, log, log2 and log10 (large ints included); floor, ceil and trunc through the special methods; frexp, ldexp, modf;
fma, fmod, pow's special cases; fsum, hypot, dist and sumprod with their extended precision; isclose, prod, nextafter with steps, ulp;
gcd, lcm, factorial, comb, perm and isqrt with the C's messages; the calling conventions; _pydatetime over modf. The libm results printed are ones every glibc
agrees on: asinh and atanh of fractions differ in their last bit between glibc versions, so the image's verify would refuse them."""
# ruff: noqa: ANN001, ANN002, ANN003, ANN201, ANN202, ANN204, B018, B023, E501, E731, E741, E742, F601, PLR0133, SLF001
import _pydatetime  # type: ignore[import-not-found]
import math
import math.integer
import struct


def m(f):  # type: ignore[no-untyped-def]
    try:
        return repr(f())
    except Exception as e:
        return type(e).__name__ + ": " + str(e)


print(math.pi, math.e, math.tau, math.inf, math.nan, math.comb is math.integer.comb, math.comb.__module__, math.sqrt.__module__, math.integer.__name__, type(math.integer).__name__)
print(math.integer.gcd(12, 18), math.gcd(), math.gcd(5), math.gcd(-4), math.gcd(12, 18, 24), math.gcd(0, 0), math.gcd(7, 0), math.lcm(), math.lcm(4), math.lcm(-4, 6), math.lcm(0, 5), math.lcm(2, 3, 4), math.gcd(2**100, 2**80 * 3), m(lambda: math.gcd(1.5)), m(lambda: math.gcd(1, "2")), m(lambda: math.gcd(x=1)))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.factorial(0), math.factorial(1), math.factorial(5), math.factorial(20), math.factorial(25), m(lambda: math.factorial(-1)), m(lambda: math.factorial(2**63)), m(lambda: math.factorial(1.0)), m(lambda: math.factorial("5")), math.factorial(True), m(lambda: math.factorial()), m(lambda: math.factorial(1, 2)))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.comb(5, 2), math.comb(5, 0), math.comb(5, 5), math.comb(5, 6), math.comb(0, 0), math.comb(100, 50), math.comb(2**70, 2), math.comb(2**70, 2**70 - 1), m(lambda: math.comb(-1, 2)), m(lambda: math.comb(2, -1)), m(lambda: math.comb(2**70, 2**64)), m(lambda: math.comb(5)), m(lambda: math.comb(5, 2, 1)), m(lambda: math.comb(5.0, 2)), m(lambda: math.comb(n=5, k=2)))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.perm(5, 2), math.perm(5), math.perm(5, None), math.perm(5, 0), math.perm(5, 6), math.perm(0, 0), math.perm(2**70, 2), m(lambda: math.perm(-1, 2)), m(lambda: math.perm(2, -1)), m(lambda: math.perm(2**70, 2**64)), m(lambda: math.perm()), m(lambda: math.perm(5, 2, 1)), m(lambda: math.perm(5.0)))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.isqrt(0), math.isqrt(1), math.isqrt(15), math.isqrt(16), math.isqrt(17), math.isqrt(2**100), math.isqrt(2**100 - 1), math.isqrt(10**40 + 12345), m(lambda: math.isqrt(-1)), m(lambda: math.isqrt(1.5)), math.isqrt(True), m(lambda: math.isqrt()), m(lambda: math.isqrt(n=4)))  # type: ignore[arg-type,call-arg,no-untyped-call]
for name, vals in (("acos", (0.5, 1.0, -1.0, 1.5, float("nan"), float("inf"), 2)), ("acosh", (1.0, 2.5, 0.5, float("inf"), -float("inf"))), ("asin", (0.5, -1.0, 2.0)), ("asinh", (0.0, -0.0, float("inf"), -float("inf"), float("nan"))), ("atan", (1.0, float("inf"), -float("inf"), float("nan"))), ("atanh", (0.0, -0.0, 1.0, -1.0, 2.0, float("nan"))), ("cbrt", (27.0, -8.0, 0.0, float("inf"), 1e308)), ("cos", (0.0, 1.0, float("inf"), float("nan"), -0.0)), ("cosh", (0.0, 1.0, 710.0, 711.0, float("inf"), -float("inf"))), ("erf", (0.0, 0.5, 6.0, -6.0, float("inf"), float("nan"))), ("erfc", (0.0, 0.5, 30.0, -30.0, float("inf"))), ("exp", (0.0, 1.0, 709.0, 710.0, -745.0, -746.0, float("inf"), -float("inf"), float("nan"))), ("exp2", (0.0, 10.0, 1023.0, 1024.0, -1075.0, float("inf"))), ("expm1", (0.0, 1e-10, 709.0, 710.0, -float("inf"), -40.0)), ("fabs", (-1.5, -0.0, float("-inf"), float("nan"))), ("log1p", (0.0, -0.0, 1e-10, -1.0, -2.0, float("inf"), -float("inf"))), ("sin", (0.0, 1.0, float("inf"), -float("inf"), float("nan"), 1e22)), ("sinh", (0.0, 1.0, 710.0, 711.0, -711.0, float("inf"))), ("sqrt", (4.0, 2.0, -1.0, -0.0, float("inf"), -float("inf"), float("nan"), 1e-320)), ("tan", (0.0, 1.0, float("inf"), float("nan"))), ("tanh", (0.0, 1.0, 1000.0, -float("inf"), float("nan")))):
    f = getattr(math, name)
    print(name, [m(lambda: f(v)) for v in vals], m(lambda: f("1")), m(lambda: f()), m(lambda: f(1, 2)), m(lambda: f(x=1)))  # type: ignore[no-untyped-call]
print(math.atan2(1.0, 1.0), math.atan2(0.0, -0.0), math.atan2(-0.0, -1.0), math.atan2(float("inf"), float("inf")), math.atan2(1, float("nan")), math.copysign(1.0, -0.0), math.copysign(float("inf"), -1), math.copysign(3, -2), m(lambda: math.atan2(1)), m(lambda: math.atan2(1, 2, 3)), m(lambda: math.atan2("1", 2)), m(lambda: math.copysign(y=1, x=2)))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.gamma(0.5), math.gamma(1.0), math.gamma(5.0), math.gamma(23.0), math.gamma(24.0), math.gamma(-0.5), math.gamma(-1.5), math.gamma(171.0), math.gamma(170.5), math.gamma(-170.5), math.gamma(-200.5), math.gamma(1e-21), math.gamma(-1e-21), math.gamma(float("inf")), math.gamma(float("nan")), m(lambda: math.gamma(0.0)), m(lambda: math.gamma(-0.0)), m(lambda: math.gamma(-1.0)), m(lambda: math.gamma(-float("inf"))), m(lambda: math.gamma(172.0)), m(lambda: math.gamma(1e-323)), math.gamma(150.3), math.gamma(-150.3), math.gamma(6.5), math.gamma(2.5), math.gamma(12.123), m(lambda: math.gamma(201.0)))  # type: ignore[no-untyped-call]
print(math.lgamma(0.5), math.lgamma(1.0), math.lgamma(2.0), math.lgamma(5.0), math.lgamma(-0.5), math.lgamma(1e-21), math.lgamma(1000.0), math.lgamma(-1000.5), math.lgamma(float("inf")), math.lgamma(-float("inf")), math.lgamma(float("nan")), m(lambda: math.lgamma(0.0)), m(lambda: math.lgamma(-2.0)), m(lambda: math.lgamma(1e308)), math.lgamma(2.5), math.lgamma(-2.5), math.lgamma(1e300))  # type: ignore[no-untyped-call]
print(math.remainder(5.0, 2.0), math.remainder(5.0, 3.0), math.remainder(-5.0, 3.0), math.remainder(7.0, 2.0), math.remainder(9.0, 2.0), math.remainder(0.5, 1.0), math.remainder(1.5, 1.0), math.remainder(-1.5, 1.0), math.remainder(1e-320, 3e-320), math.remainder(float("inf"), float("inf")) if False else m(lambda: math.remainder(float("inf"), 1.0)), m(lambda: math.remainder(1.0, 0.0)), math.remainder(1.0, float("inf")), math.remainder(float("nan"), 1.0), math.remainder(1.0, float("nan")), m(lambda: math.remainder(1)), math.remainder(5, 2))  # type: ignore[call-arg,no-untyped-call]
print(math.floor(2.5), math.floor(-2.5), math.floor(3), math.floor(True), math.ceil(2.1), math.ceil(-2.1), math.ceil(2), math.trunc(2.7), math.trunc(-2.7), math.trunc(5), m(lambda: math.floor(float("inf"))), m(lambda: math.ceil(float("nan"))), m(lambda: math.trunc("x")), m(lambda: math.floor("x")), m(lambda: math.ceil(None)), math.floor(1e300), math.ceil(-1e300), math.trunc(1e300))  # type: ignore[arg-type,call-overload,no-untyped-call]
class F:
    def __floor__(self): return "floor"  # type: ignore[no-untyped-def]
    def __ceil__(self): return "ceil"  # type: ignore[no-untyped-def]
    def __trunc__(self): return "trunc"  # type: ignore[no-untyped-def]
    def __float__(self): return 2.5  # type: ignore[no-untyped-def]
class G:
    def __float__(self): return 2.5  # type: ignore[no-untyped-def]
class I:
    def __index__(self): return 7  # type: ignore[no-untyped-def]
print(math.floor(F()), math.ceil(F()), math.trunc(F()), math.floor(G()), math.ceil(G()), m(lambda: math.trunc(G())), math.floor(I()), math.sqrt(I()), math.sqrt(G()), m(lambda: math.sqrt(F)), math.floor(2.0 ** 70), type(math.floor(2.5)))  # type: ignore[arg-type,no-untyped-call]
print(math.fmax(1.0, 2.0), math.fmax(float("nan"), 2.0), math.fmax(1, float("nan")), math.fmax(-0.0, 0.0), math.fmin(-0.0, 0.0), math.fmin(float("inf"), 1), math.signbit(-0.0), math.signbit(0.0), math.signbit(-float("nan")) , math.signbit(-5), m(lambda: math.fmax(1)), m(lambda: math.fmax("1", 2)), m(lambda: math.signbit()))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.isfinite(1.0), math.isfinite(float("inf")), math.isinf(-float("inf")), math.isnan(float("nan")), math.isnormal(1.0), math.isnormal(1e-320), math.isnormal(0.0), math.isnormal(float("inf")), math.issubnormal(1e-320), math.issubnormal(1.0), math.issubnormal(0.0), math.isinf(5), m(lambda: math.isnan("x")), math.degrees(math.pi), math.radians(180.0), math.degrees(1), math.radians(1e308))  # type: ignore[arg-type,no-untyped-call]
print(math.frexp(8.0), math.frexp(-0.75), math.frexp(0.0), math.frexp(-0.0), math.frexp(float("inf")), math.frexp(float("nan")), math.frexp(1e-320), math.frexp(5), m(lambda: math.frexp("1")), math.ldexp(1.0, 3), math.ldexp(1.0, -1074), math.ldexp(1.0, -1075), m(lambda: math.ldexp(1.0, 1024)), math.ldexp(1.0, 2**40 * -1), m(lambda: math.ldexp(1.0, 2**40)), math.ldexp(float("inf"), 2**70), math.ldexp(0.0, 2**70), math.ldexp(1.5, 2**70 * -1), m(lambda: math.ldexp(1.0, 1.0)), math.ldexp(1.0, True), m(lambda: math.ldexp(1.0, I())), math.ldexp(1e308, 1) if False else m(lambda: math.ldexp(1e308, 1)), math.ldexp(1e-310, 2000) if False else m(lambda: math.ldexp(1e-310, 2000)))  # type: ignore[arg-type,no-untyped-call]
print(math.modf(2.5), math.modf(-2.5), math.modf(float("inf")), math.modf(-float("inf")), math.modf(float("nan")), math.modf(0.0), math.modf(-0.0), math.modf(1e300), math.modf(3))
print(math.log(math.e), math.log(1.0), math.log(8, 2), math.log(100, 10), math.log(2**1000), math.log(2**10000), math.log10(10**500), math.log2(2**5000), math.log2(8), math.log10(1000), math.log(1e-300), m(lambda: math.log(0.0)), m(lambda: math.log(-1.0)), m(lambda: math.log(0)), m(lambda: math.log(-5)), m(lambda: math.log(float("-inf"))), math.log(float("inf")), math.log(float("nan")), m(lambda: math.log(8, 1)), m(lambda: math.log(8, 0)), m(lambda: math.log()), m(lambda: math.log(1, 2, 3)), m(lambda: math.log("x")), math.log(I()), math.log2(I()), m(lambda: math.log10(-0.0)), math.log(True), m(lambda: math.log(False)), math.log(2**1023 * 1.5), math.log(G()), math.log(2**2000, 2**1000))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.fma(2.0, 3.0, 4.0), math.fma(1e308, 10.0, -float("inf")), m(lambda: math.fma(1e308, 10.0, 0.0)), m(lambda: math.fma(float("inf"), 0.0, 1.0)), math.fma(float("inf"), 1.0, float("nan")), math.fma(0.1, 10.0, -1.0), m(lambda: math.fma(1, 2)), math.fma(1, 2, 3))  # type: ignore[call-arg,no-untyped-call]
print(math.fmod(5.5, 2.0), math.fmod(-5.5, 2.0), math.fmod(5.5, -2.0), math.fmod(1.0, float("inf")), math.fmod(-0.0, 1.0), m(lambda: math.fmod(1.0, 0.0)), m(lambda: math.fmod(float("inf"), 1.0)), math.fmod(float("nan"), 1.0), math.fmod(1.0, float("nan")), math.fmod(float("inf"), float("nan")), math.fmod(5, 3))  # type: ignore[no-untyped-call]
print(math.pow(2.0, 3.0), math.pow(2.0, 0.5), math.pow(-2.0, 3.0), m(lambda: math.pow(-2.0, 0.5)), m(lambda: math.pow(0.0, -1.0)), m(lambda: math.pow(-0.0, -1.0)), m(lambda: math.pow(0.0, -2.0)), m(lambda: math.pow(10.0, 400.0)), math.pow(10.0, -400.0), math.pow(0.0, 0.0), math.pow(float("nan"), 0.0), math.pow(1.0, float("nan")), math.pow(float("nan"), 1.0), math.pow(float("inf"), 2.0), math.pow(-float("inf"), 3.0), math.pow(-float("inf"), 2.0), math.pow(-float("inf"), -3.0), math.pow(float("inf"), -1.0), math.pow(float("inf"), 0.0), math.pow(2.0, float("inf")), math.pow(0.5, float("inf")), math.pow(0.5, -float("inf")), math.pow(2.0, -float("inf")), math.pow(-1.0, float("inf")), math.pow(1.0, float("inf")), math.pow(-0.0, 3.0), math.pow(-0.0, 2.0), math.pow(-8.0, 1/3) if False else m(lambda: math.pow(-8.0, 1 / 3)), math.pow(2, 10), m(lambda: math.pow(-1e308, 1.5)))  # type: ignore[no-untyped-call]
print(math.fsum([1e100, 1.0, -1e100, 1e-100, 1e50, -1.0, -1e50]), math.fsum([0.1] * 10), math.fsum([]), math.fsum([1e-16, 1, 1e16]), math.fsum([1e308, -1e308, 1e308]), m(lambda: math.fsum([1e308, 1e308, -1e308])), math.fsum([float("inf"), 1.0]), m(lambda: math.fsum([float("inf"), -float("inf")])), math.fsum([float("nan"), 1.0]), math.fsum([float("inf"), float("nan")]), math.fsum(range(10)), math.fsum([1, 2.5, True]), m(lambda: math.fsum([1, "2"])), m(lambda: math.fsum(5)), math.fsum((2.0**53, 1.0, 1.0)), math.fsum([2.0**53, 1.0, 1.0, -2.0**53]), math.fsum([1e16, 1., 1e-16]), m(lambda: math.fsum()), math.fsum(x for x in [0.1, 0.2, 0.3]))  # type: ignore[arg-type,call-arg,list-item,no-untyped-call]
print(math.hypot(3.0, 4.0), math.hypot(), math.hypot(5), math.hypot(-5.0), math.hypot(1e200, 1e200), math.hypot(1e-200, 1e-200), math.hypot(1e-320, 1e-320), math.hypot(float("inf"), float("nan")), math.hypot(float("nan"), 1), math.hypot(1, 2, 3, 4, 5), math.hypot(*([1.0] * 20)), math.hypot(1e308, 1e308), math.hypot(3, 4, 12), m(lambda: math.hypot("3", 4)), m(lambda: math.hypot(x=1)), math.hypot(0.1, 0.2, 0.3), math.hypot(1e154, 1e154))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.dist([0, 0], [3, 4]), math.dist((1, 2, 3), (4, 5, 6)), math.dist([], []), math.dist([1e308], [-1e308]), m(lambda: math.dist([1], [1, 2])), m(lambda: math.dist([1], ["2"])), m(lambda: math.dist(1, 2)), math.dist(iter([1, 2]), range(2)), math.dist([float("nan")], [1]), math.dist([float("inf")], [float("inf")]), m(lambda: math.dist([1])), math.dist([0.1, 0.2], [0.3, 0.4]))  # type: ignore[arg-type,call-arg,list-item,no-untyped-call]
print(math.sumprod([1, 2, 3], [4, 5, 6]), math.sumprod([1.0, 2.0], [3.0, 4.0]), math.sumprod([1, 2.5], [3.5, 4]), math.sumprod([], []), math.sumprod([2**70], [2**70]), math.sumprod([1e308, 1e308], [10.0, -10.0]), math.sumprod([0.1] * 10, [1.0] * 10), math.sumprod([True, 2], [3.0, 4.0]), m(lambda: math.sumprod([1], [1, 2])), m(lambda: math.sumprod([1], ["a"])), m(lambda: math.sumprod(["a"], [3])), math.sumprod([1e200, 1.0], [1e200, 1.0]), math.sumprod([2**62, 2**62], [2, 2]), math.sumprod(iter([1, 2]), iter([3, 4])), math.sumprod([1e16, 1.0, -1e16], [1.0, 1.0, 1.0]))  # type: ignore[list-item,no-untyped-call]
print(math.isclose(1.0, 1.0), math.isclose(1.0, 1.0 + 1e-10), math.isclose(1.0, 1.1), math.isclose(1.0, 1.1, rel_tol=0.2), math.isclose(0.0, 1e-10, abs_tol=1e-9), math.isclose(float("inf"), float("inf")), math.isclose(float("inf"), 1e308), math.isclose(float("nan"), float("nan")), m(lambda: math.isclose(1, 1, rel_tol=-1)), m(lambda: math.isclose(1)), m(lambda: math.isclose(1, 2, 3)), m(lambda: math.isclose(1, 2, rel_tool=1)), m(lambda: math.isclose(1, 2, a=1)), math.isclose(1, 2, abs_tol=1), m(lambda: math.isclose(a=1, b=1)), m(lambda: math.isclose(1, "2")))  # type: ignore[arg-type,call-arg,misc,no-untyped-call]
print(math.prod([1, 2, 3]), math.prod([]), math.prod([], start=5), math.prod([1.5, 2]), math.prod([2**40, 2**40]), math.prod(["a", 3]) if False else math.prod([3], start="a"), math.prod(iter([2, 3.5])), m(lambda: math.prod()), m(lambda: math.prod([1], 2)), m(lambda: math.prod([1], star=2)), m(lambda: math.prod(iterable=[2, 3])), m(lambda: math.prod([1], iterable=[2])), math.prod([1, 2**70, 0.5]), math.prod([2**62, 4, 0.5]))  # type: ignore[call-overload,no-untyped-call]
print(math.nextafter(1.0, 2.0), math.nextafter(1.0, 0.0), math.nextafter(0.0, 1.0), math.nextafter(0.0, -1.0), math.nextafter(1.0, 1.0), math.nextafter(float("nan"), 1), math.nextafter(1, float("nan")), math.nextafter(1.0, 2.0, steps=3), math.nextafter(1.0, 2.0, steps=0), math.nextafter(-1.0, 1.0, steps=2**70), math.nextafter(1.0, -1.0, steps=1), math.nextafter(0.0, 1.0, steps=5), math.nextafter(5.0, -5.0, steps=10**19), math.nextafter(1e308, float("inf"), steps=2**60), math.nextafter(1.0, 1.0, steps=5), m(lambda: math.nextafter(1.0, 2.0, steps=-1)), m(lambda: math.nextafter(1.0, 2.0, steps=1.5)), m(lambda: math.nextafter(1.0)), m(lambda: math.nextafter(1.0, 2.0, 3)), m(lambda: math.nextafter(1.0, 2.0, step=1)), math.nextafter(-0.0, 1.0, steps=1), math.nextafter(1e-320, 0.0, steps=3), math.nextafter(float("inf"), 0.0), math.nextafter(float("inf"), 0.0, steps=2))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(math.ulp(1.0), math.ulp(0.0), math.ulp(-1.0), math.ulp(1e308), math.ulp(float("inf")), math.ulp(float("nan")), math.ulp(1e-320), math.ulp(2**53), math.ulp(5), m(lambda: math.ulp()), m(lambda: math.ulp("1")))  # type: ignore[arg-type,call-arg,no-untyped-call]
print(_pydatetime.datetime.fromtimestamp(1700000000.123456, _pydatetime.timezone.utc), _pydatetime.timedelta(seconds=1.5) * 2.25)


# ---- nextafter with a NaN (review A73): its steps first, then the NaNs; with no steps the C library's, which quiets a
# signalling NaN; the NaNs by their bits, but of two NaNs' one step only its kind (which payload: the C library's build, D-57's kind)


class Steps:
    def __init__(self, n: int) -> None:
        self.n = n

    def __index__(self) -> int:
        print("index", self.n, end=" ")
        return self.n


def bits(x: float, payload: bool = True) -> str:
    return struct.pack(">d", x).hex() if payload else "quiet" if struct.pack(">d", x)[1] & 8 else "signalling"


quiet = float("nan")
signalling = struct.unpack(">d", bytes.fromhex("7ff0000000000001"))[0]
for to in (quiet, math.inf, 1.25):
    for start in (1.25, quiet, signalling):
        print(bits(math.nextafter(start, to), payload=not (math.isnan(start) and math.isnan(to))), end=" ")
        for steps in (0, 1, 3, Steps(0), Steps(2)):
            print(bits(math.nextafter(start, to, steps=steps)), end=" ")
        print(m(lambda: math.nextafter(start, to, steps=-1)), m(lambda: math.nextafter(start, to, steps=1.5)))  # type: ignore[arg-type, no-untyped-call]
