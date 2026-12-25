"""selectmodule.c on Linux, compared with the pinned interpreter."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build


def compare_program(name: str, folder: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = folder / "prog.py"
    program.write_bytes((Path(__file__).parent / "select" / f"{name}.txt").read_bytes())

    def run(command: list[str]) -> tuple[int, bytes, bytes]:
        done = subprocess.run(command, cwd=folder, env={**os.environ, "PYTHONHASHSEED": "0"},
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        return done.returncode, done.stdout, done.stderr

    want = run([sys.executable, "-P", "-s", "prog.py"])
    assert want[0] == 0 and want[1], want
    assert run([str(build(program, "prog.py", notes=False))]) == want


@pytest.mark.parametrize("name", ["select", "interrupt"])
def test_select(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)
