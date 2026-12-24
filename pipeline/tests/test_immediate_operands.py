"""Whole-program comparisons for scalar operands and the protocol fallbacks beside them."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")
@pytest.mark.parametrize(("name", "rows"), [
    ("immediate_instance", 146), ("immediate_string", 175), ("method_site", 73),
    ("immediate_unpack", 94), ("immediate_byte_store", 247), ("builtin_arity", 40), ("immediate_binary", 742),
])
def test_immediate_operands(name: str, rows: int, tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    source = Path(__file__).with_name(f"{name}.txt")
    program.write_bytes(source.read_bytes())

    def run(*cmd: str) -> tuple[bytes, bytes]:
        proc = subprocess.run(cmd, capture_output=True, cwd=tmp_path, timeout=300,
                              env={**os.environ, "PYTHONHASHSEED": "0"})
        assert proc.returncode == 0, (proc.stderr, proc.stdout[-300:])
        return proc.stdout, proc.stderr

    want = run(sys.executable, "-P", "-s", str(program))
    assert len(want[0].splitlines()) == rows
    assert run(str(build(program, "prog.py", notes=False))) == want
