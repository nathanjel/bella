"""Class attribute lookup through descriptors, with an own, inherited or absent metaclass hook."""
import os
import subprocess
import sys
from pathlib import Path

from pipeline.build import build


def test_metaclass_getattr(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(Path(__file__).with_name("metaclass_getattr.txt").read_text(encoding="utf-8"), encoding="utf-8")
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    want = subprocess.run([sys.executable, "-P", "-s", str(program)], cwd=tmp_path, env=env,
                          capture_output=True, check=True)
    assert len(want.stdout.splitlines()) == (9 * 3 + 2 * 2 + 1) * 7 * 6 + 2
    got = subprocess.run([str(build(program, program.name, notes=False))], cwd=tmp_path, env=env,
                         capture_output=True, check=True)
    assert got.stdout.splitlines(keepends=True) == want.stdout.splitlines(keepends=True)
    assert got.stderr == want.stderr
