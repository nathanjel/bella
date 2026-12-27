"""The oracle's types made in a process of their own (`python -m pipeline.oracle`), for eval2's runner (pipeline/l1/run.py): the
program runs in the runner's process, and mypy there leaves its traces where the program looks (an atexit callback C-7-54 counted,
a finaliser C-9-09 missed at the exit, the collector's state C-7-77 reads; 2026-12-09). This module imports no mypy, nor
pipeline/oracle.py, which does."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from pipeline.l1.grammar import DialectError
from pipeline.typevocab import Typed


def program_types_apart(program: Path) -> dict[Path, list[Typed]]:
    """pipeline/oracle.py's `program_types` for the program, from a child process; refuses as it refuses."""
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run([sys.executable, "-m", "pipeline.oracle", str(program.resolve())], capture_output=True, encoding="utf-8",
                          check=False, cwd=root)
    if proc.returncode != 0:
        raise RuntimeError(f"the type oracle failed:\n{proc.stderr}")
    answer = json.loads(proc.stdout)
    if "refused" in answer:
        raise DialectError(answer["refused"])
    return {Path(p): [Typed(*row) for row in rows] for p, rows in answer["types"].items()}
