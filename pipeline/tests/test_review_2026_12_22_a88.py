"""Reviews A88 to A90 (codex gpt-6.3-astra, high effort, 2026-12-22, all of 7f57999: A88 the escape codecs and UTF-7,
A89 charmap, the tables, the Python codecs and the search, A90 truths, `is` and `in` and repetition in typed code) and
the session's probe of sizes no host has (review A85's section C): the reviewers' reductions and the session's sweeps of
the classes the findings belong to, each run on both sides, the output compared whole (review_a88/*.txt,
review_a88_sizes.txt; docs/reviews/2026-12-22-codex-astra-88-escape-utf7.md to -90-truths-is-in.md; RL-1295 to RL-1306).
The programs are held to CPython's answers of the day they run: none prints an address or a hash.

* reductions (RL-1298, RL-1301 to RL-1303, RL-1305, RL-1306): the twelve reductions the runtime answers as CPython since.
* set_keys (RL-1298): a set looked for in a set. Nineteen keys (sets, frozensets, instances of subclasses with a hash that
  answers or raises a TypeError, a subclass of it, a ValueError or a KeyError, and keys that are no set) by seven stored
  elements (frozensets; one whose `__eq__` answers, refuses or raises) by four containers by `in`, `not in`,
  `__contains__` bound and from the type, `discard` and `remove`: 2,660 rows of the answer, what each comparison was given
  and whether an error's message was asked for. Membership looks for the key itself under the hash its items would have
  frozen, once, and only where a set's own hash raised a TypeError; `discard` and `remove` look twice.
* sizes (RL-1295): 612 rows of an object no host has memory for, one process a row on each side with ten seconds and
  16 GiB of address space: a str justified or centred (four fills by four texts: the characters' width decides where
  the size passes a ssize_t), filled, tabbed and formatted, bytes and bytearray the same, an int shifted left. CPython
  says MemoryError or OverflowError at each; a compiled program had stopped by name at 23, said OverflowError at 4 and
  read a range of that length item by item at 7. Nine rows are D-37's and are held as such.
* length_hints (RL-1304): an iterable's length hint where a list, bytes or a bytearray is made of it: 23 forms by 17
  hints (true, false, huge, no int, an error) from `__length_hint__` and from `__len__`, with the order of the calls.
  The room is made before an item is read: a hint no host has memory for is MemoryError at once.
* conversions (RL-1296): an int where the C reads a C integer, with values around 2**62 (where the immediates end),
  2**63 and 2**64: 40 places by 15 values, the exception and its words.
* unicode_error_positions (RL-1305, RL-1306): a UnicodeError's two positions given, set and printed, to the ends of a
  ssize_t and past them; a punycode position of 17, 18 and more digits.
* argument_names (RL-1302): the codec functions' argument errors name None `None` and a type by the first 50 bytes of
  its name, 100 where a buffer was asked for, a character the cut would split left out.
* name_capsule_other, name_capsule_kept (RL-1303): `\\N{...}` takes the name table from unicodedata's capsule by its
  name, fetched at the first use and kept.
* first_error_args (RL-1301): a codec's error after an earlier one of the same call. 164,416 rows of fifteen decoders
  and eleven encoders by eight handlers by inputs put together from good and bad pieces; in 1,754 of them CPython's
  exception holds the first error in its `args` and the last in its attributes (surrogateescape and surrogatepass in
  UTF-8, UTF-16, UTF-32, UTF-7 and the character maps).

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_22_a88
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

HERE = Path(__file__).resolve().parent / "review_a88"
SIZES = Path(__file__).resolve().parent / "review_a88_sizes.txt"
PROGRAMS = sorted(p.stem for p in HERE.glob("*.txt"))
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
    folder = Path(tempfile.mkdtemp(prefix="bella-a88-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        want = _run([sys.executable, str(program)], folder)
        got = _run([str(build(program, "prog.py", notes=False))], folder)
        assert want[0] == 0 and len(want[1].splitlines()) >= 5, (name, want[0], want[1][:200])
        if got != want:
            pairs = [(w, g) for w, g in zip(want[1].splitlines(), got[1].splitlines(), strict=False) if w != g]
            raise AssertionError((name, got[0], len(want[1].splitlines()), len(got[1].splitlines()), len(pairs), pairs[:4]))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_an_object_of_a_size_no_host_has() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a88-sizes-"))
    try:
        program = folder / "prog.py"
        program.write_text(SIZES.read_text(encoding="utf-8"), encoding="utf-8")
        status, count = _run([sys.executable, str(program)], folder)
        assert status == 0 and int(count) == 612, (status, count)
        binary = str(build(program, "prog.py", notes=False))

        def row(i: int) -> tuple[int, tuple[int, str], tuple[int, str]]:
            return (i, _run([sys.executable, str(program), str(i)], folder, 10),
                    _run([sys.executable, "-c", CAPPED, binary, str(i)], folder, 10))

        with ThreadPoolExecutor(max_workers=int(os.environ.get("BELLA_JOBS", "8"))) as pool:
            rows = list(pool.map(row, range(1, int(count) + 1)))
        differing = [(i, want, got) for i, want, got in rows if want != got]
        # D-37: a bytes object within 33 bytes of a ssize_t's end is OverflowError by CPython's own check of the size, which
        # a compiled program says as its allocation's MemoryError; nine rows, all of 2**63-1
        registered = [(i, want, got) for i, want, got in differing
                      if want[0] == got[0] == 0 and want[1].endswith("2**63-1 OverflowError\n")
                      and got[1] == want[1].replace("OverflowError", "MemoryError")]
        assert len(differing) == len(registered) == 9, (len(differing), len(registered), differing[:6])
        answers = {want[1].split()[-1] for _, want, _ in rows}
        assert {"MemoryError", "OverflowError"} <= answers and all(want[0] == 0 for _, want, _ in rows), answers
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_there_are_nine() -> None:
    assert len(PROGRAMS) == 9, PROGRAMS


if __name__ == "__main__":
    for program_name in PROGRAMS:
        test_the_program_agrees(program_name)
    test_an_object_of_a_size_no_host_has()
    print("ok")
