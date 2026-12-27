# clause: C-7-134
# spec: section 7 (Concurrency)
# status: P1
# source: Modules/_asynciomodule.c, Lib/asyncio/tasks.py
"""Task scheduling, suspension and wakeup."""
import asyncio
import contextvars
import types
from collections.abc import Generator



def field(task: object, key: str) -> object:
    return getattr(task, key)


loop = asyncio.new_event_loop()
other = asyncio.new_event_loop()
tag = contextvars.ContextVar("tag", default="default")
gate: asyncio.Future[int] = loop.create_future()
finished: asyncio.Future[int] = loop.create_future()
finished.set_result(2)


def observe(label: str) -> None:
    current = asyncio.current_task(loop)
    print(label, current.get_name() if current else None, len(asyncio.all_tasks(loop)), tag.get())


async def nested(i: int) -> int:
    return i + await finished


async def work(i: int) -> int:
    observe("start")
    tag.set(str(i))
    await asyncio.sleep(0)
    observe("wait")
    value = await gate
    observe("end")
    return value + await nested(i)


tasks: list[asyncio.Task[int]] = []
for i in range(10):
    tag.set("copy" + str(i))
    c = work(i)
    t = loop.create_task(c)
    print(type(t) is asyncio.Task, t.get_name(), t.get_coro() is c, t.done())
    t.set_name("worker" + str(i))
    tasks.append(t)
observe("scheduled")


async def join() -> int:
    observe("join")
    await asyncio.sleep(0)
    print("waiting", all(field(w, "_fut_waiter") is gate for w in tasks),
          field(gate, "_asyncio_awaited_by") == set(tasks))
    loop.call_soon(gate.set_result, 40)
    first = await tasks[0]
    observe("joined")
    print("edges", field(gate, "_asyncio_awaited_by") == frozenset())
    return first + await tasks[-1]


ctx = contextvars.copy_context()
tag.set("outer")
parent = loop.create_task(join(), name="joiner", context=ctx)
print(parent.get_context() is ctx, loop.run_until_complete(parent))
observe("outside")


async def fail() -> int:
    try:
        raise LookupError
    except LookupError:
        raise ValueError from ArithmeticError()


async def catch() -> None:
    failed = loop.create_task(fail())
    try:
        await failed
    except ValueError as exc:
        print("chain", failed.exception() is exc, type(exc.__context__).__name__,
              type(exc.__cause__).__name__, exc.__suppress_context__)


# Error formatting asks for the task's repr. Keep these rows independent
# of the coroutine frame used by the default implementation.
class Named(asyncio.Task[None]):
    def __repr__(self) -> str:
        return "named"


@types.coroutine
def pause(value: object) -> Generator[object]:
    yield value


async def errors() -> None:
    observe("errors")
    await pause(None)
    me = asyncio.current_task()
    assert me is not None
    try:
        await me
    except RuntimeError as err:
        print("self", type(err).__name__, me is asyncio.current_task())
    foreign: asyncio.Future[int] = other.create_future()
    try:
        await foreign
    except RuntimeError as err:
        print("loop", type(err).__name__, foreign.done())
    for item in (17, gate, (x for x in range(1))):
        try:
            await pause(item)
        except RuntimeError as err:
            print("yield", type(item).__name__, type(err).__name__)
    observe("resumed")


loop.run_until_complete(catch())
loop.run_until_complete(Named(errors(), loop=loop, name="errors"))
loop.close()
other.close()


async def main() -> None:
    await asyncio.sleep(0)
    print("gather", await asyncio.gather(asyncio.sleep(0, 3), asyncio.sleep(0, 5)))


asyncio.run(main())
