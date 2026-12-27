"""C-7-139. Waiter selection, transfer after cancellation and lazy loop binding."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("asyncio_sync")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.mark.parametrize("name,rows", [("queues", 9 * 6 * 3 * 2), ("locks", 12 * 6 * 3 * 2), ("binding", 24)])
def test_sync(tmp_path: Path, name: str, rows: int) -> None:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and not want[2] and len(want[1].splitlines()) == rows, want
    assert run(str(build(program, "prog.py", notes=False))) == want
