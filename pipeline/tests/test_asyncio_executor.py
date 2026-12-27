"""C-7-140. Observe submission through Thread.start, without performing DNS or starting workers."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run
from pipeline.tests.test_asyncio_runner import normal_startup as normal_startup

HERE = Path(__file__).with_name("asyncio_executor")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")
START = "bella: not implemented: creating a thread (the threads milestone, [P2+])\n"


def programs(tmp_path: Path, name: str) -> tuple[str, str]:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    return str(program), str(build(program, "prog.py", notes=False))


@pytest.mark.parametrize("name", ["bridges", "pool"])
def test_same_thread(tmp_path: Path, name: str) -> None:
    program, binary = programs(tmp_path, name)
    expected = run(sys.executable, "-P", "-s", program)
    assert expected[0] == 0 and expected[1] and not expected[2], expected
    assert run(binary) == expected


# base_events.py:889-903 checks the callable only in debug mode.
# threads.py:26, base_events.py:941/945 (even numeric), 986/1315 (readinto)
# and 1529 (_ensure_resolved) all submit through that same call.
# concurrent/futures/thread.py:215,237 starts _worker. Shutdown instead
# starts _do_shutdown at base_events.py:612. Both reach threading.py:1142.
ADDRESSES = "name service zone port convert"
RESOLVE = ADDRESSES + " family wild"
STARTS = {
    "run_in_executor": "default trace explicit coroutine noncallable",
    "to_thread": "valid coroutine noncallable",
    "shutdown_default_executor": "pool custom timeout closed",
    "getaddrinfo": RESOLVE + " numeric wrong proto badfamily",
    "getnameinfo": ADDRESSES + " numeric tuple flags wrong",
    "create_connection": RESOLVE + " local proto",
    "create_server": RESOLVE + " mixed blank",
    "create_datagram_endpoint": RESOLVE + " remote proto",
    "sock_connect": ADDRESSES,
    "sock_sendfile": "fallback",
    "sendfile": "fallback",
}
# Conversion of port catches TypeError and ValueError but not OverflowError.
# An invalid family passed to inet_pton can fail before getaddrinfo.
PRECHECK = {
    "run_in_executor": "executor retired",
    "to_thread": "missing",
    "getaddrinfo": "",
    "getnameinfo": "",
    "create_connection": "wrong overflow conflict nul badfamily",
    "create_server": "wrong overflow conflict nul badfamily",
    "create_datagram_endpoint": "wrong overflow short unix nul badfamily",
    "sock_connect": "wrong overflow short nul",
    "sock_sendfile": "text dgram count negative wrong offset type file seek disabled",
    "sendfile": "closing unsupported disabled file seek wrong negative",
}


def test_executor_boundary(tmp_path: Path) -> None:
    program, binary = programs(tmp_path, "matrix")
    for operation, shapes in STARTS.items():
        for shape in shapes.split():
            args = (operation, shape)
            status, out, err = run(sys.executable, "-P", "-s", program, *args, "reference")
            prefix, marker, tail = out.partition("reference boundary\n")
            # The reference raises at the marker. Its finally suites still
            # run, including protocol restoration in sendfile's fallback.
            assert status == 0 and not err and marker, (args, out, err)
            cleanup = "protocol Protocol\n" if operation == "sendfile" else ""
            cleanup += "unwound\n"
            if operation == "shutdown_default_executor" and shape == "custom":
                cleanup += "custom shutdown False\n"
            assert tail == cleanup, args
            assert run(binary, *args) == (70, prefix, START), args


def test_pre_pool_errors(tmp_path: Path) -> None:
    program, binary = programs(tmp_path, "matrix")
    for operation, shapes in PRECHECK.items():
        if operation != "to_thread":
            shapes += " missing closed"
        shapes += " shutdown"
        for shape in shapes.split():
            args = (operation, shape)
            expected = run(sys.executable, "-P", "-s", program, *args, "reference")
            assert expected[0] == 0 and "caught " in expected[1] and not expected[2], (args, expected)
            assert run(binary, *args) == expected, args


def test_uninstrumented_stops(tmp_path: Path) -> None:
    _, binary = programs(tmp_path, "stops")
    assert run(binary, "submit") == (70, "before\n", START)
    assert run(binary, "wait") == (
        70, "before\n",
        "bella: not implemented: _queue.SimpleQueue.get on an empty queue (the threads milestone, [P2+])\n",
    )
