"""C-7-133 and C-9-30. Same sweeps on both host implementations, C semantics compiled."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("asyncio_future")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.mark.parametrize("name", ["methods", "callbacks", "iterator", "overrides", "lifetime", "integration"])
def test_future(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    source = "".join((HERE / f"{stem}.txt").read_text(encoding="utf-8") for stem in ("common", name))
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program), "native")
    assert want[0] == 0 and want[1] and not want[2], want
    if name not in ("lifetime", "integration"):
        fallback = run(sys.executable, "-P", "-s", str(program), "python")
        assert fallback[0] == 0 and not fallback[2], fallback
        assert [s.split("|")[0] for s in fallback[1].splitlines()] == [s.split("|")[0] for s in want[1].splitlines()]
    binary = str(build(program, "prog.py", notes=False))
    assert run(binary, "native") == want


CALLS = ("policy", "debug", "stack", "repr", "soon", "late", "tail", "copy", "eq", "tail_eq",
         "handler", "exception", "reenter", "throw_check", "cancel_empty", "cancel_make", "cancel_exception", "cancel_wrap")


@pytest.mark.parametrize("name", ["binding", "calls", "delivery", "note", "throw", "restart"])
def test_native_future(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8").replace("SITES", repr(CALLS))
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and want[1] and not want[2], want
    assert run(str(build(program, "prog.py", notes=False))) == want
