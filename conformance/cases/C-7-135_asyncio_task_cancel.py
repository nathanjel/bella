# clause: C-7-135
# spec: section 7 (Concurrency)
# status: P1
# source: Modules/_asynciomodule.c, Lib/asyncio/tasks.py
"""Cancellation requests, waiter propagation and finalization."""
import asyncio
import gc
import weakref

cycle_attr = "cycle"
pending_flag = "_log_destroy_pending"


def field(task: object, key: str) -> object:
    return getattr(task, key)


loop = asyncio.new_event_loop()


class Child(asyncio.Task[int]):
    pass


class Refuse(asyncio.Future[int]):
    def cancel(self, msg: object = None) -> bool:
        print("refuse", msg)
        if msg == "fail":
            raise ValueError
        return False


async def wait(f: asyncio.Future[int], mode: str) -> int:
    try:
        return await f
    except asyncio.CancelledError as exc:
        print("caught", mode, exc.args)
        if mode == "continue":
            await asyncio.sleep(0)
            return 9
        if mode == "replace":
            raise KeyError from exc
        raise


def finish(t: asyncio.Task[int]) -> None:
    try:
        print("return", loop.run_until_complete(t))
    except (asyncio.CancelledError, KeyError) as err:
        print("raise", type(err).__name__, err.args, type(err.__cause__).__name__)
    print("done", t.done(), t.cancelled(), t.cancelling(), t.cancel(), field(t, "_must_cancel"))


def turn() -> None:
    loop.call_soon(loop.stop)
    loop.run_forever()


ready: asyncio.Future[int] = loop.create_future()
ready.set_result(3)
for n in range(3):
    task = Child(wait(ready, "early"), loop=loop)
    print("early", task.cancel(), task.cancel(msg="twice"), task.cancelling())
    for _j in range(n):
        print("undo", task.uncancel(), field(task, "_must_cancel"))
    finish(task)

for action in ("continue", "replace", "propagate", "twice", "child", "fail", "no"):
    f: asyncio.Future[int] = Refuse(loop=loop) if action in ("fail", "no") else loop.create_future()
    waiter = loop.create_task(wait(f, "inner")) if action == "child" else f
    outer = loop.create_task(wait(waiter, action))
    turn()
    print(action, field(outer, "_fut_waiter") is waiter)
    try:
        print("cancel", outer.cancel(action), f.cancelled())
        if action == "twice":
            print("again", outer.cancel("second"))
    except ValueError as err:
        print("failed", type(err).__name__)
    print("requests", outer.cancelling(), field(outer, "_must_cancel"))
    if not f.done():
        f.set_result(4)
    finish(outer)


async def last() -> int:
    me = asyncio.current_task()
    assert me is not None
    print("last", me.cancel("last"), field(me, "_must_cancel"))
    return 7


finish(loop.create_task(last()))


def report(owner: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
    print("handler", owner is loop, sorted(context), context["message"])


loop.set_exception_handler(report)


def drop(log: bool, cycle: bool) -> weakref.ReferenceType[asyncio.Task[int]]:
    pending: asyncio.Future[int] = loop.create_future()
    t = loop.create_task(wait(pending, "lost"))
    setattr(t, pending_flag, log)
    ref = weakref.ref(t)
    turn()
    if cycle:
        setattr(t, cycle_attr, t)
    return ref


for enabled, circular in ((True, False), (False, False), (True, True)):
    lost = drop(enabled, circular)
    gc.collect()
    print("lost", enabled, circular, lost() is None, len(asyncio.all_tasks(loop)))
loop.close()
