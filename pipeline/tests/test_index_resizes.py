"""Review S52, RL-1169 and RL-1170: an index or a slice bound whose __index__ changes the sequence it indexes.

CPython converts the index, or unpacks the slice (PySlice_Unpack), before it reads the sequence's length, and fits the
bounds to the length as that left it (PySlice_AdjustIndices; list_subscript, list_ass_subscript, list_index_impl;
bytearray's GH-91153 order); a bytearray given a value that is not a bytearray copies the value and does the whole again.
The runtime read the length first: a crash, a read of freed memory, a MemoryError, a double `__index__`. The class's sweep:
four kinds of sequence (list, a list subclass, bytearray, a bytearray subclass), five things an `__index__` does to it,
29 operations by index and by slice and the methods that take an index or bounds, one process for each row, so that a row that
crashes takes no other with it.

Run under pytest or directly: python3 -m pipeline.tests.test_index_resizes
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.build import build

HERE = Path(__file__).resolve().parent
ROWS = 580


def _run(command: list[str], row: int, folder: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    return subprocess.run([*command, str(row)], capture_output=True, text=True, env=env, cwd=folder, timeout=120,
                          stdin=subprocess.DEVNULL, check=False)


def test_an_index_that_resizes_the_sequence() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-index-resizes-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / "index_resizes_sweep.txt").read_text(encoding="utf-8"), encoding="utf-8")
        count = subprocess.run([sys.executable, str(program)], capture_output=True, text=True, cwd=folder, check=True)
        assert int(count.stdout) == ROWS, count.stdout
        binary = str(build(program, "prog.py", notes=False))
        with ThreadPoolExecutor(max_workers=4) as pool:
            references = list(pool.map(lambda row: _run([sys.executable, str(program)], row, folder), range(ROWS)))
            compiled = list(pool.map(lambda row: _run([binary], row, folder), range(ROWS)))
        wrong: list[str] = []
        for row, (reference, got) in enumerate(zip(references, compiled, strict=True)):
            assert reference.returncode == 0, (row, reference.stderr[-300:])
            if (got.returncode, got.stdout) != (reference.returncode, reference.stdout):
                wrong.append(f"{row}: compiled {got.stdout.strip()[:200]!r} (status {got.returncode}, {got.stderr.strip()[-200:]!r}), "
                             f"CPython {reference.stdout.strip()[:200]!r}")
        assert not wrong, f"{len(wrong)} rows differ:\n" + "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_an_index_that_resizes_the_sequence()
    print("ok")
