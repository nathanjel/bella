"""json's walks in C++ (runtime/src/json.cpp, Question 70's cost item): what a program sees of them is CPython's.

The scanner's and the encoder's walks, scanstring and the escapes moved on 2026-11-30 from the _json prelude's Python into the
runtime's C++, in Modules/_json.c's shape: a level of nested data takes a few hundred bytes of stack there, where the compiled
Python took two kilobytes and CPython's C about 150, and a document is encoded or decoded about thirty times faster. The sweep
holds what the move could change, row by row against CPython (`json_walk_sweep.txt`): every escape of every character to
U+3100 and past the BMP, lone surrogates; the scanner's every error with its position, its hooks, its memo, a subclass of str
as the document; the encoder's keys and values of each kind and their subclasses, containers of each kind (an items() of the
program's, a frozendict whose __len__ lies, a list whose __iter__ does), the notes a failing item adds (%T is the qualified
name: `Outer.L`, `collections.OrderedDict`), a note whose repr or add_note fails, circular references, markers the default
function sees or takes away, mutation under the walk, the indent cache and the separators, and the stack's RecursionError
with the C's words. Each row runs in its own process on both sides, the output compared whole.

And the depth: under a stack of 8 MiB, json.dumps of nested lists reaches at least 20 000 levels compiled (CPython's C about
58 000; the compiled prelude reached 3 961).

Run under pytest or directly: python3 -m pipeline.tests.test_json_walk
"""
from __future__ import annotations

import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.build import build

HERE = Path(__file__).resolve().parent
DEPTH = """import json, sys
def nested(n):
    v = []
    for _ in range(n):
        v = [v]
    return v
low, high = 1, int(sys.argv[1])
while low < high:                                # the deepest that encodes
    mid = (low + high + 1) // 2
    try:
        json.dumps(nested(mid))
        low = mid
    except RecursionError:
        high = mid - 1
print(low)
"""


def _run(command: list[str], folder: Path) -> tuple[int, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONWARNINGS": "ignore"}
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=folder, timeout=300, stdin=subprocess.DEVNULL)
    return done.returncode, re.sub(r" at 0x[0-9a-f]+", "", done.stdout) + ("" if done.returncode == 0 else done.stderr[-300:])


def test_the_walks_are_cpythons() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-jsonwalk-"))
    try:
        program = folder / "prog.py"
        program.write_text((HERE / "json_walk_sweep.txt").read_text(encoding="utf-8"), encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))
        count = int(_run([sys.executable, str(program), "count"], folder)[1])
        assert count >= 35, count
        with ThreadPoolExecutor(max_workers=4) as pool:
            reference = list(pool.map(lambda row: _run([sys.executable, str(program), str(row)], folder), range(count)))
            compiled = list(pool.map(lambda row: _run([binary, str(row)], folder), range(count)))
        wrong: list[str] = []
        for row, (want, got) in enumerate(zip(reference, compiled, strict=True)):
            assert want[0] == 0, (row, want)
            if got != want:
                wrong.append(f"{row}: compiled {got[1].strip()[:300]!r} (status {got[0]}), CPython {want[1].strip()[:300]!r}")
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _stack_of_8_mib() -> None:
    resource.setrlimit(resource.RLIMIT_STACK, (8 << 20, 8 << 20))


def test_a_level_of_the_walk_is_a_few_hundred_bytes() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-jsondepth-"))
    try:
        program = folder / "prog.py"
        program.write_text(DEPTH, encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))
        done = subprocess.run([binary, "200000"], capture_output=True, text=True, cwd=folder, timeout=300, stdin=subprocess.DEVNULL,
                              preexec_fn=_stack_of_8_mib)
        assert done.returncode == 0, done.stderr[-500:]
        assert int(done.stdout) >= 20_000, done.stdout
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_the_walks_are_cpythons()
    test_a_level_of_the_walk_is_a_few_hundred_bytes()
    print("ok")
