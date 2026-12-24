"""Generator entries, exit order and all eight delegate method sets."""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build

METHODS = ("""
    def send(self, value):
        print("send received", value)
        return 42
""", """
    def throw(self, typ):
        print("throw received", typ.__name__)
        if typ is KeyError:
            raise StopIteration(43)
        return 44
""", """
    def close(self):
        print("close received")
""")


def program_text() -> str:
    text = Path(__file__).with_name("suspension.txt").read_text()
    classes = [f"class D{i}(Base):\n    pass" + "".join(
        method for j, method in enumerate(METHODS) if i & (1 << j)) for i in range(8)]
    return text.replace("# VARIANTS", "\n\n".join([*classes, "classes = [D0, D1, D2, D3, D4, D5, D6, D7]"]))


def test_suspension(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(program_text())
    env = dict(os.environ, PYTHONHASHSEED="0")
    evaluator = Path(__file__).resolve().parents[1] / "l2/run.py"

    def differential(*args: str) -> bytes:
        expected = subprocess.check_output([sys.executable, "-P", "-s", str(program), *args], cwd=tmp_path, env=env)
        got = subprocess.check_output([sys.executable, str(evaluator), str(program), *args], cwd=tmp_path, env=env)
        assert got == expected
        return expected

    expected = differential()
    differential("frames")
    if shutil.which("g++"):
        with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"):
            binary = build(program, program.name, notes=False)
        assert subprocess.check_output([str(binary)], cwd=tmp_path, env=env) == expected
        # test_generators.REFUSED includes gi_frame. Keep the line observations
        # on both evaluators and require the compiled stop by name until it ships.
        stopped = subprocess.run([str(binary), "frames"], cwd=tmp_path, env=env, capture_output=True)
        assert stopped.returncode == 70 and b"not implemented" in stopped.stderr and b"gi_frame" in stopped.stderr
