"""Normal completion inside SEND and the public iterator protocol on the same drivers."""
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_async_define import PY, run

HERE = Path(__file__).with_name("async_item_path")


def sweep(wrapper_arity: bool) -> str:
    drivers = ("next", "send", "throw", "close", "default", "nested", "coro", "wrapper", "custom")
    ends = ("none", "pair", "stop", "empty", "error", "park")
    callers = ("await", "loop", "list", "expr", "delegate", "next", "send", "throw", "close")
    actions = ("resume", "tuple", "many", "inject", "cancel")
    return (f"[(d, e, c, a) for d in {drivers!r} for e in {ends!r} for c in {callers!r} "
            f"for a in ({actions!r} if e == 'park' else ('resume',)) "
            f"if ((d, a) == ('coro', 'many')) == {wrapper_arity}]")


@pytest.mark.parametrize("name", ["sweep", "wrapper_arity", "lifetime", "signals", "traceback", "proxy"])
def test_async_item_path(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    src = tmp_path / "prog.py"
    arity = name == "wrapper_arity"
    program = "sweep" if arity else name
    src.write_text((HERE / f"{program}.txt").read_text().replace("ROWS", sweep(arity)))
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2], want
    if program == "sweep":
        assert sum(line.startswith("row ") for line in want[1].splitlines()) == (9 if arity else 801)
    got = run([str(build(src, str(src), notes=False))])
    assert got == want


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
        for path in sorted(HERE.glob("*.txt")):
            test_async_item_path(path.stem, Path(folder), patch)
        test_async_item_path("wrapper_arity", Path(folder), patch)
