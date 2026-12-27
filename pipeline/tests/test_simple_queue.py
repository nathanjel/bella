"""Review A196. Single-threaded parking, ownership and capacity of _queue.SimpleQueue."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("simple_queue")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.mark.parametrize("name", ["wait", "life", "release", "ring"])
def test_simple_queue(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = build(program, "prog.py", notes=False)
    modes = ["fifo", "dropget", "dropput", "owned", "getget", "getput", "cycleget", "cycleput"]
    for mode in modes if name == "life" else [""]:
        args = [mode] if mode else []
        expected = run(sys.executable, "-P", "-s", str(program), *args)
        assert expected[0] == 0 and expected[1] and not expected[2], expected
        assert run(str(binary), *args) == expected, mode
