"""RL-973's class, swept (review F48, q37): where CPython gives back the exact immutable object an operation is given, the
compiled program gives it back too, which is also the cheaper direction (no copy). given_back_sweep.txt holds 153 rows over
str, bytes, tuple, frozenset, a big int, float and complex; each prints whether the result is the argument and its repr.
The values must agree on every row; identity only one way: D-03 lets the compiled program give back where CPython copies
(StringIO's value, struct's fields), never the other way round.

Run under pytest or directly: python3 -m pipeline.tests.test_given_back
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

SWEEP = Path(__file__).resolve().parent / "given_back_sweep.txt"


def _rows(command: list[str], folder: Path) -> list[tuple[str, str, str]]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=300, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, (command, done.returncode, done.stderr[-2000:])
    rows = []
    for line in done.stdout.splitlines():
        label, given, value = (part.strip() for part in line.split(" | ", 2)) if line.count(" | ") >= 2 else (line, "", "")
        rows.append((label, given, value))
    return rows


def test_an_object_given_back_where_cpython_gives_it_back() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-given-back-"))
    try:
        program = folder / "prog.py"
        program.write_text(SWEEP.read_text(encoding="utf-8"), encoding="utf-8")
        want = _rows([sys.executable, str(program)], folder)
        got = _rows([str(build(program, "prog.py", notes=False))], folder)
        assert len(want) == 153 and [r[0] for r in got] == [r[0] for r in want], (len(want), len(got))
        wrong = [f"{w[0]}: CPython {w[1:]}, compiled {g[1:]}" for w, g in zip(want, got, strict=True)
                 if w[2] != g[2] or (w[1] == "True" and g[1] != "True") or (w[1] == "raised") != (g[1] == "raised")]
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_an_object_given_back_where_cpython_gives_it_back()
    print("ok")
