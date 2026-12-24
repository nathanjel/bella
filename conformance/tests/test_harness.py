"""The harness fails closed and keeps user payloads observable (review 2026-11-01, astra-low-01 #7).

Run under pytest or directly: python3 -m conformance.tests.test_harness
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from conformance import harness

HERE = Path(__file__).resolve().parent


def _check(runner: str, filter_: str) -> int:
    return harness.cmd_check(argparse.Namespace(runner=runner, allow_unpinned=False, filter=filter_))


def test_user_supplied_messages_stay_observable() -> None:
    a = "Traceback (most recent call last):\n  File \"/x/c.py\", line 3, in <module>\n    raise ValueError(\"A\")\nValueError: A\n"
    b = a.replace('"A"', '"B"').replace("ValueError: A", "ValueError: B")
    assert harness.mask_stderr(a) != harness.mask_stderr(b)
    # a case that declares the type masks only that type's wording
    assert harness.mask_stderr(a, frozenset({"ValueError"})) == harness.mask_stderr(b, frozenset({"ValueError"}))
    assert harness.mask_stderr(a, frozenset({"KeyError"})) != harness.mask_stderr(b, frozenset({"KeyError"}))
    assert 'File "c.py", line 3' in harness.mask_stderr(a)          # D-06 still applies


def test_a_warnings_line_names_its_file_by_the_base_name() -> None:
    """A recording must not depend on where the repository is: a warning that names a file of the cases' directory by its
    whole path has `<cases>` for the directory and keeps the name, the line and the words, and the source line under it.
    Every other name stays as it is (review A26, RL-608): another directory, the same file by another spelling, a name
    that is no path. And the line is not the one with the bare name (review A28, RL-622)."""
    here = str(harness.CASES) + "/"
    warned = (here + 'c.py:7: SyntaxWarning: "is" with \'int\' literal. Did you mean "=="?\n  if n is 1:\n'
              "sys:1: ResourceWarning: unclosed file\n<string>:2: DeprecationWarning: old\n")
    assert harness.mask_stderr(warned) == "<cases>/" + warned.removeprefix(here)
    assert harness.mask_stderr(warned) != harness.mask_stderr(warned.removeprefix(here))       # the bare name is another line
    assert harness.mask_stderr(here + "demo.py:7: phase: done\n") == "<cases>/demo.py:7: phase: done\n" != harness.mask_stderr("demo.py:7: phase: done\n")
    assert harness.mask_stderr(warned) != harness.mask_stderr(warned.replace(":7:", ":8:"))
    assert harness.mask_stderr(warned) != harness.mask_stderr(warned.replace("if n is 1", "if n is 2"))
    for other in ("/elsewhere/", here + "../cases/", here + "sub/", here.rstrip("/") + "//"):
        elsewhere = warned.replace(here, other)
        assert harness.mask_stderr(elsewhere) == elsewhere != harness.mask_stderr(warned), other
    # review A27: any class's name is a category (RL-618); the directory with no name after it is no file of it (RL-620)
    for category in ("Warning", "Notice", "UserWarning", "pkg_Warning2"):
        assert harness.mask_stderr(f"{here}c.py:1: {category}: msg\n") == f"<cases>/c.py:1: {category}: msg\n", category
    assert harness.mask_stderr(f"{here}:1: UserWarning: msg\n") == f"{here}:1: UserWarning: msg\n" != harness.mask_stderr(":1: UserWarning: msg\n")


def test_a_case_that_writes_the_masks_own_name_fails() -> None:
    """Review A29 (RL-634): the mask writes `<cases>/` for the cases' directory, so a program that writes that name itself
    would compare equal to one that named the directory. Such a run is no result at all: it fails at a record and a check."""
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "p.py")
        prog.write_text("import sys\nprint(sys.argv[1] + 'demo.py:7: phase: done', file=sys.stderr)\n", encoding="utf-8")
        real = harness.run_case([sys.executable, str(prog), str(harness.CASES) + "/"], prog)
        literal = harness.run_case([sys.executable, str(prog), harness.MARKER], prog)
        assert real == {"stdout": "", "stderr": "<cases>/demo.py:7: phase: done\n", "exit_code": 0}, real
        assert literal["exit_code"] == -1 and "the harness's name" in str(literal["stderr"]) and literal != real, literal


def test_check_fails_closed() -> None:
    nothing = argparse.Namespace(runner="false {case}", allow_unpinned=False, filter="no-such-case-anywhere")
    assert harness.cmd_check(nothing) == 2                           # no case selected is an error, not 0/0
    failing = argparse.Namespace(runner="false {case}", allow_unpinned=False, filter="C-2-01")
    assert harness.cmd_check(failing) == 1                           # a runner that fails every case fails


def test_a_p2_case_passes_only_when_refused_with_the_marker() -> None:
    assert _check(f"{sys.executable} {{case}}", "C-3-14") == 1            # CPython runs it: an accidental pass fails
    assert _check(f"{sys.executable} {HERE / 'fake_p2_runner.py'} {{case}}", "C-3-14") == 0
    assert _check("false {case}", "C-3-14") == 1                          # failing without the marker is not enough


def test_a_deviation_case_is_checked_against_the_deviation_trace() -> None:
    assert _check(f"{sys.executable} {{case}}", "C-7-03") == 1            # CPython's own trace is not what Bella owes
    env = harness.simulation_env("D-20", sys.executable)
    runner = f"env PYTHONPATH={env['PYTHONPATH']} BELLA_SIMULATE_BLOCK={env['BELLA_SIMULATE_BLOCK']} {sys.executable} {{case}}"
    assert _check(runner, "C-7-03") == 0


def test_headers_are_validated() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp, "C-0-01_bad.py")
        for header, fragment in (("# status: P3\n", "not one of"), ("# deviation: D-01\n", "cannot be shown on CPython")):
            bad.write_text(header)
            try:
                harness.read_header(bad)
            except ValueError as exc:
                assert fragment in str(exc), exc
            else:
                raise AssertionError(f"{header!r} accepted")


def test_a_cases_own_time_limit_is_read() -> None:
    """`# timeout:` was validated and never read: the pattern of header lines left its name out, so the one case that
    declares a limit (three hundred seconds) ran with the default and met it on a loaded machine (RL-1436)."""
    with tempfile.TemporaryDirectory() as tmp:
        case = Path(tmp, "C-0-02_slow.py")
        case.write_text("# clause: C-0-02\n# timeout: 300\n")
        assert harness.read_header(case).timeout == 300
        case.write_text("# clause: C-0-02\n")
        assert harness.read_header(case).timeout == 120
        for limit in ("0", "3601", "soon"):
            case.write_text(f"# timeout: {limit}\n")
            try:
                harness.read_header(case)
            except ValueError as exc:
                assert "whole number of seconds" in str(exc), exc
            else:
                raise AssertionError(f"a limit of {limit} accepted")
    declared = [c for c in harness.iter_cases(None) if "# timeout:" in c.read_text(encoding="utf-8")]
    assert declared and all(harness.read_header(c).timeout != 120 for c in declared)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
