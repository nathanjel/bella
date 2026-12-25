"""Throw and close into a delegated await (C-3-129): the entries of the traceback, which the L1 evaluator does not keep."""
from __future__ import annotations

from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_async_define import PY, run

ROWS = Path(__file__).with_name("delegation")


def test_traceback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = tmp_path / "prog.py"
    src.write_text((ROWS / "traceback.txt").read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0 and want[2] == "", want
    assert run([*PY, str(ROWS.parents[1] / "l2" / "run.py"), str(src)]) == want
    assert run([str(build(src, src.name, notes=False))]) == want
