"""Review F48, RL-1084: every first store of an instance attribute and every class-attribute store asks the names table
whether a C type of the MRO (the metaclass's, for a class) has the name as a member or a getset the runtime lacks, which
would take the store where CPython's type does (`refuse_absent_data_descriptor`). The table is searched in the run of the
type's own names now, found once, without a key built per question; what the refusal says is unchanged, and this holds it.

Each stopping row is a store whose name CPython's C type has as a data descriptor and the runtime lacks
(conformance/names-baseline.txt): under CPython the store does what the type's descriptor does; compiled it stops with the
name, before the program goes on. Since the final round's E2 (2026-12-02) `type` lacks no data descriptor, so a class's store
has no such name left: the `class` row, a store to type's `__type_params__`, agrees with CPython. The rows that store a name
nothing defines are every other test's.

Run under pytest or directly: python3 -m pipeline.tests.test_store_refusals
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

PROGRAM = '''\
import functools
import sys


class C:
    pass


class Partial(functools.partial):
    pass


def class_store() -> str:
    C.__type_params__ = ()              # type's getset, which a class's own store sets
    return repr(C.__type_params__)


def instance_store() -> str:
    p = Partial(print)
    try:
        p.__vectorcalloffset__ = 1      # type: ignore[misc]   # partial's read-only member
    except AttributeError as e:
        return "AttributeError " + str(e)
    return "stored"


ROWS = {"class": class_store, "instance": instance_store}
print("start")
print(ROWS[sys.argv[1]]())
'''
STOPS = {"instance": "functools.partial.__vectorcalloffset__"}
AGREE = ("class",)


def test_a_store_of_a_name_the_runtime_lacks_stops() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp, "main.py")
        main.write_text(PROGRAM, encoding="utf-8")
        binary = str(build(main, "main.py", notes=False))
        for row, words in STOPS.items():
            ref = subprocess.run([sys.executable, str(main), row], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            got = subprocess.run([binary, row], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            assert ref.returncode == 0 and ref.stdout.startswith("start\n") and ref.stdout != "start\n", (row, ref)
            assert (got.returncode, got.stdout) == (70, "start\n"), (row, got)
            said = got.stderr.strip().splitlines()[-1]
            assert said.startswith(f"bella: not implemented: {words} ("), (row, said)
        for row in AGREE:
            ref = subprocess.run([sys.executable, str(main), row], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            got = subprocess.run([binary, row], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            assert (got.returncode, got.stdout) == (ref.returncode, ref.stdout) == (0, "start\n()\n"), (row, got, ref)


if __name__ == "__main__":
    test_a_store_of_a_name_the_runtime_lacks_stops()
    print("ok")
