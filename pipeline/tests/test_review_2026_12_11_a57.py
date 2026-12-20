"""Review A57 (codex, the gate's rows, `89d9583..9462257`; docs/reviews/2026-12-11-codex-astra-57-review.md). The review
found no regression of its range. Its one finding, RL-1203, is an older difference of a dict's table, registered by the
author as D-48 (Question 87): CPython rebuilds a table that held only exact strs at its first other key, so a later
lookup's probe sequence, and the number of times a colliding key's `__eq__` runs, can differ. The row holds both sides, so
neither changes without the register."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

# codex's program as it found it: the collision under seed 293 depends on the module's names, so it is kept verbatim
LOOKUPS = """class Watching(str):
    def __hash__(self) -> int:
        return hash("range")

    def __eq__(self, other: object) -> bool:
        if watching and other == "range":
            print("lookup")
        return False


def accumulate() -> int:
    result = 0
    for index in range(3):
        result += index
    return result


def replacement(stop: int) -> list[int]:
    return [stop]


watching = False
globals()[Watching("shadow")] = True
globals()["range"] = replacement
watching = True
print(accumulate())
"""


def both(text: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]] | None:
    if shutil.which("g++") is None:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(text, encoding="utf-8")
        env = dict(os.environ, PYTHONHASHSEED="293")
        ref = subprocess.run([sys.executable, "prog.py"], capture_output=True, text=True, check=False, env=env, cwd=tmp)
        got = subprocess.run([str(build(prog, str(prog)))], capture_output=True, text=True, check=False, env=env, cwd=tmp)
    return ref, got


def test_a_lookup_after_a_dicts_first_non_str_key_compares_as_its_own_table_has_it() -> None:
    """RL-1203: the globals, rebuilt at the str subclass key, probe the colliding key twice for `range`. The compiled table, never
    rebuilt then, once: D-48, from 2026-12-11 until the table got its kind on 2026-12-20 (Question 95)."""
    runs = both(LOOKUPS)
    if runs is None:
        return
    for side in runs:
        assert (side.returncode, side.stdout) == (0, "lookup\nlookup\n3\n"), side
