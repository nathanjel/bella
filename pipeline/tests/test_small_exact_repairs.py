"""RL-1540, RL-1925, RL-2036, RL-2063 and RL-2064. Keep each closure separate and compare both streams."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("small_exact_repairs")
TABLE = HERE.parents[2] / "runtime/src/cpython_names.inc"
LIFETIMES = ("joined", "handle", "failed", "clear")
ORIGINS = ("str", "subclass", "path", "bytes", "int", "none", "blocked", "order", "skip", "first", "convert",
           *(f"{site}-memory" for site in ("path", "class", "bool", "endswith", "add", "bclass")), *LIFETIMES)


class LostStagedFilename(Exception):
    """The evaluator reports <string> for every staged origin."""


LOST_FILENAME = pytest.mark.xfail(strict=True, raises=LostStagedFilename, reason="staged compile filename lost in the evaluator")


def _run(command: list[str], folder: Path) -> tuple[bytes, bytes]:
    env = dict(os.environ, PYTHONHASHSEED="0")
    env.pop("PYTHONWARNINGS", None)
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, timeout=180)
    assert done.returncode == 0, (command, done.stdout, done.stderr)
    return done.stdout, done.stderr


@pytest.mark.parametrize(("leg", "name"), [
    *((leg, name) for leg in ("compiled", "l1", "l2") for name in ("busy", "csv_error", "structs")),
    ("compiled", "lazy"),
    ("compiled", "origin"),
    pytest.param("l1", "origin", marks=LOST_FILENAME),
    pytest.param("l2", "origin", marks=LOST_FILENAME),
])
def test_small_repairs(tmp_path: Path, name: str, leg: str) -> None:
    program = tmp_path / "prog.py"
    program.write_text((HERE / f"{name}.txt").read_text())
    modes: tuple[str, ...] = ("main",)
    if name == "busy":
        (tmp_path / "busy_body.py").write_text((HERE / "busy_body.txt").read_text())
    elif name == "origin":
        # A directory passes stat but cannot be opened for reading as a source file.
        (tmp_path / "bad/origin.py").mkdir(parents=True)
        (tmp_path / "good").mkdir()
        (tmp_path / "good/origin.py").write_text("def make():\n    return f()  # creation\n")
        modes = ORIGINS
    elif name == "structs":
        # A separate process for each type so no name change can leak into another row.
        modes = tuple(re.findall(r'\{"([^"]+):n_sequence_fields", "int"\}', TABLE.read_text()))
        assert len(modes) >= 20
    py = [sys.executable, "-P", "-s"]
    if leg == "compiled":
        if shutil.which("g++") is None:
            pytest.skip("needs g++")
        command = [str(build(program, program.name, notes=False))]
    else:
        command = [*py, str(HERE.parent.parent / leg / "run.py"), str(program)]
    lost_filename = []
    for mode in modes:
        want = _run([*py, str(program), mode], tmp_path)
        assert want[0] and not want[1], (mode, want)
        got = _run([*command, mode], tmp_path)
        if name == "origin" and leg != "compiled" and got != want:
            # The evaluators label the staged function <string>, losing the relative filename.
            expected = (f"{mode} coroutine 'f' was never awaited\nCoroutine created at (most recent call last)\n"
                        '  File "<string>", line 2, in make\n')
            if mode == "clear":
                expected *= 4
            if mode in LIFETIMES:
                expected += "done\n"
            assert got == (expected.encode(), b""), got
            lost_filename.append(mode)
            continue
        assert got == want, (mode, got, want)
    assert tuple(lost_filename) in ((), ORIGINS)
    if lost_filename:
        raise LostStagedFilename
