# clause: C-7-140
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/base_events.py, futures.py, tasks.py, threads.py, Lib/concurrent/futures
"""Executor and concurrent Future bridges on the loop's own thread."""
import asyncio
import concurrent.futures as cf
import socket
import threading
from collections.abc import Callable


class Local(cf.Executor):
    def __init__(self, later: bool) -> None:
        self.later = later
        self.cancel: Callable[[], bool] = lambda: False

    def submit[T, **P](self, fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> cf.Future[T]:
        source: cf.Future[T] = cf.Future()
        self.cancel = source.cancel

        def finish() -> None:
            print("finish", source.cancelled())
            if source.set_running_or_notify_cancel():
                try:
                    source.set_result(fn(*args, **kwargs))
                except BaseException as exc:
                    source.set_exception(exc)

        source.add_done_callback(lambda f: print("source", f.cancelled()))
        if self.later:
            asyncio.get_running_loop().call_soon(finish)
        else:
            finish()
        print("submitted", source.done())
        return source


class Default(cf.ThreadPoolExecutor):
    def submit[T, **P](self, fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> cf.Future[T]:
        print("default")
        return Local(False).submit(fn, *args, **kwargs)

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        print("shutdown", wait, cancel_futures)
        super().shutdown(wait, cancel_futures=cancel_futures)


def work(a: int, b: int) -> int:
    print("work", a, b, threading.current_thread() is threading.main_thread())
    if b < 0:
        raise ValueError
    return a + b


def done(f: asyncio.Future[int]) -> None:
    print("wrapper", f.done(), f.cancelled())


async def bridge(loop: asyncio.AbstractEventLoop) -> None:
    for later in (False, True):
        executor = Local(later)
        for arg in (3, -1):
            f = loop.run_in_executor(executor, work, 4, arg)
            print("returned", f.done(), f.get_loop() is loop)
            f.add_done_callback(done)
            try:
                print("value", await f)
            except ValueError as exc:
                print("error", type(exc).__name__, f.exception() is exc)
            await asyncio.sleep(0)
    pending = Local(True)
    f = loop.run_in_executor(pending, work, 1, 2)
    f.add_done_callback(done)
    print("cancel source", pending.cancel(), f.cancelled())
    try:
        await f
    except asyncio.CancelledError as exc:
        print("await", type(exc).__name__)
    await asyncio.sleep(0)


async def child(mode: str) -> int:
    print("child", mode)
    try:
        if mode == "self":
            raise asyncio.CancelledError
        await asyncio.sleep(0)
        return 17
    finally:
        print("leaving", mode)


async def schedule(loop: asyncio.AbstractEventLoop) -> None:
    loop.call_soon(print, "first")
    handle = loop.call_soon_threadsafe(print, "second")
    other = loop.call_soon_threadsafe(print, "skipped")
    other.cancel()
    print("handles", isinstance(handle, asyncio.Handle), handle.cancelled(), other.cancelled())
    for mode in ("return", "self", "caller"):
        result = asyncio.run_coroutine_threadsafe(child(mode), loop)
        print("posted", isinstance(result, cf.Future), result.done())
        result.add_done_callback(lambda f: print("concurrent", f.cancelled()))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        if mode == "caller":
            print("caller", result.cancel())
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        try:
            print("result", result.result(timeout=0))
        except cf.CancelledError as exc:
            print("cancelled", type(exc).__name__)


async def main(loop: asyncio.AbstractEventLoop) -> None:
    await bridge(loop)
    await schedule(loop)
    try:
        loop.set_default_executor(Local(False))
    except TypeError as exc:
        print("reject", type(exc).__name__)
    loop.set_default_executor(Default())
    print("default value", await loop.run_in_executor(None, work, 5, 6))
    print("keyword", await asyncio.to_thread(work, 2, b=7))
    host = "127.0.0.1"
    # The host accelerator in closure mode looks up the idna codec for str.
    # Pass the numeric octets directly, as in C-7-123.
    print("direct", socket.getaddrinfo(b"127.0.0.1", 0, socket.AF_INET, socket.SOCK_STREAM)[0][4] == (host, 0))
    infos = await loop.getaddrinfo(b"127.0.0.1", 0, family=socket.AF_INET, type=socket.SOCK_STREAM)
    print("loop", infos[0][4] == (host, 0))
    print("reverse", await loop.getnameinfo((host, 0), socket.NI_NUMERICHOST | socket.NI_NUMERICSERV))
    server = await loop.create_server(asyncio.Protocol, host, 0, start_serving=False)
    print("literal", server.is_serving(), len(server.sockets))
    server.close()
    await server.wait_closed()


empty = asyncio.new_event_loop()
empty.run_until_complete(empty.shutdown_default_executor())
try:
    empty.run_in_executor(None, work, 0, 0)
except RuntimeError as err:
    print("after shutdown", type(err).__name__)
empty.close()
active = asyncio.new_event_loop()
try:
    active.run_until_complete(main(active))
finally:
    active.close()
print("closed", active.is_closed())
