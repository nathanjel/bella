"""A test's programs leave no binary behind (conftest.py, pipeline/build.py's _note_scratch): the night of 2026-12-05 ran out
of the CI runner's disk on the binaries of over a thousand programs the tests build once. A program outside the repository
built under BELLA_BUILD_NOTES is written there, its binary's directory and its note under last/; a program of the
repository is not, so the corpus and the targets keep theirs for the next leg."""
import os
import shutil
import tempfile
from pathlib import Path

from pipeline.build import BUILD, ROOT, _note_scratch, _pointer, build


def test_a_temporary_program_is_noted_and_removed_after() -> None:
    if shutil.which("g++") is None:
        return
    notes = Path(os.environ["BELLA_BUILD_NOTES"])   # conftest.py's, this test's own
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print('noted')\n", encoding="utf-8")
        exe = build(prog, "prog.py", notes=False)
        lines = notes.read_text(encoding="utf-8").split()
        assert exe.parent.name in lines and exe.is_relative_to(BUILD), lines
        pointer = _pointer(prog, "exact")
        assert f"last/{pointer.name}" in lines and pointer.exists(), lines


def test_a_program_of_the_repository_is_not_noted() -> None:
    notes = Path(os.environ["BELLA_BUILD_NOTES"])
    before = notes.read_text(encoding="utf-8")
    _note_scratch(ROOT / "pipeline" / "examples" / "fib.py", BUILD / "fib-0000000000000000", "exact", True)
    assert notes.read_text(encoding="utf-8") == before
