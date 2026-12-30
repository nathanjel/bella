#!/usr/bin/env python3
"""Total a batch of orders from a JSON lines file.

Each item is a price in cents. Workers can finish out of order, but the caller
needs one reply per input line, including a diagnostic for invalid JSON.
"""
from __future__ import annotations

import asyncio
import gc
import json
import os
import sys
import warnings
from collections.abc import Coroutine
from contextvars import Context, ContextVar
from pathlib import Path
from typing import Never

WORKERS = 3
CAPACITY = 2
request = ContextVar("request", default=0)


def reply(**fields: object) -> dict[str, object]:
    return {"line": request.get(), **fields}


async def total(order: str, items: list[int]) -> dict[str, object]:
    cents = 0
    for price in items:
        # Yield between items so a large order needn't delay shorter ones.
        await asyncio.sleep(0)
        cents += price
    return reply(order=order, cents=cents)


async def handle(line: str) -> dict[str, object]:
    try:
        row = json.loads(line)
    except json.JSONDecodeError as error:
        return reply(error="invalid JSON", column=error.colno)
    return await total(row["order"], row["items"])


async def produce(lines: list[str], inbox: asyncio.Queue[tuple[int, str] | None]) -> bool:
    waited = False
    for number, line in enumerate(lines, 1):
        if inbox.full():
            waited = True
        await inbox.put((number, line))
    for _ in range(WORKERS):
        await inbox.put(None)
    await inbox.join()
    return waited


async def worker(
    inbox: asyncio.Queue[tuple[int, str] | None],
    outbox: asyncio.Queue[tuple[int, dict[str, object]]],
) -> int:
    handled = 0
    while True:
        job = await inbox.get()
        try:
            if job is None:
                return handled
            number, line = job
            token = request.set(number)
            try:
                result = await handle(line)
            finally:
                request.reset(token)
            assert request.get() == 0
            await outbox.put((number, result))
            handled += 1
        finally:
            inbox.task_done()


async def collect(count: int, outbox: asyncio.Queue[tuple[int, dict[str, object]]]) -> int:
    pending: dict[int, dict[str, object]] = {}
    next_line = 1
    errors = 0
    for _ in range(count):
        number, result = await outbox.get()
        pending[number] = result
        outbox.task_done()
        while next_line in pending:
            row = pending.pop(next_line)
            if "error" in row:
                errors += 1
            print(json.dumps(row, sort_keys=True))
            next_line += 1
    assert next_line == count + 1
    return errors


async def process(lines: list[str]) -> None:
    inbox: asyncio.Queue[tuple[int, str] | None] = asyncio.Queue(CAPACITY)
    outbox: asyncio.Queue[tuple[int, dict[str, object]]] = asyncio.Queue(CAPACITY)
    workers: list[asyncio.Task[int]] = []
    async with asyncio.TaskGroup() as group:
        producer = group.create_task(produce(lines, inbox))
        for _ in range(WORKERS):
            workers.append(group.create_task(worker(inbox, outbox)))
        collector = group.create_task(collect(len(lines), outbox))
    await outbox.join()
    counts = [task.result() for task in workers]
    active = sum(1 for count in counts if count)
    print(f"handled={sum(counts)} errors={collector.result()} workers={active} waited={producer.result()}")


class OrderLoop(asyncio.EventLoop):
    """Account for the runner's own tasks too, including shutdown."""

    def __init__(self) -> None:
        super().__init__()
        self.tasks: list[asyncio.Task[object]] = []
        self.executor_calls = 0
        self.set_task_factory(self.track)

    def track[T](
        self, loop: asyncio.AbstractEventLoop, coro: Coroutine[object, object, T],
        *, context: Context | None = None, name: str | None = None,
    ) -> asyncio.Task[T]:
        task = asyncio.Task(coro, loop=loop, context=context, name=name)
        self.tasks.append(task)
        return task

    def run_in_executor(self, executor: object, func: object, *args: object) -> Never:
        self.executor_calls += 1
        raise RuntimeError("orders must run on the event loop")

    def report(self) -> None:
        finished = sum(1 for task in self.tasks if task.done())
        cancelled = sum(1 for task in self.tasks if task.cancelled())
        pending = len(asyncio.all_tasks(self))
        print(f"done={finished}/{len(self.tasks)} cancelled={cancelled} pending={pending}")
        ready = len(vars(self)["_ready"])
        scheduled = len(vars(self)["_scheduled"])
        print(f"closed={self.is_closed()} ready={ready} scheduled={scheduled} executor={self.executor_calls}")
        self.tasks.clear()


def run(path: str) -> None:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    loop = OrderLoop()
    with asyncio.Runner(loop_factory=lambda: loop) as runner:
        runner.run(process(lines))
    loop.report()


def main(path: str) -> int:
    unraisable = 0

    def count_error(event: object) -> None:
        nonlocal unraisable
        unraisable += 1

    before = len(os.listdir("/proc/self/fd"))
    previous = sys.unraisablehook
    sys.unraisablehook = count_error
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            run(path)
            gc.collect()
    finally:
        sys.unraisablehook = previous
    delta = len(os.listdir("/proc/self/fd")) - before
    print(f"fd_delta={delta} unraisable={unraisable} warnings={len(seen)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
