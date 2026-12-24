"""RL-1356. A failed growth must give back every reference held by a local vector."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import CXX, FP_FLAGS, INCLUDE, STD, build, runtime_library


@pytest.mark.parametrize("name", ["concat", "sort"])
def test_growth(tmp_path: Path, name: str) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    source = tmp_path / "prog.py"
    shutil.copyfile(Path(__file__).with_name("growth_memory") / f"{name}.txt", source)
    # As in test_receiver_view, cap only the children. The allocation that fails may vary.
    # Allow for the binary and runtime mappings, while leaving less room than two arrays of 33 Mi pointers.
    limit = 512 if name == "sort" else 256
    cap = ("import os, resource, sys\n"
           f"resource.setrlimit(resource.RLIMIT_AS, ({limit} << 20, {limit} << 20))\n"
           "os.execv(sys.argv[1], sys.argv[1:])\n")

    def run(*cmd: str) -> bytes:
        result = subprocess.run([sys.executable, "-c", cap, *cmd], cwd=tmp_path,
                                env=dict(os.environ, PYTHONHASHSEED="0"), capture_output=True, timeout=120)
        assert result.returncode == 0, result.stderr
        return result.stdout

    want = run(sys.executable, "-P", "-s", str(source))
    assert want.endswith(b"['released']\n")
    assert run(str(build(source, source.name, notes=False))) == want


def test_constructor_growth(tmp_path: Path) -> None:
    if not shutil.which(CXX):
        pytest.skip("needs g++")
    source = Path(__file__).with_name("growth_memory") / "constructors.cpp"
    exe = tmp_path / "constructors"
    subprocess.run([CXX, f"-std={STD}", *FP_FLAGS, "-I", str(INCLUDE), "-I", str(INCLUDE.parent / "src"),
                    str(source), str(runtime_library()), "-Wl,--wrap=_Znwm", "-o", str(exe)], check=True)
    subprocess.run([exe], check=True)
