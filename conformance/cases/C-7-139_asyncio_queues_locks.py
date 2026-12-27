# clause: C-7-139
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/queues.py, locks.py, mixins.py
"""Queue accounting and transfer of wakeups between waiting tasks."""
import asyncio


async def cancelled(task: asyncio.Task[object]) -> None:
    try:
        await task
    except asyncio.CancelledError:
        print("cancelled", task.cancelled())


async def queues() -> None:
    queues: list[asyncio.Queue[int]] = [
        asyncio.Queue(), asyncio.LifoQueue(), asyncio.PriorityQueue()
    ]
    for q in queues:
        for i in (3, 1, 4, 2):
            await q.put(i)
        print(type(q).__name__, q.qsize(), [await q.get() for _ in range(4)])
        joined = asyncio.create_task(q.join())
        await asyncio.sleep(0)
        for _ in range(3):
            q.task_done()
        await asyncio.sleep(0)
        print("in flight", q.empty(), joined.done())
        q.task_done()
        await joined
        try:
            q.task_done()
        except ValueError as exc:
            print("joined", joined.done(), type(exc).__name__)

    bounded: asyncio.Queue[int] = asyncio.Queue(1)
    bounded.put_nowait(10)
    putters = [asyncio.create_task(bounded.put(i)) for i in (11, 12, 13)]
    await asyncio.sleep(0)
    print("full", bounded.full(), [t.done() for t in putters], bounded.get_nowait())
    putters[0].cancel()
    await cancelled(putters[0])
    for put in putters[1:]:
        await put
        print("put", bounded.qsize(), putters[-1].done(), await bounded.get())
    for _ in range(3):
        bounded.task_done()
    await bounded.join()

    getters = [asyncio.create_task(bounded.get()) for _ in range(3)]
    await asyncio.sleep(0)
    bounded.put_nowait(21)
    getters[0].cancel()
    await cancelled(getters[0])
    print("get", await getters[1], getters[2].done())
    await bounded.put(22)
    print("get", await getters[2], bounded.empty())
    bounded.task_done()
    bounded.task_done()
    await bounded.join()


async def shutdown(immediate: bool, active: bool) -> None:
    q: asyncio.Queue[int] = asyncio.Queue(2)
    empty: asyncio.Queue[int] = asyncio.Queue()
    if active:
        q.put_nowait(0)
        print("taken", q.get_nowait())
    q.put_nowait(1)
    q.put_nowait(2)
    getter = asyncio.create_task(empty.get())
    putter = asyncio.create_task(q.put(3))
    joined = asyncio.create_task(q.join())
    await asyncio.sleep(0)
    print("blocked", immediate, active, getter.done(), putter.done(), joined.done())
    empty.shutdown(immediate)
    q.shutdown(immediate)
    rows = await asyncio.gather(*[getter, putter], return_exceptions=True)
    print("shutdown", [type(row).__name__ for row in rows], q.qsize(), joined.done())
    while not q.empty():
        print("drain", q.get_nowait())
        q.task_done()
    try:
        q.get_nowait()
    except asyncio.QueueShutDown as exc:
        print("get", type(exc).__name__)
    try:
        q.put_nowait(4)
    except asyncio.QueueShutDown as exc:
        print("put", type(exc).__name__)
    await asyncio.sleep(0)
    print("removed", q.empty(), joined.done())
    if active:
        q.task_done()
    await joined
    print("finished", joined.done())


async def events() -> None:
    event = asyncio.Event()
    a = asyncio.create_task(event.wait())
    b = asyncio.create_task(event.wait())
    await asyncio.sleep(0)
    event.set()
    print("set", event.is_set(), a.done(), await event.wait())
    event.clear()
    a.cancel()
    await cancelled(a)
    c = asyncio.create_task(event.wait())
    await asyncio.sleep(0)
    print("clear", event.is_set(), await b, c.done())
    event.set()
    print("again", await c)


async def contend(lock: asyncio.Lock | asyncio.Semaphore, i: int, trace: list[int]) -> None:
    async with lock:
        trace.append(i)
        await asyncio.sleep(0)


async def handoff(lock: asyncio.Lock | asyncio.Semaphore, interrupt: bool) -> None:
    trace: list[int] = []
    await lock.acquire()
    tasks = [asyncio.create_task(contend(lock, i, trace)) for i in range(3)]
    await asyncio.sleep(0)
    lock.release()
    print(type(lock).__name__, interrupt, lock.locked(), trace)
    if interrupt:
        tasks[0].cancel()
    tasks.append(asyncio.create_task(contend(lock, 3, trace)))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    print("handoff", trace, lock.locked(), [type(r).__name__ for r in results])


async def notified(cond: asyncio.Condition, i: int) -> None:
    async with cond:
        try:
            print("notified", i, await cond.wait(), cond.locked())
        except asyncio.CancelledError as exc:
            print("reacquired", i, cond.locked(), exc.args)
            raise


async def conditions() -> None:
    for stage in ("selected", "reacquiring"):
        cond = asyncio.Condition()
        first = asyncio.create_task(notified(cond, 1))
        second = asyncio.create_task(notified(cond, 2))
        await asyncio.sleep(0)
        async with cond:
            cond.notify()
            if stage == "reacquiring":
                await asyncio.sleep(0)
            first.cancel(stage)
            await asyncio.sleep(0)
            first.cancel("again")
            await asyncio.sleep(0)
            print(stage, first.done(), second.done(), first.cancelling())
        await cancelled(first)
        await second
        print("released", cond.locked())


async def barriers() -> None:
    barrier = asyncio.Barrier(3)
    a = asyncio.create_task(barrier.wait())
    b = asyncio.create_task(barrier.wait())
    await asyncio.sleep(0)
    print("waiting", barrier.parties, barrier.n_waiting)
    b.cancel()
    await cancelled(b)
    print("remaining", barrier.n_waiting, barrier.broken)
    print("replace", await asyncio.gather(*[a, barrier.wait(), barrier.wait()]))
    for reset in (True, False):
        tasks = [asyncio.create_task(barrier.wait()) for _ in range(2)]
        await asyncio.sleep(0)
        if reset:
            await barrier.reset()
        else:
            await barrier.abort()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        print("reset" if reset else "abort", barrier.broken, barrier.n_waiting,
              [type(v).__name__ for v in results])
        if not reset:
            try:
                await barrier.wait()
            except asyncio.BrokenBarrierError as exc:
                print("broken", type(exc).__name__)
            await barrier.reset()
        print("reuse", barrier.broken, await asyncio.gather(*(barrier.wait() for _ in range(3))))


async def main(lock: asyncio.Lock) -> None:
    await queues()
    for immediate in (False, True):
        for active in (False, True):
            await shutdown(immediate, active)
    await events()
    for interrupt in (False, True):
        await handoff(lock, interrupt)
        await handoff(asyncio.Semaphore(1), interrupt)
    bounded = asyncio.BoundedSemaphore(1)
    try:
        bounded.release()
    except ValueError as exc:
        print("bounded", type(exc).__name__, bounded.locked())
    await conditions()
    await barriers()
    print("remaining", len(asyncio.all_tasks()) - 1)


async def another_loop(lock: asyncio.Lock) -> None:
    async with lock:
        try:
            await lock.acquire()
        except RuntimeError as exc:
            print("contended", type(exc).__name__, lock.locked())
    print("released", lock.locked())


shared = asyncio.Lock()
asyncio.run(main(shared))
asyncio.run(another_loop(shared))
