"""Ownership marks and positional data lost in set comparisons."""
from dataclasses import replace
from itertools import permutations
from typing import Any

import pytest

from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2 import wf
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2


def _module(source: str) -> G.Module:
    m: G.Module = lifetimes(to_l2(lower(source, "plant.py")))
    wf.check(m)
    return m


def _change(m: G.Module, old: G.Stmt, new: G.Stmt) -> G.Module:
    return replace(m, code=replace(m.code, body=tuple(new if s is old else s for s in m.code.body)))


@pytest.mark.parametrize("source", ["f(x)", "f(x,y,z=a)", "f(*x, **y)"])
def test_move_positions(source: str) -> None:
    m = _module(source)
    for s in m.code.body:
        if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.Call, G.CallEx)):
            op = s.op
            assert op.moved
            for i, pos in enumerate(op.moved):
                wrong: Any
                for wrong in ((*op.moved, pos), (*op.moved[:i], float(pos), *op.moved[i + 1:]), list(op.moved)):
                    with pytest.raises(wf.WellFormednessError, match="mov"):
                        wf.check(_change(m, s, replace(s, op=replace(op, moved=wrong))))
            return
    raise AssertionError(source)


def test_mask_width() -> None:
    t = G.Temp(1)
    call = G.Call(G.Const(None), (G.Const(0),) * 64 + (t,), (), (64,))
    with pytest.raises(wf.WellFormednessError, match="mov"):
        wf.check(replace(_module("pass"), code=G.Code("", "", "module", (), (), (), (),
                 (G.Let(t, G.Copy(G.Const(1))), G.Do(call)))))


def test_hold_and_target_positions() -> None:
    m = _module("for x in y: pass\na,b,c = z")
    for s in m.code.body:
        if isinstance(s, G.Loop):
            with pytest.raises(wf.WellFormednessError, match="hold"):
                wf.check(_change(m, s, replace(s, holds=s.holds * 2)))
        if isinstance(s, G.Unpack):
            for targets in [*permutations(s.targets), s.targets * 2]:
                if targets != s.targets:
                    with pytest.raises(wf.WellFormednessError, match="unpack"):
                        wf.check(_change(m, s, replace(s, targets=targets)), lifetimes=False)


@pytest.mark.parametrize("flag", ["view", "bound"])
def test_load_flags(flag: str) -> None:
    m = _module("def f(x): return x+1")
    s = next(s for s in m.code.body if isinstance(s, G.Let) and isinstance(s.op, G.MakeFunction))
    assert isinstance(s.op, G.MakeFunction)
    c = s.op.code
    plant: dict[str, Any] = {flag: 1}
    body = tuple(replace(st, op=replace(st.op, **plant)) if isinstance(st, G.Let) and isinstance(st.op, G.Load)
                 else st for st in c.body)
    with pytest.raises(wf.WellFormednessError, match=flag):
        wf.check(_change(m, s, replace(s, op=replace(s.op, code=replace(c, body=body)))))


def test_handlers() -> None:
    m = _module("try: f()\nexcept E: pass\nexcept: pass")
    s = next(s for s in m.code.body if isinstance(s, G.Try))
    typed, bare = s.handlers
    for handlers in ((typed, typed), (bare, typed), (bare, bare)):
        with pytest.raises(wf.WellFormednessError, match="handler"):
            wf.check(_change(m, s, replace(s, handlers=handlers)))


def test_distinct_typed_handlers_and_move_order() -> None:
    _module("try: f()\nexcept E: pass\nexcept E: pass")
    m = _module("f(x, k=y)")
    for s in m.code.body:
        if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Call):
            for positions in permutations(s.op.moved):
                wf.check(_change(m, s, replace(s, op=replace(s.op, moved=positions))))


def test_one_owner_per_bit() -> None:
    t = G.Temp(1)
    for op in (G.Call(G.Const(None), (t, t), moved=(0, 1)),
               G.Call(t, (t,), moved=(-1, 0)),
               G.CallEx(G.Const(None), t, t, moved=(0, 1))):
        body = (G.Let(t, G.Copy(G.Const(1))), G.Do(op))
        with pytest.raises(wf.WellFormednessError, match="mov"):
            wf.check(G.Module(G.Code("", "", "module", (), (), (), (), body)))


def test_handler_shared_between_tries() -> None:
    m = _module("try: pass\nexcept: pass\n" * 2)
    first, second = (s for s in m.code.body if isinstance(s, G.Try))
    with pytest.raises(wf.WellFormednessError, match="handler"):
        wf.check(_change(m, second, replace(second, handlers=first.handlers)))
