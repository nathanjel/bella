"""E-05. Each way to encounter the setter runs in a fresh process, as does its control."""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path

from pipeline.build import build

SETTER = "setswitchinterval"
CONTROL = "getallocatedblocks"
REASONS = {
    SETTER: "a compiled program's threads have no interpreter time slice to set, E-05",
    CONTROL: "CPython's internals: no CPython object graph exists, E-05",
}


def _run(*command: str) -> tuple[int, str, str]:
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
                          env={**os.environ, "PYTHONHASHSEED": "0"})
    return done.returncode, done.stdout, done.stderr


def test_switch_interval_stop(tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        return
    source = Path(__file__).with_name("switch_interval_stop.txt").read_text(encoding="utf-8")
    binaries: dict[str, str] = {}
    for name in (CONTROL, SETTER):
        program = tmp_path / f"{name}.py"
        text = source.replace(SETTER, name).replace(f"{CONTROL}(0.01)", f"{CONTROL}()")
        program.write_text(text, encoding="utf-8")
        with redirect_stderr(io.StringIO()) as notes:
            binaries[name] = str(build(program, program.name))
        for line in (11, 13, 15):  # call, read, from import
            assert f"{program}:{line}: E-05: sys.{name}:" in notes.getvalue(), notes.getvalue()

    python = [sys.executable, "-P", "-s", str(tmp_path / f"{SETTER}.py")]
    for row in ("call", "read", "import", "getattr", "hasattr", "dir"):
        results = []
        for name, binary in binaries.items():
            code, out, err = _run(binary, row)
            print(row, name, code, out, err)
            stop = f"sys.{name} ({REASONS[name]})"
            results.append((code, out, err.replace(stop, "<stop>")))
        # Native modules include CPython's names in dir() even when reading one stops.
        expected = _run(*python, row) if row == "dir" else (70, "", "bella: not implemented: <stop>\n")
        assert results[0] == results[1] == expected, (row, results)

    reference = _run(*python, "getter")
    assert reference[0] == 0 and reference[1].startswith("0.005\nTypeError ") and not reference[2], reference
    assert _run(binaries[SETTER], "getter") == reference
