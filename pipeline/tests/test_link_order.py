"""The runtime is linked first (D5 of docs/phase2-work-list.md, 2026-12-04).

C++ keeps one copy of each inline function, the first definition the linker meets. With the runtime an archive linked after
the program's units, that was the first unit's copy, often one of a standard-library unit built at -O0, and the runtime's
out-of-line calls (std::string's move and size(), Str::index()) ran it: the benchmark's strings, dicts and json.dumps rows
took a quarter more time. Linked with all its members first (pipeline/build.py, RUNTIME_FIRST), the runtime's own copies win.

The test reads the symbol tables: for every inline function the archive defines (a weak symbol), the binary's copy has the
size of the copy in the first member that defines it, the one the linker meets first. A unit's copy built with other flags
differs in size; a copy of the same size from elsewhere would be the same code.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from pipeline.build import build, runtime_library


def weak_sizes(nm_output: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for line in nm_output.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[2] in ("W", "V"):
            sizes.setdefault(parts[3], int(parts[1], 16))
    return sizes


def test_the_runtimes_inline_functions_are_its_own_copies() -> None:
    if shutil.which("g++") is None or shutil.which("nm") is None:
        return
    lib = runtime_library()
    # nm lists an archive's members in their order, each under its name: the first definition is the linker's choice
    archive = subprocess.run(["nm", "-S", "--defined-only", str(lib)], capture_output=True, text=True, check=True).stdout
    first: dict[str, int] = {}
    for name, size in weak_sizes(archive).items():
        first.setdefault(name, size)
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("parts = [str(i) + '-' + hex(i) for i in range(3)]\nprint(''.join(parts))\n", encoding="utf-8")
        exe = build(prog, "prog.py", notes=False)
        linked = subprocess.run(["nm", "-S", "--defined-only", str(exe)], capture_output=True, text=True, check=True).stdout
    sizes: dict[str, int] = {}
    for line in linked.splitlines():
        parts = line.split()
        if len(parts) == 4:
            sizes.setdefault(parts[3], int(parts[1], 16))
    shared = [name for name in first if name in sizes]
    other = sorted(name for name in shared if sizes[name] != first[name])
    assert len(shared) > 500, len(shared)            # 816 in the benchmark rows program on 2026-12-04
    assert not other, f"{len(other)} of {len(shared)} inline functions are another unit's copy, e.g. {other[:5]}"
    assert "_ZN5bella3Str5indexEv" in shared        # the one the strings row called out of line
