"""A188-1. Read weak references at each point where user code runs during release.

The sweep includes the pin's exact types and slotted subclasses, at last reference and
during collection, with and without resurrection. Two GenericAlias rows have a separate
weak-list ownership difference. Keep both orders explicit, as in test_managed_release.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import run

HERE = Path(__file__).with_name("weak_release")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


def test_review(tmp_path: Path) -> None:
    for name, modes in (("watch", ("exact", "child")), ("extra", ("attr", "basic", "slot", "partial"))):
        program = tmp_path / f"{name}.py"
        program.write_text("# mypy: ignore-errors\n" + (HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        binary = build(program, program.name, notes=False)
        for mode in modes:
            want = run(sys.executable, "-P", "-s", str(program), mode)
            assert want[0] == 0 and want[1] and not want[2], want
            assert run(str(binary), mode) == want, (name, mode)


def _alias(shape: str, compiled: bool) -> str:
    # The callback runs before the slot and attr compiled. Only finalize.alive changes
    # at their destructors. Neither reference may reach the object in either order.
    live = (True, True, True, (8, 8, True), True, (True, True, 1, True), True, True, True, True, True)
    dead = (False, False, False, None, False, (False, False, 0, True))
    gone = (False, False, False, True)
    start: list[tuple[object, ...]] = [("del", *live)]
    if shape == "revive":
        start.append(("saved", *live))
    fields: list[tuple[object, ...]] = [(label, *dead, not compiled, *gone) for label in ("slot", "attr")]
    callbacks: list[tuple[object, ...]] = [("callback", *dead, True, *gone), ("finalize",), ("other", True)]
    events = start + (callbacks + fields if compiled else fields + callbacks) + [("arg", *dead, False, *gone)]
    return f"GenericAlias {shape} False True True {events}"


def test_weak_release(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    shutil.copyfile(HERE / "sweep.txt", program)
    want = run(sys.executable, "-P", "-s", str(program))
    got = run(str(build(program, "prog.py", notes=False)))
    assert want[0] == got[0] == 0 and not want[2] and not got[2], (want[2], got[2])
    expected, actual = want[1].splitlines(), got[1].splitlines()
    assert len(expected) == len(actual) == 155
    for reference, compiled in zip(expected, actual, strict=True):
        if reference.startswith(("GenericAlias child False ", "GenericAlias revive False ")):
            shape = reference.split()[1]
            assert reference == _alias(shape, False)
            assert compiled == _alias(shape, True)
        else:
            assert compiled == reference


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        test_review(Path(folder))
        test_weak_release(Path(folder))
