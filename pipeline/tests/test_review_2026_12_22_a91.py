"""Reviews A91 and A92 (codex gpt-6.3-astra, high effort, 2026-12-22, both of ad7bebc, the step that answered A88 to A90:
A91 a set as a key, a list's room and sizes no host has, A92 the codecs' errors): the 24 reductions, the sweep of the
class the one finding an ordinary program reaches belongs to, and the reviewers' own sweeps that showed the findings, each
run on both sides, the output compared whole (review_a91/*.txt, review_a91_hints.txt;
docs/reviews/2026-12-22-codex-astra-91-set-keys-list-room-sizes.md and -92-codec-errors.md; RL-1307 to RL-1326).
The programs are held to CPython's answers of the day they run: none prints an address or a hash.

* reductions (RL-1307 to RL-1326): the sixteen reductions of A91 and the eight of A92, in the reports' order.
* keyword_names (RL-1320): a keyword's name that came through a `**` mapping and is not the interned str, at 115 built-ins,
  methods and functions that take keywords, each called with names made at run time, interned and written, and with a
  name no parameter has: 433 calls. The bytes and bytearray methods, `bytes()`, `bytearray()`, `str()`, `list.sort` and
  `sorted` had compared the name's address alone (17 places); case C-3-122 holds the same for a typed program.
* views (A91; RL-1310): a set subclass whose `__len__`, `__iter__` and `__contains__` answer other than its contents, and
  five other operands, against a set's and a dict view's methods and operators: 3,990 rows with every call made.
* mutation (A91; RL-1311): a set whose table an element's `__eq__` or a key's `__hash__` clears, replaces, grows, shrinks
  or swaps for another of the same size while it is searched: 2,304 rows.
* special (A91; RL-1309): `__len__` and `__length_hint__` as descriptors, on metaclasses and on subclasses of built-ins,
  where a list, a tuple, bytes or a bytearray is made of the object: 800 rows.
* visible, finish, byte_sources (A91; RL-1313, RL-1315 to RL-1317): what the source's own code sees of a list or a
  bytearray being initialised, extended or assigned to; when an iterator and its items die; which error comes first
  where bytes are made of an iterable (constructors, `extend`, slice assignment, `int.from_bytes`): 1,592 rows.
* hints (A91; RL-1307): a hint of 2**60 and more from an iterator that gives three items, at sixteen places a list, a
  tuple, bytes or a bytearray takes an iterable, one process a row: 112 rows, of which six are D-37's (a bytes object
  within 33 bytes of a ssize_t's end) and are held as such.
* refill (RL-1327, the session's; D-58's class): a set that an element's `__eq__` empties and fills again with the same
  elements while it is searched, three ways of refilling, seven sizes, four operations: 168 rows. A compiled program
  starts the look-up again wherever the set took another table (a count of them, SetObject::tables); CPython knows a
  table by its address, which its allocator may give again, and then goes on. The 40 rows where a set of more than four
  elements is cleared and filled again are held to that: the compiled program started again (but `add`, which a true
  answer ends before the table is looked at, in the C as here), and CPython's row is the same or the one that went on.
  The other 128 rows agree.
* arguments, validation, integers, sources, longnames (A92; RL-1319 to RL-1323): the arguments of the codec functions,
  `bytes.decode`, `str.encode`, `bytes()`, `bytearray()`, `int.from_bytes` and `int.to_bytes`: wrong types, None, names
  given twice, too many, a null or a lone surrogate in a name, the order the errors come in, type names past the
  formatter's cut: 5,851 rows.
* construction, reinit, changing (A92; RL-1324 to RL-1326): a UnicodeError made of a memoryview, one whose `__init__`
  never ran or ran twice, and one whose fields change while `str()` reads them: 632 rows.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_22_a91
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).resolve().parent / "review_a91"
HINTS = Path(__file__).resolve().parent / "review_a91_hints.txt"
REFILL = Path(__file__).resolve().parent / "review_a91_refill.txt"
PROGRAMS = sorted(p.stem for p in HERE.glob("*.txt"))
ROWS = {"arguments": 4572, "byte_sources": 280, "changing": 372, "construction": 49, "finish": 528, "integers": 276,
        "keyword_names": 436, "longnames": 672, "mutation": 2304, "reductions": 71, "reinit": 211, "sources": 114,
        "special": 800, "validation": 217, "views": 3990, "visible": 784}
# the compiled row runs under a cap on its address space: a size that is not refused is then an error, not a full host
CAPPED = ("import os, resource, sys\n"
          "resource.setrlimit(resource.RLIMIT_AS, (16 << 30, 16 << 30))\n"
          "os.execv(sys.argv[1], sys.argv[1:])\n")


def _run(command: list[str], folder: Path, limit: int = 300) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    try:
        done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=limit,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return -1, "no end"
    return done.returncode, done.stdout


@pytest.mark.parametrize("name", PROGRAMS)
def test_the_program_agrees(name: str) -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a91-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        want = _run([sys.executable, str(program)], folder)
        got = _run([str(build(program, "prog.py", notes=False))], folder)
        assert want[0] == 0 and len(want[1].splitlines()) == ROWS[name], (name, want[0], len(want[1].splitlines()), want[1][:200])
        if got != want:
            pairs = [(w, g) for w, g in zip(want[1].splitlines(), got[1].splitlines(), strict=False) if w != g]
            raise AssertionError((name, got[0], len(want[1].splitlines()), len(got[1].splitlines()), len(pairs), pairs[:4]))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_a_hint_no_host_has_room_for() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a91-hints-"))
    try:
        program = folder / "prog.py"
        program.write_text(HINTS.read_text(encoding="utf-8"), encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))

        def row(i: int) -> tuple[int, tuple[int, str], tuple[int, str]]:
            return (i, _run([sys.executable, "-c", CAPPED, sys.executable, str(program), str(i)], folder, 10),
                    _run([sys.executable, "-c", CAPPED, binary, str(i)], folder, 10))

        with ThreadPoolExecutor(max_workers=int(os.environ.get("BELLA_JOBS", "8"))) as pool:
            rows = list(pool.map(row, range(112)))
        assert all(want[0] == 0 and want[1].count("\n") == 1 for _, want, _ in rows), [r for r in rows if r[1][0] != 0][:3]
        differing = [(i, want, got) for i, want, got in rows if want != got]
        # D-37: bytes(it) and bytearray.extend(it) with a hint within 33 bytes of a ssize_t's end are OverflowError by
        # CPython's own check of the size, which a compiled program says as its allocation's MemoryError
        registered = [(i, want, got) for i, want, got in differing
                      if want[0] == got[0] == 0 and " OverflowError " in want[1]
                      and got[1] == want[1].replace(" OverflowError ", " MemoryError ")]
        assert [i for i, _, _ in differing] == [i for i, _, _ in registered] == [43, 45, 59, 61, 75, 77], differing[:6]
        answers = {want[1].split()[2] for _, want, _ in rows}
        assert {"MemoryError", "OverflowError", "ok"} <= answers, answers
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_a_set_refilled_while_it_is_searched() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a91-refill-"))
    try:
        program = folder / "prog.py"
        program.write_text(REFILL.read_text(encoding="utf-8"), encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))
        want = _run([sys.executable, str(program)], folder)
        got = _run([binary], folder)
        assert want[0] == got[0] == 0 and got == _run([binary], folder), (want[0], got[0])
        rows = list(zip(want[1].splitlines(), got[1].splitlines(), strict=True))
        assert len(rows) == 168, len(rows)
        another_table = [(w, g) for w, g in rows if g.split()[1] == "clear" and int(g.split()[0]) >= 5]
        assert len(another_table) == 40, len(another_table)
        for w, g in rows:
            if (w, g) not in another_table:
                assert w == g, (w, g)
        for w, g in another_table:
            size, how, answer, operation = g.split()[:4]
            if operation == "add" and answer == "True":
                assert w == g and g.endswith("['eq']"), (w, g)       # found: set_add_entry looks at no table then
                continue
            assert g.endswith("['eq', 'eq']"), g                     # compiled: started again
            assert w == g or w.endswith(" ['eq']"), (w, g)           # CPython: the same, or it went on (D-58's class)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_there_are_sixteen() -> None:
    assert PROGRAMS == sorted(ROWS), PROGRAMS


if __name__ == "__main__":
    for program_name in PROGRAMS:
        test_the_program_agrees(program_name)
    test_a_hint_no_host_has_room_for()
    test_a_set_refilled_while_it_is_searched()
    test_there_are_sixteen()
    print("ok")
