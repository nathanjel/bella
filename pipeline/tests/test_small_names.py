"""Explicit tp_getattro wrappers, code metadata and built-in text signatures against the pin."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from pipeline.build import build
from tools.missing_names import NOT_IMPORTED

HERE = Path(__file__).resolve().parent / "small_names"
ROOT = HERE.parents[2]


def signatures() -> str:
    manifest = tomllib.loads((ROOT / "manifest.toml").read_text(encoding="utf-8"))["phase1"]
    modules = sorted(set(manifest["core"] + manifest["mapped"] + ["_thread"]) - NOT_IMPORTED)
    stops = (ROOT / "conformance/names-baseline.txt").read_text(encoding="utf-8").splitlines()
    imports = ", ".join(modules)
    source = (HERE / "signatures.txt").read_text(encoding="utf-8")
    return source.replace("# IMPORTS", f"import {imports}\nmodules = [{imports}, sys._jit]\nstops = set({stops!r})")


@pytest.mark.parametrize("name", ["slots", "metadata", "signatures", "bound"])
def test_small_names(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    monkeypatch.setenv("BELLA_ORACLE", "off")
    program = tmp_path / "prog.py"
    source = signatures() if name == "signatures" else (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text(source, encoding="utf-8")

    def run(*command: str) -> str:
        result = subprocess.run(command, cwd=tmp_path, env=dict(os.environ, PYTHONHASHSEED="0"), timeout=180,
                                capture_output=True, text=True, stdin=subprocess.DEVNULL)
        assert result.returncode == 0, (name, result.returncode, result.stdout[-500:], result.stderr[-1000:])
        return result.stdout

    want = run(sys.executable, "-P", "-s", str(program))
    got = run(str(build(program, program.name, notes=False)))
    if name == "signatures":
        assert len(want.splitlines()) > 2000
        assert set(got.splitlines()) == set(want.splitlines())
    assert got == want
