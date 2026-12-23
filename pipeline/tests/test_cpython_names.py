"""CPython's name table. Compare the runtime with its former search and exercise Python-visible misses."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import CXX, FP_FLAGS, INCLUDE, STD, build, runtime_library

HERE = Path(__file__).resolve().parent


def test_cpython_names_index() -> None:
    if shutil.which(CXX) is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp, "lookup")
        subprocess.run([CXX, f"-std={STD}", "-O2", *FP_FLAGS, "-I", str(INCLUDE), "-I", str(INCLUDE.parent / "src"),
                        str(HERE / "cpython_names.cpp"), str(runtime_library()), "-o", str(exe)], check=True)
        subprocess.run([exe], check=True)


def test_cpython_names_attribute_misses() -> None:
    if shutil.which(CXX) is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        shutil.copyfile(HERE / "cpython_names.txt", prog)
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        reference = subprocess.run([sys.executable, "-P", "-s", prog], cwd=tmp, env=env, capture_output=True, check=True)
        compiled = subprocess.run([build(prog, prog.name, notes=False)], cwd=tmp, env=env, capture_output=True, check=True)
        assert (compiled.stdout, compiled.stderr) == (reference.stdout, reference.stderr)


if __name__ == "__main__":
    test_cpython_names_index()
    test_cpython_names_attribute_misses()
