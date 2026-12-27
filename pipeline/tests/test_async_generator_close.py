"""Both modes of async_generator_athrow, including continuation after a delayed catch."""
from pathlib import Path

import pytest

from pipeline.tests.test_async_define import PY, legs, run
from pipeline.tests.test_coroutine_never_awaited import HINT

HERE = Path(__file__).with_name("async_generator_close")


SHAPES = ("plain", "finally", "except", "with", "for")


def sweep(shape: str) -> str:
    states = ("created", "yield", "await", "running", "finished", "closed")
    methods = ("class", "instance", "exit", "async", "stop", "close")
    actions = ("await", "send", "value", "throw", "close", "drop")
    others = ("none", "asend", "athrow", "aclose")
    return (f"[({shape!r}, t, m, a, o) for t in {states!r} for m in {methods!r} "
            f"for a in {actions!r} for o in {others!r}]")


@pytest.mark.parametrize("name", [*SHAPES, "continuation", "delegation", "arguments", "indirect", "warning", "default", "holds"])
def test_async_generator_close(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    # One process per body keeps each evaluator run within the test timeout.
    if name in SHAPES:
        src.write_text((HERE / "sweep.txt").read_text().replace("ROWS", sweep(name)))
    else:
        src.write_text((HERE / f"{name}.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0, want
    for cmd in legs(src):
        expected = want
        if name == "default" and len(cmd) == 1:
            expected = (*want[:2], want[2].replace(HINT, ""))  # D-20
        assert run(cmd) == expected, cmd
