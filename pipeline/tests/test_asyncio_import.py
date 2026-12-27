"""C-7-131. Fresh processes for both sides of the accelerator cycle and each named stop."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("asyncio_import")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


def run(*command: str) -> tuple[int, str, str]:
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


def test_native_operations_stop(tmp_path: Path) -> None:
    import _asyncio

    program, binary, output = compare(tmp_path, "operations")
    names = [name for name in vars(_asyncio) if not name.startswith("__")]
    for name in [*names, *(f"{cls}.{method}" for cls in ("Future", "Task") for method in ("__new__", "__class_getitem__"))]:
        want = run(sys.executable, "-P", "-s", program, name)
        assert want[0] == 0 and want[1].endswith("returned\n") and not want[2], (name, want)
        if name.split(".")[0] != "Task":
            assert run(binary, name) == want, name
            continue
        if name == "Task":
            assert want[1].splitlines() == [output.splitlines()[0], "returned"]
        operation = name + ".__new__" if name == "Task" else name
        assert run(binary, name) == (70, output.splitlines()[0] + "\n",
                                     f"bella: not implemented: _asyncio.{operation}\n"), name


def test_execution_boundary(tmp_path: Path) -> None:
    compare(tmp_path, "execution", "entry", "replace", "skip")


def test_private_construction(tmp_path: Path) -> None:
    program, binary, _ = compare(tmp_path, "private")
    want = run(sys.executable, "-P", "-s", program, "private")
    assert want == (0, "TaskStepMethWrapper True True\nNone\nNone\nFutureIter True True\nTrue None\nTrue None\n", "")
    status, out, err = run(binary, "private")
    assert status == 70 and not out and "subclasses of the built-in type 'object'" in err
