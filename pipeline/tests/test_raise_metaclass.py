"""Exception delivery with and without a metaclass subclass check."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run


@pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")
def test_raise_metaclass(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    source = Path(__file__).with_name("raise_metaclass.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and want[1] and not want[2], want
    assert run(str(build(program, "prog.py", notes=False))) == want


@pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")
def test_throw_owners(tmp_path: Path) -> None:
    """A191-1. A separate process per row so the previous traceback holds nothing."""
    program = tmp_path / "prog.py"
    source = Path(__file__).with_name("throw_owners.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    for kind in ("generator", "coroutine", "async_generator", "future"):
        for mode in ("instance", "constructed", "type", "value", "accepted", "repeat"):
            for count in ("1", "2", "3"):
                args = (kind, mode, count)
                want = run(sys.executable, "-P", "-s", str(program), *args)
                assert want[0] == 0 and want[1] and not want[2], (args, want)
                assert run(binary, *args) == want, args
