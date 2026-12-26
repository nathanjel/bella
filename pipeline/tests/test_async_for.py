"""Protocol acquisition and loop edges for a program's own asynchronous iterator."""
from itertools import product
from pathlib import Path

import pytest

from pipeline.tests.test_async_with import compare


def test_edges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    turns = ("normal", "empty", "stop", "exit", "error", "invalid", "wrong")
    bodies = ("continue", "break", "return", "stop", "end", "exit", "nested", "unpack")
    rows = [f"({mode!r}, 'ok', None, '')" for mode in turns]
    rows.extend(f"('normal', {body!r}, None, '')" for body in bodies)
    actions = ("'close'", "ValueError", "StopIteration", "StopAsyncIteration", "GeneratorExit")
    rows.extend(f"('normal', 'ok', {action}, {step!r})" for action, step in product(actions, ("turn", "body")))
    compare(tmp_path, monkeypatch, "for", "[" + ", ".join(rows) + "]")


def test_lifetimes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [(mode, "") for mode in ("normal", "break", "return", "error")]
    rows.extend(product(("throw", "close"), ("turn", "body")))
    compare(tmp_path, monkeypatch, "lifetime", repr(rows))


def test_async_generator_stops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pipeline.tests.test_async_define import PY, legs, run

    monkeypatch.setenv("BELLA_ORACLE", "off")
    path = tmp_path / "prog.py"
    path.write_text((Path(__file__).with_name("async_statements") / "async_generator.txt").read_text())
    assert run([*PY, str(path)]) == (0, "1\n", "")
    for cmd in legs(path):
        status, out, err = run(cmd)
        assert status == 70 and not out and "asynchronous generator" in err and "line 5" in err, (cmd, err)
