"""C-7-134/135. Differential tests of native Task and its library counterpart."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("asyncio_task")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


@pytest.mark.parametrize("name", ["methods", "step", "native", "lifetime", "errors", "retirement"])
def test_task(tmp_path: Path, name: str) -> None:
    program = tmp_path / "prog.py"
    source = "".join((HERE / f"{stem}.txt").read_text(encoding="utf-8") for stem in ("common", name))
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program), "native")
    assert want[0] == 0 and want[1] and not want[2], want
    if name in ("methods", "step"):
        fallback = run(sys.executable, "-P", "-s", str(program), "python")
        assert fallback[0] == 0 and not fallback[2], fallback
        native = want[1].splitlines()
        python = fallback[1].splitlines()
        assert [s.split("|")[0] for s in python] == [s.split("|")[0] for s in native]
        if name == "step":
            # PyIter_Send reads the C field of StopIteration and uses tp_iternext
            # when available. The C wrapper returns the cancel result. Only two
            # native endpoints contribute to a Future's awaited-by set.
            different = [a.split(" |")[0] for a, b in zip(native, python, strict=True) if a != b]
            assert different == [str(("step", i)) for i in (2, 6, 7)] + [
                str(("wait", mode)) for mode in ("result", "fail", "cancel", "twice")]
    binary = str(build(program, "prog.py", notes=False))
    assert run(binary, "native") == want
    if name == "methods":
        for cls in ("Task", "Child"):
            for method in ("get_stack", "print_stack"):
                args = ("native", cls, method)
                ref = run(sys.executable, "-P", "-s", str(program), *args)
                assert ref[0] == 0 and method in ref[1] and not ref[2], ref
                assert run(binary, *args) == (
                    70, "", "bella: not implemented: traceback.tb_frame (frame introspection: "
                    "a compiled program has no frame objects of CPython's, E-02)\n")


def test_task_stops(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text("# mypy: ignore-errors\n" + (HERE / "stops.txt").read_text(encoding="utf-8"), encoding="utf-8")
    binary = str(build(program, "prog.py", notes=False))
    for mode in ("eager", "register", "repr", "get_stack", "print_stack"):
        want = run(sys.executable, "-P", "-s", str(program), mode)
        assert want[0] == 0 and want[1].endswith("end\n") and not want[2], want
        stop = {"eager": "_asyncio.Task eager_start=True",
                "register": "_asyncio._register_eager_task for a native Task"}.get(mode, "coroutine.cr_frame (E-02)")
        assert run(binary, mode) == (70, "start\n", f"bella: not implemented: {stop}\n"), mode


def test_task_reentry(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    source = (HERE / "reentry.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    want = run(sys.executable, "-P", "-s", str(program))
    assert want[0] == 0 and want[1] and not want[2], want
    assert run(str(build(program, "prog.py", notes=False))) == want
