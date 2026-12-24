# clause: C-6-47
# spec: section 6 (float)
# status: P1
# source: Objects/floatobject.c (float_mul, float_sub, float_div), Python/bltinmodule.c (builtin_locals_impl)
"""Stores and arithmetic inside one turn, including a change of representation before the next operation."""


def show(x: float) -> str:
    return repr(x) + " " + x.hex()


def edges(x: float, y: float) -> None:
    for i in range(4):
        square: float = x * x
        product: float = x * y
        delta: float = product - product
        print(i, show(square), show(product), show(delta))
        if i == 0:
            x = 5e-324
            y = 1.0
            continue
        if i == 1:
            x = 1e300
            y = 1e10
            continue
        x = 1.25
        y = 2.0


def observed(x: float, y: float) -> None:
    held: float = x

    def read() -> float:
        return held

    for i in range(7):
        x = x * x + y
        y = y - 1.0
        held = x
        print(i, show(read()), show(locals()["x"]), show(locals()["held"]))
        if x > 10.0:
            break
        if i == 0:
            continue
        x = -x
    else:
        print("exhausted")


def failure(x: float, y: float) -> None:
    try:
        for _i in range(4):
            x = x + 1.0
            y -= 1.0
            x = x / y
    except ZeroDivisionError:
        print("zero", _i, show(locals()["x"]), show(locals()["y"]))


def mixed(x: float, y: float) -> None:
    for i in range(4):
        x = x + y
        y = y * 0.5
        print(i, show(x), show(y))
        if i == 1:
            x = 17


edges(0.0, -1.0)
edges(2.0 ** 200, 2.0 ** 100)
observed(1.0, 1.0)
failure(5.5, 2.0)
mixed(3, 0.5)
