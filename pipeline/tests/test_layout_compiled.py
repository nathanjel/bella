"""The exceptional cut in refmodel/tests/test_layout.py, through the actual build."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build


def test_comparison_unwind() -> None:
    if not shutil.which("g++"):
        return
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "prog.py"
        path.write_bytes(Path(__file__).with_name("layout.txt").read_bytes())
        env = dict(os.environ, PYTHONHASHSEED="0")
        expected = subprocess.check_output([sys.executable, "-P", "-s", str(path)], cwd=directory, env=env)
        actual = subprocess.check_output([str(build(path, path.name, notes=False))], cwd=directory, env=env)
        assert actual == expected


if __name__ == "__main__":
    test_comparison_unwind()
