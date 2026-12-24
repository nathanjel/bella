"""Creation of functions and classes, including the two excluded code operations."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("creation")


@pytest.mark.parametrize(("name", "lines"), [("functions", 11), ("hooks", 13826), ("names", 35)])
def test_creation(name: str, lines: int, tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_bytes((HERE / f"{name}.txt").read_bytes())
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    reference = [sys.executable, "-P", "-s", str(program)]
    want = subprocess.run(reference, capture_output=True, env=env, check=True, timeout=120)
    assert len(want.stdout.splitlines()) == lines
    binary = str(build(program, program.name, notes=False))
    got = subprocess.run([binary], capture_output=True, env=env, timeout=120)
    assert got.returncode == 0, got.stderr[-500:]
    assert got.stdout == want.stdout
    if name == "functions":
        for arg, exclusion in (("clone", b"E-07"), ("doc", b"E-02")):
            extra = subprocess.run([*reference, arg], capture_output=True, env=env, check=True, timeout=120)
            assert extra.stdout == want.stdout + (b"True True True\n" if arg == "clone" else b"True\n")
            stop = subprocess.run([binary, arg], capture_output=True, env=env, timeout=120)
            assert stop.returncode == 70 and exclusion in stop.stderr, stop.stderr
