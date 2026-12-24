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


@pytest.mark.parametrize("number", [True, 1.0, 0, -1])
def test_exact_temporary_numbers(number: Any) -> None:
    m = _module("f()")
    body = m.code.body
    s = next(s for s in body if isinstance(s, G.Let) and isinstance(s.op, G.Call))
    assert isinstance(s.op, G.Call) and s.op.func == G.Temp(1) and s.op.moved == (-1,)
    with pytest.raises(wf.WellFormednessError, match="temporary number"):
        wf.check(_change(m, s, replace(s, op=replace(s.op, func=G.Temp(number)))))
    t = G.Temp(number)
    for statements in ((G.Let(t, G.Copy(G.Const(1))), G.Release(t)),
                       (G.Let(t, G.Copy(G.Const(1))), G.Do(G.Call(G.Const(None), (), (("x", t),), (0,))))):
        for program in (statements, (G.Loop((G.Break(),), (), statements),)):
            with pytest.raises(wf.WellFormednessError, match="temporary number"):
                wf.check(replace(m, code=replace(m.code, body=program)))


@pytest.mark.parametrize("source", ["f(x)", "x.f()", "x.f(y.g(z) if b else h(), k=w.m())"])
def test_method_pair(source: str) -> None:
    before = to_l2(lower(source, "pair.py"))
    for m in (before, lifetimes(before)):
        after = m is not before
        wf.check(m, lifetimes=after)
        for s in m.code.body:
            if isinstance(s, G.Let) and isinstance(s.op, (G.Call, G.GetAttr)):
                flag: Any
                for flag in (not s.op.method, int(s.op.method)):
                    wrong = replace(s.op, method=flag)
                    with pytest.raises(wf.WellFormednessError, match="method"):
                        wf.check(_change(m, s, replace(s, op=wrong)), lifetimes=after)


def test_method_receiver_and_only_use() -> None:
    m = _module("x.f(y)")
    s = next(s for s in m.code.body if isinstance(s, G.Let) and isinstance(s.op, G.Call))
    assert isinstance(s.op, G.Call)
    with pytest.raises(wf.WellFormednessError, match="method"):
        wf.check(_change(m, s, replace(s, op=replace(s.op, args=s.op.args[::-1]))))
    body = m.code.body
    i = body.index(s)
    extra = G.Do(G.Copy(s.op.func))
    for use in (extra, G.If(G.Temp(3), (extra,))):
        with pytest.raises(wf.WellFormednessError, match="method"):
            wf.check(replace(m, code=replace(m.code, body=(*body[:i], use, *body[i:]))), lifetimes=False)


@pytest.mark.parametrize("exit_stmt", [G.Break(), G.EndLoop(), G.Return(G.Const(None)), G.Raise()])
def test_loop_hold_through_exits(exit_stmt: G.Stmt) -> None:
    m = _module("for x in y: break")
    loop = next(s for s in m.code.body if isinstance(s, G.Loop))
    branch = next(s for s in loop.body if isinstance(s, G.IfEnd))
    release = G.Release(loop.holds[0])
    for tail in ((release, exit_stmt), (G.Try((release, exit_stmt), finalbody=(G.Line(2),)),),
                 (G.Try((G.Break(),), finalbody=(release, exit_stmt)),)):
        broken = replace(branch, orelse=(*branch.orelse[:-1], *tail))
        body = tuple(broken if s is branch else s for s in loop.body)
        with pytest.raises(wf.WellFormednessError, match="loop hold"):
            wf.check(_change(m, loop, replace(loop, body=body)))


@pytest.mark.parametrize("source", ["a,b=x", "*a,b=x", "a,*b=x"])
def test_star_index(source: str) -> None:
    m = _module(source)
    s = next(s for s in m.code.body if isinstance(s, G.Unpack))
    wrong: Any
    for wrong in (False, True, 0.0, -2, len(s.targets)):
        with pytest.raises(wf.WellFormednessError, match="star"):
            wf.check(_change(m, s, replace(s, star=wrong)))


def test_bare_match() -> None:
    m = _module("try: pass\nexcept: pass")
    s = next(s for s in m.code.body if isinstance(s, G.Try))
    bare, = s.handlers
    with pytest.raises(wf.WellFormednessError, match="bare handler"):
        wf.check(_change(m, s, replace(s, handlers=(replace(bare, match=(G.Line(99),)),))))


@pytest.mark.parametrize("lifetimes_on", [False, True])
def test_copied_handler_shares_match(lifetimes_on: bool) -> None:
    m = _module("try: pass\nexcept E: pass")
    s = next(s for s in m.code.body if isinstance(s, G.Try))
    h, = s.handlers
    assert h.match
    # A fresh handler and fresh body still alias the match program (review 4f).
    copy = replace(h, body=())
    with pytest.raises(wf.WellFormednessError, match="shared statement"):
        wf.check(_change(m, s, replace(s, handlers=(h, copy))), lifetimes=lifetimes_on)
