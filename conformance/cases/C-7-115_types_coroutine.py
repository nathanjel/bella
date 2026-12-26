# clause: C-7-115
# spec: sections 3 and 7 (generator-based coroutines)
# status: P1
# source: Lib/types.py, Objects/genobject.c, Objects/funcobject.c and Python/ceval.c
import inspect
import types
from collections.abc import Awaitable, Generator
from typing import cast


def pause() -> Generator[str, int, int]:
    answer = yield "pause"
    return answer + 1


async def take(it: object) -> int:
    return await cast(Awaitable[int], it)


old = pause.__code__
before = pause()
marked: object = types.coroutine(pause)
new = pause.__code__
after = pause()
assert isinstance(before, types.GeneratorType) and isinstance(after, types.GeneratorType)
print("function", marked is pause, new is old, new == old, new.co_flags == old.co_flags | 0x100)
again: object = types.coroutine(pause)
print("again", again is pause, pause.__code__ is new)
print("kinds", inspect.isgeneratorfunction(pause), inspect.iscoroutinefunction(pause))
print("instances", before.gi_code is old, after.gi_code is new, inspect.isawaitable(before), inspect.isawaitable(after))
print("protocol", inspect.iscoroutine(after), isinstance(after, Awaitable))
pause.__code__ = old
print("restored", pause.__code__ is old, inspect.isawaitable(pause()), inspect.isawaitable(after))
try:
    take(before).send(None)
except TypeError as exc:
    print("before", type(exc).__name__)
before.close()
driver = take(after)
assert isinstance(driver, types.CoroutineType)
print("yield", driver.send(None), driver.cr_await is after)
try:
    driver.send(41)
except StopIteration as done:
    print("return", done.value, driver.cr_await is None)


@types.coroutine
def sleep0() -> Generator[None]:
    yield


async def run() -> int:
    await sleep0()
    return 17


task = run()
print("sleep", task.send(None))
try:
    task.send(None)
except StopIteration as stop:
    print("wake", stop.value)
