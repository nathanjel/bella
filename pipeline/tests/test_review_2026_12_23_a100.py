"""A100 findings 1–6. Compare whole programs on both legs, keeping the open rows visible.

The reviewer's reductions and numbered rows keep their original labels. The sweeps give
each test a separate source site so that CPython's specialisation cannot change its order.
"""
from __future__ import annotations

import itertools
import os
import subprocess
import sys
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.build import build

HERE = Path(__file__).resolve().parent / "review_a100"
RUN = HERE.parents[1] / "l2" / "run.py"
ROWS = {"aug": 4, "stores": 7, "store_sweep": 68, "wild": 3, "mapping": 3, "controlmap": 2, "patterns": 14,
        "classmatch": 3, "twoattrs": 4, "attributes": 72, "match_sweep": 54, "answer": 2, "answers": 16,
        "with_sweep": 40, "mapadd": 3, "partial": 10, "add_sweep": 18}
# One-based output lines in each kept program, including the cut-down numbered batches.
OPEN: dict[str, list[int]] = {
    # Before STORE_SLICE, a failing RHS still has two bounds on CPython's stack.
    "aug": [], "stores": [], "store_sweep": [20, 52],
    "wild": [], "mapping": [], "controlmap": [], "patterns": [],
    "classmatch": [],
    # Finding 4. Property results are still held together in a tuple.
    "twoattrs": [2, 3], "attributes": [*range(7, 37), *range(43, 67)],
    "match_sweep": [13, 14, 15, 16, 18, 31, 32, 33, 34, 36, 49, 50, 51, 52, 54],
    "answer": [], "answers": [], "with_sweep": [],
    # Finding 6. Hash errors only. A collision comparison that raises agrees.
    "mapadd": [1, 2], "partial": list(range(1, 11)), "add_sweep": [9],
}


def _sweep(name: str) -> list[str]:
    rows: list[str] = []
    if name == "store_sweep":
        for bad, target in itertools.product((True, False), ('.attr', '[R("k")]', '[R("lo"):R("hi")]', '[::R("step")]')):
            lhs = 'R("box")' + target
            for statement in (f'{lhs} = R("v")', f'{lhs} += R("v")', f'del {lhs}', f'{lhs} += fail()',
                              f'{lhs} = R("other")[0] = R("v")', f'*{lhs}, x = [R("v"), 0]',
                              f'{lhs}, *x = [R("v"), 0]', f'{lhs}, y = R("v"), R("other")'):
                rows.append(f"bad = {bad}\n{statement}")
        # A generator has a slot per temporary. Resume through the RHS and fail
        # at the store, or fail before the in-place operation makes a result.
        for target, rhs in itertools.product(('.attr', '[R("k")]'), ('R("v")', 'fail()')):
            rows.append(f'bad = True\ndef gen():\n    R("box"){target} += ((yield) or {rhs})\n'
                        f'stream = gen()\nnext(stream)\nstream.send(None)')
    if name == "match_sweep":
        for tail in ("", "\n    case _:\n        pass", "\n    case 2:\n        pass"):
            for pattern in ('{"x": _}', '{"x": R()}', '{"x": _, "z": _}', '{"x": _, **rest}', '{"x": 1}',
                            '{"x": _} as held', '{"missing": _}', '{"x": _} | {"z": _}'):
                rows.append('match {"x": R("x"), "y": R("y"), "z": R("z")}:\n'
                            f'    case {pattern} if guard():\n        pass{tail}')
            for pattern in ("R(a=1)", "R(a=1) as held", "R(a=1) | R(b=1)", "R(a=None)", "R(a=_, b=_)",
                            "R(_, _, _)", "R(a=_, b=1, c=_)", "R(a=R(), b=R())", "R(a=x, b=_)", "R(a=_, b=None, c=_)"):
                rows.append(f'match R("s"):\n    case {pattern} if guard():\n        pass{tail}')
    if name == "with_sweep":
        for mode, managers, body in itertools.product(("no", "yes", "test", "exit"), ('R("a")', 'R("a"), R("b")'),
                                                       ("pass", 'return R("r")', "break", "continue", "raise KeyError")):
            rows.append(f'mode = "{mode}"\nfor i in [0]:\n    with {managers}:\n        {body}')
    if name == "add_sweep":
        for mode, expr in itertools.product(("k", "v", "hash", "eq", "same", "ok"),
                                             ('[make("v", i) for i in [0, 1]]', '{make("k", i) for i in [0, 1]}',
                                              '{make("k", i): make("v", i) for i in [0, 1]}')):
            rows.append(f'mode = "{mode}"\n{expr}')
    return rows


def _program(name: str) -> str:
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    for i, body in enumerate(_sweep(name), 1):
        source += f"""
def run{i}():
    global bad, mode
{indent(body, '    ')}
events.clear()
try:
    run{i}()
except (KeyError, ValueError):
    events.append("caught")
print({i}, " ".join(events))
"""
    return source


@pytest.mark.parametrize("name", sorted(OPEN))
def test_release_orders(name: str, tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(_program(name), encoding="utf-8")

    def run(*cmd: str) -> list[str]:
        done = subprocess.run(cmd, cwd=tmp_path, env={**os.environ, "PYTHONHASHSEED": "0"}, timeout=300,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        assert done.returncode == 0 and not done.stderr, (cmd, done.returncode, done.stderr[-500:])
        return done.stdout.splitlines(keepends=True)

    want = run(sys.executable, "-P", "-s", str(program))
    assert len(want) == ROWS[name]
    for leg, got in (("eval2", run(sys.executable, str(RUN), str(program))),
                     ("compiled", run(str(build(program, "prog.py", notes=False))))):
        diff = [i for i, (w, g) in enumerate(zip(want, got, strict=True), 1) if w != g]
        assert diff == OPEN[name], (leg, diff, [(i, want[i - 1], got[i - 1]) for i in diff[:4]])


@pytest.mark.parametrize("target", ["obj().attr", "obj()[key()]"])
def test_store_unwind_and_release_order(target: str) -> None:
    """A later-numbered result or reversed releases would put it above the owner."""
    from dataclasses import replace

    from pipeline.l2 import grammar as G
    from pipeline.l2 import wf
    from pipeline.tests.test_views import _l2

    module = _l2(f"{target} += rhs()")
    body = list(module.code.body)
    i = next(i for i, s in enumerate(body) if isinstance(s, G.Do) and isinstance(s.op, (G.SetAttr, G.SetItem)))
    store = body[i]
    assert isinstance(store, G.Do) and isinstance(store.op, (G.SetAttr, G.SetItem))
    op = store.op
    assert isinstance(op.value, G.Temp) and isinstance(op.obj, G.Temp)
    assert op.value.n < op.obj.n
    count = 3 if isinstance(op, G.SetItem) else 2
    wf.check(module)
    body[i] = G.Do(replace(op, value=op.obj, obj=op.value))
    with pytest.raises(wf.WellFormednessError, match="store unwind"):
        wf.check(replace(module, code=replace(module.code, body=tuple(body))))
    body[i] = store
    body[i + 1], body[i + count] = body[i + count], body[i + 1]
    with pytest.raises(wf.WellFormednessError, match="store release"):
        wf.check(replace(module, code=replace(module.code, body=tuple(body))))
