"""S22, RL-485, RL-491, RL-504 and RL-505. One sweep of C argument conversions and error order.

The warnings use the C fallback. Eval1 refuses dir() in a function. Eval2 runs all the rows,
but exposes its host frame at level three and calls sorted(ns.keys()) for class locals.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

SOURCE = Path(__file__).with_name("owed_conversions.txt")
EVAL2 = SOURCE.resolve().parents[1] / "l2" / "run.py"


def _run(folder: Path, *command: str) -> str:
    env = dict(os.environ, PYTHONHASHSEED="0")
    env.pop("PYTHONWARNINGS", None)
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=300)
    assert done.returncode == 0 and not done.stderr, (done.returncode, done.stderr, done.stdout[-500:])
    return done.stdout


@pytest.fixture
def reference(tmp_path: Path) -> tuple[Path, str]:
    program = tmp_path / "prog.py"
    shutil.copyfile(SOURCE, program)
    want = _run(tmp_path, sys.executable, "-P", "-s", str(program))
    assert len(want.splitlines()) == 532
    return program, want


def test_compiled(reference: tuple[Path, str]) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program, want = reference
    binary = build(program, program.name, notes=False)
    assert _run(program.parent, str(binary)) == want


def test_eval2(reference: tuple[Path, str]) -> None:
    program, want = reference
    got = _run(program.parent, sys.executable, str(EVAL2), str(program))
    pairs = zip(want.splitlines(), got.splitlines(), strict=True)
    differences = {line: b for line, (a, b) in enumerate(pairs, 1) if a != b}
    # Level 3 exposes the evaluator's frame. Its source line can move.
    for line in (61, 62):
        if line in differences:
            differences[line] = re.sub(r"'eval2\.py', \d+", "'eval2.py', N", differences[line])
    # sorted(ns.keys()) propagates the first iteration error and skips the second iter.
    assert differences == {
        61: "485 20 warn [] None ('eval2.py', N)",
        62: "485 20 prefix [] None ('eval2.py', N)",
        66: """491 int TypeError ("'int' object is not iterable",) NoneType""",
        67: """491 none TypeError ("'NoneType' object is not iterable",) NoneType""",
        71: "491 iter TypeError ('iter',) NoneType",
        73: "491 twice []",
        74: "491 arg ['keys', 'iter', ('TypeError', 'Payload', 'NoneType'), 'drop error argument', 'drop output']",
        75: "491 exc ['keys', 'iter', ('Fail', ('inner',), 'NoneType'), 'drop error', 'drop output']",
    }
