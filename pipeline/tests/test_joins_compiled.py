"""The range handover in refmodel/tests/test_joins.py, through the actual build."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build


def test_range_miss() -> None:
    if not shutil.which("g++"):
        return
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "prog.py"
        path.write_bytes(Path(__file__).with_name("joins.txt").read_bytes())
        env = dict(os.environ, PYTHONHASHSEED="0")
        expected = subprocess.check_output([sys.executable, "-P", "-s", str(path)], cwd=directory, env=env)
        with patch.dict(os.environ, BELLA_TYPED="on"):
            binary = build(path, path.name, notes=False, keep=path.with_suffix(".cpp"))
        actual = subprocess.check_output([str(binary)], cwd=directory, env=env)
        assert actual == expected
        assert "loop region of f" in path.with_suffix(".cpp").read_text()


if __name__ == "__main__":
    test_range_miss()
