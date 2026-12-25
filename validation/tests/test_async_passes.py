"""A no-await coroutine is still a resume body. Transplant real ordinary optimisations."""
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


def pair(body: str, *, typed: bool = False) -> tuple[U.Inputs, int, int]:
    source = "".join(f"{head} {fn}(a, b):\n    " + body.replace("\n", "\n    ") + "\n"
                     for head, fn in (("def", "ordinary"), ("async def", "delayed")))
    module = bound(views(lifetimes(to_l2(lower(source)))))
    wf.check(module)
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on", BELLA_TYPED="on" if typed else "off",
                    BELLA_ENTRIES="on", BELLA_COUNTED="on", BELLA_DOUBLE_LOCALS="on", BELLA_TRUTHS="on"):
        inp = U.Planner(module, "bella::m_main", "async.py").inputs()
    keys = {sym.code.name: key for key, sym in inp.selection.symbols.items()}
    return inp, keys["ordinary"], keys["delayed"]


@pytest.mark.parametrize("mark", ["bound", "view"])
def test_fast_load(mark: str) -> None:
    inp, ordinary, key = pair("return a + b")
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
def test_storage(mark: str) -> None:
    inp, ordinary, key = pair("x = a + b\nif x: return a + b\nreturn x")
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
def test_loop_optimisations(body: str, node: type[C.Count] | type[C.Region]) -> None:
    inp, ordinary, key = pair(body)
    src, plan = inp.controls[key]
    _, fast = inp.controls[ordinary]
    assert nodes(fast, node) and not nodes(plan, node)
    with pytest.raises(control.InvalidControl):
        control.check(src, replace(plan, blocks=fast.blocks))


@pytest.mark.parametrize("mark", ["plain", "marked", "entry poll", "inline", "sequence"])
def test_entries(mark: str) -> None:
    inp, ordinary, key = pair("return a")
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
def test_typed_selection(mark: str, body: str) -> None:
    inp, ordinary, key = pair(body, typed=True)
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
