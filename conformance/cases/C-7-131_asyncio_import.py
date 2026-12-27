# clause: C-7-131
# spec: section 7 (Concurrency), section 3 (Imports)
# status: P1
# source: Lib/asyncio, Modules/_asynciomodule.c, Linux
"""The import cycle and a selector loop closed without running it."""
import errno
import os
import sys
import warnings

# Start with the same dependencies loaded on the evaluators and both runtimes
# (D-30). ssl alone can also pull in base64 and linecache (D-20).
import base64  # noqa: F401
import concurrent.futures as cf
import contextvars  # noqa: F401
import dataclasses  # noqa: F401
import heapq  # noqa: F401
import inspect  # noqa: F401
import linecache  # noqa: F401
import socket  # noqa: F401
import subprocess  # noqa: F401

before: set[str] = set(sys.modules)
import asyncio  # noqa: E402

print("added", sorted(set(sys.modules) - before - {"ssl", "_ssl"}))
print(asyncio.__all__)
for name in asyncio.__all__:
    value: object = getattr(asyncio, name)
    print(name, type(value).__name__, getattr(value, "__module__", None), getattr(value, "__qualname__", None))

import _asyncio as native  # noqa: E402
print("native", asyncio.Future is native.Future, asyncio.Task is native.Task,
      asyncio.get_event_loop is native.get_event_loop)
for sub, names in (
    ("events", "_get_running_loop _set_running_loop get_running_loop get_event_loop"),
    ("futures", "Future future_add_to_awaited_by future_discard_from_awaited_by"),
    ("tasks", "Task _register_task _register_eager_task _unregister_task _unregister_eager_task "
              "_enter_task _leave_task _swap_current_task current_task all_tasks"),
):
    module = getattr(asyncio, sub)
    for key in names.split():
        suffix: str = key.lstrip("_") if sub == "tasks" else key
        c, py = ("_C", "_Py") if key in ("Future", "Task") else ("_c_", "_py_")
        obj: object = getattr(native, key)
        print(sub, key, getattr(module, key) is obj, getattr(module, c + suffix) is obj,
              getattr(module, py + suffix) is not obj)
for pool in ("ThreadPoolExecutor", "ProcessPoolExecutor", "InterpreterPoolExecutor"):
    print(pool, type(vars(cf)[pool]).__name__)


def never() -> None:
    print("ran")


warnings.simplefilter("always", ResourceWarning)
loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
try:
    selector = vars(loop)["_selector"]
    reader = vars(loop)["_ssock"]
    writer = vars(loop)["_csock"]
    print(type(loop).__name__, type(selector).__name__, type(reader).__name__, type(writer).__name__)
    fds: tuple[int, int, int] = selector.fileno(), reader.fileno(), writer.fileno()
    print(len(set(fds)), reader.getblocking(), writer.getblocking())
    print(loop.is_running(), loop.is_closed(), loop.get_debug(), type(loop.time()).__name__)
    handle: asyncio.Handle = loop.call_soon(never)
    print(type(handle).__name__, handle.cancelled())
    handle.cancel()
    print(handle.cancelled())
finally:
    loop.close()
loop.close()
print(loop.is_running(), loop.is_closed())
for fd in fds:
    try:
        os.fstat(fd)
        print("open")
    except OSError as error:
        print("closed", error.errno == errno.EBADF)
