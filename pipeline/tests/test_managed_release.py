"""A186-7. The last reference to an exact built-in or a Python subclass with its base's dict.

sweep.txt generates three shapes for each of 145 bases, including the 126 _ast node classes.
The weak references of the latter have a separate, pre-existing difference with slots.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("managed_release")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.mark.parametrize("name", ["child", "release"])
def test_future_release(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    program.write_text("# mypy: ignore-errors\n" + (HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and want[1] and not want[2], want
    assert run(str(build(program, "prog.py", notes=False))) == want


def test_builtin_dict_release(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    shutil.copyfile(HERE / "sweep.txt", program)
    want = run(sys.executable, "-P", "-s", str(program))
    got = run(str(build(program, "prog.py", notes=False)))
    assert want[0] == got[0] == 0 and not want[2] and not got[2], (want[2], got[2])
    expected, actual = want[1].splitlines(), got[1].splitlines()
    assert len(expected) == len(actual) == 435
    for i, (reference, compiled) in enumerate(zip(expected, actual, strict=True)):
        if i >= 19 * 3 and i % 3 == 2:  # _ast only: the weak callback runs after the slot instead of before
            label = reference.split()[0]
            assert reference == f"{label} slots True ['del', 'weak', 'slot', 'attr']"
            assert compiled == f"{label} slots True ['del', 'slot', 'weak', 'attr']"
        else:
            assert compiled == reference
