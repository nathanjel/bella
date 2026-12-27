# clause: C-9-30
# spec: section 9
# status: P1
# source: Modules/_asynciomodule.c (FutureIter, FutureObj_finalize), Lib/asyncio/tasks.py
"""Suspension, awaited-by edges and lifetime of a native future."""
import _asyncio
import asyncio
import gc
import weakref
from collections.abc import Coroutine, Generator
from typing import cast


def factory[T](loop: asyncio.AbstractEventLoop, coro: Coroutine[object, object, T] | Generator[object, object, T],
               **kwargs: object) -> asyncio.Task[T]:
    task = vars(asyncio.tasks)["_PyTask"](coro, loop=loop, **kwargs)
    return cast("asyncio.Task[T]", task)


loop = asyncio.new_event_loop()
loop.set_task_factory(factory)
f: asyncio.Future[int] = loop.create_future()
it = f.__await__()
print(type(it).__name__, iter(it) is it, next(it) is f, f._asyncio_future_blocking)
try:
    next(it)
except RuntimeError as err:
    print(type(err).__name__)
f.set_result(17)
for _ in range(2):
    try:
        it.send(None)
    except StopIteration as stop:
        print("returned", stop.value)
it.close()
print("closed", next(it, None) is None)
other: asyncio.Future[int] = loop.create_future()
peer: asyncio.Future[int] = loop.create_future()
for method in ("add", "discard"):
    for waiter in (other, peer, other):
        vars(_asyncio)["future_" + method + ("_to" if method == "add" else "_from") + "_awaited_by"](f, waiter)
        edges: frozenset[asyncio.Future[int]] = object.__getattribute__(f, "_asyncio_awaited_by")
        print(method, len(edges), other in edges, peer in edges)


async def main() -> None:
    pending: asyncio.Future[int] = loop.create_future()
    loop.call_soon(pending.set_result, 23)
    print("await", await pending, await pending, await asyncio.sleep(0.001, 5))
    print("gather", await asyncio.gather(pending, asyncio.sleep(0, 7), pending))
    inner: asyncio.Future[int] = loop.create_future()
    loop.call_soon(inner.set_result, 11)
    print("shield", await asyncio.shield(inner))
    print("ready", await asyncio.wait_for(inner, 0))
    try:
        print(await asyncio.wait_for(inner, 10))
    except RuntimeError as err:
        print("no registered task", type(err).__name__)
    waiting: asyncio.Future[int] = loop.create_future()
    loop.call_soon(waiting.cancel)
    try:
        await waiting
    except asyncio.CancelledError:
        print("cancelled", waiting.cancelled())
    timeout: asyncio.Future[int] = loop.create_future()
    try:
        await asyncio.wait_for(timeout, 0)
    except TimeoutError:
        print("timeout", timeout.cancelled())


loop.run_until_complete(main())
kept: list[object] = []


def handler(owner: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
    print("handler", owner is loop, sorted(context), type(context["exception"]).__name__)
    kept.append(context["future"])


class Last(asyncio.Future[int]):
    def __del__(self) -> None:
        print("del", self.done())
        super().__del__()


def cycle() -> weakref.ReferenceType[asyncio.Future[int]]:
    pending: asyncio.Future[int] = loop.create_future()

    def callback(done: asyncio.Future[int]) -> None:
        print(done is pending)

    pending.add_done_callback(callback)
    return weakref.ref(pending)


loop.set_exception_handler(handler)
lost = Last(loop=loop)
lost.set_exception(ValueError)
del lost
gc.collect()
print("kept", len(kept))
kept.clear()
ref = cycle()
gc.collect()
print("collected", ref() is None)
loop.close()
