"""Review A50 (codex gpt-6.2-astra, low effort, 2026-12-01, range f31e301..0ee91e6): the reviewer's five programs and the session's
sweep of the first one's class, each run on both sides, the output compared whole (review_a50/*.txt;
docs/reviews/2026-12-01-codex-astra-50-review.md; RL-1117 to RL-1121).

* descriptor_gains_set, kinds_of_found (RL-1117): an inline cache entry that read an instance's value depends on the
  version of the class of what the class lookup found, for an object of a program's class of every kind (a subclass of
  list, int, float, str, tuple, dict, bytes, set, complex) and for a class under a program's metaclass.
* key_compared_twice (RL-1118): a cached class attribute's check asks the instance's storage once and gives its value.
* folded_docstring (RL-1119): a first statement that folds to a str is no docstring.
* bytesio_rejected_state (RL-1120): BytesIO.__setstate__ empties the stream before it refuses a None value.
* surrogate_class_name (RL-1121): a class's name with a lone surrogate is a UnicodeEncodeError, by type() and by assignment.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_01_a50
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

HERE = Path(__file__).resolve().parent / "review_a50"
PROGRAMS = sorted(p.stem for p in HERE.glob("*.txt"))


def _run(command: list[str], folder: Path) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=120, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout


@pytest.mark.parametrize("name", PROGRAMS)
def test_the_reviewers_program_agrees(name: str) -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a50-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        want = _run([sys.executable, str(program)], folder)
        got = _run([str(build(program, "prog.py", notes=False))], folder)
        assert got == want, (name, got, want)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_there_are_six() -> None:
    assert len(PROGRAMS) == 6, PROGRAMS


if __name__ == "__main__":
    for program_name in PROGRAMS:
        test_the_reviewers_program_agrees(program_name)
    print("ok")
