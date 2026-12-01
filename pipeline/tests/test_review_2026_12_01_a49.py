"""Review A49 (codex gpt-6.2-astra, low effort, 2026-12-01, range f4ba545..f31e301): the reviewer's seven programs, each run on
both sides, the output compared whole (review_a49/*.txt; docs/reviews/2026-12-01-codex-astra-49-review.md; RL-1110 to RL-1116).

* wide_varargs, wide_failed (RL-1110, RL-1113): a call past _PY_STACK_USE_GUIDELINE (30 stack items) is CALL_FUNCTION_EX in
  CPython, its arguments built into a tuple that the frame lets go of once it has them, and that a failed binding drops
  from its end.
* receiver (RL-1111): a bound method nothing else holds gives its self to the frame (CPython's method form), so `del self`
  finalises a temporary receiver there.
* method_64 (RL-1112): the 64th argument of a bound method's call stays the caller's, never lost.
* failed_clear (RL-1114): a binding that fails clears the frame's variables from the last to the first.
* json_key_value (RL-1115): json's walk over a dict lets go of the key, then the value.
* empty_module (RL-1116): %T of a class whose __module__ is an empty str keeps the dot.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_01_a49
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

HERE = Path(__file__).resolve().parent / "review_a49"
PROGRAMS = sorted(p.stem for p in HERE.glob("*.txt"))


def _run(command: list[str], folder: Path) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=120, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout


@pytest.mark.parametrize("name", PROGRAMS)
def test_the_reviewers_program_agrees(name: str) -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a49-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        want = _run([sys.executable, str(program)], folder)
        got = _run([str(build(program, "prog.py", notes=False))], folder)
        assert got == want, (name, got, want)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_there_are_seven() -> None:
    assert len(PROGRAMS) == 7, PROGRAMS


if __name__ == "__main__":
    for program_name in PROGRAMS:
        test_the_reviewers_program_agrees(program_name)
    print("ok")
