"""Reviews A81 to A84 (codex gpt-6.3-astra, high effort, 2026-12-22; A81 of 0d6d283, A82 of 8c54491, A83 of 72ef658, A84
of the plan for `is` and `in` where they stand): the reviewers' programs and the session's sweeps of the two classes the
reviews found, each run on both sides, the output compared whole (review_a81/*.txt, review_a81_sizes.txt;
docs/reviews/2026-12-22-codex-astra-81.md to -84-plan.md; RL-1281 to RL-1292).

* reflected_dispatch (RL-1281): whether the right operand's reflected method goes first is asked of the two classes
  (`getattr(type(right), name)`, `getattr(type(left), name)`, `!=`), not read off the classes' entries as they stand:
  a descriptor's `__get__` runs with no instance, and two descriptors that give one function are no override.
* statement_lines, statement_lines_more (RL-1283): the line a statement of several lines stands at when its last part
  runs (a `return` whose value spans lines, `not` over a call below it, a display's and a call's starred items): the
  session's sweep of the class, one function a shape, each printing the lines a tracing-free program can see (a
  finaliser's and an `__index__`'s caller line).
* repeat_large, repeat_rows and the sizes (RL-1284): a sequence repeated to a size no host has is MemoryError or
  OverflowError as CPython says, an empty one is empty whatever the count, and nothing is multiplied before it is
  checked. review_a81_sizes.txt is the sweep: 18 sources (list, tuple, str of three widths, bytes, bytearray; empty, one
  item, four) by 8 counts by 3 forms (`s * n`, `n * s`, `s *= n`), one process a row on each side with ten seconds and
  16 GiB of address space, since a row that went wrong filled memory or never ended (360 of the 432 differed before).
  repeat_blocks is the session's, for the copy that followed the fix (each item's references taken at once, the items
  copied in blocks): lists and tuples of one to four items by seven counts, new, reflected and in place, with what the
  result holds, which objects are the same, and the moment each item dies (a count too few or too many shows there).
* counted_bounds, counted_turns, counted_binding, float_numbers, power_oracle (A81); entry_ownership, entry_binding,
  entry_frames, entry_width (A82); sum_stages, sum_walk, sum_lifetimes (A83); is_in_controls, is_in_forms,
  is_in_members (A84): the reviewers' controls, in which no difference was predicted or found; they hold the rows the
  reviews asked the cases for (a two-clause comprehension in a lambda, a guarded site under a deleted and a shadowed
  `range`, one object passed twice, a reducer that keeps its arguments, a scan resumed after a mutation).
  is_in_members stands without the reviewer's last three rows, which assign `__class__`: that is [P2+] (specification
  section 3) and a compiled program stops there by name (the stop is held by test_review_2026_11_26_f48).

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_22_a81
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

HERE = Path(__file__).resolve().parent / "review_a81"
SIZES = Path(__file__).resolve().parent / "review_a81_sizes.txt"
PROGRAMS = sorted(p.stem for p in HERE.glob("*.txt"))
# the compiled row runs under a cap on its address space: a size that is not refused is then an error, not a full host
CAPPED = ("import os, resource, sys\n"
          "resource.setrlimit(resource.RLIMIT_AS, (16 << 30, 16 << 30))\n"
          "os.execv(sys.argv[1], sys.argv[1:])\n")


def _run(command: list[str], folder: Path, limit: int = 120) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    try:
        done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=limit,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return -1, "no end"
    return done.returncode, done.stdout


@pytest.mark.parametrize("name", PROGRAMS)
def test_the_reviewers_program_agrees(name: str) -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a81-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        want = _run([sys.executable, str(program)], folder)
        got = _run([str(build(program, "prog.py", notes=False))], folder)
        assert got == want, (name, got, want)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_a_sequence_repeated_to_a_size_no_host_has() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-a81-sizes-"))
    try:
        program = folder / "prog.py"
        program.write_text(SIZES.read_text(encoding="utf-8"), encoding="utf-8")
        status, count = _run([sys.executable, str(program)], folder)
        assert status == 0 and int(count) == 432, (status, count)
        binary = str(build(program, "prog.py", notes=False))

        def row(i: int) -> tuple[int, tuple[int, str], tuple[int, str]]:
            return (i, _run([sys.executable, str(program), str(i)], folder, 10),
                    _run([sys.executable, "-c", CAPPED, binary, str(i)], folder, 10))

        with ThreadPoolExecutor(max_workers=int(os.environ.get("BELLA_JOBS", "8"))) as pool:
            rows = list(pool.map(row, range(int(count))))
        differing = [(i, want, got) for i, want, got in rows if want != got]
        assert not differing, (len(differing), differing[:6])
        answers = {want[1].split()[-1] for _, want, _ in rows}
        assert {"MemoryError", "OverflowError"} <= answers and all(want[0] == 0 for _, want, _ in rows), answers
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_there_are_twenty_one() -> None:
    assert len(PROGRAMS) == 21, PROGRAMS


if __name__ == "__main__":
    for program_name in PROGRAMS:
        test_the_reviewers_program_agrees(program_name)
    test_a_sequence_repeated_to_a_size_no_host_has()
    print("ok")
