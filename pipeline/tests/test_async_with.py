"""Exercise async manager lookup, suspension and unwinding on all three legs."""
from itertools import product
from pathlib import Path

import pytest

from pipeline.tests.test_async_define import PY, legs, run


def compare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, rows: str) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    template = Path(__file__).with_name("async_statements") / f"{name}.txt"
    src = tmp_path / "prog.py"
    src.write_text(template.read_text().replace("ROWS", rows))
    want = run([*PY, str(src)])
    assert want[0] == 0, want
    for cmd in legs(src):
        assert run(cmd) == want, cmd


def test_lookup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    places = ("class", "instance", "missing")
    rows = list(product(places, places, ("", "__aenter__", "__aexit__")))
    compare(tmp_path, monkeypatch, "lookup", repr(rows))


def test_unwind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    modes = ("ok", "return", "error", "raise-enter", "raise-body", "raise-exit", "invalid-enter", "invalid-exit")
    steps = ("enter", "body", "exit")
    rows = [(mode, truth, "", "") for mode, truth in product(modes, ("yes", "no", "bad"))]
    rows.extend(product(("ok", "error", "return", "raise-exit"), ("yes", "no", "bad"), ("throw", "close"), steps))
    compare(tmp_path, monkeypatch, "with", repr(rows))


@pytest.mark.parametrize("name", ["acquire", "mini", "sync", "edge", "extra", "control", "getiter"])
def test_review_a141(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    # extra includes the three extra_for rows. sync omits the independent tb_frame inspection (E-02).
    compare(tmp_path, monkeypatch, name, "")


def test_suspension_frame(tmp_path: Path) -> None:
    # Host frame inspection in eval1. Compiled tb_frame is excluded by E-02.
    from pipeline.tests.test_async_define import evaluators

    src = tmp_path / "prog.py"
    src.write_text((Path(__file__).with_name("async_statements") / "frame.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0
    assert run(evaluators(src)[0]) == want


def test_exception_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fields = ("__context__", "__cause__", "__traceback__")
    rows = list(product(fields, (True, False), (True, False)))
    compare(tmp_path, monkeypatch, "metadata", repr(rows))


def test_lookup_releases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = list(product((False, True), (False, True), ("missing", "instance", "raises", "retains")))
    compare(tmp_path, monkeypatch, "handles", repr(rows))


@pytest.mark.parametrize("name", ["builtins", "iteration", "turn_slot", "direct", "hooks"])
def test_review_a145(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    compare(tmp_path, monkeypatch, name, "")


def test_replaced_class_builder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text((Path(__file__).with_name("async_statements") / "builder.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0
    for cmd in legs(src):
        got = run(cmd)
        if len(cmd) == 1:  # Existing E-01 stop on a replaced class builder (RL-1167).
            assert got[:2] == (70, "") and "__build_class__ was replaced" in got[2], got
        else:
            assert got == want, cmd


def test_exc_info_gives_the_exceptions_own_traceback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # sys.exc_info() gives the exception's own traceback (PyException_GetTraceback), whatever property its class has
    # under that name; the compiled program read the attribute. Found by the independent read S53 of the two
    # statements (RL-1497), beside the exits' own reading of the traceback (review A141).
    compare(tmp_path, monkeypatch, "exc_info", "")
