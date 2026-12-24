# clause: C-6-38
# spec: section 6 (D-01)
# status: P1
# source: Objects/floatobject.c (float_add and its kin, float_rem, float_pow, float_richcompare, float_hash, float_repr), and what any
#         object can be asked: Objects/object.c, Objects/abstract.c, Objects/dictobject.c (identity first)
"""Phase 2.5 (how a float is held). Floats of every size, the least and the greatest of the sizes a runtime may hold in the
value itself and their neighbours among them, zeros of both signs, infinities and NaN: every bit kept through every operation and
every kind of place (a list, a dict's key and its value, a set, an attribute, a slot, a default, a closure, a generator, a global),
a NaN found where the very object is and not where another is, and every question that a float refuses refused as a float."""
import math
from collections.abc import Callable, Iterator
from typing import cast

EDGES = [0.0, -0.0, 1.0, -1.0, 1.5, 0.1, 1 / 3, 2.0**-255, math.nextafter(2.0**-255, 0.0), math.nextafter(2.0**-255, 1.0), 2.0**257,
         math.nextafter(2.0**257, 0.0), -(2.0**257), 1.7272337110188893e-77, 2.0**-256, 2.0**-1022, 5e-324, -5e-324, 1.7976931348623157e308,
         math.inf, -math.inf, math.nan, 2.0**53, 2.0**53 + 2, 1e16, 1e15, 123456789.125, -2.5]
INTS: list[float] = [0, 1, -1, 3, 2**53 + 1, 2**62 - 1, -(2**62), 2**63, 10**30, True]


def bits(x: object) -> object:
    """A float by its hexadecimal digits and its sign, anything else by its type and itself."""
    if type(x) is float:
        return x.hex() if x == x else "nan"
    return type(x).__name__, x


Op = Callable[[float, float], object]
OPS: dict[str, Op] = {
    "+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b, "//": lambda a, b: a // b,
    "%": lambda a, b: a % b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "divmod": divmod, "min": min, "max": max, "fmod": math.fmod, "hypot": math.hypot}


def operations() -> None:
    for name, op in OPS.items():
        total = 0
        row: list[object] = []
        for a in [*EDGES, *INTS]:
            for b in [*EDGES, *INTS]:
                try:
                    got = op(a, b)
                    out = tuple(bits(x) for x in got) if type(got) is tuple else bits(got)
                except (ZeroDivisionError, OverflowError, ValueError) as e:
                    out = type(e).__name__
                total = (total * 31 + sum(map(ord, str(out)))) % 1000003
                if len(row) < 12 and a in (1.5, -2.5):
                    row.append(out)
        print(name, total, row)
    for x in EDGES:
        kept = x
        x += 1
        x -= 1
        y = -kept
        print(bits(x), bits(y), bits(+kept), bits(abs(kept)), not kept, bool(kept), repr(kept), str(kept), f"{kept:.3e} {kept!r:>8}", "%r %.2f" % (kept, kept))  # noqa: UP031


class Plain:
    default = 2.5

    def __init__(self, x: float) -> None:
        self.x = x


class Slots:
    __slots__ = ("x",)

    def __init__(self, x: float) -> None:
        self.x = x


def defaulted(a: float, b: float = 2.5, *, c: float = 0.1) -> float:
    return a + b + c


def closure(x: float) -> Callable[[], float]:
    def give() -> float:
        return x
    return give


def generator(x: float) -> Iterator[float]:
    yield x
    x = x * 2.0
    yield x


held = 0.5


def places() -> None:
    global held
    for x in EDGES:
        plain, slots = Plain(x), Slots(x)
        listed, keyed, valued, members = [x, x], {x: "k"}, {"v": x}, {x, x}
        held = x
        a, *rest = [x, x, 1.0]
        row = [listed[1], next(iter(keyed)), valued["v"], plain.x, slots.x, (x,)[0], closure(x)(), *generator(x), held, a, rest[0],
               getattr(plain, "x" * 1), vars(plain)["x"], max([x]), sorted([x, x])[0], listed.pop(), dict(v=x)["v"], [*members][0]]
        print([bits(v) for v in row])
        print(x in listed, x in keyed, x in members, len(members), len({x, plain.x, slots.x, x}), listed == [x], keyed.get(x), listed.index(x), listed.count(x),
              (x,) == (x,), {x: 1} == {x: 1}, hash(x) == hash(plain.x), x is plain.x, id(x) == id(slots.x))
        print(defaulted(x) == x + 2.5 + 0.1, plain.default, bits(defaulted(1.0, c=x)))
    other = math.inf - math.inf
    print(other in [other], other in [math.nan], other in {other: 1}, other in {math.nan: 1}, len({other, math.nan, other}), [other] == [other])
    zeros = {0.0: "first"}
    zeros[-0.0] = "second"
    zeros[0] = "third"
    print(zeros, {-0.0: 1, 0.0: 2}, {1: "int", 1.0: "float", True: "bool"})  # noqa: F601
    print(sorted(x for x in EDGES if x == x), sum([0.1] * 10), math.fsum([0.1] * 10), sum([1, 0.5, 2]), sum([1e100, 1.0, -1e100]))


def asked() -> None:
    """What a float answers and what it refuses, by the error's type."""
    questions: list[Callable[[object], object]] = [
        lambda x: type(x).__name__, lambda x: isinstance(x, float), lambda x: isinstance(x, int), lambda x: x.__class__.__name__,
        lambda x: cast(float, x).real, lambda x: cast(float, x).imag, lambda x: cast(float, x).is_integer(), lambda x: cast(float, x).as_integer_ratio(),
        lambda x: cast(float, x).hex(), lambda x: cast(float, x).conjugate(), lambda x: round(cast(float, x)), lambda x: round(cast(float, x), 2),
        lambda x: int(cast(float, x)), lambda x: math.floor(cast(float, x)), lambda x: complex(cast(float, x)), lambda x: float(cast(float, x)),
        lambda x: cast(float, x).__add__(1), lambda x: cast(float, x).__radd__(1), lambda x: cast(float, x).__eq__("a"), lambda x: hash(x) == hash(x),
        lambda x: callable(x), lambda x: cast(Callable[[], int], x)(), lambda x: cast(list[int], x)[0], lambda x: len(cast(str, x)),
        lambda x: iter(cast(str, x)), lambda x: 1 in cast(list[int], x), lambda x: getattr(x, "nothing" * 1), lambda x: getattr(x, "nothing", "given"),
        lambda x: setattr(x, "a", 1), lambda x: delattr(x, "real"), lambda x: vars(x), lambda x: cast(int, x) << 1, lambda x: cast(int, x) | 1,
        lambda x: ~cast(int, x), lambda x: "a" + cast(str, x), lambda x: cast(str, x) + "a", lambda x: [1] * cast(int, x), lambda x: range(cast(int, x)),
        lambda x: [1, 2][cast(int, x)], lambda x: "ab"[: cast(int, x)], lambda x: chr(cast(int, x)), lambda x: cast(str, x) < "a", lambda x: x == "a",
        lambda x: x is None, lambda x: x or "none", lambda x: x and "some", lambda x: {cast(str, x): 1}[cast(str, x)], lambda x: f"{x}", lambda x: bytes(cast(int, x)),
        lambda x: isinstance(1, cast(type, x)), lambda x: next(cast(Iterator[int], x)), lambda x: str.upper(cast(str, x)), lambda x: "".join([cast(str, x)])]
    for x in (0.0, -0.0, 2.5, -7.0, 1e300, 5e-324, math.inf, math.nan):
        row: list[object] = []
        for ask in questions:
            try:
                got = ask(x)
                row.append(bits(got) if type(got) is float else got if type(got) in (bool, int, str, tuple) else repr(got))
            except Exception as e:
                row.append(type(e).__name__)
        print(row)
    for wrong in (1.5, 1e300):
        try:
            raise cast(Exception, wrong)
        except TypeError:
            print("raised a TypeError")
        try:
            with cast("Plainly", wrong):
                pass
        except TypeError:
            print("with gave a TypeError")


class Plainly:
    def __enter__(self) -> None: ...
    def __exit__(self, *args: object) -> None: ...


operations()
places()
asked()
# object's own hash of a float, which has an address in CPython and may have none here: the same float, the same hash
print([object.__hash__(v) == object.__hash__(v) for v in (2.5, 0.0, -0.0, 1e300, 5e-324, math.inf, math.nan, -7.0)])
