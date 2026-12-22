"""Review R51 (A51, S51, the external review of phase 1): the rows a conformance case cannot hold. The cases C-3-98, C-3-99,
C-6-30, C-7-102 to C-7-104 and C-8-28 hold the rest, and test_type_new_order.py sweeps RL-1124's class.

RL-1143 (the author's decision of 2026-12-03, A): a submodule the pinned CPython has of a standard-library package the build
compiles, where the build has none of it, stops by name when imported, however it is imported: where it was a
ModuleNotFoundError a program could take a fallback for (`logging.handlers` imports pickle, [P2+], at its top). CPython imports
it, so the row is a stop and no case. A codec the build lacks is still not installed (D-20: the codec search takes its
ModuleNotFoundError), and a package of the program's own is the program's.

RL-1136 (A): an allocation no host can give, uncaught, is reported as an uncaught MemoryError, exit status 1.

Run under pytest or directly: python3 -m pipeline.tests.test_review_2026_12_03_r51
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build
from pipeline.tests.test_compiled_imports import same

SUBMODULE = """\
import sys
import importlib
import logging
print("start")
how = sys.argv[1]
try:
    if how == "statement":
        import logging.handlers
    elif how == "from":
        from logging import handlers
    elif how == "import_module":
        importlib.import_module("logging.handlers")
    elif how == "json":
        import json.tool
    elif how == "codec":
        import codecs
        codecs.lookup("shift_jis")
except (ImportError, LookupError) as e:
    print("fallback", type(e).__name__)
print("imported")
"""
STOPS = {"statement": "logging.handlers", "from": "logging.handlers", "import_module": "logging.handlers", "json": "json.tool"}


def test_a_missing_stdlib_submodule_stops_by_name() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp, "main.py")
        main.write_text(SUBMODULE, encoding="utf-8")
        binary = str(build(main, "main.py", notes=False))
        for how, name in STOPS.items():
            ref = subprocess.run([sys.executable, str(main), how], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            assert (ref.returncode, ref.stdout) == (0, "start\nimported\n"), (how, ref)
            got = subprocess.run([binary, how], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            assert (got.returncode, got.stdout) == (70, "start\n"), (how, got)
            assert f"bella: not implemented: importing '{name}' (the standard library: step 3b)" in got.stderr, (how, got.stderr)
        # a codec CPython has and the build does not: not installed (D-20), the codec search's ModuleNotFoundError, no stop
        got = subprocess.run([binary, "codec"], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
        assert (got.returncode, got.stdout) == (0, "start\nfallback LookupError\nimported\n"), got


def test_what_is_not_installed_stays_not_found() -> None:
    same({"main.py": """\
            import codecs
            import email
            for name in ("no-such-codec",):
                try:
                    codecs.lookup(name)
                except LookupError as e:
                    print(name, type(e).__name__)
            print(email.MINE)
            try:
                import email.nothere
            except ModuleNotFoundError as e:
                print(type(e).__name__, e.name)
            """, "email/__init__.py": "MINE = 'the program''s email'\n"})


def test_an_uncaught_allocation_failure_is_a_memory_error() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp, "main.py")
        main.write_text("print('start')\n'a'.zfill(2**62)\nprint('never')\n", encoding="utf-8")
        ref = subprocess.run([sys.executable, str(main)], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
        got = subprocess.run([str(build(main, "main.py", notes=False))], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
        for run in (ref, got):
            assert (run.returncode, run.stdout, run.stderr.strip().splitlines()[-1]) == (1, "start\n", "MemoryError"), run


if __name__ == "__main__":
    test_a_missing_stdlib_submodule_stops_by_name()
    test_what_is_not_installed_stays_not_found()
    test_an_uncaught_allocation_failure_is_a_memory_error()
    print("ok")
