# clause: C-6-39
# spec: section 6
# status: P1
# source: Objects/frameobject.c (the frame's fast locals), Python/bltinmodule.c (builtin_locals_impl,
#         builtin_vars_impl); review A72 (codex, 2026-12-20): locals() reads a frame's variables, by any name it is called by
"""A function's floats as locals() and vars() give them: the same objects (an ordinary float, -0.0, the
infinities, a NaN, the very large and small), by locals called under another name too, before and after a store, in a loop's
turns, in a generator and in a closure's cell."""
import math
from collections.abc import Callable, Iterator, Mapping

seen = locals


def shown(d: Mapping[str, object], names: tuple[str, ...]) -> str:
    return " ".join(f"{n}=" + (v.hex() if isinstance(v, float) else repr(v)) for n in names if (v := d.get(n, "absent")) is not None)


def plain() -> None:
    x = 2.5
    z = -0.0
    big = 1e300
    tiny = 5e-324
    inf = math.inf
    nan = math.nan
    names = ("x", "z", "big", "tiny", "inf", "nan")
    print(shown(locals(), names))
    print(shown(seen(), names), shown(vars(), names))
    d = locals()
    print(d["x"] is x, d["z"] is z, d["big"] is big, d["nan"] is nan, seen()["nan"] is nan, vars()["tiny"] is tiny)
    x = x * 3.0
    nan = nan + 1.0
    print(shown(locals(), names), d["x"], locals()["x"] is x, locals()["nan"] is nan, d["nan"] is nan)


def turns() -> None:
    total = 0.0
    for step in (0.5, 1.25, -0.0, 1e-300):
        total += step
        print(shown(locals(), ("total", "step")), locals()["total"] is total)


def gen() -> Iterator[float]:
    v = 0.75
    yield v
    print(shown(locals(), ("v",)))
    v = v / 3.0
    yield v
    print(shown(locals(), ("v",)), locals()["v"] is v)


def outer() -> Callable[[], float]:
    held = 1.5

    def inner() -> float:
        print(shown(locals(), ("held",)))
        return held

    held = held * 2.0
    print(shown(locals(), ("held",)), "inner" in locals())
    return inner


plain()
turns()
print([g.hex() for g in gen()])
print(outer()().hex())
