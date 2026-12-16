"""The compiled program's allocator (Question 93, 2026-12-16; docs/licences.md L-12): mimalloc 3.7.2, a member of the runtime
library compiled as C++ with its static override (pipeline/build.py, ALLOCATOR).

* The binary defines the `malloc` family and `operator new` and `delete` and exports them, so the C library's and libstdc++'s
  calls reach them too, not glibc's.
* No `MIMALLOC_*` variable in the environment changes what the program prints (MI_NO_GETENV): with verbose output, statistics
  and error messages asked for, a program's streams are CPython's.
* A request the allocator cannot serve is MemoryError (C-8-28 and C-7-104 hold that over the corpus).

Run under pytest or directly: python3 -m pipeline.tests.test_allocator
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

PROGRAM = textwrap.dedent('''
    items = {str(i): [i] * 3 for i in range(2000)}
    del items["7"]
    print(len(items), sum(len(v) for v in items.values()))
    try:
        bytearray(1 << 62)
    except MemoryError:
        print("MemoryError")
''')
ASKING = {"MIMALLOC_VERBOSE": "1", "MIMALLOC_SHOW_STATS": "1", "MIMALLOC_SHOW_ERRORS": "1", "MIMALLOC_ARENA_EAGER_COMMIT": "1"}


def test_the_allocator_is_the_processs_and_reads_no_environment() -> None:
    if not _HAVE_CXX:
        return
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(PROGRAM, encoding="utf-8")
        exe = build(prog, "prog.py", notes=False)
        defined = subprocess.run(["nm", "-D", "--defined-only", str(exe)], capture_output=True, text=True, check=True).stdout
        names = {line.split()[-1] for line in defined.splitlines() if line.split()[1:2] == ["T"]}
        assert {"malloc", "free", "calloc", "realloc", "posix_memalign", "aligned_alloc", "_Znwm", "_ZdlPv"} <= names, names
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("MIMALLOC_")}, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, cwd=tmp, env=env)
        for extra in ({}, ASKING):
            got = subprocess.run([str(exe)], capture_output=True, text=True, check=False, cwd=tmp, env={**env, **extra})
            assert (got.returncode, got.stdout, got.stderr) == (ref.returncode, ref.stdout, ref.stderr), (extra, got.stderr[-500:])


if __name__ == "__main__":
    test_the_allocator_is_the_processs_and_reads_no_environment()
    print("ok")
