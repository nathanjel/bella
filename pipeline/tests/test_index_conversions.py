"""Integer conversions (RL-466 through RL-469). Compare every row, including calls and warnings."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")
def test_index_conversions(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(Path(__file__).with_name("index_conversions.txt").read_text(encoding="utf-8"), encoding="utf-8")
    env = {**os.environ, "PYTHONHASHSEED": "0"}

    def run(*cmd: str) -> list[str]:
        done = subprocess.run(cmd, cwd=tmp_path, env=env, text=True, capture_output=True, timeout=300)
        assert done.returncode == 0, (done.returncode, done.stderr, done.stdout[-300:])
        return done.stdout.splitlines()

    want = run(sys.executable, "-P", "-s", str(program))
    assert len(want) == 209 * 8 + 5 + 7 * 2
    got = run(str(build(program, "prog.py", notes=False)))
    assert got == want
