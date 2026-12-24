"""Faults in ordinary boxed emission, one field of a real operation at a time."""
from dataclasses import replace
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.backend.cpp import Emitter
from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G, wf
from pipeline.l2.bound import bound
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import views
from pipeline.l4 import joins as J
from pipeline.l4 import operations as O
from pipeline.l4.operations import Arg, H
from validation import joins as V
from validation.operations import InvalidOperation, check


def _inputs(body: str, marked: bool) -> J.Inputs:
    source = "def f(a,b,c):\n    " + body.replace("\n", "\n    ")
    m = lifetimes(to_l2(lower(source, "ops.py")))
    if marked:
        m = bound(views(m))
    wf.check(m, lifetimes=True)
    return Emitter(m, "bella::m_main", "ops.py").prepare()


def _plan(body: str, *, marked: bool = False, state: tuple[str, ...] = ()) -> tuple[O.Context, O.Table]:
    inputs = _inputs(body, marked)
    c = next(v.code for v in inputs.symbols.values() if v.code.name == "f")
    ctx = O.Context(c, inputs.layouts[id(c)], c, True, False, True, frozenset(state))
    table = O.operations(ctx)
    check(ctx, table)
    return ctx, table


def _reject(ctx: O.Context, table: O.Table, row: O.Row, *changes: O.Row) -> None:
    path = next(p for p, r in table.rows.items() if r is row)
    for wrong in changes:
        with pytest.raises(InvalidOperation):
            check(ctx, replace(table, rows={**table.rows, path: wrong}))


def test_locations_lines_and_releases() -> None:
    ctx, t = _plan("x = a + b\ndel a\nreturn x + -0.0")
    for p, r in t.rows.items():
        with pytest.raises(InvalidOperation):
            check(ctx, replace(t, rows={k: v for k, v in t.rows.items() if k != p}))
        _reject(ctx, t, r, replace(r, line=77), replace(r, args=(*r.args, Arg("unset"))))
    row = next(r for r in t.rows.values() if len(r.releases) >= 2)
    _reject(ctx, t, row, replace(row, releases=()), replace(row, releases=row.releases[::-1]),
            replace(row, releases=row.releases * 2), replace(row, dest=Arg("slot", 99)),
            replace(row, releases=list(row.releases)))  # type: ignore[arg-type]
    literal = next(r for r in t.rows.values() if any(isinstance(a, Arg) and isinstance(a.key, G.Const) for a in r.args))
    _reject(ctx, t, literal, replace(literal, args=(*literal.args[:-1], Arg("constant", G.Const(0.0)))))
    with pytest.raises(InvalidOperation):
        check(ctx, replace(t, index={}))
    with pytest.raises(InvalidOperation):
        check(ctx, replace(t, rows={(p[0], float(p[1])): r for p, r in t.rows.items()}))  # type: ignore[misc]


def test_views() -> None:
    ctx, t = _plan("return a+b", marked=True)
    row = next(r for r in t.rows.values() if r.helper is H.ARITH)
    a, b = row.args
    assert isinstance(a, Arg) and a.mode == "view"
    _reject(ctx, t, row, replace(row, args=(Arg("hand", 1, a.logical), b)))
    ctx, t = _plan("return a+b")
    row = next(r for r in t.rows.values() if r.helper is H.ARITH)
    _reject(ctx, t, row, replace(row, args=(Arg("view", "a", 1), row.args[1])))


def test_operators_and_items() -> None:
    for op in "+ - * / // % ** << >> & | ^ @".split():
        for aug in (False, True):
            ctx, t = _plan(f"a {op}= b" if aug else f"return a {op} b")
            pairs = {H.ARITH: H.IARITH, H.BINARY: H.INPLACE}
            pairs.update({v: k for k, v in pairs.items()})
            r = next(r for r in t.rows.values() if r.helper in pairs)
            _reject(ctx, t, r, replace(r, helper=pairs[r.helper]), replace(r, operator="Sub" if op == "+" else "Add"),
                    replace(r, args=r.args[::-1]), replace(r, args=r.args[:1]))
    for text in ["a[b] = c", "return a[b]", "del a[b]",
                 *(f"return a {op} b" for op in ("is", "is not", "in", "not in", "<", ">", "==", "!=", "<=", ">="))]:
        ctx, t = _plan(text)
        r = next(r for r in t.rows.values() if r.helper in (H.GETITEM, H.SETITEM, H.DELITEM, H.ORDER, H.IS, H.IS_NOT, H.COMPARE))
        _reject(ctx, t, r, replace(r, args=r.args[::-1]), replace(r, helper=H.ARITH))


def test_transfer_positions() -> None:
    for recv in ("a", "a.g"):
        for given in ("b", "b, c", "b, k=c", "k=b", "*b", "*b, **c"):
            ctx, t = _plan(f"return {recv}({given})")
            r = next(r for r in t.rows.values() if r.mask is not None)
            assert r.mask is not None
            _reject(ctx, t, r, replace(r, mask=r.mask << 1 or 1), replace(r, callable=not r.callable),
                    replace(r, mask=True), replace(r, cleanup=r.cleanup + (-1,)),
                    replace(r, args=(Arg("hand", 99), *r.args[1:])), replace(r, args=r.args[:-1]))


def test_sites_and_state_policy() -> None:
    for state in ((), ("x",)):
        ctx, t = _plan("b = a.x\na.x = b\na.x()\ndel a.x\nreturn a.y", state=state)
        for plain, field in ((H.GETATTR, H.STATE_GET), (H.METHOD, H.STATE_METHOD),
                             (H.SETATTR, H.STATE_SET), (H.DELATTR, H.STATE_DEL)):
            r = next(r for r in t.rows.values() if r.helper is (field if state else plain))
            _reject(ctx, t, r, replace(r, helper=plain if state else field), replace(r, site=("body", 999)))
        y = next(r for r in reversed(t.rows.values()) if r.helper is H.GETATTR)
        _reject(ctx, t, y, replace(y, helper=H.METHOD), replace(y, site=("body", 1)))


def test_displays_and_intrinsics() -> None:
    ctx, t = _plan("import math\nx = {'a': a, 'b': b}\ny = [a,b]\nz = {a,b}\nreturn x, y[:2], z")
    for h in (H.RUNTIME, H.MAP_AT, H.LIST, H.SET, H.TUPLE, H.SLICE):
        r = next(r for r in t.rows.values() if r.helper is h)
        _reject(ctx, t, r, replace(r, helper=H.INTRINSIC), replace(r, args=r.args[:-1]))


def test_checked_failure() -> None:
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch("validation.operations.check", side_effect=SyntaxError):
        with pytest.raises(RuntimeError, match="operations checker"):
            build.to_cpp("pass", "plant.py", "bella::staged_plant")


def test_unpack_and_iteration() -> None:
    for pattern in ("x, y", "x, *y", "*x, y"):
        ctx, t = _plan(f"{pattern} = a")
        r = next(r for r in t.rows.values() if r.helper is H.UNPACK)
        source, star, targets = r.args
        assert not isinstance(targets, Arg)
        _reject(ctx, t, r, replace(r, args=(source, star, targets[::-1])),
                replace(r, args=(source, Arg("star", 2), targets)))
    ctx, t = _plan("for i in a: pass\nreturn [x+b for x in c]")
    for h in (H.NEXT, H.INLINED):
        r = next(r for r in t.rows.values() if r.helper is h)
        _reject(ctx, t, r, replace(r, args=r.args[:-1]), replace(r, helper=H.ITER))


def test_discovery_order_and_intrinsic_site() -> None:
    ctx, t = _plan("return a(b, c[1:])")
    r = next(r for r in t.rows.values() if r.mask is not None)
    _reject(ctx, t, r, replace(r, order=(0, 1)))
    ctx, t = _plan("return f'{a}'")
    r = next(r for r in t.rows.values() if r.helper is H.INTRINSIC)
    _reject(ctx, t, r, replace(r, site=None), replace(r, helper=H.RUNTIME))


def test_real_sites_names_and_abi() -> None:
    ctx, t = _plan("a.x = b.x\nreturn g(a, k=b)")
    load, store = (r for r in t.rows.values() if r.site is not None)
    _reject(ctx, t, load, replace(load, site=store.site), replace(load, line=store.line + 1 if store.line else 99))
    global_load = next(r for r in t.rows.values() if r.helper is H.GLOBAL)
    _reject(ctx, t, global_load, replace(global_load, args=(Arg("module"), Arg("cell", "h"))),
            replace(global_load, args=(Arg("module"), Arg("intern", "g"))))
    call = next(r for r in t.rows.values() if r.helper is H.KW_MOVING)
    fn, args, names = call.args
    assert not isinstance(args, Arg)
    _reject(ctx, t, call, replace(call, args=(fn, args[::-1], names)),
            replace(call, args=(fn, args, (Arg("intern", "z"),))))
    assert H.UNPACK.value.signature == "Obj Ref[] int"


def test_exact_slot_spelling_and_borrowed_callable() -> None:
    ctx, t = _plan("return a(b)")
    first = next(r for r in t.rows.values() if r.dest and r.dest.key == 1)
    assert first.dest
    _reject(ctx, t, first, replace(first, dest=first.dest._replace(key=True)))
    call = next(r for r in t.rows.values() if r.helper is H.MOVING)
    assert call.callable
    fn, args = call.args
    assert isinstance(fn, Arg)
    _reject(ctx, t, call, replace(call, args=(fn._replace(mode="read"), args)),
            replace(call, callable=False, cleanup=call.cleanup[:-1], args=(fn._replace(mode="read"), args)))


def test_uncommon_helper_forms() -> None:
    """Zero-hit forms in the default archive. Use checked L2 with explicit releases."""
    from pipeline.l4.layout import layout
    from validation import layout as validator

    x, y = G.Temp(1), G.Temp(2)
    truth = G.Let(x, G.Truth(G.Const(True)))
    cases: tuple[tuple[H, tuple[G.Stmt, ...]], ...] = (
        (H.BOX, (truth, G.Let(y, G.Truth(x)), G.Release(x), G.Return(y))),
        (H.NOT_OBJ, (truth, G.Let(y, G.Not(x)), G.If(y, (), ()), G.Return(x))),
        (H.KW, (G.Let(x, G.Builtin("print")), G.Do(G.Call(x, (), (("end", G.Const("")),))), G.Release(x))),
        (H.STATE_DEL, (G.Let(x, G.Builtin("print")), G.Do(G.DelAttr(x, "field")), G.Release(x))))
    for helper, body in cases:
        c = G.Code("f", "f", "function", (), (), (), (), body)
        wf.check(G.Module(G.Code("", "", "module", (), (), (), (), (G.Do(G.MakeFunction(c)),))), lifetimes=True)
        with patch.dict("os.environ", BELLA_TRUTHS="on"):
            plan = layout(c)
        validator.check(c, plan, frozenset(), validator.CodePaths(c))
        ctx = O.Context(c, plan, c, True, False, True, frozenset({"field"}))
        table = O.operations(ctx)
        check(ctx, table)
        row = next(r for r in table.rows.values() if r.helper is helper)
        _reject(ctx, table, row, replace(row, helper=H.OMIT), replace(row, args=()))


@pytest.mark.parametrize("entries", ["on", "off"])
@pytest.mark.parametrize("views_enabled", [True, False])
def test_sequence_exit(entries: str, views_enabled: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_SEQ_END", "on")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    monkeypatch.setenv("BELLA_ENTRIES", entries)
    monkeypatch.setenv("BELLA_TYPED", "off")
    for body in ("a[b]\nreturn a[b]", "try:\n    return a[b]\nexcept IndexError:\n    pass\nreturn a[b]"):
        inputs = _inputs(body, views_enabled)
        plan = J.joins(inputs)
        V.check(inputs, plan)
        key, = inputs.ends
        entry = plan.entries[key]
        assert entry.end is not None
        code = inputs.symbols[key].code
        ctx = O.Context(code, inputs.layouts[key], code, True, False, True, frozenset(), entry)
        table = O.operations(ctx)
        check(ctx, table)
        path, = entry.end.paths
        item = table.rows[path]
        early = item.early
        assert item.helper is H.LIST_END and early is not None and early.helper is H.SLOT_EXIT
        assert early.fail_frame == ("try:" in body or entries == "off")
        assert early.refs == tuple(ctx.layout.slots[n] for n in ctx.layout.steps[path].unwind)
        ordinary = next(r for r in table.rows.values() if r.helper is H.GETITEM)
        _reject(ctx, table, ordinary, replace(ordinary, early=early),
                replace(ordinary, helper=H.LIST_END, args=(*ordinary.args, Arg("output")), early=early))
        _reject(ctx, table, item, replace(item, early=None), replace(item, args=item.args[:-1]),
                replace(item, early=replace(early, helper=H.GETITEM)),
                replace(item, early=replace(early, refs=(999,))),
                replace(item, early=replace(early, stack=("extra",))),
                replace(item, early=replace(early, fail_frame=not early.fail_frame)))
        for wrong in (None, replace(entry.end, paths=()), replace(entry.end, name=entry.wrapper)):
            with pytest.raises(V.InvalidJoin):
                V.check(inputs, replace(plan, entries={key: replace(entry, end=wrong)}))
