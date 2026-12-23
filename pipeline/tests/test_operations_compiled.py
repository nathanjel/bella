"""The ordinary boxed helper paths in checked emission."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build


def test_boxed_calls() -> None:
    if not shutil.which("g++"):
        return
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "prog.py"
        path.write_bytes(Path(__file__).with_name("operations.txt").read_bytes())
        env = dict(os.environ, PYTHONHASHSEED="0")
        expected = subprocess.check_output([sys.executable, "-P", "-s", str(path)], cwd=directory, env=env)
        with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on", BELLA_TYPED="off"):
            binary = build(path, path.name, notes=False, keep=path.with_suffix(".cpp"))
        actual = subprocess.check_output([str(binary)], cwd=directory, env=env)
        assert actual == expected
        assert "rt::invoke_kw_method_moving" in path.with_suffix(".cpp").read_text()


if __name__ == "__main__":
    test_boxed_calls()
