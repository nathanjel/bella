"""Exercise resume bodies with and without delegation. Transplant real ordinary optimisations."""
from __future__ import annotations

from dataclasses import replace
from unittest.mock import patch

import pytest

from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G, wf
from pipeline.l2.bound import bound
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import views
from pipeline.l3.lower import loop_regions, typed_body
from pipeline.l4 import control as C, unit as U
from validation import control, joins, layout
from validation.tests.test_control_plan import nodes


@pytest.fixture(params=["", "await b\n"])
def suspension(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def pair(body: str, suspension: str, *, typed: bool = False) -> tuple[U.Inputs, int, int]:
    source = "".join(f"{head} {fn}(a, b):\n    " + ((suspension if fn == "delayed" else "") + body).replace("\n", "\n    ") + "\n"
                     for head, fn in (("def", "ordinary"), ("async def", "delayed")))
    module = bound(views(lifetimes(to_l2(lower(source)))))
    wf.check(module)
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on", BELLA_TYPED="on" if typed else "off",
                    BELLA_LOCAL_RAISE="on", BELLA_ENTRIES="on", BELLA_COUNTED="on", BELLA_DOUBLE_LOCALS="on", BELLA_TRUTHS="on"):
        inp = U.Planner(module, "bella::m_main", "async.py").inputs()
    keys = {sym.code.name: key for key, sym in inp.selection.symbols.items()}
    machine = inp.controls[keys["delayed"]][1].machine
    assert machine and bool(machine.points) == bool(suspension)
    return inp, keys["ordinary"], keys["delayed"]


@pytest.mark.parametrize("mark", ["bound", "view"])
def test_fast_load(mark: str, suspension: str) -> None:
    inp, ordinary, key = pair("return a + b", suspension)
    c = inp.selection.symbols[key].code
    fast = inp.selection.symbols[ordinary].code
    assert any(isinstance(s, G.Let) and isinstance(s.op, G.Load) and getattr(s.op, mark) for s in fast.body)
    for i, s in enumerate(c.body):
        if isinstance(s, G.Let) and isinstance(s.op, G.Load):
            assert not getattr(s.op, mark)
            altered = replace(s, op=replace(s.op, bound=True) if mark == "bound" else replace(s.op, view=True))
            bad = replace(c, body=(*c.body[:i], altered, *c.body[i+1:]))
            with pytest.raises(wf.WellFormednessError):
                wf.check(replace(inp.module, code=bad))


@pytest.mark.parametrize("mark", ["truth", "reuse"])
def test_storage(mark: str, suspension: str) -> None:
    inp, ordinary, key = pair("x = a + b\nif x: return a + b\nreturn x", suspension)
    c, plan = inp.selection.symbols[key].code, inp.selection.layouts[key]
    fast = inp.selection.layouts[ordinary]
    assert not plan.truths and all(k == v for k, v in plan.slots.items())
    if mark == "truth":
        assert fast.truths
        bad = replace(plan, truths=fast.truths)
    else:
        assert fast.slots != plan.slots
        bad = replace(plan, slots=fast.slots)
    with pytest.raises(layout.InvalidLayout):
        layout.check(c, bad, frozenset(), layout.CodePaths(inp.module.code))


@pytest.mark.parametrize(("body", "node"), [
    ("for i in range(10): a = i", C.Count),
    ("while a: b = abs(b)", C.Region),
])
def test_loop_optimisations(body: str, node: type[C.Count] | type[C.Region], suspension: str) -> None:
    inp, ordinary, key = pair(body, suspension)
    src, plan = inp.controls[key]
    _, fast = inp.controls[ordinary]
    assert nodes(fast, node) and not nodes(plan, node)
    with pytest.raises(control.InvalidControl):
        control.check(src, replace(plan, blocks=fast.blocks))


@pytest.mark.parametrize("mark", ["plain", "marked", "entry poll", "inline", "sequence"])
def test_entries(mark: str, suspension: str) -> None:
    inp, ordinary, key = pair("return a", suspension)
    src, plan = inp.controls[key]
    assert not src.entry and not src.eligible and not plan.native.marked and not plan.entry_look
    if mark == "plain":
        unit = U.unit(inp)
        f = next(f for f in unit.functions if f.key == key)
        factory = f.entries[1]
        actions = tuple(replace(a, kind="rt::bind_here") if a.kind == "factory-arguments" else a for a in factory.actions)
        from validation.tests.test_unit_plan import change, reject
        reject((inp, unit), change(unit, f, replace(f, entries=(f.entries[0], replace(factory, actions=actions)))))
        return
    if mark == "marked":
        plan = replace(plan, native=replace(plan.native, marked=True))
    elif mark == "entry poll":
        plan = replace(plan, entry_look=True)
    elif mark == "inline":
        src = replace(src, context=replace(src.context, inlined=True))
    else:
        src = replace(src, eligible=True)
    with pytest.raises(control.InvalidControl):
        control.check(src, plan)


@pytest.mark.parametrize(("mark", "body"), [
    ("typed", "x = 0\nfor i in range(5): x += i\nreturn x"),
    ("direct", "x = 0\nfor i in range(5): x += i\nreturn x"),
    ("region", "x = []\nfor i in range(5): x.append(i)\nreturn x"),
])
def test_typed_selection(mark: str, body: str, suspension: str) -> None:
    inp, ordinary, key = pair(body, suspension, typed=True)
    src, linked = inp.selection, inp.joins
    c = src.symbols[key].code
    assert typed_body(c) is None and not loop_regions(c)
    assert ordinary in linked.entries and key not in linked.entries
    assert key not in src.targets.values() and key not in src.selected
    if mark == "direct":
        assert ordinary in src.targets.values()
        forged = replace(src, targets={**src.targets, ("global", "delayed"): key})
    else:
        forged = replace(src, selected={**src.selected, key: src.selected[ordinary]})
        linked = replace(linked, entries={**linked.entries, key: linked.entries[ordinary]},
                         fragments={**linked.fragments, key: linked.fragments[ordinary]})
    with pytest.raises(joins.InvalidJoin):
        joins.check(forged, linked)


def test_local_status(suspension: str) -> None:
    inp, ordinary, key = pair("try: return a[b]\nexcept KeyError: return b", suspension)
    src, plan = inp.controls[key]
    fast, = inp.controls[ordinary][1].native.tries.values()
    (site, slow), = plan.native.tries.items()
    assert fast.local and not slow.local
    forged = replace(plan.native, tries={site: replace(slow, local=fast.local)})
    with pytest.raises(control.InvalidControl):
        control.check(src, replace(plan, native=forged))


def test_await_point() -> None:
    inp, _, key = pair("return a", "try:\n    a = a + await b\nfinally:\n    await a\n")
    src, plan = inp.controls[key]
    machine = plan.machine
    assert machine
    site, hot, cold = machine.points
    point = machine.points[site]
    d = point.delegate
    assert d and point.live and d.install[0].kind == "install-await"
    assert machine.start.send[-1].kind == "poll"
    (protected, span), = machine.flat.items()
    assert span.begin and point.label.parents
    outside = replace(point, label=replace(point.label, parents=()))
    for damaged in (
        replace(machine, flat={protected: replace(span, begin=())}),
        replace(machine, points=machine.points | {site: outside}),
        replace(machine, points={hot: machine.points[hot], cold: machine.points[cold]}),
        replace(machine, points=machine.points | {hot: machine.points[cold], cold: machine.points[hot]}),
        replace(machine, points=machine.points | {site: replace(point, live=())}),
        replace(machine, points=machine.points | {site: replace(point, line=point.line+1)}),
        replace(machine, points=machine.points | {site: replace(point, delegate=replace(
            d, install=(C.Event("install"), *d.install[1:])))}),
        replace(machine, start=replace(machine.start, send=machine.start.send[:-1])),
    ):
        with pytest.raises(control.InvalidControl):
            control.check(src, replace(plan, machine=damaged))

    # Shorten the persistent span so the protected body no longer covers its await.
    c, storage = src.context.code, src.context.layout
    scope = site[0][:-1]
    assert storage.scopes[scope].persistent
    bad = replace(storage, scopes=storage.scopes | {scope: replace(storage.scopes[scope], persistent=False)})
    with pytest.raises(layout.InvalidLayout):
        layout.check(c, bad, frozenset(), layout.CodePaths(inp.module.code))


@pytest.mark.parametrize(("statement", "modes", "helper"), [
    ("async with a: await b", {"enter", "exit"}, "ASYNC_SPECIAL"),
    ("async for x in a: await b", {"anext"}, "ASYNC_ITER"),
])
def test_statement_installation(statement: str, modes: set[str], helper: str) -> None:
    from pipeline.l4 import body as B
    from validation import operations
    from validation.tests.test_unit_plan import change, reject

    inp, _, key = pair("return a", statement + "\n")
    src, plan = inp.controls[key]
    machine = plan.machine
    assert machine
    unit = U.unit(inp)
    f = next(f for f in unit.functions if f.key == key)
    rows = src.operations.rows
    helpers = [p for p, r in rows.items() if r.helper.name == helper]
    assert helpers
    for p in helpers:
        damaged = replace(src.operations, rows=rows | {p: replace(rows[p], args=())})
        with pytest.raises(operations.InvalidOperation):
            operations.check(src.context, damaged)
    for mode in modes:
        kind = f"install-{mode}"
        sites = [k for k, point in machine.points.items() if point.delegate and point.delegate.install[0].kind == kind]
        assert sites
        for site in sites:
            point = machine.points[site]
            d = point.delegate
            assert d and len(d.install) == 2
            for install in (d.install[:1], (C.Event("install-await"), *d.install[1:])):
                altered = replace(point, delegate=replace(d, install=install))
                bad = replace(machine, points=machine.points | {site: altered})
                with pytest.raises(control.InvalidControl):
                    control.check(src, replace(plan, machine=bad))
            if mode == "anext":
                assert point.live
                bad = replace(machine, points=machine.points | {site: replace(point, live=())})
                with pytest.raises(control.InvalidControl):
                    control.check(src, replace(plan, machine=bad))
        steps = f.body.steps
        actions = [i for i, step in enumerate(steps) if isinstance(step, B.Action) and step.kind == kind]
        assert actions
        for i in actions:
            reject((inp, unit), change(unit, f, replace(f, body=B.Body(steps[:i] + steps[i+1:]))))


@pytest.mark.parametrize(("statement", "helper", "access"), [
    ("async with a: await b", "TRACEBACK", "read"),
    ("with a: await b", "TRACEBACK", "read"),
    ("async for x in a: await b", "ASYNC_ITER", "move"),
])
def test_statement_ownership(statement: str, helper: str, access: str) -> None:
    from pipeline.l4.operations import Arg
    from validation import operations

    inp, _, key = pair("return a", statement + "\n")
    src, _ = inp.controls[key]
    rows = src.operations.rows
    path = next(p for p, r in rows.items() if r.helper.name == helper)
    row = rows[path]
    arg, = row.args
    assert isinstance(arg, Arg) and arg.mode == access
    wrong = arg._replace(mode="read" if access == "move" else "move")
    damaged = replace(src.operations, rows=rows | {path: replace(row, args=(wrong,))})
    with pytest.raises(operations.InvalidOperation):
        operations.check(src.context, damaged)


@pytest.mark.parametrize("asynchronous", [False, True])
def test_failed_lookup_stack_order(asynchronous: bool) -> None:
    inp, ordinary, delayed = pair("with a: pass", "async with b: pass\n")
    key = delayed if asynchronous else ordinary
    code, plan = inp.selection.symbols[key].code, inp.selection.layouts[key]
    # Put the saved enter above the manager in the acquisition region.
    for path, scope in plan.scopes.items():
        if path == ("body",) or path[-1] != "body":
            continue
        hidden = list(scope.hidden)
        for i, name in enumerate(hidden[:-1]):
            if name.startswith("_mgr") and hidden[i + 1].startswith("_aenter" if asynchronous else "_enter"):
                hidden[i], hidden[i + 1] = hidden[i + 1], name
                bad = replace(plan, scopes={**plan.scopes, path: replace(scope, hidden=tuple(hidden))})
                with pytest.raises(layout.InvalidLayout, match="hidden exception order"):
                    layout.check(code, bad, frozenset(), layout.CodePaths(inp.module.code))
                return
    pytest.fail("no acquisition cleanup")


def test_async_generator_wrap() -> None:
    from pipeline.l4 import body as B
    from validation.tests.test_unit_plan import change, reject

    inp, _, key = pair("return", "try:\n    a = yield a + await b\nfinally:\n    yield b\n")
    src, plan = inp.controls[key]
    m = plan.machine
    assert m
    unit = U.unit(inp)
    f = next(f for f in unit.functions if f.key == key)
    steps = f.body.steps
    kinds = {"yield-async": "yield", "return-unless-end": "yield-async"}
    seen = set()
    for i, step in enumerate(steps):
        if isinstance(step, B.Action) and step.kind in kinds:
            seen.add(step.kind)
            wrong = replace(step, kind=kinds[step.kind])
            reject((inp, unit), change(unit, f, replace(f, body=B.Body((*steps[:i], wrong, *steps[i + 1:])))))
    assert seen == kinds.keys()
    for site, point in m.points.items():
        bad = replace(point, suspend=(*point.suspend[:-2], C.Event("yield"), point.suspend[-1]))
        for mutation in (bad, replace(point, close=()), replace(point, send=())):
            altered = replace(m, points=m.points | {site: mutation})
            with pytest.raises(control.InvalidControl):
                control.check(src, replace(plan, machine=altered))
    c, storage = src.context.code, src.context.layout
    path = next(p for p, step in storage.steps.items() if step.handed)
    damaged = replace(storage.steps[path], handed=frozenset())
    with pytest.raises(layout.InvalidLayout):
        layout.check(c, replace(storage, steps=storage.steps | {path: damaged}), frozenset(), layout.CodePaths(inp.module.code))


@pytest.mark.parametrize("head", ["with", "async with"])
def test_async_generator_folded_exit(head: str) -> None:
    # Each inactive sibling's saved exit must be dead even if both loops
    # share the escape row. The handler resets the flag before testing the exit.
    loop = f"for item in a:\n    {head} item:\n        yield item\n"
    inp, _, key = pair("return", loop * 2)
    src, plan = inp.controls[key]
    control.check(src, plan)
    from pipeline.l2.views import lists

    regions = [(block[i-1], s) for block in lists(src.context.code.body)
               for i, s in enumerate(block) if i and isinstance(s, G.Try) and s.finalbody]
    assert len(regions) == 2
    prior, region = regions[0]
    inner, = region.body
    assert isinstance(inner, G.Try)
    clause, = inner.handlers
    clear, flag, *test = clause.body
    assert isinstance(flag, G.Store) and isinstance(test[-1], G.If)
    branch = region.finalbody[-1]
    assert isinstance(branch, G.If)
    reset, = branch.orelse
    assert isinstance(reset, G.Store)
    hidden = frozenset(src.context.layout.stack)
    assert control._hot_with_exit(prior, region, hidden) == reset.ref.id

    def changed_handler(*body: G.Stmt) -> G.Try:
        wrong = replace(clause, body=body)
        return replace(region, body=(replace(inner, handlers=(wrong,)),))

    # Neither a third state nor a falsey integer is the frontend's False.
    for value in (None, 0):
        bad = changed_handler(clear, replace(flag, value=G.Const(value)), *test)
        assert control._hot_with_exit(prior, bad, hidden) is None
    # A store after the truth test would be skipped on a bare re-raise.
    assert control._hot_with_exit(prior, changed_handler(clear, *test, flag), hidden) is None
    # Each arm must reset the same slot unconditionally.
    for wrong_branch in (replace(branch, orelse=()), replace(branch, orelse=(replace(reset, ref=flag.ref),)),
                         replace(branch, body=tuple(s for s in branch.body if s != reset))):
        bad = replace(region, finalbody=(*region.finalbody[:-1], wrong_branch))
        assert control._hot_with_exit(prior, bad, hidden) is None


def test_async_genexpr() -> None:
    from pipeline.l4 import body as B
    from validation import operations
    from validation.tests.test_unit_plan import change, plan, reject

    pair_ = plan("def make(xs): return (x async for x in xs)")
    inp, unit = pair_
    _, outer, gen = unit.functions
    caller, _ = inp.controls[outer.key]
    src, control_plan = inp.controls[gen.key]
    machine = control_plan.machine
    assert machine and gen.frame.names == (".0", "x")
    # GET_AITER belongs in the caller, never on a resume path.
    rows = caller.operations.rows
    path, = (p for p, r in rows.items() if r.helper.name == "ASYNC_ITER")
    assert all(r.helper.name != "ASYNC_ITER" for r in src.operations.rows.values())
    with pytest.raises(operations.InvalidOperation):
        operations.check(caller.context, replace(caller.operations, rows=rows | {path: replace(rows[path], args=())}))

    # Both suspensions keep the same iterator across a transfer to the caller.
    turn, item = machine.points.values()
    assert turn.delegate and turn.delegate.install[0].kind == "install-anext"
    assert not item.delegate and turn.live == item.live and turn.live
    for site, point in machine.points.items():
        bad = replace(machine, points=machine.points | {site: replace(point, live=())})
        with pytest.raises(control.InvalidControl):
            control.check(src, replace(control_plan, machine=bad))
    storage = src.context.layout
    damaged = replace(storage, generator=tuple(x for x in storage.generator if x not in turn.live))
    with pytest.raises(layout.InvalidLayout):
        layout.check(src.context.code, damaged, frozenset(), layout.CodePaths(inp.module.code))

    # A synchronous yield, a lost end edge, or exposing the iterator is wrong.
    steps = gen.body.steps
    for kind in ("yield-async", "break"):
        i = next(i for i, step in enumerate(steps) if isinstance(step, B.Action) and step.kind == kind)
        body = B.Body((*steps[:i], *steps[i+1:]))
        reject(pair_, change(unit, gen, replace(gen, body=body)))
    reject(pair_, change(unit, gen, replace(gen, record=replace(gen.record, positional=2))))


@pytest.mark.parametrize("expr", [
    "[await f(x) async for x in xs]",
    "{x async for x in xs if await f(x)}",
    "{await f(x): await f(x) async for x in xs}",
])
def test_suspending_comprehension(expr: str) -> None:
    from pipeline.l4 import body as B
    from validation.tests.test_unit_plan import change, plan, reject

    built = plan(f"async def work(xs, f, x): return {expr}")
    inp, unit = built
    _, fn = unit.functions  # no helper frame
    src, dispatch = inp.controls[fn.key]
    machine = dispatch.machine
    assert machine and fn.frame.names == ("xs", "f", "x")
    assert [p.delegate.install[0].kind for p in machine.points.values() if p.delegate] == [
        "install-anext", *(["install-await"] * expr.count("await"))]
    for site, point in machine.points.items():
        assert point.live and point.label.parents
        for wrong in (replace(point, live=()), replace(point, label=replace(point.label, parents=()))):
            damaged = replace(machine, points=machine.points | {site: wrong})
            with pytest.raises(control.InvalidControl):
                control.check(src, replace(dispatch, machine=damaged))

    storage = src.context.layout
    result, = (n for n in storage.stack if n.startswith("_res"))
    assert result in storage.generator
    bad = replace(storage, generator=tuple(n for n in storage.generator if n != result))
    with pytest.raises(layout.InvalidLayout):
        layout.check(src.context.code, bad, frozenset(), layout.CodePaths(inp.module.code))

    # Lose the shadow slot, the exhaustion edge, or installation of an await.
    frame = replace(fn.frame, slots=fn.frame.slots[:3])
    reject(built, change(unit, fn, replace(fn, frame=frame)))
    steps = fn.body.steps
    for kind in ("install-anext", "break", "install-await"):
        i = next(i for i, step in enumerate(steps) if isinstance(step, B.Action) and step.kind == kind)
        body = B.Body((*steps[:i], *steps[i+1:]))
        reject(built, change(unit, fn, replace(fn, body=body)))


def test_comprehension_cell() -> None:
    from pipeline.l4.operations import H
    from validation import operations
    from validation.tests.test_unit_plan import plan

    inp, unit = plan("async def work(xs): return [lambda: x async for x in xs]")
    src, _ = inp.controls[unit.functions[1].key]
    rows = src.operations.rows
    path, = (p for p, r in rows.items() if r.helper.name == "MAKE_CELL")
    with pytest.raises(operations.InvalidOperation):
        operations.check(src.context, replace(src.operations, rows=rows | {path: replace(rows[path], helper=H.ASYNC_ITER)}))


def test_comprehension_private_read() -> None:
    from pipeline.l4.operations import Arg, H
    from validation import operations
    from validation.tests.test_unit_plan import plan

    inp, unit = plan("async def work(xs): return [lambda: y async for x in xs if y for y in [1]]")
    src, _ = inp.controls[unit.functions[1].key]
    rows = src.operations.rows
    path, = (p for p, r in rows.items() if r.helper is H.DEREF)
    row = rows[path]
    slot, name, free = row.args
    assert (name, free) == (Arg("text", "y"), Arg("false"))
    for args in ((slot, name, Arg("true")), (slot, Arg("text", "x"), free)):
        damaged = replace(row, args=args)
        with pytest.raises(operations.InvalidOperation):
            operations.check(src.context, replace(src.operations, rows=rows | {path: damaged}))
