"""A failing first comparison drops the left value before the retained middle one (RL-1297).
Replay the layout's exceptional cut with the model's counted references.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.wf import check
from pipeline.l4.layout import layout
from refmodel.objects import RefClass, RefObject, decref, incref

PROGRAM = Path(__file__).resolve().parents[2] / "pipeline/tests/layout.txt"


def test_first_compare_fails() -> None:
    module = lifetimes(to_l2(lower(PROGRAM.read_text(), "layout.py")))
    check(module)
    code = next(s.op.code for s in module.code.body if isinstance(s, G.Let) and isinstance(s.op, G.MakeFunction)
                and s.op.code.name == "compare")
    plan = layout(code)
    seen: list[str] = []
    objects: dict[int, RefObject] = {}
    for i, stmt in enumerate(code.body):
        if isinstance(stmt, G.Let) and isinstance(stmt.op, G.Call):
            arg = stmt.op.args[0]
            assert isinstance(arg, G.Const)
            def record(obj: RefObject, label: str = str(arg.value)) -> None:
                seen.append(label)
            value = RefObject(RefClass("Token", attrs={"__del__": record}))
            incref(value)
            objects[stmt.t.n] = value
        if isinstance(stmt, G.Let) and isinstance(stmt.op, G.Compare):
            for temp in plan.steps[("body", i)].unwind:
                decref(objects[temp])
            break
    reference = subprocess.check_output([sys.executable, "-P", "-s", str(PROGRAM)], text=True)
    assert [*seen, "caught"] == reference.splitlines()


if __name__ == "__main__":
    test_first_compare_fails()
