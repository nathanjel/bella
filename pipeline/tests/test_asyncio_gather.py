"""C-7-138. Cancellation at each stage of the wait, group exits and splitting."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("asyncio_gather")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


def program_in(tmp_path: Path, name: str) -> Path:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    return program


@pytest.mark.parametrize("name", ["matrix", "exit", "split", "origin"])
def test_combinators(tmp_path: Path, name: str) -> None:
    program = program_in(tmp_path, name)
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and want[1] and not want[2], want
    if name == "matrix":
        assert len(want[1].splitlines()) == 7 * 3 * 3 * 6
    if name in ("split", "origin"):
        # except* cleanup has no source line, including in an async function.
        for level in ("l1", "l2"):
            runner = HERE.parents[1] / level / "run.py"
            assert run(sys.executable, str(runner), str(program)) == want
    assert run(str(build(program, "prog.py", notes=False))) == want


def test_taskgroup_eager_stops(tmp_path: Path) -> None:
    program = program_in(tmp_path, "stops")
    binary = str(build(program, "prog.py", notes=False))
    for mode in ("factory", "eager"):
        assert run(sys.executable, "-P", "-s", str(program), mode) == (0, "start\nend\n", "")
        assert run(binary, mode) == (
            70, "start\n", "bella: not implemented: _asyncio.Task eager_start=True\n")
