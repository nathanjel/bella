"""RL-1439 (review A129, older than the step it read): a generator expression in a class body that reads `__class__`, where no
method of the class does. CPython's symbol table counts the generator expression among the class's functions (all of it
but its first iterable, which the class body evaluates), so the class makes its `__class__` cell and fills it; the
frontend counted `def` and `lambda` only, the cell was never filled, and the read raised NameError.

The rows (class_cell_readers.txt): the element, a filter, a second clause, a generator expression inside another, a
lambda in the first iterable and one in an inlined comprehension (both right before), and a class with no reader, which
must get no cell. Compiled and under both evaluators against CPython.

Run under pytest or directly: python3 -m pipeline.tests.test_class_cell_readers
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

ROWS = Path(__file__).with_name("class_cell_readers.txt")
PIPELINE = Path(__file__).resolve().parents[1]


def _lines(*cmd: str, cwd: Path) -> list[str]:
    proc = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, PYTHONHASHSEED="0"), capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and not proc.stderr, (cmd[0], proc.returncode, proc.stderr[-400:])
    return proc.stdout.splitlines()


def _program(tmp: Path) -> tuple[Path, list[str]]:
    source = tmp / "prog.py"
    source.write_text("# mypy: ignore-errors\n" + ROWS.read_text(encoding="utf-8"), encoding="utf-8")
    reference = _lines(sys.executable, "-P", "-s", str(source), cwd=tmp)
    assert len(reference) == 7 and not any("NameError" in line for line in reference), reference
    return source, reference


@pytest.mark.parametrize("level", ["l1", "l2"])
def test_the_evaluators(tmp_path: Path, level: str) -> None:
    source, reference = _program(tmp_path)
    assert _lines(sys.executable, str(PIPELINE / level / "run.py"), str(source), cwd=tmp_path) == reference


def test_compiled(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    source, reference = _program(tmp_path)
    assert _lines(str(build(source, source.name, notes=False)), cwd=tmp_path) == reference


if __name__ == "__main__":
    for test, args in ((test_the_evaluators, ("l1",)), (test_the_evaluators, ("l2",)), (test_compiled, ())):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp), *args)
        print("ok", test.__name__, *args)
