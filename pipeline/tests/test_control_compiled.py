"""One loop, the ordinary and counted iterators, and both forms of the truth result."""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build


def test_control(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_bytes(Path(__file__).with_name("control.txt").read_bytes())
    env = dict(os.environ, PYTHONHASHSEED="0")
    expected = subprocess.check_output([sys.executable, "-P", "-s", str(program)], cwd=tmp_path, env=env)
    evaluator = Path(__file__).resolve().parents[1] / "l2/run.py"
    assert subprocess.check_output([sys.executable, str(evaluator), str(program)], cwd=tmp_path, env=env) == expected
    if shutil.which("g++"):
        with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"):
            binary = build(program, program.name, notes=False, keep=program.with_suffix(".cpp"))
        assert subprocess.check_output([str(binary)], cwd=tmp_path, env=env) == expected
        text = program.with_suffix(".cpp").read_text()
        assert all(f"rt::{helper}" in text for helper in ("is_here", "in_here", "order_here", "range_here", "range_step"))
