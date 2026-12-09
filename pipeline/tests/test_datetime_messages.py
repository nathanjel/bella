"""Review S52, RL-1168: datetime's error messages against CPython's C module. Since B3 (2026-12-09) datetime is that module,
written in C++ (runtime/src/datetime.cpp): every row agrees, and OPEN, which held the rows of the Python version's words until
then, is empty. A row of it that agrees fails, so it stays empty.

Run under pytest or directly: python3 -m pipeline.tests.test_datetime_messages
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

HERE = Path(__file__).resolve().parent
OPEN: dict[str, str] = {}                         # the rows still in other words than CPython's: none since B3


def label_of(line: str) -> str:
    return next((row for row in sorted(OPEN, key=len, reverse=True) if line.startswith(row + " ")), line)


def test_datetime_messages() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp, "prog.py")
        program.write_text((HERE / "datetime_messages_sweep.txt").read_text(encoding="utf-8"), encoding="utf-8")
        env = dict(os.environ, PYTHONHASHSEED="0")
        want = subprocess.run([sys.executable, "prog.py"], capture_output=True, text=True, cwd=tmp, env=env, check=True).stdout.splitlines()
        got = subprocess.run([str(build(program, "prog.py", notes=False))], capture_output=True, text=True, cwd=tmp, env=env,
                             stdin=subprocess.DEVNULL, check=False)
    assert got.returncode == 0, got.stderr[-500:]
    lines = got.stdout.splitlines()
    assert len(lines) == len(want), (len(lines), len(want))
    wrong = [f"compiled {g!r}, CPython {w!r}" for w, g in zip(want, lines, strict=True) if w != g and label_of(w) not in OPEN]
    agreeing = sorted({label_of(w) for w, g in zip(want, lines, strict=True) if label_of(w) in OPEN} -
                      {label_of(w) for w, g in zip(want, lines, strict=True) if w != g})
    assert not wrong, "\n".join(wrong)
    assert not agreeing, f"agree now, take out of OPEN: {agreeing}"


if __name__ == "__main__":
    test_datetime_messages()
    print("ok")
