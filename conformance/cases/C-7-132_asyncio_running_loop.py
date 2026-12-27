# clause: C-7-132
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio, Modules/_asynciomodule.c, Linux
"""A selector loop with the library's Python tasks and futures."""
import _asyncio
import asyncio
import socket
import sys
from collections.abc import AsyncGenerator, Coroutine, Generator
from typing import cast


def factory[T](loop: asyncio.AbstractEventLoop, coro: Coroutine[object, object, T] | Generator[object, object, T],
               **kwargs: object) -> asyncio.Task[T]:
    task = vars(asyncio.tasks)["_PyTask"](coro, loop=loop, **kwargs)
    return cast("asyncio.Task[T]", task)


def outside(loop: asyncio.AbstractEventLoop) -> None:
    print("outside", loop.is_running(), asyncio.current_task(loop) is None, len(asyncio.all_tasks(loop)))
    for fn in (asyncio.get_running_loop, asyncio.get_event_loop, asyncio.current_task, asyncio.all_tasks):
        try:
            fn()
        except RuntimeError as exc:
            print(fn.__name__, type(exc).__name__)


loop = asyncio.new_event_loop()
loop.set_task_factory(factory)
outside(loop)
asyncio.set_event_loop(loop)
print("policy", asyncio.get_event_loop() is loop)
asyncio.set_event_loop(None)
before = sys.get_asyncgen_hooks()
print("hooks", before.firstiter is None, before.finalizer is None)


def callback() -> None:
    hooks = sys.get_asyncgen_hooks()
    print("callback", loop.is_running(), asyncio.current_task() is None, len(asyncio.all_tasks()),
          hooks.firstiter is not None,
          hooks.finalizer is not None)
    for name in ("_enter_task", "_enter_task", "_leave_task", "_leave_task"):
        try:
            print(name, getattr(_asyncio, name)(loop, "token"))
        except RuntimeError as exc:
            print(name, type(exc).__name__)


start: float = loop.time()
loop.call_soon(callback)
loop.call_later(0, print, "later")
loop.call_at(start - 1, print, "at")
loop.call_soon(print, "soon")
loop.call_soon(loop.stop)
loop.run_forever()
print("stopped", loop.time() > start, loop.is_running(), sys.get_asyncgen_hooks() == before)

reader, writer = socket.socketpair()


def ready() -> None:
    print("read", reader.recv(1), loop.remove_reader(reader), loop.remove_reader(reader))
    loop.stop()


loop.add_reader(reader, ready)
loop.call_soon(writer.send, b"x")
loop.run_forever()
reader.close()
writer.close()


async def nested() -> int:
    await asyncio.sleep(0)
    return 17


async def main() -> int:
    print("running", asyncio.get_running_loop() is loop, asyncio.get_event_loop() is loop)
    # _PyTask uses the distinct _py_* registry even with the accelerator loaded.
    current: object = vars(asyncio.tasks)["_py_current_task"]()
    print("tasks", asyncio.current_task() is None, len(asyncio.all_tasks()),
          current in vars(asyncio.tasks)["_py_all_tasks"]())
    vars(_asyncio)["_register_task"](current)
    vars(_asyncio)["_enter_task"](loop, current)
    print("registered", asyncio.current_task(loop) is current, asyncio.all_tasks() == {current})
    vars(_asyncio)["_leave_task"](loop, current)
    vars(_asyncio)["_unregister_task"](current)
    loop.call_soon(print, "suspended")
    return await nested()


async def fail() -> None:
    await asyncio.sleep(0)
    raise ValueError(42)


print("result", loop.run_until_complete(main()))
try:
    loop.run_until_complete(fail())
except ValueError as error:
    print("raised", type(error).__name__)
cancelled = loop.create_task(nested())
loop.call_soon(cancelled.cancel)
try:
    loop.run_until_complete(cancelled)
except asyncio.CancelledError:
    print("cancelled", cancelled.done(), cancelled.cancelled())


async def stream() -> AsyncGenerator[int]:
    try:
        yield 23
    finally:
        print("finalized", asyncio.get_running_loop() is loop)


async def begin(it: AsyncGenerator[int]) -> None:
    print("first", await anext(it))


# gather constructs its outer future directly, bypassing loop.create_future.
# Supply a Python outer future for this non-cancelling shutdown only.
def outer(children: object, *, loop: asyncio.AbstractEventLoop) -> object:
    future = vars(asyncio.futures)["_PyFuture"](loop=loop)
    future._cancel_requested = False
    return future


it = stream()
loop.run_until_complete(begin(it))
tasks: dict[str, object] = vars(asyncio.tasks)
saved: object = tasks["_GatheringFuture"]
tasks["_GatheringFuture"] = outer
try:
    loop.run_until_complete(loop.shutdown_asyncgens())
finally:
    tasks["_GatheringFuture"] = saved
print("restored", sys.get_asyncgen_hooks() == before)
loop.close()
print("closed", loop.is_closed(), loop.is_running())
outside(loop)
