"""Every completion from the body, a named handler and else through two finalizers."""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build

ACTION = """if reason == "continue":
    continue
if reason == "break":
    break
if reason in ("return", "cancel"):
    return Token("result")
if reason == "raise":
    raise LookupError from None
if reason == "reraise":
    raise"""


def program_text() -> str:
    lines = Path(__file__).with_name("completions.txt").read_text().splitlines()
    return "\n".join(line.replace("ACTION", ACTION.replace("\n", "\n" + line.split("ACTION")[0]))
                     for line in lines) + "\n"


def test_completions(tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(program_text())
    env = dict(os.environ, PYTHONHASHSEED="0")
    expected = subprocess.check_output([sys.executable, "-P", "-s", str(program)], cwd=tmp_path, env=env)
    evaluator = Path(__file__).resolve().parents[1] / "l2/run.py"
    assert subprocess.check_output([sys.executable, str(evaluator), str(program)], cwd=tmp_path, env=env) == expected
    if shutil.which("g++"):
        with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"):
            binary = build(program, program.name, notes=False, keep=program.with_suffix(".cpp"))
        assert subprocess.check_output([str(binary)], cwd=tmp_path, env=env) == expected
        text = program.with_suffix(".cpp").read_text()
        assert "frame.returning();" in text and "ret = Ref{};" in text
