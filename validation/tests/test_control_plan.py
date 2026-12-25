"""Question 111, step 4. Change one decision in an accepted production plan."""
from __future__ import annotations

from dataclasses import replace
from itertools import product
from textwrap import indent
from typing import Any
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.l1.frontend import lower
from pipeline.l4 import control as C
from pipeline.l4.operations import H
from validation.control import InvalidControl, check
from validation.tests.test_layout_inputs import _damage


def plans(body: str, **settings: str) -> list[tuple[C.Inputs, C.Plan]]:
    source = "def f(a, b, c):\n" + indent(body, "    ") + "\n"
    results = []
    real = C.control

    def capture(inputs: C.Inputs) -> C.Plan:
        result: C.Plan = real(inputs)
        if inputs.context.code.kind == "function":
            results.append((inputs, result))
        return result

    env = dict(BELLA_CHECK_LAYOUT="on", BELLA_TYPED="off", BELLA_COUNTED="on", BELLA_IS_IN="on",
               BELLA_TRUTHS="on", BELLA_VIEWS="off")
    with patch.dict("os.environ", env | settings), patch.object(C, "control", capture):
        build.to_cpp(source, "control.py", "bella::m_main")
    for inputs, result in results:
        check(inputs, result)
    return results


def nodes[T](p: C.Plan, kind: type[T]) -> list[T]:
    return [n for b in p.blocks.values() for n in b.nodes if isinstance(n, kind)]


def change(p: C.Plan, old: object, new: Any) -> C.Plan:
    return replace(p, blocks={k: replace(b, nodes=tuple(new if n is old else n for n in b.nodes))
                              for k, b in p.blocks.items()})


def reject(inputs: C.Inputs, p: C.Plan, old: Any, *bad: Any) -> None:
    for n in bad:
        with pytest.raises(InvalidControl):
            check(inputs, change(p, old, n))


@pytest.mark.parametrize("op,mode", tuple(product(("<", "<=", ">", ">=", "==", "!=", "is", "is not", "in", "not in"),
                                            ("on", "off"))))
def test_fusion(op: str, mode: str) -> None:
    (inputs, p), = plans(f"if a {op} b: return c", BELLA_TRUTHS=mode)
    f, = nodes(p, C.Fusion)
    assert len(f.hit.drops) == 2
    reject(inputs, p, f, replace(f, op="bogus"), replace(f, modes=f.modes[:1]),
           replace(f, hit=replace(f.hit, writes=None)), replace(f, miss=replace(f.miss, writes=None)))
    for field in ("hit", "miss"):
        arm = getattr(f, field)
        for coverage in (arm.cover[:-1], (*arm.cover, arm.cover[-1]), arm.cover[::-1]):
            reject(inputs, p, f, replace(f, **{field: replace(arm, cover=coverage)}))
        reject(inputs, p, f, replace(f, **{field: replace(arm, drops=arm.drops[::-1])}))
    if f.kind != "identity":
        # Skip the user truth hook while still releasing the comparison result.
        reject(inputs, p, f, replace(f, miss=replace(f.miss, run=(*f.miss.run[:-2], f.miss.run[-1]))))


def test_cover_join_and_ordinary_region() -> None:
    (inputs, p), = plans("return b(a) if a else c(a)")
    t, = nodes(p, C.Test)
    assert t.join
    reject(inputs, p, t, replace(t, join=()), replace(t, value=t.value + 1), replace(t, kind="end"))
    key = ("body", t.at, "body")
    b = p.blocks[key]
    indices = tuple(range(len(b.nodes)))
    assert indices and all(type(n) is int for n in b.nodes)
    region = C.Region(0, indices)
    wrapped = replace(p, blocks=p.blocks | {key: replace(b, nodes=(region,))})
    check(inputs, wrapped)
    for wrong in (indices[:-1], indices + indices, indices[::-1]):
        reject(inputs, wrapped, region, replace(region, ordinary=wrong))
    for block in (replace(b, owns=True), replace(b, nodes=b.nodes[:-1]), replace(b, nodes=b.nodes * 2)):
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, blocks=p.blocks | {key: block}))


def test_loop_edges() -> None:
    for body in ("if b: continue\nif c: break", "try:\n    b()\nfinally:\n    c()"):
        (inputs, p), = plans("for i in a:\n" + indent(body, "    ") + "\nelse: return b")
        loop, = nodes(p, C.Loop)
        assert loop.turn == "increment" and loop.holds
        reject(inputs, p, loop, replace(loop, holds=()), replace(loop, otherwise=False),
               replace(loop, turn="none"), replace(loop, turn="body"))
        step, = nodes(p, C.Use)
        reject(inputs, p, step, replace(step, iterator=step.iterator + 1))
        for jump in nodes(p, C.Jump):
            reject(inputs, p, jump, replace(jump, drops=jump.drops + loop.holds),
                   replace(jump, run_else=not jump.run_else))
            if jump.drops:
                reject(inputs, p, jump, replace(jump, drops=()))
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, entry_look=False))
    (inputs, p), = plans("for i in a:\n    for j in b: return c")
    ret = next(j for j in nodes(p, C.Jump) if j.kind == "return")
    assert len(ret.drops) == 2
    reject(inputs, p, ret, replace(ret, drops=ret.drops[::-1]))


def test_counter_and_child() -> None:
    (inputs, p), (child, sub) = plans("for i in range(10, a, -2): b(i)\nreturn [i for i in range(a)]")
    first, second = nodes(p, C.Count)
    for count, other in ((first, second), (second, first)):
        reject(inputs, p, count, replace(count, load=other.load), replace(count, at=other.at),
               replace(count, hit=count.hit[:-1]), replace(count, miss=count.miss[::-1]),
               replace(count, drops=()), replace(count, use=other.use),
               replace(count, words=other.words), replace(count, signs=()), replace(count, limit=1 << 63))
    assert first.signs == (-1,)
    reject(inputs, p, first, replace(first, signs=(1,)))
    call, step = nodes(p, C.Use)
    assert second.child and call.words and sub.incoming == second.child
    reject(inputs, p, call, replace(call, words=step.words), replace(call, words=replace(call.words, fields=("on", "step", "at", "left"))))
    reject(inputs, p, second, replace(second, child=None), replace(second, child=replace(second.child, iterator=999)))
    receive, = nodes(sub, C.Receive)
    reject(child, sub, receive, replace(receive, miss=receive.miss[:1]))
    with pytest.raises(InvalidControl):
        check(child, replace(sub, incoming=None))
    # A stretch starting before the load must not swallow the receive.
    b = sub.blocks["body",]
    pos = b.nodes.index(receive)
    wrapped = C.Region(0, tuple(range(receive.at + 2)))
    with pytest.raises(InvalidControl):
        check(child, replace(sub, blocks=sub.blocks | {("body",): replace(b, nodes=(wrapped, *b.nodes[pos+1:]))}))
    reject(inputs, p, first, replace(first, bounds=second.bounds),
           replace(first, drops=first.drops[::-1]), replace(first, miss=first.miss * 2))
    reject(inputs, p, step, replace(step, words=None))
    for key, block in p.blocks.items():
        if step in block.nodes:
            with pytest.raises(InvalidControl):
                check(inputs, replace(p, blocks=p.blocks | {key: replace(block, nodes=(step, *block.nodes))}))


def test_splice_and_exact_types() -> None:
    (inputs, p), = plans("if a is b: c()\nx = []\nfor i in range(a): x.append(i % 3)\nreturn x", BELLA_TYPED="on")
    s, = p.splices
    f, = nodes(p, C.Fusion)
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, splices=(replace(s, miss=((f.at + 1, "wrong"),)),)))
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, splices=()))
    # Even if the splice and its label agree, a label inside the window
    # cannot be entered. Supply the bad cut on both sides of the interface.
    fragment, = inputs.fragments
    start, miss, end = fragment.boundaries
    moved = replace(miss, at=f.at+1)
    crossed = replace(inputs, fragments=(replace(fragment, boundaries=(start, moved, end)),))
    with pytest.raises(InvalidControl, match="resume inside"):
        check(crossed, replace(p, splices=(replace(s, miss=((moved.at, moved.label),)),)))
    for wrong in _damage(p):
        with pytest.raises(InvalidControl):
            check(inputs, wrong)


def test_checker_failure() -> None:
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch("validation.control.check", side_effect=RecursionError):
        with pytest.raises(RuntimeError, match="control checker"):
            build.to_cpp("pass", "control.py", "bella::m_main")


def test_slot_exit_coverage_and_drops() -> None:
    (inputs, p), = plans("x = a[b]\nreturn a[b]", BELLA_SEQ_END="on")
    exit_node, = nodes(p, C.SlotExit)
    k = exit_node.at
    key = ("body", k)
    row = inputs.operations.rows[key]
    assert row.early and row.early == exit_node.early and len(row.early.refs) == 2
    assert exit_node.result == k + 3
    reject(inputs, p, exit_node, k, C.Region(k, (k,)), replace(exit_node, result=k + 2))
    for wrong in _damage(exit_node):
        reject(inputs, p, exit_node, wrong)

    # Move the exit to another actual subscript or swallow it inside a longer ordinary region.
    b = p.blocks["body",]
    other, = (i for (name, i), r in inputs.operations.rows.items() if r.helper is H.GETITEM)
    assert isinstance(other, int)
    for edits in ((*b.nodes[:other], replace(exit_node, at=other, result=other+3), *b.nodes[other+1:k], k, *b.nodes[k+1:]),
                  (*b.nodes[:k-1], C.Region(k-1, (k-1, k)), *b.nodes[k+1:])):
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, blocks={("body",): replace(b, nodes=edits)}))

    # Damaged evidence even when control and the row agree.
    for early in (replace(row.early, refs=row.early.refs[::-1]), replace(row.early, stack=("fake",)),
                  replace(row.early, fail_frame=not row.early.fail_frame)):
        table = replace(inputs.operations, rows=inputs.operations.rows | {key: replace(row, early=early)})
        with pytest.raises(InvalidControl):
            check(replace(inputs, operations=table), change(p, exit_node, replace(exit_node, early=early)))
    cert = inputs.certificate
    assert cert
    tail, = cert.tails
    for damaged in (None, replace(cert, tails=(replace(tail, result=replace(tail.result)),))):
        with pytest.raises(InvalidControl):
            check(replace(inputs, certificate=damaged), p)
    with pytest.raises(InvalidControl):
        check(replace(inputs, eligible=False), p)

    (off, ordinary), = plans("x = a[b]\nreturn a[b]", BELLA_SEQ_END="off")
    assert not nodes(ordinary, C.SlotExit) and not off.certificate
    with pytest.raises(InvalidControl):
        check(off, p)
    for target in off.operations.rows:
        table = replace(off.operations, rows=off.operations.rows | {target: row})
        with pytest.raises(InvalidControl):
            check(replace(off, operations=table), ordinary)


def test_slot_exit_windows_and_holds() -> None:
    (inputs, p), = plans("for i in range(c):\n    if i: return a[b]\nif a is c: return a[b]\nreturn c[b]",
                         BELLA_SEQ_END="on", BELLA_TRUTHS="off")
    assert len(nodes(p, C.SlotExit)) == 2
    loop, = nodes(p, C.Loop)
    assert loop.holds
    count, = nodes(p, C.Count)
    fused, = nodes(p, C.Fusion)
    assert fused.branch
    tail = next(n for n in p.blocks["body",].nodes if isinstance(n, C.SlotExit))
    reject(inputs, p, count, replace(count, use=tail.at), replace(count, hit=(*count.hit, tail.at)))
    reject(inputs, p, fused, replace(fused, miss=replace(fused.miss, cover=(*fused.miss.cover, tail.at))))
    for path, block in p.blocks.items():
        if path[:3] == ("body", loop.at, "body"):
            for i, n in enumerate(block.nodes):
                if isinstance(n, int) and (*path, n) in inputs.operations.rows and inputs.operations.rows[*path, n].helper is H.GETITEM:
                    inserted = replace(tail, at=n, result=n+3)
                    bad = replace(block, nodes=(*block.nodes[:i], inserted, *block.nodes[i+1:]))
                    with pytest.raises(InvalidControl):
                        check(inputs, replace(p, blocks=p.blocks | {path: bad}))
                    return
    raise AssertionError("no loop subscript")


def test_slot_exit_outside_typed_splice() -> None:
    (inputs, p), = plans("x = []\nfor i in range(a): x.append(i % 3)\nreturn x[b]",
                         BELLA_TYPED="on", BELLA_SEQ_END="on")
    exit_node, = nodes(p, C.SlotExit)
    splice, = p.splices
    fragment, = inputs.fragments
    *prefix, after = fragment.boundaries
    for cut in range(exit_node.at, exit_node.result + 2):
        crossed = replace(fragment, boundaries=(*prefix, replace(after, at=cut)))
        with pytest.raises(InvalidControl):
            check(replace(inputs, fragments=(crossed,)),
                  replace(p, splices=(replace(splice, after=(cut, after.label)),)))


@pytest.mark.parametrize("exit_", ("break", "continue"))
def test_leaving_finally(exit_: str) -> None:
    with patch("pipeline.l1.frontend.check_finally"):
        for loop in ("for x in a:", "while a:"):
            for body in ("b()", "yield b"):
                with pytest.raises(InvalidControl, match=rf"{exit_} leaving finally"):
                    plans(f"{loop}\n    try: {body}\n    finally: {exit_}")
        plans(f"try: a()\nfinally:\n    for x in b: {exit_}")


def test_return_in_finally() -> None:
    with patch("pipeline.l1.frontend.check_finally"):
        plans("try: a()\nfinally: return b")
        plans("for x in a:\n    try: b()\n    finally: return x")


@pytest.mark.parametrize("views", ("on", "off"))
def test_double_splice(views: str) -> None:
    source = "while c:\n    x = a * 2.0\n    a = (x - b) / a\n    if a > 0.0: break"
    (inp, p), = plans(source, BELLA_DOUBLE_LOCALS="on", BELLA_VIEWS=views)
    node, = nodes(p, C.Region)
    arm = node.doubles
    assert arm
    cert, splice = arm.certificate, arm.splice
    assert cert.inputs == ("a", "b") and cert.outputs == ("x",)
    assert len(splice.miss) == 3 and splice.after == (node.ordinary[-1] + 1, "after")
    assert [a.kind for a in cert.actions if a.fit] == ["*", "-", "/"]
    with pytest.raises(InvalidControl):
        check(replace(inp, doubles=False), p)
    for wrong in (replace(splice, at=node.at + 1), replace(splice, miss=splice.miss[:-1]),
                  replace(splice, miss=splice.miss[::-1]), replace(splice, after=None),
                  replace(splice, after=(node.at, "after"))):
        reject(inp, p, node, replace(node, doubles=replace(arm, splice=wrong)))
    for bad in (replace(cert, inputs=("a",)), replace(cert, outputs=()), replace(cert, absolute=17),
                replace(cert, actions=cert.actions[:-1]), replace(cert, actions=cert.actions[::-1])):
        reject(inp, p, node, replace(node, doubles=replace(arm, certificate=bad)))
    for i, action in enumerate(cert.actions):
        for mutation in (replace(action, kind="drop" if action.kind != "drop" else "load"),
                         replace(action, fit=not action.fit), replace(action, restore=() if action.restore else (1,))):
            damaged = replace(cert, actions=(*cert.actions[:i], mutation, *cert.actions[i+1:]))
            reject(inp, p, node, replace(node, doubles=replace(arm, certificate=damaged)))


def test_abs_callable_guard() -> None:
    (inp, p), = plans("while a: b = abs(b)", BELLA_DOUBLE_LOCALS="on")
    node, = nodes(p, C.Region)
    arm = node.doubles
    assert arm and arm.certificate.absolute is not None
    for wrong in (None, arm.certificate.absolute + 1):
        reject(inp, p, node, replace(node, doubles=replace(arm, certificate=replace(arm.certificate, absolute=wrong))))


def test_double_boundaries() -> None:
    for source in ("a = b * 0.5", "while c: a = b.x * 2.0", "while c: a = b[0] * 2.0", "while c: a = b() * 2.0",
                   "while c: a = b * -0.0", "while c: a = b * 1e300", "while c: a = b ** 2.0",
                   "while c: a = b + (b := 1.0)", "while c: a = b * 3", "while c: a = b % 3.0"):
        (_, p), = plans(source, BELLA_DOUBLE_LOCALS="on")
        assert not nodes(p, C.Region)
    for settings in (dict(BELLA_DOUBLE_LOCALS="off"), dict(BELLA_DOUBLE_LOCALS="on", BELLA_FLOAT_WORDS="off")):
        (_, p), = plans("while c: a = a * 2.0", **settings)
        assert not nodes(p, C.Region)


def test_double_truth_and_finally_copies() -> None:
    (inp, p), = plans("while a:\n    try: b()\n    finally:\n        if a * 0.5 > b: c()", BELLA_DOUBLE_LOCALS="on")
    node, = nodes(p, C.Region)
    arm = node.doubles
    assert arm and arm.tail
    reject(inp, p, node, replace(node, doubles=replace(arm, tail=None)),
           replace(node, doubles=replace(arm, tail=replace(arm.tail, hit=replace(arm.tail.hit, writes=None)))))


def test_double_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BELLA_DOUBLE_LOCALS", raising=False)
    monkeypatch.delenv("BELLA_FLOAT_WORDS", raising=False)
    assert dict(build.SWITCH_NAMES)["BELLA_DOUBLE_LOCALS"]()
    for bad in ("", "ON", "0", "yes", "off "):
        monkeypatch.setenv("BELLA_DOUBLE_LOCALS", bad)
        with pytest.raises(ValueError, match="BELLA_DOUBLE_LOCALS"):
            build._switches()
        with pytest.raises(ValueError, match="BELLA_DOUBLE_LOCALS"):
            build.to_cpp("pass", "prog.py", "bella::m_main")
    monkeypatch.setenv("BELLA_DOUBLE_LOCALS", "on")
    for body in ("yield a", "def read(): return a\n        read()"):
        source = f"def f(a):\n    while a:\n        a = a * 0.5\n        {body}\n"
        assert "Obj::float_fits" not in build.to_cpp(source, "prog.py", "bella::m_main")


def test_nested_genexpr_fold() -> None:
    source = "none = ()\nouter = ((x + y for y in none) for x in (1,))\n"
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"):
        checked = build.to_cpp(source, "nested.py", "bella::m_main")
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="off"):
        assert checked == build.to_cpp(source, "nested.py", "bella::m_main")

    # RL-1433 removed the loop's only synthetic store. Supply a hidden loop
    # target in L1 to exercise the folded row and both corruptions below.
    source = "none = ()\nouter = ((x + y for y in none) for x, _scratch9 in ((1, 2),))\n"
    module = lower(source, "nested.py")
    fixture = replace(module, synthetic=module.synthetic | {"_scratch9"})
    outer: list[tuple[C.Inputs, C.Plan]] = []
    real = C.control

    def capture(inputs: C.Inputs) -> C.Plan:
        plan: C.Plan = real(inputs)
        if plan.machine and inputs.context.code.cellvars == ("x",):
            outer.append((inputs, plan))
        return plan

    with patch.object(build, "lower", return_value=fixture):
        with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch.object(C, "control", capture):
            checked = build.to_cpp(source, "nested.py", "bella::m_main")
        with patch.dict("os.environ", BELLA_CHECK_LAYOUT="off"):
            assert checked == build.to_cpp(source, "nested.py", "bella::m_main")

    (inputs, plan), = outer
    machine = plan.machine
    assert machine
    row, = machine.rows
    layout = inputs.context.layout
    loop, = layout.loops.values()
    hold, = loop.holds
    assert loop.folded and row.loops == loop.unwind and row.loops[-1] == hold.n
    missing_hold = replace(row, loops=row.loops[:-1])
    with pytest.raises(InvalidControl, match="folded cleanup order"):
        check(inputs, replace(plan, machine=replace(machine, rows=(missing_hold,))))

    # At the delete before the loop the iterator is live. A body temporary
    # at that same cut must still be rejected, even in correct drop order.
    cut, = (p for p, op in inputs.operations.rows.items() if op.helper is H.DELETE)
    step = layout.steps[cut]
    body_temp = row.loops[0]
    assert isinstance(body_temp, int) and step.unwind == (hold.n,)
    damaged = replace(step, unwind=(body_temp, hold.n))
    wrong = replace(layout, steps=layout.steps | {cut: damaged})
    with pytest.raises(InvalidControl, match="occupied sibling in folded drop"):
        check(replace(inputs, context=replace(inputs.context, layout=wrong)), plan)


@pytest.mark.parametrize("body", (
    "for x in a: yield (x for x in a)\nyield",
    "for x in a: yield (x for x in a)\nelse: yield",
    "for x in a:\n    for y in a: yield (x for x in a)",
    "for x in a: yield x and (x for x in a)\nyield",
))
def test_genexpr_helper_does_not_survive_the_loop(body: str) -> None:
    """RL-1433. An exhausted loop cannot own a helper at the next suspension."""
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"):
        build.to_cpp("def f(a):\n" + indent(body, "    ") + "\n", "control.py", "bella::m_main")


@pytest.mark.parametrize("operation", ["return a[b]", "return a.x", "raise a", "raise a from b"])
def test_local_status_mutations(operation: str) -> None:
    body = f"try: {operation}\nexcept LookupError: return c"
    (inp, plan), = plans(body, BELLA_LOCAL_RAISE="on")
    (site, t), = plan.native.tries.items()
    edge, = t.local
    for changed in ((), (edge, edge), (replace(edge, at=edge.at + 1),),
                    (replace(edge, kind="wrong"),), (replace(edge, owners=(999,)),)):
        bad = replace(plan.native, tries={site: replace(t, local=changed)})
        with pytest.raises(InvalidControl):
            check(inp, replace(plan, native=bad))
    (off, ordinary), = plans(body, BELLA_LOCAL_RAISE="off")
    with pytest.raises(InvalidControl):
        check(inp, ordinary)
    with pytest.raises(InvalidControl):
        check(off, plan)


def test_local_status_sweep() -> None:
    (inputs, plan), = plans("try: return a[b].x\nexcept c as e: return e", BELLA_LOCAL_RAISE="on")
    (site, t), = plan.native.tries.items()
    assert len(t.local) == 2
    for bad in _damage(t):
        with pytest.raises(InvalidControl):
            check(inputs, replace(plan, native=replace(plan.native, tries={site: bad})))


def test_coroutine_control() -> None:
    real = C.control
    found: list[tuple[C.Inputs, C.Plan]] = []

    def capture(inputs: C.Inputs) -> C.Plan:
        result: C.Plan = real(inputs)
        if inputs.context.code.kind == "coroutine":
            found.append((inputs, result))
        return result

    with patch.object(C, "control", capture):
        cpp = build.to_cpp("async def f(x):\n    return x", "async.py", "bella::m_main")
    assert "make_coroutine(fn, *fn->code," in cpp
    assert cpp.count("FrameGuard frame(*gen1->code, M") == 2
    (inputs, p), = found
    check(inputs, p)
    m = p.machine
    assert m and not m.points and not m.flat
    for damaged in (None, replace(m, factory=(C.Event("make"), *m.factory[1:])),
                    replace(m, factory=(*m.factory[:3], C.Event("frame"), *m.factory[4:])),
                    replace(m, start=replace(m.start, throw=())), replace(m, start=replace(m.start, close=())),
                    replace(m, finished=replace(m.finished, send=(C.Event("stop"),))),
                    replace(m, finished=replace(m.finished, throw=(C.Event("propagate"),))),
                    replace(m, resume=m.resume[:-1]), replace(m, fields=()), replace(m, release=())):
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, machine=damaged))
