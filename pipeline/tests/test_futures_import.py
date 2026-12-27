"""The first-use boundary of concurrent.futures and the native probe that controls __all__.

Both evaluators run the host library. For a force compare their entire runs with the pin, and
the compiled run too. Process and interpreter pools still stop at the import.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).resolve().with_name("futures_import")
POOLS = ("thread", "process", "interpreter")


def run(*command: str) -> tuple[int, str, str]:
    result = subprocess.run(command, env={**os.environ, "PYTHONHASHSEED": "0"}, text=True,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    return result.returncode, result.stdout, result.stderr


def compare(tmp_path: Path, source: str) -> tuple[str, str]:
    program = tmp_path / "prog.py"
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and want[1] and not want[2], want
    for leg in ("l1", "l2"):
        runner = HERE.parents[1] / leg / "run.py"
        assert run(sys.executable, str(runner), str(program)) == want, leg
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    return str(build(program, "prog.py", notes=False)), want[1]


@pytest.mark.parametrize("name", ["alone", "logging_first", "bindings", "cache", "interpreters"])
def test_import(tmp_path: Path, name: str) -> None:
    binary, output = compare(tmp_path, (HERE / f"{name}.txt").read_text(encoding="utf-8"))
    assert run(binary) == (0, output, "")


@pytest.mark.parametrize(("mode", "pool"), [
    *((mode, pool) for mode in ("read", "from", "retry") for pool in POOLS),
    ("star", "process"), ("lazy", "thread"),
])
def test_pool_first_use_and_stops(tmp_path: Path, mode: str, pool: str) -> None:
    template = "force" if mode in ("read", "from") else mode
    source = (HERE / f"{template}.txt").read_text(encoding="utf-8")
    force = "chosen = cf.POOL" if mode == "read" else "from concurrent.futures import POOL as chosen"
    source = source.replace("FORCE", force).replace("POOL", pool.title() + "PoolExecutor").replace("MODULE", pool)
    binary, output = compare(tmp_path, source)
    if pool == "thread":
        assert run(binary) == (0, output, "")
        return
    before, marker, after = output.partition("loaded ")
    assert marker and after
    assert run(binary) == (70, before, f"bella: not implemented: importing 'concurrent.futures.{pool}' "
                           "(the standard library: step 3b)\n")


def test_interpreter_operations_stop(tmp_path: Path) -> None:
    import _interpreters

    binary, output = compare(tmp_path, (HERE / "operations.txt").read_text(encoding="utf-8"))
    methods = sorted(name for name, value in vars(_interpreters).items() if type(value) is type(len))
    assert output == f"{methods}\n"
    for name in methods:
        assert run(binary, name) == (70, output, f"bella: not implemented: _interpreters.{name} (subinterpreters)\n")
