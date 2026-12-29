"""D-19's clause of 2026-12-28 (RL-1682), held on both sides: where the execution of one of the runtime's own modules
fails, what that module had already taken hold of lives to the exit.

The program (failed_native_module_state.txt) puts a stand-in for `asyncio.base_tasks` into `sys.modules` and imports
`asyncio`: the native `_asyncio` takes two objects of the program's from the stand-in, each with a finaliser, and fails on
the third name it reads. Nothing of the program's holds the two afterwards. CPython frees them with the failed module, at
the `gc.collect()`; in a compiled program the failed module lives to the exit, as every module of the runtime's own does,
and the two are finalised there, after the program's last line.

Run under pytest or directly: python3 -m pipeline.tests.test_failed_native_module_state
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

PROGRAM = Path(__file__).with_name("failed_native_module_state.txt")
HEAD = "failed, _asyncio in sys.modules: False\nalive: [True, True, True]\n"
CPYTHON = HEAD + "finalised token1\nfinalised token2\nalive after a collection: [False, False, False]\nthe last line\n"
COMPILED = HEAD + "alive after a collection: [True, True, True]\nthe last line\nfinalised token2\nfinalised token1\n"


def test_what_a_failed_native_module_had_taken_lives_to_the_exit(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    program.write_text("# mypy: ignore-errors\n" + PROGRAM.read_text(encoding="utf-8"), encoding="utf-8")
    assert run(sys.executable, "-P", "-s", str(program)) == (0, CPYTHON, "")
    assert run(str(build(program, "prog.py", notes=False))) == (0, COMPILED, "")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_what_a_failed_native_module_had_taken_lives_to_the_exit(Path(tmp))
    print("ok", test_what_a_failed_native_module_had_taken_lives_to_the_exit.__name__)
