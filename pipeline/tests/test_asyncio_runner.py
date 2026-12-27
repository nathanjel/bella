"""C-7-137. Runner, cancellation at turn boundaries and the debug/frame boundary."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("asyncio_runner")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.fixture(autouse=True)
def normal_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONASYNCIODEBUG", raising=False)
    monkeypatch.delenv("PYTHONDEVMODE", raising=False)


def build_fixture(tmp_path: Path, name: str) -> tuple[str, str]:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    return str(program), str(build(program, "prog.py", notes=False))


def compare(tmp_path: Path, name: str, *rows: str) -> None:
    program, binary = build_fixture(tmp_path, name)
    for row in rows or ("",):
        args = (row,) if row else ()
        want = run(sys.executable, "-P", "-s", program, *args)
        assert want[0] == 0 and want[1] and not want[2], (name, row, want)
        assert run(binary, *args) == want, (name, row)


@pytest.mark.parametrize("name", ["states", "contexts", "timers"])
def test_runner(tmp_path: Path, name: str) -> None:
    compare(tmp_path, name)


def test_sigint(tmp_path: Path) -> None:
    # Each row gets its own pair of processes and signals only itself.
    compare(tmp_path, "signals", "cancel", "preinstalled", "suppress", "second", "replace")


# test_asyncio_task holds direct eager start/registration and Task repr,
# get_stack and print_stack. test_shims holds Runner(debug=True) via unittest.
FRAME = "sys._getframe (a frame object: frame introspection, E-02)"
CORO = "coroutine.cr_frame (E-02)"
STOPS = {
    # events.py:51-52, including set_debug on a running loop
    # (base_events.py:2098) and the self-pipe (selector_events.py:125).
    "debug": FRAME,
    "live": FRAME,
    "ambient": FRAME,
    "origin": FRAME,  # format_helpers.py:75
    "slow": CORO,  # base_events.py:2069 -> _format_handle:77 -> coroutines.py:101
    "eager": "_asyncio.Task eager_start=True",  # tasks.py:1062-64
    "graph": CORO,  # graph.py:61
    "current": FRAME,  # graph.py:155
    # base_events.py:1896 formats a Task under either key via base_tasks.py:22.
    "task": CORO,
    "future": CORO,
}


def test_runner_stops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program, binary = build_fixture(tmp_path, "stops")
    # A bare Future has no coroutine to format. The same key holding
    # a Task (e.g. an unretrieved Task exception) needs its cr_frame.
    plain = run(sys.executable, "-P", "-s", program, "plain")
    assert plain[0] == 0 and plain[1] == "start\nend\n" and "future: <Future pending>" in plain[2]
    assert run(binary, "plain") == plain
    for mode, stop in STOPS.items():
        with monkeypatch.context() as env:
            if mode == "ambient":
                env.setenv("PYTHONASYNCIODEBUG", "1")
            status, out, err = run(sys.executable, "-P", "-s", program, mode)
            assert (status, out) == (0, "start\nend\n"), (mode, err)
            if mode in ("task", "future"):
                assert err.startswith(f"diagnostic\n{mode}: <Task "), err
            elif mode == "slow":
                assert err.startswith("Executing <Task "), err
            else:
                assert not err, (mode, err)
            assert run(binary, mode) == (70, "start\n", f"bella: not implemented: {stop}\n"), mode
