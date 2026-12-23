"""A111 findings 1, 3, 4 and 5. Compare complete runs and check the existing named stops separately."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("attribute_names")
EVAL2 = HERE.parents[1] / "l2" / "run.py"
ROWS = {"fields": 806, "names": 108, "ordinary": 358, "stores": 136}


def _run(folder: Path, *cmd: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, cwd=folder, env={**os.environ, "PYTHONHASHSEED": "0"},
                          capture_output=True, timeout=120, check=False)


def _program(folder: Path, name: str) -> Path:
    program = folder / "prog.py"
    program.write_bytes((HERE / f"{name}.txt").read_bytes())
    return program


@pytest.mark.parametrize("name", ROWS)
def test_attribute_names(tmp_path: Path, name: str) -> None:
    program = _program(tmp_path, name)
    want = _run(tmp_path, sys.executable, "-P", "-s", str(program))
    assert want.returncode == 0 and len(want.stdout.splitlines()) == ROWS[name], want.stderr
    for cmd in ((sys.executable, str(EVAL2), str(program)), (str(build(program, program.name, notes=False)),)):
        got = _run(tmp_path, *cmd)
        assert got.returncode == 0, got.stderr
        assert got.stdout.splitlines(keepends=True) == want.stdout.splitlines(keepends=True), cmd
        assert got.stderr == want.stderr


def test_attribute_name_limits(tmp_path: Path) -> None:
    program = _program(tmp_path, "limits")
    binary = str(build(program, program.name, notes=False))
    stops = dict.fromkeys(("get", "has", "default", "set", "del", "direct"), "__hash__ or __eq__")
    stops.update(dict.fromkeys(("instance", "object", "module", "class"), "storing an attribute"))
    stops.update(getter="overrides __getattribute__", error="overrides __getattribute__", namespace="namespace")
    for mode, reason in stops.items():
        want = _run(tmp_path, sys.executable, "-P", "-s", str(program), mode)
        assert want.returncode == 0 and want.stdout, (mode, want)
        evaluated = _run(tmp_path, sys.executable, str(EVAL2), str(program), mode)
        assert (evaluated.returncode, evaluated.stdout, evaluated.stderr) == (0, want.stdout, want.stderr), mode
        got = _run(tmp_path, binary, mode)
        assert got.returncode == 70 and reason.encode() in got.stderr, (mode, got)
