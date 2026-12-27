"""Hooks on first use and on finalization, including the thread roots at shutdown."""
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_async_define import PY, evaluators, legs, run

HERE = Path(__file__).with_name("async_generator_hooks")
VALUES = "(None, len, abs, 1, 's')"
METHODS = """(('__anext__', ()), ('asend', (None,)), ('athrow', (ValueError,)), ('aclose', ()),
              ('__anext__', (1,)), ('asend', ()), ('athrow', ()), ('athrow', (ValueError, None)),
              ('athrow', (1, 2, 3, 4)), ('aclose', (1,)))"""
ACTIONS = ("unused", "none", "closed", "finished", "drop", "close", "again", "raise", "manual", "pause")
ROWS = {
    "arguments": f"[(a, b, mode) for a in {VALUES} for b in {VALUES} for mode in range(7)]",
    "initialization": f"[(m, a, op) for m, a in {METHODS} for op in ('fail', 'reenter', 'replace', 'warn')]",
    "lifetime": f"[(c, a) for c in (False, True) for a in {ACTIONS!r}]",
    "drivers": "[(m, p, h) for m in ('asend', 'athrow', 'aclose') for p in (False, True) for h in (False, True)]",
}


@pytest.mark.parametrize("name", [*ROWS, "owners", "callbacks"])
def test_async_generator_hooks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    src.write_text((HERE / f"{name}.txt").read_text().replace("ROWS", ROWS.get(name, "")))
    want = run([*PY, str(src)])
    assert want[0] == 0, want
    for cmd in legs(src):
        assert run(cmd) == want, cmd

EARLY = ("atexit", "cycle", "reset")
LATE = ("module", "none", "root")


def test_compiled_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    src.write_text((HERE / "exit.txt").read_text().replace("STAGES", repr(EARLY + LATE)))
    want = run([*PY, str(src)])
    assert want[0] == 0 and want[2] == "", want
    assert run([str(build(src, str(src), notes=False))]) == want


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("stages", [
    EARLY,
    pytest.param(LATE, marks=pytest.mark.xfail(strict=True, raises=AssertionError,
                 reason="Hosted frames lose late callbacks after the evaluator's modules are cleared")),
])
def test_hosted_exit(tmp_path: Path, level: int, stages: tuple[str, ...]) -> None:
    src = tmp_path / "prog.py"
    src.write_text((HERE / "exit.txt").read_text().replace("STAGES", repr(stages)))
    want = run([*PY, str(src)])
    assert want[0] == 0 and want[2] == "", want
    assert run(evaluators(src)[level - 1]) == want
