"""The line at a join, observed while running, on propagation and on resumption."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.frame_lines.generate import batches, exits, program


@pytest.mark.parametrize("batch", batches())
def test_frame_lines(batch: list[tuple[str, str]], tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        return
    path = tmp_path / "prog.py"
    path.write_text(program(batch), encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0")

    def run(*cmd: str) -> list[str]:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=tmp_path, timeout=180)
        assert (proc.returncode, proc.stderr) == (0, "")
        return proc.stdout.splitlines()

    want = run(sys.executable, "-P", "-s", str(path))
    got = run(str(build(path, path.name, notes=False)))
    diffs = [(x, y) for x, y in zip(want, got, strict=True) if x != y]
    assert not diffs, (len(diffs), diffs[:4])


def test_eval2_branch_entry(tmp_path: Path) -> None:
    here = Path(__file__).parent
    probe = tmp_path / "probe.py"
    shutil.copyfile(here / "frame_lines" / "branches.txt", probe)
    env = dict(os.environ, PYTHONHASHSEED="0", BELLA_ORACLE="off")
    ref = subprocess.run([sys.executable, "-P", "-s", probe], capture_output=True, check=True, env=env)
    got = subprocess.run([sys.executable, here.parent / "l2/run.py", probe], capture_output=True, check=True, env=env)
    assert (got.stdout, got.stderr) == (ref.stdout, ref.stderr)


def test_decisions_and_class_exits(tmp_path: Path) -> None:
    probe = tmp_path / "exits.py"
    probe.write_text(exits(), encoding="utf-8")
    env = dict(os.environ, PYTHONHASHSEED="0", BELLA_ORACLE="off")
    ref = subprocess.run([sys.executable, "-P", "-s", probe], capture_output=True, check=True, env=env)
    run = Path(__file__).parents[1] / "l2/run.py"
    got = subprocess.run([sys.executable, run, probe], capture_output=True, check=True, env=env)
    assert (got.stdout, got.stderr) == (ref.stdout, ref.stderr)
    if shutil.which("g++"):
        native = subprocess.run([build(probe, probe.name, notes=False)], capture_output=True, check=True, env=env)
        assert (native.stdout, native.stderr) == (ref.stdout, ref.stderr)
