"""Question 111, step 2. Change one contract of a real splice at a time."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from unittest.mock import patch
import pytest

from pipeline.backend.cpp import Emitter
from pipeline.l1.frontend import lower
from pipeline.l2 import wf
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l3 import grammar as T
from pipeline.l4 import grammar as C
from pipeline.l4 import joins as J
from pipeline.typevocab import Typed
from validation.joins import InvalidJoin, check


def _plan(source: str, *types: Typed) -> tuple[J.Inputs, J.Joins]:
    module = lifetimes(to_l2(lower(source, "joins.py", typed=list(types))))
    wf.check(module, lifetimes=True)
    emitter = Emitter(module, "bella::m_main", "joins.py")
    with patch.dict("os.environ", BELLA_TYPED="on"):
        inputs = emitter.prepare()
        plan = J.joins(inputs)
    check(inputs, plan)
    assert plan.fragments
    return inputs, plan


def _reject(inputs: J.Inputs, plan: J.Joins, old: J.Fragment, new: J.Fragment) -> None:
    assert new != old
    broken = replace(plan, fragments={k: tuple(new if x is old else x for x in v)
                                      for k, v in plan.fragments.items()})
    try:
        check(inputs, broken)
    except InvalidJoin:
        return
    raise AssertionError(f"accepted damage to {old.entry}")


def test_ranges_and_boxed_edges() -> None:
    inputs, plan = _plan("""def f(n, m):
    a = []
    for i in range(n):
        a.append(i % 3)
    for j in range(2, m, 2):
        a.append(j)
    return a
""")
    first, second = next(iter(plan.fragments.values()))
    assert isinstance(first.source, T.Region) and isinstance(second.source, T.Region)
    one, two = first.source, second.source
    for loop in (replace(one.loop, stop=two.loop.stop), replace(one.loop, cert=two.loop.cert),
                 replace(one.loop, deopt=two.loop.deopt), replace(one.loop, step=-1),
                 replace(one.loop, range_temp=two.loop.range_temp), replace(one.loop, prelude=()),
                 replace(one.loop, body=one.loop.body[1:])):
        _reject(inputs, plan, first, replace(first, source=replace(one, loop=loop)))
    _reject(inputs, plan, first, replace(first, source=replace(one, certificates=two.certificates)))
    for i, edge in enumerate(first.boundaries):
        for bad in (replace(edge, live=edge.live | {999}), replace(edge, bound=edge.bound - {"n"}),
                    replace(edge, at=edge.at + 1), replace(edge, label="boxed_999")):
            _reject(inputs, plan, first, replace(first, boundaries=(*first.boundaries[:i], bad, *first.boundaries[i+1:])))
    _reject(inputs, plan, first, replace(first, slots={}))
    block = first.tree[1]
    assert isinstance(block, C.CBlock)
    turn = block.body[-1]
    assert isinstance(turn, C.CFor)
    for body in ((block.body[1], *block.body), block.body[::-1],
                 (*block.body[:-1], replace(turn, steps=())), (*block.body[:-1], replace(turn, body=turn.body[1:]))):
        _reject(inputs, plan, first, replace(first, tree=(first.tree[0], replace(block, body=body), first.tree[2])))
    _reject(inputs, plan, first, replace(first, tree=(*first.tree[:-1], second.tree[-1])))


def test_check28_and_scope_exits() -> None:
    inputs, plan = _plan("def f(x):\n    for i in range(3):\n        x = str(x)\n    return x\n")
    f, = next(iter(plan.fragments.values()))
    assert isinstance(f.source, T.TypedBody)
    block = f.tree[1]
    assert isinstance(block, C.CBlock)
    b = C.CName("b")
    probes: tuple[C.CStmt, ...] = (
        C.CBlock((C.CDecl("bool", "b"), C.CIf(b, (C.CBreak(),)))),
        C.CGoto(next(e.label for e in f.boundaries if e.label)),
        C.CExprStmt(C.CBin("/", C.CInt(1), C.CInt(2))),
        C.CExprStmt(C.CCall("rt::is_exact_int", (C.CStr("x"),))),
        C.CBreak(), C.CAssign("frame.line", C.CInt(999)),
        C.CExprStmt(C.CCall("rt::invoke_moving", (C.CName("x"), C.CBraced((C.CMethod(C.CName("x"), "release"),)), C.CInt(0)))),
        C.CReturn(C.CInt(1)), C.CGoto("boxed_999"))
    for s in probes:
        _reject(inputs, plan, f, replace(f, tree=(f.tree[0], replace(block, body=(s, *block.body)))))
    for i in range(len(block.body)):
        _reject(inputs, plan, f, replace(f, tree=(f.tree[0], replace(block, body=block.body[:i]+block.body[i+1:]))))
    for k in f.cleanup:
        _reject(inputs, plan, f, replace(f, cleanup={p: v for p, v in f.cleanup.items() if p != k}))
    assert f.cleanup


def test_targets() -> None:
    inputs, plan = _plan("""class A:
    def g(self): return 1
class B:
    def g(self): return 2
def f(a, b):
    return a.g() + b.g()
def rec(x):
    return rec(x)
""", Typed("NameExpr", "a", 6, 11, 6, 12, "__main__.A"), Typed("NameExpr", "b", 6, 19, 6, 20, "__main__.B"))
    f = next(x for v in plan.fragments.values() for x in v if len(x.edges) == 2)
    a, b = f.edges.values()
    for target in (b, replace(a, record=b.record), replace(a, params=()), replace(a, wrapper=b.wrapper),
                   replace(a, path=b.path)):
        _reject(inputs, plan, f, replace(f, edges={**f.edges, next(iter(f.edges)): target}))
    for v in plan.fragments.values():
        x = v[0]
        _reject(inputs, plan, x, replace(x, entry=replace(x.entry, body="wrong")))


def test_branch_loads_releases_and_guards() -> None:
    inputs, plan = _plan("""def f(x, y):
    for i in range(3):
        value = x if i < 1 else y
        value = value + (value := x)
        if i > 0:
            later = value
        print(later)
    return value
""")
    f, = next(iter(plan.fragments.values()))
    src = f.source
    assert isinstance(src, T.TypedBody)
    loop = next(x for x in src.body if isinstance(x, T.RangeLoop))
    flags = set()
    for i, st in enumerate(loop.body):
        wrong: T.Stmt
        if isinstance(st, T.Let) and isinstance(st.op, T.LoadLocal):
            flags.add((st.op.checked, st.op.held))
            held = replace(st, op=replace(st.op, held=not st.op.held))
            changed = replace(loop, body=(*loop.body[:i], held, *loop.body[i+1:]))
            _reject(inputs, plan, f, replace(f, source=replace(src, body=tuple(changed if s is loop else s for s in src.body))))
            wrong = replace(st, op=replace(st.op, checked=not st.op.checked))
        elif isinstance(st, T.If):
            wrong = replace(st, then=st.orelse, orelse=st.then)
        elif isinstance(st, T.Release):
            wrong = replace(st, t=T.T(999, "obj"))
        elif isinstance(st, T.Declare):
            wrong = replace(st, t=T.T(999, "obj"))
        else:
            continue
        bad = replace(loop, body=(*loop.body[:i], wrong, *loop.body[i+1:]))
        _reject(inputs, plan, f, replace(f, source=replace(src, body=tuple(bad if s is loop else s for s in src.body))))
    assert {(True, False), (False, True)} <= flags
    for guard in f.guards:
        _reject(inputs, plan, f, replace(f, guards=tuple(g for g in f.guards if guard != g)))
    assert f.guards


def test_calls_into_one_branch_join_have_distinct_origins() -> None:
    for left, right in (("str", "hex"), ("a", "b"), ("b", "b")):
        inputs, plan = _plan(f"""def a(n): return a(n)
def b(n): return b(n)
def f():
    for i in range(3):
        value = {left}(i) if i > 1 else {right}(i)
    return value
""")
        f = next(x for v in plan.fragments.values() for x in v if len(x.guards) == 3)
        _, one, two = f.guards
        assert one.path != two.path
        _reject(inputs, plan, f, replace(f, guards=(f.guards[0], two, one)))
        if left != "str":
            assert set(f.edges) == {one.path, two.path}


def test_actual_handover_mask_and_guard_dominance() -> None:
    inputs, plan = _plan("def f(x):\n    for i in range(x):\n        return str(i)\n",
                         Typed("NameExpr", "x", 2, 19, 2, 20, "int"))
    f, = next(iter(plan.fragments.values()))
    block = f.tree[1]
    assert isinstance(block, C.CBlock)
    comment, guard, *rest = block.body
    assert isinstance(guard, C.CIf) and guard.then == (C.CGoto("boxed_0"),)
    _reject(inputs, plan, f, replace(f, tree=(f.tree[0], C.CBlock((comment, *rest, guard)))))
    loop = next(x for x in rest if isinstance(x, C.CBlock))
    check_range = next(x for x in loop.body if isinstance(x, C.CIf))
    turn = loop.body[-1]
    assert isinstance(turn, C.CFor)
    call = next(x for x in turn.body if isinstance(x, C.CIf) and x.orelse)
    slow, = call.orelse
    assert isinstance(slow, C.CAssign) and isinstance(slow.value, C.CCall)
    args = slow.value.args
    mask = args[2]
    assert isinstance(mask, C.CInt) and mask.value
    bad_call = replace(slow.value, args=(*args[:2], C.CInt(0), *args[3:]))
    bad_branch = replace(call, orelse=(replace(slow, value=bad_call),))
    bad_turn = replace(turn, body=tuple(bad_branch if x is call else x for x in turn.body))
    for before, after in ((turn, bad_turn), (check_range, replace(check_range, then=check_range.then[1:]))):
        bad_loop = C.CBlock(tuple(after if x is before else x for x in loop.body))
        bad_block = C.CBlock(tuple(bad_loop if x is loop else x for x in block.body))
        _reject(inputs, plan, f, replace(f, tree=(f.tree[0], bad_block)))


def test_scope_exit_only_destroys_its_own_slots() -> None:
    inputs, plan = _plan("def f(x):\n    for i in range(3):\n        return str(i)\n")
    f, = next(iter(plan.fragments.values()))
    # The counter's range owner is outside the for body. An error unwinds it,
    # an ordinary end of the body leaves it in the loop's enclosing block.
    assert any("ctr_i_range" in slots for key, slots in f.cleanup.items() if key[-1] == "steps")
    for key, slots in f.cleanup.items():
        if key[-1] == "end" and key.count("body") >= 3:
            assert "ctr_i_range" not in slots
        if slots:
            _reject(inputs, plan, f, replace(f, cleanup={**f.cleanup, key: slots[1:]}))


def test_exact_shapes_and_coverage() -> None:
    inputs, plan = _plan("def f(x):\n    for i in range(3):\n        return str(i)\n")
    k, = plan.entries
    e = plan.entries[k]
    f, = plan.fragments[k]
    assert isinstance(f.source, T.TypedBody)
    zero, *cuts = f.boundaries
    for damaged in (J.Joins({}, {}), replace(plan, entries={k: replace(e, marked=int(e.marked))}),  # type: ignore[arg-type]
                    replace(plan, entries={k: replace(e, params="x")})):  # type: ignore[arg-type]
        with pytest.raises(InvalidJoin):
            check(inputs, damaged)
    # Equal under Python comparison, different types and printed spellings.
    for bad in (replace(f, boundaries=(replace(zero, at=False), *cuts)),
                replace(f, source=replace(f.source, resumes=set(f.source.resumes))),  # type: ignore[arg-type]
                replace(f, boundaries=(replace(zero, bound="x"), *cuts)),  # type: ignore[arg-type]
                replace(f, tree=list(f.tree)), replace(f, pool=(*f.pool, f.pool[0]))):  # type: ignore[arg-type]
        with pytest.raises(InvalidJoin):
            check(inputs, replace(plan, fragments={k: (bad,)}))


def test_guard_multiplicity() -> None:
    inputs, plan = _plan("def f(x):\n    for i in range(x):\n        return str(i)\n",
                         Typed("NameExpr", "x", 2, 19, 2, 20, "int"))
    k, = plan.entries
    f, = plan.fragments[k]
    assert isinstance(f.source, T.TypedBody)
    guard, *body = f.source.body
    assert isinstance(guard, T.EnterGuard)
    changed = replace(f.source, body=(replace(guard, params=guard.params * 2), *body))
    duplicate = replace(inputs, selected={k: (changed,)})
    with pytest.raises(InvalidJoin):
        check(duplicate, J.joins(duplicate))


def test_checker_failure() -> None:
    from pipeline import build
    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch("validation.joins.check", side_effect=RecursionError):
        with pytest.raises(RuntimeError, match="joins checker"):
            build.to_cpp("pass", "plant.py", "bella::staged_plant")


def test_nested_record_shapes() -> None:
    from validation.tests.test_layout_inputs import _damage
    inputs, plan = _plan("def f(x):\n    for i in range(3):\n        return str(i)\n")
    for damaged in _damage(plan):
        with pytest.raises(InvalidJoin):
            check(inputs, damaged)


def test_first_use_of_every_pool_key() -> None:
    inputs, plan = _plan("""def f(x):
    for i in range(1):
        print("a", "b", x.a_b, x.a__b, "a")
""")
    f, = next(iter(plan.fragments.values()))
    assert f.pool == (("@g", "range"), ("@s", "range"), ("@g", "print"), ("@s", "print"),
                      ("@s", "a_b"), ("@s", "a__b"), ("@k", "a"), ("@k", "b"))
    for i in range(len(f.pool)):
        for j in range(i):
            keys = list(f.pool)
            keys[i], keys[j] = keys[j], keys[i]
            _reject(inputs, plan, f, replace(f, pool=tuple(keys)))


def test_guard_values_at_checked_occurrences() -> None:
    inputs, plan = _plan("""class A:
    def g(self): return 1
def f(a):
    return f(a) + a.g()
""", Typed("NameExpr", "a", 4, 18, 4, 19, "__main__.A"))
    fragments = {}
    paths: set[tuple[str | int, ...]] = set()
    for k, spans in plan.fragments.items():
        copies = []
        for f in spans:
            paths.update(f.edges)
            guards = tuple(replace(g, test=replace(g.test)) for g in f.guards)
            copies.append(replace(f, guards=guards))
        fragments[k] = tuple(copies)
    assert len(paths) == 2
    copy = replace(plan, fragments=fragments)
    assert copy == plan
    check(inputs, copy)


def test_literal_comments() -> None:
    inputs, plan = _plan("""def f(x):
    for i in range(x):
        return str(i)
def g():
    a = []
    for i in range(2):
        a.append(i)
    return a
""", Typed("NameExpr", "x", 2, 19, 2, 20, "int"))
    seen = set()

    def changed(tree: J.Tree) -> Iterator[J.Tree]:
        for i, st in enumerate(tree):
            if isinstance(st, C.CComment):
                seen.add(st.text.split()[0])
                yield (*tree[:i], replace(st, text=st.text + " "), *tree[i+1:])
            if isinstance(st, C.CBlock):
                for body in changed(st.body):
                    yield (*tree[:i], replace(st, body=body), *tree[i+1:])

    for v in plan.fragments.values():
        for f in v:
            for tree in changed(f.tree):
                _reject(inputs, plan, f, replace(f, tree=tree))
    assert seen == {"typed", "loop", "int", "for"}


def test_sequence_entry_and_typed_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_SEQ_END", "on")
    monkeypatch.setenv("BELLA_CHECK_LAYOUT", "on")
    inputs, plan = _plan("""def f(n, m):
    a = []
    for i in range(n):
        a.append(i % 3)
    return a[m]
""")
    key, = inputs.ends
    entry = plan.entries[key]
    region, = plan.fragments[key]
    assert region.region and region.entry == entry and entry.end is not None
    assert entry.body is None and entry.end.paths[0][1] == len(inputs.symbols[key].code.body) - 4
    name, cert = inputs.ends[key]
    with pytest.raises(InvalidJoin):
        check(replace(inputs, ends={key: (name, replace(cert, function="other"))}), plan)
    with pytest.raises(InvalidJoin):
        check(replace(inputs, eligible=frozenset()), plan)
    with pytest.raises(InvalidJoin):
        check(replace(inputs, bodies={key: "f_direct"}),
              replace(plan, entries={key: replace(entry, body="f_direct")}))


def test_sequence_entry_preserves_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    source = """def f(a, b):
    for i in range(1):
        print("a", "b", a.a_b, a.a__b, "a")
    return a[b]
"""
    monkeypatch.setenv("BELLA_SEQ_END", "off")
    _, plain = _plan(source)
    before, = next(iter(plain.fragments.values()))
    assert before.entry.end is None
    monkeypatch.setenv("BELLA_SEQ_END", "on")
    inputs, plan = _plan(source)
    key, = inputs.ends
    region, = plan.fragments[key]
    entry = plan.entries[key]
    end = entry.end
    assert end and region.pool == before.pool and region.pool
    _reject(inputs, plan, region, replace(region, pool=region.pool[::-1]))
    for wrong in (None, replace(end, paths=()), replace(end, paths=end.paths * 2),
                  replace(end, paths=(("body", 0),)), replace(end, name=entry.wrapper)):
        # Change both copies so fragment identity alone cannot detect it.
        changed = replace(entry, end=wrong)
        with pytest.raises(InvalidJoin):
            check(inputs, replace(plan, entries={key: changed}, fragments={key: (replace(region, entry=changed),)}))
