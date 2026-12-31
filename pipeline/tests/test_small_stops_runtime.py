"""Small runtime refusals, measured against CPython 3.15.2."""
import os
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_async_define import PY, run

CACHE_MODES = ("choice", "key", "second", "third", "negative", "stale", "replace", "retire")


def test_namespace_package_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "prog.py"
    src.write_text(Path(__file__).with_name("small_stops_namespace.txt").read_text())
    roots = [tmp_path / "first", tmp_path / "second"]
    for directory in (tmp_path / "one_part", *(p / "many_parts" for p in [tmp_path, *roots])):
        directory.mkdir(parents=True)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(map(str, roots)))
    binary = str(build(src, str(src), notes=False))
    for name, more in (("one_part", ""), ("many_parts", " and 2 more")):
        message = (f"bella: not implemented: importing '{name}', a namespace package "
                   f"(its directory {tmp_path.resolve() / name}{more} has no __init__.py: add an empty one; "
                   "a package spread over several directories is not supported yet)\n")
        assert run([binary, name]) == (70, "", message)


def test_runtime_stops(tmp_path: Path) -> None:
    src = tmp_path / "prog.py"
    src.write_text(Path(__file__).with_name("small_stops_runtime.txt").read_text())
    binary = str(build(src, str(src), notes=False))
    for mode in ("new", "attributes", "display", "spy", "switch", "trace", "missing", "noncall", "broken",
                 "firstfail", "flushfail", *CACHE_MODES, "namespaces", "exit", "flush", "subclass"):
        want = run([*PY, str(src), mode])
        assert want[0] == 0
        got = run([binary, mode])
        if mode == "subclass":
            # The separate stop at class creation precedes super.__new__.
            assert want == (0, "Child\n", "")
            assert got == (70, "", "bella: not implemented: subclassing the built-in type 'super'\n")
        else:
            assert got == want, mode


def test_linked_traceback(tmp_path: Path) -> None:
    # First let the hook import the linked module. Then replace only its printer.
    src = tmp_path / "prog.py"
    src.write_text(Path(__file__).with_name("small_stops_runtime.txt").read_text()
                   + Path(__file__).with_name("small_stops_linked.txt").read_text())
    binary = str(build(src, str(src), notes=False))
    for mode in ("switch", *CACHE_MODES):
        want = run([*PY, str(src), mode])
        assert want[0] == 0
        assert run([binary, mode]) == want, mode
