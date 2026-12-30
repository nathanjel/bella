"""A212. A broken await must change the pinned transcript, even if shutdown succeeds."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ECHO = ROOT / "targets/drivers/async_tricky_echo.py"
QUEUES = ROOT / "conformance/cases/C-7-139_asyncio_queues_locks.py"


def _run(source: Path, patch: str = "") -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp, source.name)
        text = source.read_text(encoding="utf-8")
        if source == QUEUES:
            # Run C-7-139 through the last put observation. With full() broken
            # the cancelled put already succeeded, so the subsequent three
            # acknowledgements would leave a fourth job and hang join().
            prefix, marker, _ = text.partition("    for _ in range(3):\n        bounded.task_done()")
            assert marker
            text = prefix + "\nasyncio.run(queues())\n"
        program.write_text(text.replace("import asyncio\n", "import asyncio\n" + patch + "\n", 1), encoding="utf-8")
        args = ["data/echo.txt"] if source == ECHO else []
        run = subprocess.run([sys.executable, "-P", "-s", program, *args], cwd=ROOT / "targets",
                             env={**os.environ, "PYTHONHASHSEED": "0"}, timeout=30, capture_output=True, text=True)
        assert run.returncode == 0 and not run.stderr, run.stderr
        return run.stdout.splitlines()


def _echo_difference(patch: str, expected: str, changed: str) -> None:
    real = _run(ECHO)
    mutant = _run(ECHO, patch)
    assert expected in real
    assert mutant == [changed if line == expected else line for line in real]


def test_drain_waits_for_peer_and_low_watermark() -> None:
    _echo_difference("""
async def instant(writer): pass
asyncio.StreamWriter.drain = instant
""", "paused=True waiting=True peer_read=True low=True", "paused=True waiting=False peer_read=False low=False")


def test_wait_closed_releases_socket_before_return() -> None:
    _echo_difference("""
async def instant(writer): pass
asyncio.StreamWriter.wait_closed = instant
""", "streams_closed=True", "streams_closed=False")


def test_dropped_late_handler_exceptions_are_counted() -> None:
    # A212-06 row 9. Both handlers fail after closing. Suppress propagation
    # while keeping TaskGroup's normal accounting for the two completed tasks.
    _echo_difference("""
create = asyncio.TaskGroup.create_task
def late(group, coro, **kwargs):
    if coro.__qualname__ != "Echo.serve":
        return create(group, coro, **kwargs)
    async def fail():
        await coro
        raise ArithmeticError("late")
    return create(group, fail(), **kwargs)
asyncio.TaskGroup.create_task = late

done = asyncio.TaskGroup._on_task_done
def lost(group, task):
    if task.cancelled() or task.exception() is None:
        return done(group, task)
    group._tasks.discard(task)
    asyncio.futures.future_discard_from_awaited_by(task, group._parent_task)
    waiter = group._on_completed_fut
    if waiter is not None and not waiter.done() and not group._tasks:
        waiter.set_result(True)
asyncio.TaskGroup._on_task_done = lost
""", "handler_errors=0", "handler_errors=2")


def test_join_still_waits_after_last_get() -> None:
    real = _run(QUEUES)
    mutant = _run(QUEUES, """
async def instant(queue): pass
asyncio.Queue.join = instant
""")
    assert real[1:3] == ["in flight True False", "joined True ValueError"]
    assert mutant[1] == "in flight True True"


def test_full_queue_blocks_putters_until_get() -> None:
    real = _run(QUEUES)
    mutant = _run(QUEUES, "asyncio.Queue.full = lambda queue: False")
    assert real[9:13] == ["full True [False, False, False] 10", "cancelled True", "put 1 False 12", "put 1 True 13"]
    assert mutant[9] == "full False [True, True, True] 10"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
