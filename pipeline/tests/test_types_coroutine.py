"""Generator-based coroutines, including the boundary of E-02 and E-07."""
from collections.abc import Iterator
from pathlib import Path

import pytest

from pipeline.tests.test_async_define import PY, legs, run

ROWS = Path(__file__).with_name("types_coroutine")


def program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> Path:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text((ROWS / f"{name}.txt").read_text())
    return src


@pytest.mark.parametrize("name", ["branches", "copies", "delegation", "statements", "with_async_generators"])
def test_protocol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    src = program(tmp_path, monkeypatch, name)
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2], want
    for cmd in legs(src):
        assert run(cmd) == want, cmd


def sweep() -> Iterator[tuple[str, int, str, str]]:
    replace = "code.replace"
    assign = "function.__code__ assignment"
    for key in ("argcount", "posonlyargcount", "kwonlyargcount", "nlocals", "stacksize", "firstlineno", "code", "consts",
                "names", "varnames", "freevars", "cellvars", "filename", "name", "qualname", "linetable", "exceptiontable"):
        for op in ("single", "pair"):
            yield op, 1, "co_" + key, replace
    for op in ("alias", "unbound", "positional", "bad", "unknown"):
        yield op, 1, "-", replace
    for bit in range(32):
        yield "bit", 1, str(bit), "" if bit == 8 else replace
        yield "marked", 1, str(bit), replace
    for index in range(12):
        generator = index in (1, 2, 6, 7, 9, 10, 11)
        for op in ("add", "same", "empty"):
            yield op, index, "-", "" if generator else replace
        for key in ("del", "invalid", "self"):
            yield "assign", index, key, ""
        if generator:
            yield "assign", index, "own", ""
    for index in (1, 10):
        for key in ("plain", "other", "2", "11"):
            # A different free count raises ValueError before the same-body check.
            yield "assign", index, key, assign if (index == 10) == (key == "11") else ""


# Spread independent processes across the ordinary pytest workers.
SHARDS = 8


@pytest.mark.parametrize("shard", range(SHARDS))
def test_sweep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shard: int) -> None:
    src = program(tmp_path, monkeypatch, "sweep")
    commands = legs(src)
    for op, index, key, stop in list(sweep())[shard::SHARDS]:
        args = [op, str(index), key]
        want = run([*PY, str(src), *args])
        assert want[0] == 0, (args, want)
        for cmd in commands:
            got = run([*cmd, *args])
            if stop:
                assert got[:2] == (70, "") and stop in got[2], (cmd, args, got)
            else:
                assert got == want, (cmd, args, got, want)


def test_async_generator_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = program(tmp_path, monkeypatch, "async_generator_code")
    commands = legs(src)
    for stop, operations in (
        ("", ("self", "closure", "invalid", "delete")),
        ("function.__code__ assignment", ("other", "from_marked", "to_marked")),
        ("code.replace", ("copy", "same", "mark")),
    ):
        for op in operations:
            want = run([*PY, str(src), op])
            assert want[0] == 0 and "end " in want[1], (op, want)
            for cmd in commands:
                got = run([*cmd, op])
                if stop:
                    assert got[:2] == (70, want[1].partition("after ")[0]) and stop in got[2], (cmd, op, got)
                else:
                    assert got == want, (cmd, op, got, want)
