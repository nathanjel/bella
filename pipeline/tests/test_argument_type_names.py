"""RL-1302. Compare the argument errors with CPython, including which name each formatter prints.

The name sweep runs on None, an int, a float subclass, a dotted name, two 60-character names
and names straddling four more UTF-8 byte limits. The module and qualified name differ
from tp_name. PyArg_Parse can itself fail decoding an incomplete character.

RL-477 (clinic) also exercises the integer converters in time, zlib, _json and _warnings,
including exceptions from __index__ and the C type named on overflow.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("review_a94_names")
ROWS = {"core": 1300, "modules": 1480, "extra": 630, "paths": 380,
        "protocols": 550, "subclasses": 290, "edges": 90, "clinic": 691}


def _run(command: list[str], folder: Path) -> list[str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, (done.returncode, done.stdout[-500:], done.stderr[-500:])
    return done.stdout.splitlines()


@pytest.mark.parametrize("name", sorted(ROWS))
def test_argument_type_names(name: str, tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    program.write_text("".join((HERE / f"{part}.txt").read_text(encoding="utf-8")
                               for part in ("common", name)), encoding="utf-8")
    want = _run([sys.executable, "-P", "-s", str(program)], tmp_path)
    assert len(want) == ROWS[name]
    got = _run([str(build(program, "prog.py", notes=False))], tmp_path)
    if want != got:
        pairs = [(w, g) for w, g in zip(want, got, strict=False) if w != g]
        raise AssertionError((name, len(want), len(got), len(pairs), pairs[:4]))
