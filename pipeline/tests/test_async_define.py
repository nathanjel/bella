"""A native coroutine before the first suspension. Compare the complete trace on every leg."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("async_define")
PY = [sys.executable, "-P", "-s"]


def run(cmd: list[str]) -> tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env={**os.environ, "PYTHONHASHSEED": "0"})
    return p.returncode, p.stdout, p.stderr


@pytest.fixture(autouse=True)
def typed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BELLA_ORACLE", raising=False)


def evaluators(src: Path) -> list[list[str]]:
    return [[*PY, str(HERE.parents[1] / level / "run.py"), str(src)] for level in ("l1", "l2")]


def legs(src: Path) -> list[list[str]]:
    return [*evaluators(src), [str(build(src, src.name, notes=False))]]


@pytest.mark.parametrize("name", ["lifetime", "protocol", "binding", "calls", "flags", "throws", "drop", "tracked"])
def test_async_define(name: str, tmp_path: Path) -> None:
    src = tmp_path / "prog.py"
    src.write_text((HERE / f"{name}.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0
    for cmd in legs(src):
        got = run(cmd)
        if name == "tracked" and len(cmd) == 1:
            assert got[0] == 70 and "gc.is_tracked" in got[2], got
        elif name != "drop":
            assert got == want, cmd
        elif len(cmd) == 1:
            assert got == (70, "drop\n", "bella: not implemented: RuntimeWarning: coroutine 'f' was never awaited\n"), got
        else:
            assert got[:2] == want[:2] and "RuntimeWarning" in got[2] and "never awaited" in got[2], got


@pytest.mark.parametrize(("construct", "statement"), [
    ("async comprehension", "[await manager.__aenter__() for _ in range(1)]"),
    ("async comprehension", "try: [x async for x in xs]\n        except BaseException: print(1)\n        finally: print(2)"),
    ("async for", "async for x in xs: pass"),
    ("async with", "async with manager: pass"),
    ("async comprehension", "[x async for x in xs]"),
    ("async comprehension", "{x async for x in xs}"),
    ("async comprehension", "{x: x async for x in xs}"),
    ("async comprehension", "(x async for x in xs)"),
    ("yield", "yield 1"),
])
def test_refuse_at_statement(construct: str, statement: str, tmp_path: Path) -> None:
    gen = construct == "yield"
    src = tmp_path / "prog.py"
    src.write_text(f"""from collections.abc import AsyncGenerator, AsyncIterable
from contextlib import AbstractAsyncContextManager

manager: AbstractAsyncContextManager[object]
async def f(go: bool, xs: AsyncIterable[int]) -> {"AsyncGenerator[int, None]" if gen else "None"}:
    print("entered", go, flush=True)
    if go:
        {statement}

xs: AsyncIterable[int]
class Items:
    async def __aiter__(self) -> AsyncGenerator[int, None]:
        yield 1
xs = Items()
for go in (False, True):
    c = f(go, xs)
    print("created", flush=True)
    try:
        {"c.__anext__()" if gen else "c"}.send(None)
    except (StopIteration, StopAsyncIteration):
        print("done", flush=True)
""")
    for cmd in legs(src):
        status, out, err = run(cmd)
        assert (status, out) == (70, "created\nentered False\ndone\ncreated\nentered True\n"), (cmd, err)
        assert "refused:" in err and construct in err and "line 8" in err, (cmd, err)


def test_async_build_notes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from pipeline.build import _say_exclusions
    src = tmp_path / "prog.py"
    src.write_text("""async def f(xs):
    def ordinary():
        yield 1
    async for x in xs:
        async with x:
            yield [await y async for y in x]
""")
    _say_exclusions(src, src.name, [])
    err = capsys.readouterr().err
    for line, construct in ((4, "async for"), (5, "async with"), (6, "yield"), (6, "async comprehension"), (6, "await")):
        assert f"prog.py:{line}: [P2+] {construct}" in err
    assert "prog.py:3:" not in err


def test_pickle(tmp_path: Path) -> None:
    """Section 3 admits the reduction protocol. pickle itself is a later module."""
    src = tmp_path / "prog.py"
    src.write_text((HERE / "pickle.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0
    for cmd in evaluators(src):
        assert run(cmd) == want
    src.write_text((HERE / "reduction.txt").read_text())
    for cmd in [[*PY, str(src)], *legs(src)]:
        assert run(cmd) == want
