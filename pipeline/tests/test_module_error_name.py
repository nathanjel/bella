"""RL-495. A formatter can raise while inspecting a name. The uncaught report
still prints the original exception. Compare that report under the harness's D-06 mask.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conformance.harness import mask_stderr
from pipeline.build import build


def test_module_name(tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    shutil.copyfile(Path(__file__).with_name("module_error_name.txt"), program)
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHON_COLORS": "0"}
    want = subprocess.run([sys.executable, "-P", "-s", program], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert want.returncode == 1 and len(want.stdout.splitlines()) == 68
    assert want.stderr.endswith("ModuleNotFoundError: uncaught\n")
    got = subprocess.run([build(program, program.name, notes=False)], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert got.returncode == want.returncode, got.stderr
    assert got.stdout.splitlines(keepends=True) == want.stdout.splitlines(keepends=True)
    assert mask_stderr(got.stderr) == mask_stderr(want.stderr)
