# clause: C-3-127
# spec: section 3
# status: P1
# source: CPython Objects/genobject.c, Lib/inspect.py, RL-1443 to RL-1445
import functools
import inspect
import types
import weakref
from collections.abc import AsyncIterable, Awaitable, Coroutine


async def unused(xs: AsyncIterable[int]) -> list[int]:
    return [x async for x in xs]


async def f(x: int) -> int:
    print("body", x)
    return x


class C:
    async def method(self, x: int) -> int:
        return x + 1


@functools.wraps(f)
def wrapped(x: int) -> int:
    return x


def drive(c: Coroutine[object, object, int]) -> None:
    try:
        c.send(None)
    except StopIteration as done:
        print("done", done.value)


print(f.__code__.co_flags & 0x3a0, f.__code__.co_varnames)
p = functools.partial(f, 9)
print(inspect.iscoroutinefunction(f), inspect.iscoroutinefunction(C().method),
      inspect.iscoroutinefunction(p), inspect.iscoroutinefunction(wrapped))
args: list[int] = []
try:
    f(*args).close()
except TypeError as exc:
    print(type(exc).__name__)
a = f(4)
b = f(x=5)
assert isinstance(a, types.CoroutineType) and isinstance(b, types.CoroutineType)
print(type(a) is types.CoroutineType, isinstance(a, Coroutine), isinstance(a, Awaitable))
print(inspect.iscoroutine(a), inspect.isawaitable(a), a.cr_code is f.__code__, b.cr_code is a.cr_code)
print(a.__name__, a.__qualname__, a.cr_running, a.cr_suspended, a.cr_await, a.cr_origin)
a.__name__ = "a"
a.__qualname__ = "A.a"
print(a.__name__, a.__qualname__, b.__name__, b.__qualname__)
r = weakref.ref(b)
print(r() is b)
b.close()
del b
print(r() is None)
drive(a)
print(a.cr_running, a.cr_suspended, a.cr_await, a.cr_code is f.__code__)
a.close()
drive(C().method(6))
drive(p())
