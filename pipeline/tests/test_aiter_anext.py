"""C-7-116. Compare the entire protocol trace to CPython on both evaluators and compiled."""
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_async_define import PY, legs, run

HERE = Path(__file__).with_name("aiter_anext")


def sweep() -> str:
    kinds = ("agen", "both", "aiter", "anext", "instance", "bad_iter", "coroutine",
             "awaitable", "marked", "int", "bad_await", "iterator")
    calls = ("aiter", "raw", "default")
    uses = ("await", "next", "send", "value", "throw", "close", "drop")
    ends = ("value", "empty", "error", "stop")
    return (f"[(k, c, u, e) for k in {kinds!r} for c in {calls!r} "
            f"for u in {uses!r} for e in {ends!r}]")


@pytest.mark.parametrize("name", ["surface", "slots", "proxy", "release", "sweep"])
def test_aiter_anext(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    src.write_text((HERE / f"{name}.txt").read_text().replace("ROWS", sweep()))
    want = run([*PY, str(src)])
    assert want[0] == 0, want
    for cmd in legs(src):
        assert run(cmd) == want, cmd


@pytest.mark.parametrize("name", ["descriptor", "combined"])
def test_compiled_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """The compiled program against CPython alone. `descriptor`: where `__aiter__`, `__anext__` or `__await__` is a
    descriptor that raises a subclass of AttributeError, `async for` and `await` raise what CPython raises (RL-1612).
    `combined`: the steps of C-3-133 and C-7-116 at once, 217 rows (review A169), four of them with such descriptors.
    Both evaluators let the subclass through (their limit, open under RL-1612), so they are not legs of these rows."""
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    src.write_text((HERE / f"{name}.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0, want
    assert run([str(build(src, str(src), notes=False))]) == want
