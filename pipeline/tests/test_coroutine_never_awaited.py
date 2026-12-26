"""L5. Native coroutine finalization, including the diagnostic on stderr and the shutdown steps."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("coroutine_never_awaited")
PY = [sys.executable, "-P", "-s"]
HINT = "RuntimeWarning: Enable tracemalloc to get the object allocation traceback\n"


def observe(command: list[str], option: str = "") -> tuple[int, str, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    env.pop("PYTHONWARNINGS", None)
    if option:
        env["PYTHONWARNINGS"] = option
    p = subprocess.run(command, env=env, text=True, capture_output=True, timeout=300)
    # D-01. Only the address in the unraisable heading varies from process to process.
    return p.returncode, p.stdout, re.sub(r"(?<=<coroutine object f at )0x[0-9a-f]+(?=>:)", "ADDRESS", p.stderr)


def compiled_output(ref: tuple[int, str, str], row: str) -> tuple[int, str, str]:
    status, out, err = ref
    if row == "default":
        assert out == "False\nTrue\n" and err.endswith("  f()\n" + HINT)
        out = "False\nFalse\n"  # D-27. This closure holds no warnings module.
    if row == "error":
        # D-06 applies to the traceback in an unraisable report. Keep every frame.
        err = "".join(line for line in err.splitlines(True) if not line.startswith("    "))
    return status, out, err.removesuffix(HINT)  # D-20


def exit_events(run: tuple[int, str, str]) -> tuple[int, str, list[str], list[str]]:
    # D-07 leaves the order of the collector's finalizers free. In the
    # container rows compare every byte, including both other finalizers
    # in order, independently of the warning's position after atexit.
    status, out, err = run
    lines = err.splitlines(keepends=True)
    assert lines[:2] == ["end\n", "atexit\n"]
    return status, out, [s for s in lines if not s.startswith("<sys>:")], [s for s in lines if s.startswith("<sys>:")]


@pytest.mark.parametrize("row", ["containers", "default", "depth", "error", "exit", "helper_errors", "hooks", "origin", "prime", "resurrect", "started", "sweep"])
def test_unawaited(row: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text((HERE / f"{row}.txt").read_text())
    exe = str(build(src, str(src), notes=False))
    for mode in (["global", "cycle", "gone", "held", "other", "list"] if row == "exit" else ["main"]):
        args = [str(src), mode]
        ref = observe([*PY, *args])
        assert ref[0] == 0, ref
        for option in (["", "error"] if row == "default" else [""]):
            want = observe([*PY, *args], option) if option else ref
            if option:
                assert "Exception ignored while finalizing coroutine" in want[2]
            for level in ("l1", "l2"):
                run = str(HERE.parents[1] / level / "run.py")
                assert observe([*PY, run, *args], option) == want, (level, row, mode, option)
            # D-18. Compare the binary even under PYTHONWARNINGS=error to the pin without it.
            actual = observe([exe, mode], option)
            expected = compiled_output(ref, row)
            if row == "exit" and mode in ("held", "cycle", "other"):
                assert exit_events(actual) == exit_events(expected), mode
            else:
                assert actual == expected, (row, mode, option)
    if row == "origin":
        lean = str(build(src, str(src), notes=False, fidelity="lean"))
        assert observe([lean]) == ref


def test_imported_coroutine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the imported module contains a coroutine definition."""
    monkeypatch.setenv("BELLA_ORACLE", "off")
    for module in ("mod_async", "importer"):
        (tmp_path / f"{module}.py").write_text((HERE / f"{module}.txt").read_text())
    src = tmp_path / "importer.py"
    # Allow the adjacent module on the script path on each leg.
    py = [sys.executable, "-s"]
    ref = observe([*py, str(src)])
    assert ref[0] == 0 and "RuntimeWarning" in ref[2]
    for level in ("l1", "l2"):
        run = str(HERE.parents[1] / level / "run.py")
        assert observe([*py, run, str(src)]) == ref
    exe = str(build(src, str(src), notes=False))
    assert observe([exe]) == compiled_output(ref, "importer")


@pytest.mark.parametrize(("row", "mode"), [
    ("plain", ""), ("crash", ""), ("ending", ""), ("latehook", ""), ("localexit", ""),
    ("edge", "inspect"), ("edge", "lookup"), ("dedup", ""), ("blocked", ""), ("origin_registry", ""),
])
def test_review(row: str, mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / (row + ".py")
    src.write_text((HERE / f"{row}.txt").read_text())
    args = [mode] if mode else []
    ref = observe([*PY, str(src), *args])
    status, out, err = ref
    uncaught = row in ("plain", "crash", "ending", "latehook")
    assert status == int(uncaught)
    if row in ("dedup", "blocked"):
        assert err.count("was never awaited") == (2 if row == "dedup" else 1)
    if row == "ending":
        assert err.endswith("callback\n<sys>:0: RuntimeWarning: coroutine 'f' was never awaited\narg\nfirst\nsecond\n")
    for level in ("l1", "l2"):
        run = str(HERE.parents[1] / level / "run.py")
        # run.py reports the header and exception alone on an uncaught error.
        # Keep the entire warning, callbacks, finalizers and their order.
        host = re.sub(r'(?m)^  (?:File "|  ).*\n', "", err) if uncaught else err
        assert observe([*PY, run, str(src), *args]) == (status, out, host), level
    if uncaught:
        err = "".join(line for line in err.splitlines(True) if not line.startswith("    "))  # D-06
    if row in ("dedup", "origin_registry"):
        assert out.startswith("True\n")
        out = "False\n" + out.removeprefix("True\n")  # D-27
    exe = str(build(src, str(src), notes=False))
    assert observe([exe, *args]) == (status, out, err.replace(HINT, ""))  # D-20
