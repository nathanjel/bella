"""C-7-131. Fresh processes for both sides of the accelerator cycle and each named stop."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("asyncio_import")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@contextmanager
def child_reaping() -> Iterator[None]:
    # SIG_IGN discards exit statuses, including those of grandchildren.
    previous = signal.getsignal(signal.SIGCHLD)
    if previous == signal.SIG_DFL:
        yield
        return
    if previous is None:
        pytest.skip("cannot restore an unknown SIGCHLD handler after child reaping")
    try:
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    except (OSError, ValueError) as exc:
        pytest.skip(f"cannot set SIGCHLD to default for child reaping ({exc})")
    try:
        yield
    finally:
        signal.signal(signal.SIGCHLD, previous)


def run(*command: str) -> tuple[int, str, str]:
    with child_reaping():
        result = subprocess.run(command, env={**os.environ, "PYTHONHASHSEED": "0"}, text=True,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    return result.returncode, result.stdout, result.stderr


def compare(tmp_path: Path, name: str, *rows: str) -> tuple[str, str, str]:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    output = ""
    for row in rows or ("",):
        args = [row] if row else []
        want = run(sys.executable, "-P", "-s", str(program), *args)
        assert want[0] == 0 and want[1] and not want[2], want
        assert run(binary, *args) == want, row
        output = want[1]
    return str(program), binary, output


def test_import_orders(tmp_path: Path) -> None:
    compare(tmp_path, "order", "package", "native")


def test_failed_native_execution_and_retry(tmp_path: Path) -> None:
    compare(tmp_path, "failure", "_task_repr", "_task_get_stack", "_task_print_stack")


@pytest.mark.parametrize("name", ["star", "loop", "cached", "package_failure"])
def test_import(tmp_path: Path, name: str) -> None:
    compare(tmp_path, name)


def test_native_operations(tmp_path: Path) -> None:
    import _asyncio

    program, binary, _ = compare(tmp_path, "operations")
    names = [name for name in vars(_asyncio) if not name.startswith("__")]
    for name in [*names, *(f"{cls}.{method}" for cls in ("Future", "Task") for method in ("__new__", "__class_getitem__"))]:
        want = run(sys.executable, "-P", "-s", program, name)
        assert want[0] == 0 and want[1].endswith("returned\n") and not want[2], (name, want)
        assert run(binary, name) == want, name


def test_execution_boundary(tmp_path: Path) -> None:
    compare(tmp_path, "execution", "entry", "replace", "skip")


def test_private_construction(tmp_path: Path) -> None:
    program, binary, _ = compare(tmp_path, "private")
    want = run(sys.executable, "-P", "-s", program, "private")
    assert want == (0, "TaskStepMethWrapper True True\nNone\nNone\nFutureIter True True\nTrue None\nTrue None\n", "")
    status, out, err = run(binary, "private")
    assert status == 70 and not out and "subclasses of the built-in type 'object'" in err


def test_shutdown(tmp_path: Path) -> None:
    compare(tmp_path, "shutdown", "control", "python", "pending", "child", "done", "failed", "drop")


def test_weak_references_before_the_cache_finalizers(tmp_path: Path) -> None:
    # Review A192: the pass over what only the module's caches hold clears a weak reference that has a callback
    # before the finalisers run, as a collection does; one without a callback is still live in the finaliser.
    compare(tmp_path, "exit_weak", "weak", "save")


@pytest.mark.parametrize(("name", "modes"), [
    ("helpers", ("helpers",)),
    ("exit_tasks", ("exitgc", "exit", "exitcycle")),
])
def test_cache_finalizers(tmp_path: Path, name: str, modes: tuple[str, ...]) -> None:
    # D-07 leaves exit order to the runtime. Compare sorted lines on each
    # stream separately, retaining duplicates and the helpers' stderr writes.
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    for mode in modes:
        want = run(sys.executable, "-P", "-s", str(program), mode)
        got = run(binary, mode)
        assert got[0] == want[0] == 0 and want[1], (mode, got, want)
        for actual, expected in zip(got[1:], want[1:], strict=True):
            assert sorted(actual.splitlines(keepends=True)) == sorted(expected.splitlines(keepends=True)), mode
