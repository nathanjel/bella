"""The exit's order and steps, as the runtime chooses them (D-07; the author's decision of 2026-11-24, Question 39: B).

Section 9 promises which of the objects still alive at exit are finalised, and C-9-13 holds that promise: each row prints
the tags of what its finalisers wrote, sorted. The order among them and the step of the exit each runs in (what it still
finds of its module's globals, `sys` and the builtins) are unspecified but for the single-underscore order CPython's
reference guarantees, kept free for a faster exit. The exit's steps are CPython's (H4, RL-514: `finalize_modules`' steps,
`_PyModule_ClearDict`'s two passes); within a step the runtime finalises in its own order, which differs from CPython's in
some placements (RL-988). This test holds C-9-13's rows: the same case with BELLA_CASE_STEPS set prints all its finalisers
wrote, in order, under CPython and compiled, and adds the rows whose outcome follows the order, a weak reference's callback
at exit among them (`ORDER_ROWS`; Question 66: B).
A change that relaxes the order changes this test openly, with an entry in docs/DECISIONS.md.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

CASES = Path(__file__).resolve().parents[2] / "conformance" / "cases"
CASE = CASES / "C-9-13_the_steps_of_the_exit.py"


def _run(command: list[str], folder: Path) -> tuple[str, str, int]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "BELLA_CASE_STEPS": "1"}
    env.pop("PYTHONWARNINGS", None)
    env.pop("BELLA_CASE_SHOW", None)
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=300, stdin=subprocess.DEVNULL)
    return done.stdout, done.stderr, done.returncode


def test_the_exit_keeps_cpython_order() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-exit-steps-"))
    try:
        shutil.copy(CASE, folder / "prog.py")
        shutil.copytree(CASES / "exitpkg", folder / "exitpkg", ignore=shutil.ignore_patterns("__pycache__"))
        binary = str(build(folder / "prog.py", "prog.py", notes=False))
        want = _run([sys.executable, "prog.py"], folder)
        got = _run([binary], folder)
        assert "asker: finalised" in want[0] and "kept._under: LABEL='kept'" in want[0], want
        assert got == want, f"compiled {got!r}\nCPython {want!r}"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


ROWS = sorted(Path(__file__).with_name("exit_steps").glob("*.txt"))


def _observe(command: list[str], folder: Path) -> tuple[int, bytes, bytes, bytes | None]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    env.pop("PYTHONWARNINGS", None)
    done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    trace = folder / "trace"
    return done.returncode, done.stdout, done.stderr, trace.read_bytes() if trace.exists() else None


@pytest.mark.skipif(shutil.which("g++") is None, reason="requires g++")
@pytest.mark.parametrize("row", ROWS, ids=lambda row: row.stem)
def test_exit_effects(row: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Compare every byte, including the final file or its absence. Each run starts with an empty directory."""
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    shutil.copyfile(row, src)
    reference = tmp_path / "reference"
    reference.mkdir()
    want = _observe([sys.executable, "-P", "-s", str(src)], reference)
    assert want[0] == {"flush": 120, "unraisable": 7, "lifecycle": 17}.get(row.stem, 0), want
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    exe = build(src, src.name, notes=False)
    assert _observe([str(exe)], compiled) == want


CODE_HELD = """\
import gc
import os
import weakref


def target():
    pass


def cleared(ref, write=os.write):
    write(1, b"code cleared\\n")


def keep(code):
    cycle = [weakref.ref(code, cleared)]
    cycle.append(cycle)
    gc.garbage.append(cycle)


keep(target.__code__)
del target
print("script", flush=True)
"""


@pytest.mark.skipif(shutil.which("g++") is None, reason="requires g++")
def test_a_code_object_weakly_referenced_when_the_process_ends(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """RL-1446. A weak reference with a callback to a function's code object, alive when the process ends. CPython frees the
    code object in its finalisation and calls the callback; a compiled program's code objects live to the end of the process
    (D-19), so the callback is never called. The record that owns the code object is a unit's static, destroyed after the
    heap's tables of weak references: its release of the code object read those tables when they were gone, which the
    allocator reported on stderr. The record lets go of the object without a death."""
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text(CODE_HELD)
    reference = tmp_path / "reference"
    reference.mkdir()
    assert _observe([sys.executable, "-P", "-s", str(src)], reference) == (0, b"script\ncode cleared\n", b"", None)
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    assert _observe([str(build(src, src.name, notes=False))], compiled) == (0, b"script\n", b"", None)


STOP_INSIDE = """\
import sys
import weakref


class Finalised:
    def __del__(self):
        sys._getframe()


class Referent:
    pass


def callback(ref):
    sys._getframe()


print("before")
if sys.argv[1:] == ["callback"]:
    kept = Referent()
    ref = weakref.ref(kept, callback)
    del kept
else:
    one = Finalised()
    del one
print("after")
"""


@pytest.mark.skipif(shutil.which("g++") is None, reason="requires g++")
def test_a_stop_where_nothing_leaves_keeps_what_was_printed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """RL-1447. A stop by name inside a finaliser or a weak reference's callback, where no exception can leave: the program
    ends there with status 70, and what it printed before the stop is on its standard output first. With the output a pipe
    or a file the lines were lost (the terminal path flushed the runtime's own buffer, not sys.stdout). The stop used here is
    a frame's (E-02), which stays a stop; any other would do."""
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text(STOP_INSIDE)
    exe = str(build(src, src.name, notes=False))
    for mode in ("finaliser", "callback"):
        folder = tmp_path / mode
        folder.mkdir()
        status, out, err, _ = _observe([exe, mode], folder)
        assert (status, out) == (70, b"before\n"), (mode, status, out, err)
        assert err.startswith(b"bella: ") and err.count(b"\n") == 1, (mode, err)


if __name__ == "__main__":
    test_the_exit_keeps_cpython_order()
    print("ok")
