# clause: C-3-142
# spec: section 3
# status: P1
# source: Language Reference, Generic functions (PEP 695), Python/codegen.c codegen_function
"""Defaults and decorator expressions see the enclosing binding. Annotations see the type parameter."""
from collections.abc import Callable

T: int = 53
events: list[str] = []


def mark(label: str, value: object) -> object:
    events.append(label)
    return value


def decorate(label: str, value: object) -> Callable[[Callable[[int], int]], Callable[[int], int]]:
    events.append(label)
    print("decorator", label, value)

    def apply(f: Callable[[int], int]) -> Callable[[int], int]:
        events.append("apply " + label)
        print("apply", label, len(f.__type_params__), f.__defaults__, f.__kwdefaults__)
        return f

    return apply


@decorate("first", T)
@decorate("second", T)
def pick[T](item: T, a: object = mark("positional", T), *, b: object = mark("keyword", T)) -> T:
    return item


print("order", events)
print("annotation", pick.__annotations__["item"] is pick.__type_params__[0])
print("result", pick(11))


def outer() -> None:
    T: int = 71

    def inner[T](item: T, /, a: object = T, *, b: object = T) -> tuple[T, object, object]:
        return item, a, b

    print("nested", inner("value"))


class Box[U]:
    T: int = 61

    def method[T](self, item: U, a: object = T, *, b: object = T) -> tuple[U, object, object]:
        return item, a, b

    async def later[T](self, item: U, *, b: object = T) -> U:
        return item


outer()
box: Box[int] = Box()
print("method", box.method(13))
print("async", Box.later.__kwdefaults__)
