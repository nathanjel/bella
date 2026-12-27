# clause: C-7-138
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/tasks.py, timeouts.py, taskgroups.py
"""Deferred tasks, ordered completion and cancellation ownership."""
import asyncio


def linked(f: asyncio.Future[int]) -> bool:
    edges: frozenset[object] | None = object.__getattribute__(f, "_asyncio_awaited_by")
    return edges is not None and asyncio.current_task() in edges


async def gathers() -> None:
    loop = asyncio.get_running_loop()
    empty: asyncio.Future[list[int]] = asyncio.gather()
    a: asyncio.Future[int] = loop.create_future()
    b: asyncio.Future[int] = loop.create_future()
    b.set_result(2)
    a.set_result(1)
    ready = asyncio.gather(*[a, b, a])
    print("ready", empty.done(), await empty, ready.done(), await ready, linked(a))
    for mode in ("reverse", "error", "child", "outer", "collect"):
        left: asyncio.Future[int] = loop.create_future()
        right: asyncio.Future[int] = loop.create_future()
        err = KeyError()
        g = asyncio.gather(*[left, right, left], return_exceptions=mode in ("collect", "outer"))
        print(mode, g.done(), linked(left), linked(right))
        if mode == "reverse":
            right.set_result(4)
            await asyncio.sleep(0)
            print("partial", g.done(), linked(left), linked(right))
            left.set_result(3)
        elif mode == "outer":
            print("cancel", g.cancel(), left.cancelled(), right.cancelled())
        elif mode == "child":
            right.cancel()
        else:
            right.set_exception(err)
            if mode == "collect":
                left.cancel()
        try:
            values = await g
            print("values", [v if isinstance(v, int) else type(v).__name__ for v in values],
                  values[1] is err)
        except (KeyError, asyncio.CancelledError) as exc:
            print("raised", type(exc).__name__, exc is err, g.cancelled(), g.cancel())
        print("after", left.done(), right.cancelled(), linked(left), linked(right))
        if not left.done():
            left.set_result(5)
            print("survived", await left)
            await asyncio.sleep(0)


async def selection() -> None:
    loop = asyncio.get_running_loop()
    a: asyncio.Future[int] = loop.create_future()
    b: asyncio.Future[int] = loop.create_future()
    outer = asyncio.shield(a)
    print("shield", linked(a), outer.cancel())
    try:
        await outer
    except asyncio.CancelledError:
        await asyncio.sleep(0)
        print("protected", outer.cancelled(), a.cancelled(), linked(a))
    loop.call_soon(b.set_result, 2)
    done, pending = await asyncio.wait([a, b], return_when=asyncio.FIRST_COMPLETED)
    print("wait", done == {b}, pending == {a}, linked(a), linked(b))
    async for f in asyncio.as_completed([a, b, b]):
        print("completed", f is b, await f)
        if f is b:
            a.set_result(1)
    print("shortcut", asyncio.shield(a) is a)


async def step() -> int:
    print("step")
    await asyncio.sleep(0)
    return 17


async def recover(started: asyncio.Event, finish: asyncio.Event) -> int:
    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        started.set()
        await finish.wait()
        return 23
    raise AssertionError


async def waits() -> None:
    print("none", await asyncio.wait_for(step(), None))
    for delay in (0, -1):
        ready = asyncio.create_task(step())
        await ready
        print("done", delay, await asyncio.wait_for(ready, delay))
        cold = asyncio.create_task(step())
        try:
            await asyncio.wait_for(cold, delay)
        except TimeoutError as exc:
            print("cold", delay, cold.cancelled(), cold.cancelling(),
                  type(exc.__cause__).__name__, exc.__cause__ is exc.__context__)
    for interrupt in (False, True):
        started = asyncio.Event()
        finish = asyncio.Event()
        child = asyncio.create_task(recover(started, finish))
        drain = asyncio.create_task(asyncio.wait_for(child, 0))
        await started.wait()
        print("draining", interrupt, drain.done(), child.cancelling())
        if interrupt:
            drain.cancel()
        else:
            finish.set()
        try:
            print("suppressed", await drain)
        except asyncio.CancelledError as cancelled:
            print("interrupted", drain.cancelled(), drain.cancelling(), child.done(),
                  cancelled.__cause__ is None, cancelled.__context__ is None)
        finish.set()
        print("recovered", await child, child.cancelled(), child.cancelling())


async def deadline(mode: str) -> None:
    me = asyncio.current_task()
    assert me is not None
    outer = asyncio.timeout(0 if mode in ("nested", "outside", "immediate") else None)
    inner = asyncio.timeout(0 if mode == "nested" else None)
    seen: list[BaseException] = []
    try:
        async with outer, inner:
            if mode == "reschedule":
                outer.reschedule(asyncio.get_running_loop().time() - 1)
            if mode == "outside":
                asyncio.get_running_loop().call_soon(me.cancel, "outside")
            try:
                await asyncio.sleep(0)
            except asyncio.CancelledError as cancel:
                seen.append(cancel)
                print("inside", mode, outer.expired(), inner.expired(), me.cancelling())
                raise
    except (TimeoutError, asyncio.CancelledError) as exc:
        print("exit", type(exc).__name__, exc is seen[0], exc.__cause__ is seen[0],
              exc.__context__ is seen[0], exc.__cause__ is exc.__context__)
        if isinstance(exc, asyncio.CancelledError):
            raise
    finally:
        print(mode, outer.expired(), inner.expired(), me.cancelling(), me.cancelled())


async def sibling() -> None:
    try:
        await asyncio.Event().wait()
    finally:
        await asyncio.sleep(0)
        print("clean")


async def fail(error: Exception) -> None:
    raise error


async def pair() -> None:
    async with asyncio.TaskGroup() as group:
        group.create_task(fail(ValueError()))
        group.create_task(fail(KeyError()))


def members(group: BaseExceptionGroup[BaseException]) -> list[str]:
    return [type(e).__name__ for e in group.exceptions]


async def groups() -> None:
    me = asyncio.current_task()
    assert me is not None
    async with asyncio.TaskGroup() as good:
        task = good.create_task(step())
        print("entry", task.done(), linked(task))
    print("success", task.result(), linked(task), me.cancelling())
    for mode in ("before", "during", "body", "children", "nested", "outside"):
        group = asyncio.TaskGroup()
        if mode == "before":
            group.cancel()
        try:
            async with group:
                print("group", mode, me.cancelling())
                if mode == "before":
                    await asyncio.sleep(0)
                group.create_task(sibling())
                await asyncio.sleep(0)
                if mode == "during":
                    group.cancel()
                    group.cancel()
                elif mode == "body":
                    raise ArithmeticError
                elif mode == "nested":
                    group.create_task(pair())
                else:
                    group.create_task(fail(ValueError()))
                    group.create_task(fail(KeyError()))
                    if mode == "outside":
                        asyncio.get_running_loop().call_soon(me.cancel, "outside")
                await asyncio.Event().wait()
        except BaseExceptionGroup as exc:
            print("errors", type(exc).__name__, members(exc), me.cancelling(),
                  exc.__cause__ is None, type(exc.__context__).__name__, exc.__suppress_context__)
            first = exc.exceptions[0]
            if isinstance(first, BaseExceptionGroup):
                print("nested", members(first))
        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            print("redelivered", me.cancelling(), me.uncancel())
        print("left", mode, me.cancelling(), me.cancelled())
    try:
        await pair()
    except* KeyError as keys:
        print("keys", members(keys))
    except* ValueError as values:
        print("values", members(values))
    print("split", me.cancelling())


async def main() -> None:
    await gathers()
    await selection()
    await waits()
    for mode in ("disabled", "immediate", "reschedule", "nested", "outside"):
        timeout_task = asyncio.create_task(deadline(mode))
        try:
            await timeout_task
        except asyncio.CancelledError:
            print("external", timeout_task.cancelled(), timeout_task.cancelling())
    await groups()
    print("remaining", len(asyncio.all_tasks()) - 1)


asyncio.run(main())
