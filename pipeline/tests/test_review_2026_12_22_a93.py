"""Reviews A93 and A94 (codex gpt-6.3-astra, high effort, 2026-12-22, both of f3b9aae, the step of Question 103: A93 what
an exception lets go of first, around a chain's operands and elsewhere; A94 a set's table while it is searched): the
reviewers' programs that showed a difference, and the generated sweeps of the two classes that were fixed, each run on
both sides and the output compared whole (review_a93/*.txt; docs/reviews/2026-12-22-codex-astra-93-chain-lifetimes.md and
-94-set-table-during-search.md; RL-1328 to RL-1341). None prints an address or a hash.

Fixed, and held to CPython's answer on every row:

* unpacking (RL-1333; the sweep of the class): every assignment of two to four targets, starred at each place or not,
  whose target at each place fails in one of four ways (its key raises, its object raises, its attribute's store, its
  item's store), from a list, a tuple, an iterator, a display and bare values: 644 rows of when each value died. 440
  differed at f3b9aae, compiled and under eval2: the values not yet stored died the last first.
* cursor (RL-1339; the sweep of the class): where `pop` goes on after a set was emptied in one of fourteen ways (or not),
  at nineteen sizes, with pops before and a refill after, and 400 generated sequences of pops, adds, updates, copies,
  swapped bodies and growth: 7,876 rows, of which 1,493 differed at f3b9aae. popstate and finger are the reviewer's.
* cleanup, control, comps, resume (A93; RL-1328, RL-1330, RL-1332): a loop's iterator, the blocks of a `try` statement
  and a comprehension's variables on the exception edge. The compiled program was right; eval2 was not, and the same
  programs run under it here.
* interror, differror, itererror (A94; RL-1335, RL-1337): what `&`, `-`, `update`, `difference_update` and
  `intersection` let go of first when a comparison ends them. cached, nestedfrozen (RL-1336): two frozensets that both
  keep a hash. identity (RL-1340): an exact frozenset finds the key itself before it compares hashes. scatter: 6,000
  generated rows of two actions on a set of colliding keys, where two rows showed the cursor.

Open, with the author (Questions 104 and 105), and held to the rows that differ today, so that a change shows:

* reduced, structures (A93 finding 2, RL-1329): the items a sequence pattern takes apart die together, the last first.
* closing, unwind (finding 4, RL-1331): a `return` that a raising `finally` block ends lives into a handler of the same
  function. eval2 agrees with CPython on every row since the review.
* subjects, held, stack (finding 7, RL-1334): a loop's iterator dies before the `match` subject, the decorator or the
  chained assignment's value its body holds.
* construct, displayerror (A94 finding 9, RL-1341, and D-43's own rows): a set display whose add raises or finds a
  duplicate.
* twice, trim (A94 findings 5 and 6, RL-1338; D-58's class): a set whose table is replaced without being emptied; a
  compiled program starts the look-up again, CPython goes on where its allocator gave the old address again.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_22_a93
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).resolve().parent / "review_a93"
RUN = Path(__file__).resolve().parents[1] / "l2" / "run.py"
ROWS = {"cached": 1, "cleanup": 12, "closing": 125, "comps": 114, "construct": 7920, "control": 119, "cursor": 7876,
        "differror": 3, "displayerror": 4, "finger": 1, "held": 201, "identity": 1, "interror": 3, "itererror": 9,
        "nestedfrozen": 3, "popstate": 8736, "reduced": 7, "resume": 117, "scatter": 6000, "stack": 11, "structures": 105,
        "subjects": 131, "trim": 2, "twice": 2, "unpacking": 644, "unwind": 113}
# the lines (from 0) that differ compiled, of the programs whose findings are with the author
OPEN = {
    "reduced": [4, 5],
    "structures": [63, 64, 65],
    "closing": [1, 5, 6, 7, 8, 18, 19, 23, 24, 25, 26, 119, 120, 122, 123],
    "unwind": [3, 4, 5, 6, 10, 11, 12, 13, 17, 18, 19, 20, 24, 25, 26, 27, 31, 32, 33, 34, 38, 39, 40, 41, 45, 46, 47, 48,
               *range(52, 63), 112],
    "subjects": [10, 11, 12, 13, 31, 32, 33, 34, 52, 53, 54, 55, 73, 74, 75, 76, 94, 95, 96, 97, 115, 116, 117, 118, 128, 129],
    "held": [10, 11, 12, 13, 66, 67, 68, 69, 94, 95, 96, 97, 108, 109, 110, 111],
    "stack": [2, 3, 8, 9],
    "displayerror": [0, 1],
}
ANOTHER_TABLE = ("twice", "trim")
AGREEING = sorted(set(ROWS) - set(OPEN) - set(ANOTHER_TABLE) - {"construct"})
# under eval2: the programs of A93, and the unpacking's sweep. The cancelled return's rows agree there (closing, unwind)
EVAL2 = {"cleanup": [], "control": [], "comps": [], "resume": [], "closing": [], "unwind": [], "unpacking": [],
         "reduced": OPEN["reduced"], "structures": OPEN["structures"], "subjects": OPEN["subjects"], "held": OPEN["held"],
         "stack": OPEN["stack"]}


def _run(command: list[str], folder: Path, limit: int = 300) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    try:
        done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=limit,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return -1, "no end"
    return done.returncode, done.stdout


def _both(name: str, folder: Path) -> tuple[list[str], list[str]]:
    """The program's lines under CPython and compiled."""
    program = folder / "prog.py"
    program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
    want = _run([sys.executable, str(program)], folder)
    got = _run([str(build(program, "prog.py", notes=False))], folder)
    assert want[0] == 0 and got[0] == 0, (name, want[0], got[0], got[1][-300:])
    assert len(want[1].splitlines()) == ROWS[name], (name, len(want[1].splitlines()))
    return want[1].splitlines(), got[1].splitlines()


def _differing(want: list[str], got: list[str]) -> list[int]:
    return [i for i, (w, g) in enumerate(zip(want, got, strict=False)) if w != g]


@pytest.mark.parametrize("name", AGREEING)
def test_the_program_agrees(name: str) -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a93-"))
    try:
        want, got = _both(name, folder)
        if got != want:
            lines = _differing(want, got)
            raise AssertionError((name, len(want), len(got), len(lines), [(want[i], got[i]) for i in lines[:4]]))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@pytest.mark.parametrize("name", sorted(OPEN))
def test_the_rows_with_the_author(name: str) -> None:
    """The rows of findings that are the author's to decide differ as they did when the question was put, and no other."""
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a93-open-"))
    try:
        want, got = _both(name, folder)
        assert len(got) == len(want) and _differing(want, got) == OPEN[name], (name, len(got), _differing(want, got))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_a_display_that_does_not_end() -> None:
    """construct.txt: 7,920 rows of sets made in thirteen ways. The 255 that differ are all of a display, whose items a
    compiled program holds until the set is built (D-43, and RL-1341 where an add raises)."""
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a93-display-"))
    try:
        want, got = _both("construct", folder)
        lines = _differing(want, got)
        assert len(got) == len(want) and len(lines) == 255, (len(got), len(lines))
        assert {want[i].split()[1] for i in lines} == {"display"}, {want[i].split()[1] for i in lines}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@pytest.mark.parametrize("name", ANOTHER_TABLE)
def test_a_table_replaced_without_being_emptied(name: str) -> None:
    """D-58's class for a set (RL-1338): two `intersection_update`s, or removals that rebuild the table, inside the
    comparison. The compiled program starts the look-up again, at every run; CPython's answer is its allocator's."""
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a93-table-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))
        want = _run([sys.executable, str(program)], folder)
        got = _run([binary], folder)
        assert want[0] == got[0] == 0 and got == _run([binary], folder), (want[0], got[0])
        assert got[1].splitlines() == ["eq", "eq", "False"], got[1]                       # started again
        assert want[1].splitlines() in (["eq", "True"], ["eq", "eq", "False"]), want[1]    # went on, or the same
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@pytest.mark.parametrize("name", sorted(EVAL2))
def test_the_program_under_eval2(name: str) -> None:
    folder = Path(tempfile.mkdtemp(prefix="bella-a93-eval2-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        want = _run([sys.executable, str(program)], folder)
        got = _run([sys.executable, str(RUN), str(program)], folder, 600)
        assert want[0] == 0 and got[0] == 0, (name, want[0], got[0], got[1][-300:])
        lines = _differing(want[1].splitlines(), got[1].splitlines())
        assert len(want[1].splitlines()) == len(got[1].splitlines()) == ROWS[name] and lines == EVAL2[name], (name, lines)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    for program in AGREEING:
        test_the_program_agrees(program)
    for program in sorted(OPEN):
        test_the_rows_with_the_author(program)
    test_a_display_that_does_not_end()
    for program in ANOTHER_TABLE:
        test_a_table_replaced_without_being_emptied(program)
    for program in sorted(EVAL2):
        test_the_program_under_eval2(program)
    print(f"review A93 and A94: {len(ROWS)} programs agree, or differ where the author's questions say")
