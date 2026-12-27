# clause: C-7-137
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/runners.py, tasks.py, base_events.py, events.py
"""One thread, deferred tasks, real event loops."""
import asyncio
import contextvars
import os
import sys

hooks = sys.get_asyncgen_hooks()
errors: list[str] = []
made: list[asyncio.AbstractEventLoop] = []
value = contextvars.ContextVar("value", default="empty")


def handler(loop: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
    errors.append(str(context["message"]))


def factory() -> asyncio.AbstractEventLoop:
    loop = asyncio.new_event_loop()
    made.append(loop)
    loop.set_exception_handler(handler)
    return loop


def outside() -> None:
    try:
        asyncio.get_running_loop()
    except RuntimeError as err:
        print("outside", type(err).__name__, sys.get_asyncgen_hooks() == hooks)


def state(loop: asyncio.AbstractEventLoop) -> None:
    print("loop", loop.is_running(), loop.is_closed(), loop.get_debug(),
          vars(loop)["_default_executor"] is None)


async def identify() -> asyncio.AbstractEventLoop:
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(handler)
    state(loop)
    active = sys.get_asyncgen_hooks()
    print("hooks", active.firstiter is not None, active.finalizer is not None)
    return loop


def observe() -> None:
    print("callback", value.get(), asyncio.current_task() is None)
    value.set("callback")


async def change(label: str) -> str:
    loop = asyncio.get_running_loop()
    print("enter", label, value.get())
    value.set(label)
    loop.call_soon(observe)
    value.set(label + "-saved")
    await asyncio.sleep(0)
    return value.get()


async def sleeper(started: asyncio.Event) -> None:
    started.set()
    try:
        await asyncio.sleep(3600)
    except asyncio.CancelledError:
        print("cancelling")
        await asyncio.sleep(0)
        print("drained")
        raise


async def launch() -> asyncio.Task[None]:
    started = asyncio.Event()
    work = asyncio.create_task(sleeper(started))
    await started.wait()
    return work


async def turns(runner: asyncio.Runner) -> asyncio.Task[None]:
    loop = asyncio.get_running_loop()
    for nested in (asyncio.run, runner.run):
        coro = asyncio.sleep(0)
        try:
            nested(coro)
        except RuntimeError as err:
            print("nested", type(err).__name__)
        finally:
            coro.close()

    trace: list[str] = []

    def first() -> None:
        trace.append("first")
        loop.call_soon(trace.append, "next")

    for delay in (0, -1):
        trace.clear()
        loop.call_soon(first)
        loop.call_soon(trace.append, "second")
        trace.append(await asyncio.sleep(delay, "awake"))
        loop.call_soon(trace.append, "last")
        await asyncio.sleep(0)
        print("ready", delay, trace)

    timer = loop.call_later(0, trace.append, "cancelled")
    timer.cancel()
    print("positive", await asyncio.sleep(0.001, "result"), timer.cancelled(), "cancelled" in trace)
    try:
        await asyncio.sleep(float("nan"))
    except ValueError as err:
        print("nan", type(err).__name__)

    child = await launch()
    print("cancel", child.cancel())
    try:
        await child
    except asyncio.CancelledError as exc:
        print("child", type(exc).__name__, child.done(), child.cancelled())
    return await launch()


fds = sorted(os.listdir("/proc/self/fd"))
outside()
one = asyncio.run(identify())
state(one)
outside()
two = asyncio.run(identify(), loop_factory=factory, debug=False)
print("factory", one is two, two is made[0])
state(two)
outside()

for custom in (False, True):
    value.set("initial")
    with asyncio.Runner(loop_factory=factory, debug=False) if custom else asyncio.Runner() as runner:
        owner = runner.get_loop()
        owner.set_exception_handler(handler)
        print("runner", custom, len(made), owner is made[-1])
        state(owner)
        owner.set_debug(True)
        print("idle", owner.get_debug())
        owner.set_debug(False)
        print("same", runner.run(identify()) is owner)
        outside()
        value.set("outer")
        supplied = contextvars.copy_context()
        print("return", runner.run(change("first")))
        print("return", runner.run(change("explicit"), context=supplied))
        print("return", runner.run(change("again")))
        print("contexts", value.get(), supplied.run(value.get))
        pending = runner.run(turns(runner))
        print("outstanding", pending.done(), len(asyncio.all_tasks(owner)))
        outside()
    runner.close()
    print("shutdown", pending.done(), pending.cancelled(), len(asyncio.all_tasks(owner)))
    state(owner)
    outside()
print("errors", errors, "fds restored", sorted(os.listdir("/proc/self/fd")) == fds)
