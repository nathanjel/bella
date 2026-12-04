"""The classes of RL-926 and RL-934, swept (owed since review A43, RL-1076; the final round's A3): what the exit does with a
program's values on the namespaces the runtime keeps, and with an exception raised in one of the exit's steps. exit_sweep.txt's
90 rows (`list`) each store a value with a finaliser on one module's namespace, or make one step of the exit raise ValueError,
KeyboardInterrupt or SystemExit. One build, one process a row on each side: a row agrees in its exit status, its output and
the report lines of its error output (what the exit reports as ignored, sys.excepthook's failure; the addresses cut, the
tracebacks' lines left to D-06 and D-28).

The sweep found one class, RL-1123, registered as D-36 (the author's decision, 2026-12-03, narrowed 2026-12-04): a value the
program stored on the namespace of a module CPython writes in C is let go of before the main module's values at the exit, where
CPython lets it go after them (34 rows: the runtime keeps those modules for its own code). Two more rows differ the same way,
`collections` and `functools`: their namespace and the main module's go in one collection in another order (D-04).
exit_differs.txt lists the 36; each must still differ, and only in that order (the same status, the same lines, the same
reports): one that agrees now fails, to be taken out of the list.

Run under pytest or directly: python3 -m pipeline.tests.test_exit_sweep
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
SWEEP = HERE / "exit_sweep.txt"
DIFFERS = set((HERE / "exit_differs.txt").read_text(encoding="utf-8").split())
REPORTS = ("Exception ignored", "Error in sys.excepthook", "Original exception was")


def _reports(stderr: str) -> list[str]:
    """The lines of the error output that the exit's own reports begin with, each cut before an address."""
    return [line.split(" at 0x")[0] for line in stderr.splitlines() if line.startswith(REPORTS)]


def _run(command: list[str], folder: Path) -> tuple[int, str, list[str], str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=120, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout, _reports(done.stderr), done.stderr


def test_what_the_exit_does() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-exit-"))
    try:
        program = folder / "prog.py"
        program.write_text(SWEEP.read_text(encoding="utf-8"), encoding="utf-8")
        rows = _run([sys.executable, str(program), "list"], folder)[1].splitlines()
        assert len(rows) == 90, len(rows)
        assert DIFFERS <= set(rows), DIFFERS - set(rows)
        binary = str(build(program, "prog.py", notes=False))

        def both(row: str) -> tuple[str, tuple[int, str, list[str], str], tuple[int, str, list[str], str]]:
            return row, _run([sys.executable, str(program), row], folder), _run([binary, row], folder)

        wrong = []
        with ThreadPoolExecutor(max_workers=int(os.environ.get("BELLA_JOBS", "8"))) as pool:
            for row, want, got in pool.map(both, rows):
                if row in DIFFERS:
                    if got[:3] == want[:3]:
                        wrong.append(f"{row}: agrees now: take it out of exit_differs.txt (D-36)")
                    elif (got[0], sorted(got[1].splitlines()), got[2]) != (want[0], sorted(want[1].splitlines()), want[2]):
                        wrong.append(f"{row}: differs other than in D-36's order: {got[:3]} {got[3][-300:]!r} / CPython {want[:3]}")
                elif got[:3] != want[:3]:
                    wrong.append(f"{row}: compiled {got[:3]} {got[3][-300:]!r} / CPython {want[:3]}")
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_what_the_exit_does()
    print("ok")
