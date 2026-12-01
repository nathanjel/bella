"""The class of RL-939 and RL-941, swept (owed since review A43, RL-1076): what a class holds. CPython's type object keeps the
objects it is given (ht_name, ht_qualname, ht_slots, tp_bases, the tuple of a metaclass's mro(), the namespace's entries,
__module__ and __doc__) and lets them go when they are replaced or the class dies. class_holds_sweep.txt's 25 rows print,
for each part, whether it is the object given and the same at each read, and whether a part made of a str subclass's object
is held while the class lives and let go of after. One build, one process a row on each side: a row agrees whole, or stops
by name with the words class_holds_stops.txt gives it (a stop that agrees now fails, to be taken out of the list).

Run under pytest or directly: python3 -m pipeline.tests.test_class_holds_sweep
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
SWEEP = HERE / "class_holds_sweep.txt"
STOPS = dict(line.split("\t", 1) for line in (HERE / "class_holds_stops.txt").read_text(encoding="utf-8").splitlines() if line)


def _run(command: list[str], folder: Path) -> tuple[int, str, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=120, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout, done.stderr


def test_what_a_class_holds() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-holds-"))
    try:
        program = folder / "prog.py"
        program.write_text(SWEEP.read_text(encoding="utf-8"), encoding="utf-8")
        rows = _run([sys.executable, str(program), "list"], folder)[1].splitlines()
        assert len(rows) == 25, len(rows)
        binary = str(build(program, "prog.py", notes=False))

        def both(row: str) -> tuple[str, tuple[int, str, str], tuple[int, str, str]]:
            return row, _run([sys.executable, str(program), row], folder), _run([binary, row], folder)

        wrong = []
        with ThreadPoolExecutor(max_workers=int(os.environ.get("BELLA_JOBS", "8"))) as pool:
            for row, want, got in pool.map(both, rows):
                if row in STOPS:
                    stopped = got[0] == 70 and f"bella: not implemented: {STOPS[row]} (" in got[2]
                    if got[:2] == want[:2]:
                        wrong.append(f"{row}: agrees now: take it out of class_holds_stops.txt")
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
        assert f"def {row}() -> None:" in text, row


if __name__ == "__main__":
    test_what_a_class_holds()
    test_every_stop_is_a_row()
    print("ok")
