"""Async generator protocol and source yields, checked against the pinned interpreter."""
from pathlib import Path

import pytest

from pipeline.l1.frontend import lower
from pipeline.tests.test_async_define import PY, legs, run
from pipeline.tests.test_coroutine_never_awaited import HINT

HERE = Path(__file__).with_name("async_generators")


@pytest.fixture(autouse=True)
def switches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")


def sweep() -> str:
    shapes = ("plain", "await", "finally", "with", "for", "expr")
    ends = ("fall", "return", "value", "stop", "async", "forever")
    drives = [(action, 0) for action in ("loop", "asend", "send", "next")]
    drives.extend((action, i) for action in ("close", "throw", "drop", "other") for i in range(4))
    return (f"[(s, e, op, i) for s in {shapes!r} for e in {ends!r} for op, i in {drives!r}]")


@pytest.mark.parametrize("name", ["leak", "awaitable", "surface", "driver", "arguments", "nested", "finalize", "handled", "holds", "warning", "default", "sweep"])
def test_async_generator(tmp_path: Path, name: str) -> None:
    src = tmp_path / "prog.py"
    src.write_text((HERE / f"{name}.txt").read_text().replace("ROWS", sweep()))
    want = run([*PY, str(src)])
    assert want[0] == 0, want
    for cmd in legs(src):
        expected = want
        if name == "default" and len(cmd) == 1:
            expected = (*want[:2], want[2].removesuffix(HINT))  # D-20
        assert run(cmd) == expected, cmd


@pytest.mark.parametrize("invalid", ["return None", "yield from ()"])
def test_async_generator_compile(invalid: str) -> None:
    text = f"async def unused():\n    yield\n    {invalid}\n"
    with pytest.raises(SyntaxError) as ref:
        compile(text, "<test>", "exec")
    with pytest.raises(SyntaxError) as got:
        lower(text)
    assert (got.value.msg, got.value.lineno) == (ref.value.msg, ref.value.lineno)


@pytest.mark.parametrize("op", ["athrow(ValueError)", "aclose()", "ag_frame"])
def test_async_generator_stops(tmp_path: Path, op: str) -> None:
    src = tmp_path / "prog.py"
    src.write_text(f"async def f(): yield 1\ng = f()\ng.{op}\n")
    for cmd in legs(src):
        if op == "ag_frame" and len(cmd) > 1:
            continue  # E-02. The evaluators run with host frames.
        status, _, err = run(cmd)
        assert status == 70 and op.split("(")[0] in err, (cmd, err)
