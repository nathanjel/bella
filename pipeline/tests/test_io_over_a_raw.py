"""A program's raw stream under each buffered class and under TextIOWrapper.

RL-474, RL-475 and RL-478 exercise the original flush and constructor paths.
RL-476's rows are what readinto() answers when it is no size the buffer has.
The sweep changes one callback at a time, at construction and during use.
Each row includes all raw calls, even reads of closed, and the bytes accepted
before an error. Operations which bypass the callback check that too.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("io_over_a_raw")


@pytest.mark.parametrize(("name", "rows"), [("review", 6), ("sweep", 1184), ("readinto", 80)])
def test_over_a_raw(tmp_path: Path, name: str, rows: int) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    shutil.copyfile(HERE / f"{name}.txt", program)
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    want = subprocess.run([sys.executable, "-P", "-s", program], cwd=tmp_path, env=env, capture_output=True, timeout=60)
    assert want.returncode == 0 and not want.stderr, want.stderr
    assert len(want.stdout.splitlines()) == rows
    got = subprocess.run([build(program, program.name, notes=False)], cwd=tmp_path, env=env, capture_output=True, timeout=60)
    assert got.returncode == 0 and not got.stderr, got.stderr
    assert got.stdout.splitlines(keepends=True) == want.stdout.splitlines(keepends=True)
