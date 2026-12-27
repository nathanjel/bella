"""C-7-132. Exercise the accelerator directly and through the Python event loop."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("asyncio_running_loop")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


def _build(tmp_path: Path, name: str) -> tuple[str, str]:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    return str(program), binary


@pytest.mark.parametrize("name", ["clinic", "state", "registry", "exit", "loop"])
def test_running_loop(tmp_path: Path, name: str) -> None:
    program, binary = _build(tmp_path, name)
    rows = ("before", "callback", "later", "at", "raise", "early", "future", "native") if name == "loop" else ("sweep",)
    for row in rows:
        want = run(sys.executable, "-P", "-s", str(program), row)
        assert want[0] == 0 and want[1] and not want[2], want
        assert run(binary, row) == want, row


def test_release_order(tmp_path: Path) -> None:
    rows = ["policy", "add", "discard", "iterate", "effect", "_get_running_loop", "get_running_loop",
            "get_event_loop", "current_task", "future_add_to_awaited_by", "future_discard_from_awaited_by"]
    rows.extend(f"{registry}-{owner}" for registry in ("weak", "eager") for owner in ("owner", "fallback", "match"))
    rows.extend(f"{fn}-{owner}" for fn in ("_enter_task", "_leave_task", "_swap_current_task")
                for owner in ("wrong", "running"))
    program, binary = _build(tmp_path, "releases")
    for row in rows:
        want = run(sys.executable, "-P", "-s", program, row)
        assert want[0] == 0 and want[1] and not want[2], want
        assert run(binary, row) == want, row


def test_reentrant_exit(tmp_path: Path) -> None:
    rows = [f"{kind} {mode} {count}" for kind in ("loop", "task", "weak", "eager")
            for mode in ("plain", "cycle", "same", "chain") for count in (1, 2)]
    rows.extend(["loop-to-weak plain 1", "eager-to-weak plain 1"])
    program, binary = _build(tmp_path, "reenter")
    for row in rows:
        want = run(sys.executable, "-P", "-s", program, row)
        assert want[0] == 0 and want[1].startswith("end\nfirst\n") and not want[2], want
        got = run(binary, row)
        if row.startswith("weak ") and row.endswith(" 2"):
            # D-04 and D-07 allow the two weak referents to die in either
            # order. Keep the atexit boundary and each loop's full trace.
            assert got[0] == 0 and not got[2], (row, got)
            assert _by_loop(got[1]) == _by_loop(want[1]), row
        else:
            assert got == want, row


def _by_loop(output: str) -> tuple[str, list[str]]:
    prefix, last, rest = output.partition("last\n")
    return prefix + last, sorted(rest.splitlines(keepends=True), key=lambda line: line[-2:])


@pytest.mark.parametrize("name", ["ordinary", "latefuture", "late", "late_registry", "late_task"])
def test_late_finalizer(tmp_path: Path, name: str) -> None:
    program, binary = _build(tmp_path, name)
    functions = ("_get_running_loop", "_set_running_loop", "get_running_loop", "get_event_loop",
                 "current_task", "all_tasks", "_enter_task", "_leave_task", "_swap_current_task",
                 "_register_task", "_unregister_task", "_register_eager_task", "_unregister_eager_task",
                 "future_add_to_awaited_by", "future_discard_from_awaited_by")
    for fn in functions if name in ("late", "late_registry") else ("",):
        args = ["late", fn] if name == "late_registry" else [fn] if fn else []
        want = run(sys.executable, "-P", "-s", program, *args)
        assert want[0] == 0 and want[1].endswith("leave\n") and not want[2], want
        assert run(binary, *args) == want, fn
