# clause: C-7-133
# spec: section 7 (Concurrency)
# status: P1
# source: Modules/_asynciomodule.c, Lib/asyncio/futures.py
"""Native future state and delivery on a selector loop."""
import asyncio
import concurrent.futures
import contextvars
import weakref

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)
tag = contextvars.ContextVar("tag", default="initial")
future: asyncio.Future[int] = loop.create_future()
print(type(future) is asyncio.Future, asyncio.isfuture(future), future.get_loop() is loop, repr(future))
print(asyncio.Future[int] == asyncio.Future.__class_getitem__(int), asyncio.Future[int]().get_loop() is loop)


def observe(f: asyncio.Future[int]) -> None:
    print("callback", tag.get(), f is future, f.result())


def remove(f: asyncio.Future[int]) -> None:
    print("removed", f.done())


saved = contextvars.copy_context()
tag.set("first")
future.add_done_callback(observe)
future.add_done_callback(remove)
future.add_done_callback(observe, context=saved)
future.add_done_callback(remove)
print("removed", future.remove_done_callback(remove), len(future._callbacks))
tag.set("last")
future.set_result(42)
future.add_done_callback(observe)
print("finished", future.done(), future.cancel(), repr(future))
print("ran", loop.run_until_complete(future), future.exception())

cancelled: asyncio.Future[int] = loop.create_future()
print("cancel", cancelled.cancel("stop"), cancelled.cancel(), cancelled.cancelled(), repr(cancelled))
try:
    cancelled.result()
except asyncio.CancelledError as exc:
    print(type(exc).__name__, exc.args == ("stop",))

failed: asyncio.Future[int] = loop.create_future()
failed.set_exception(LookupError)
print("failed", failed._log_traceback, repr(failed))
try:
    failed.result()
except LookupError as caught:
    print("caught", caught is failed.exception(), failed._log_traceback)
bad: asyncio.Future[int] = loop.create_future()
bad.set_exception(StopIteration)
error = bad.exception()
print(type(error).__name__, error is not None and isinstance(error.__cause__, StopIteration))


class Plain(asyncio.Future[int]):
    label: str


class Slotted(Plain):
    __slots__ = ("value",)
    value: int


class Empty(asyncio.Future[int]):
    def __init__(self) -> None:
        pass


plain = Plain()
plain.label = "plain"
slotted = Slotted(loop=loop)
slotted.label = "slot"
slotted.value = 7
print(plain.label, slotted.label, slotted.value, weakref.ref(slotted)() is slotted)
empty = Empty()
print("raw", empty.done(), empty.cancelled(), asyncio.isfuture(empty))
try:
    empty.set_result(3)
except RuntimeError as err:
    print(type(err).__name__)

source: concurrent.futures.Future[int] = concurrent.futures.Future()
wrapped = asyncio.wrap_future(source, loop=loop)
chained: asyncio.Future[int] = loop.create_future()
vars(asyncio.futures)["_chain_future"](source, chained)
source.set_result(19)
print("chain", loop.run_until_complete(chained), wrapped.result())
asyncio.set_event_loop(None)
loop.close()
