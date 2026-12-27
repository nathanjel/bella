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


@pytest.mark.parametrize("name", ["clinic", "state", "registry", "exit", "loop"])
def test_running_loop(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    rows = ("before", "callback", "later", "at", "raise", "early", "future") if name == "loop" else ("sweep",)
    for row in rows:
        want = run(sys.executable, "-P", "-s", str(program), row)
        assert want[0] == 0 and want[1] and not want[2], want
        assert run(binary, row) == want, row
    if name == "loop":
        assert run(sys.executable, "-P", "-s", str(program), "native") == (0, "False\nend default False True\n", "")
        assert run(binary, "native") == (70, "", "bella: not implemented: _asyncio.Future.__new__\n")
