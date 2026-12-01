"""The class of RL-931 and RL-943, swept (owed since review A43, RL-1076): a str subclass's object where CPython's C reads an
exact str. str_subclass_sweep.txt hands one object of a subclass whose __hash__ and __eq__ log their calls, and again of a
subclass with str's own (` [plain]`), to each of 50 entry points that take a name or a key (attribute reads, stores and
deletions by the builtins and by object's own methods, a class's, a module's and a dict's keys, keyword names, the names of
modules, functions and classes, joining and formatting, os.fspath, imports, __slots__), and prints what comes back, the
calls, and whether the object is still held. One build, one process a row on each side: a row agrees whole, or stops by
name with the words str_subclass_stops.txt gives it (a stop that agrees now fails, to be taken out of the list).

The sweep found object.__getattribute__, object.__setattr__ and object.__delattr__ taking such a name silently (by its text:
no __hash__ or __eq__ called, an exact str stored where CPython keeps the object); they stop as the builtins do now.

Run under pytest or directly: python3 -m pipeline.tests.test_str_subclass_sweep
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
SWEEP = HERE / "str_subclass_sweep.txt"
STOPS = dict(line.split("\t", 1) for line in (HERE / "str_subclass_stops.txt").read_text(encoding="utf-8").splitlines() if line)


def _run(command: list[str], folder: Path) -> tuple[int, str, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=120, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout, done.stderr


def test_a_str_subclass_where_cpython_reads_an_exact_str() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-strsub-"))
    try:
        program = folder / "prog.py"
        program.write_text(SWEEP.read_text(encoding="utf-8"), encoding="utf-8")
        rows = _run([sys.executable, str(program), "list"], folder)[1].splitlines()
        assert len(rows) == 100, len(rows)
        binary = str(build(program, "prog.py", notes=False))

        def both(row: str) -> tuple[str, tuple[int, str, str], tuple[int, str, str]]:
            return row, _run([sys.executable, str(program), row], folder), _run([binary, row], folder)

        wrong = []
        with ThreadPoolExecutor(max_workers=int(os.environ.get("BELLA_JOBS", "8"))) as pool:
            for row, want, got in pool.map(both, rows):
                if row in STOPS:
                    stopped = got[0] == 70 and f"bella: not implemented: {STOPS[row]} (" in got[2]
                    if got[:2] == want[:2]:
                        wrong.append(f"{row}: agrees now: take it out of str_subclass_stops.txt")
                    elif not stopped:
                        wrong.append(f"{row}: neither stops with its words nor agrees: {got} / CPython {want[:2]}")
                elif got[:2] != want[:2]:
                    wrong.append(f"{row}: compiled {got} / CPython {want[:2]}")
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_every_stop_is_a_row() -> None:      # a name in the list is a row of the program's
    text = SWEEP.read_text(encoding="utf-8")
    for row in STOPS:
        assert f'@row("{row.removesuffix(" [plain]")}")' in text, row


if __name__ == "__main__":
    test_a_str_subclass_where_cpython_reads_an_exact_str()
    test_every_stop_is_a_row()
    print("ok")
