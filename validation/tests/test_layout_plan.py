"""L4 locations (Question 111). Damage one part of an accepted plan at a time."""
from __future__ import annotations

import os
from itertools import product
from textwrap import indent
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from pipeline import build, oracle
from pipeline.closed_world import find_program_modules
from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2 import wf
from pipeline.l2.bound import bound
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import views
from pipeline.l4 import layout as L
from validation.layout import CodePaths, InvalidLayout, check


def _function(body: str, *, marks: bool = False) -> G.Code:
    source = "def f(a, b, c):\n    " + body.replace("\n", "\n    ") + "\n"
    module = lifetimes(to_l2(lower(source, "layout.py")))
    if marks:
        module = bound(views(module))
    wf.check(module)
    return next(s.op.code for s in module.code.body if isinstance(s, G.Let) and isinstance(s.op, G.MakeFunction))


def _accepted(c: G.Code, barriers: frozenset[int] = frozenset()) -> L.Layout:
    plan = L.layout(c, barriers)
    check(c, plan, barriers, CodePaths(c))
    return plan


def _reject(c: G.Code, plan: L.Layout, reason: str, barriers: frozenset[int] = frozenset()) -> None:
    try:
        check(c, plan, barriers, CodePaths(c))
    except InvalidLayout as error:
        assert reason in str(error), error
    else:
        raise AssertionError(f"accepted a plan with bad {reason}")


def test_lifetimes_and_stack_order() -> None:
    for source, reason in (("return a + b", "live"), ("return a.m(b)", "method"),
                           ("return a < b < c", "reserved"), ("a[b] += c", "reserved"),
                           ("a.x += b", "reserved"), ("a, b = c", "unpack")):
        c = _function(source)
        plan = _accepted(c)
        loads = [s.t.n for s in c.body if isinstance(s, G.Let)]
        if reason == "unpack":
            x, y = (t.n for s in c.body if isinstance(s, G.Unpack) for t in s.targets)
        elif "+=" in source:
            x = next(s.t.n for s in c.body if isinstance(s, G.Let) and isinstance(s.op, G.InPlace))
            y = loads[0]
        else:
            x, y = loads[:2]
        slots = plan.slots.copy()
        slots[x], slots[y] = slots[y], slots[y] if reason == "live" else slots[x]
        _reject(c, replace(plan, slots=slots), reason)


def test_missing_unused_and_misplaced_declarations() -> None:
    c = _function("try:\n    a(b)\nexcept Exception:\n    c()")
    plan = _accepted(c)
    for path, scope in plan.scopes.items():
        if scope.refs:
            for refs in (scope.refs[1:], (*scope.refs, 999), scope.refs[::-1]):
                if refs != scope.refs:
                    wrong = replace(scope, refs=refs)
                    _reject(c, replace(plan, scopes={**plan.scopes, path: wrong}), "declaration")
    _reject(c, replace(plan, scopes={}), "scope")


def test_view_at_resume_and_move() -> None:
    c = _function("return a + b", marks=True)
    plan = _accepted(c)
    assert plan.views
    barriers = frozenset({1 + next(i for i, s in enumerate(c.body) if isinstance(s, G.Let))})
    assert _accepted(c, barriers).views != plan.views
    _reject(c, replace(plan, barriers=barriers), "resume", barriers)
    _reject(c, replace(plan, bound=frozenset()), "bound")
    c = _function("return a(b, k=c)")
    plan = _accepted(c)
    assert plan.moves
    _reject(c, replace(plan, moves={}), "move")


def test_loop_and_suspend() -> None:
    for key in ("i", "(yield i)"):
        c = _function(f"for i in a:\n    b[0] = b[{key}] = c()")
        plan = _accepted(c)
        path, loop = next(iter(plan.loops.items()))
        assert any(isinstance(k, str) for k in loop.unwind)
        for unwind in (loop.unwind[::-1], tuple(k for k in loop.unwind if not isinstance(k, str))):
            wrong = replace(loop, unwind=unwind)
            _reject(c, replace(plan, loops={path: wrong}), "loop")
        if "yield" in key:
            order = list(plan.generator)
            x = order.index(loop.holds[0].n)
            y = next(i for i, n in enumerate(order) if n in plan.stack)
            order[x], order[y] = order[y], order[x]
            _reject(c, replace(plan, generator=tuple(order)), "generator")


def test_origins_and_failure_before_assignment() -> None:
    c = _function("try:\n    return a(b)\nfinally:\n    c(a, b)")
    plan = _accepted(c)
    assert plan.steps == _accepted(_function("try:\n    return a(b)\nfinally:\n    c(a, b)")).steps
    path = next(p for p, step in plan.steps.items() if "finalbody" in p and step.handed)
    call = plan.steps[path]
    assert call.before and not call.unwind and call.success and not call.handover
    assert len(set(plan.origins(path, L.Phase.UNWIND))) == 2
    assert len(set(plan.origins(path, L.Phase.BEFORE, 0)) | set(plan.origins(path, L.Phase.BEFORE, 1))) == 4
    for phase in L.Phase:
        seen = [o for o, _ in plan.occurrences(c, phase)]
        assert len(set(seen)) == len(seen)
        assert set(plan.origins(path, phase, 1)) <= set(seen)
    bad = replace(call, unwind=tuple(call.success))
    _reject(c, replace(plan, steps={**plan.steps, path: bad}), "unwind")


def test_suspension_order_and_exception_rows() -> None:
    for key, jump, wrapper in product(("(yield i)", "i"), ("break", "continue", "return a"),
                                      ("finally:\n    c()", "except Exception as error:\n    c(error)")):
        body = f"b[0] = b[{key}] = c()\n{jump}"
        protected = "try:\n" + indent(body, "    ") + "\n" + wrapper
        c = _function("for i in a:\n" + indent(protected, "    "))
        plan = _accepted(c)
        if "yield" in key:
            _reject(c, replace(plan, escape=()), "escape")
            _reject(c, replace(plan, handlers={}, finals={}), "exception rows")
        _reject(c, replace(plan, stack=()), "hidden guard")


def test_native_try_entries() -> None:
    # The same native catches are used inside a generator when this try cannot suspend.
    for prefix in ("", "yield a\n"):
        c = _function(prefix + """try:
    @a()
    @b()
    def f(): pass
except a as e:
    b[0] = b[1] = c()
except b:
    @c()
    def g(): pass
else:
    @a()
    @c()
    class C: pass
finally:
    @b()
    def last(): pass""")
        plan = _accepted(c)
        path, entry = next(iter(plan.native.items()))
        assert len(entry.to_handlers) == 2 and len(entry.to_finally) == 6
        _reject(c, replace(plan, native={}), "native")
        for field in ("to_handlers", "to_finally"):
            names = getattr(entry, field)
            damaged = [names[:i] + names[i + 1:] for i in range(len(names))]
            damaged.extend(names[:i] + names[i:i + 2][::-1] + names[i + 2:] for i in range(len(names) - 1))
            for drops in damaged:
                wrong = replace(entry, **{field: drops})
                _reject(c, replace(plan, native={path: wrong}), "native")
        # A named handler uses its own scope before deleting the exception name.
        body = (*path, "handlers", 0, "body")
        assert entry.before_delete == (plan.scopes[body].hidden, ())
        wrong = replace(entry, before_delete=((), ()))
        _reject(c, replace(plan, native={path: wrong}), "native")
        scope = replace(plan.scopes[body], hidden=())
        _reject(c, replace(plan, scopes={**plan.scopes, body: scope}), "hidden exception order")
    # A with statement's generated handler has no user name to clear.
    plan = _accepted(_function("with a:\n    b()"))
    assert all(not any(row.before_delete) for row in plan.native.values())


def test_generator_row_spanning_a_native_handler() -> None:
    # C-3-15's closable. The combined row names even the inactive slots of the native handler.
    c = _function("try:\n    yield a\nexcept GeneratorExit:\n    b(c)\nfinally:\n    c()")
    plan = _accepted(c)
    path, drops = next(iter(plan.finals.items()))
    handler = plan.scopes[(*path, "handlers", 0, "body")]
    assert not handler.persistent and handler.refs and set(handler.refs) <= set(drops)
    _reject(c, replace(plan, generator=tuple(n for n in plan.generator if n != handler.refs[0])), "generator")


def test_checked_build_has_its_own_lowering_keys() -> None:
    prelude = build._prelude_modules()[0]
    with patch.dict(os.environ, BELLA_CHECK_LAYOUT="off"):
        plain = build._prelude_key(prelude)
    with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"):
        assert build._prelude_key(prelude) != plain


def test_checked_emission_of_preludes_and_examples() -> None:
    # The actual build path supplies the barriers. Count calls too, so disabling the checking mode fails the test.
    examples = Path(__file__).resolve().parents[2] / "pipeline/examples"
    with patch.dict(os.environ, BELLA_CHECK_LAYOUT="on"), patch("validation.layout.check", wraps=check) as validate:
        for path in build._prelude_modules():
            before = validate.call_count
            build.to_cpp(path.read_text(encoding="utf-8"), f"<bella prelude {path.name}>",
                         f"bella::prelude_{path.stem.lstrip('_')}", prelude=True,
                         frames=build.bootstrap_frames().get(path.name),
                         class_lines=build.bootstrap_class_lines().get(path.name))
            assert validate.call_count > before, path
            validate.reset_mock()
        for path in sorted(examples.glob("*.py")):
            typed = oracle.check(oracle.own_modules(path, find_program_modules(path)), [examples])
            build.to_cpp(path.read_text(encoding="utf-8"), path.name, "bella::m_main", typed=typed[path])
            assert validate.called, path
            validate.reset_mock()


def test_unreached_loop_else_keeps_logical_numbers() -> None:
    c = _function("while True:\n    break\nelse:\n    a+b")
    loop = next(s for s in c.body if isinstance(s, G.Loop))
    body = tuple(replace(s, orelse=(G.Break(),)) if isinstance(s, G.If) else s for s in loop.body)
    c = replace(c, body=tuple(replace(loop, body=body) if s is loop else s for s in c.body))
    plan = _accepted(c)
    x, y, _ = (s.t.n for s in loop.orelse if isinstance(s, G.Let))
    slots = {**plan.slots, x: y, y: x}
    _reject(c, replace(plan, slots=slots), "unreached")


if __name__ == "__main__":
    test_lifetimes_and_stack_order()
    test_missing_unused_and_misplaced_declarations()
    test_view_at_resume_and_move()
    test_loop_and_suspend()
    test_origins_and_failure_before_assignment()
    test_suspension_order_and_exception_rows()
    test_native_try_entries()
    test_generator_row_spanning_a_native_handler()
    test_checked_build_has_its_own_lowering_keys()
    test_checked_emission_of_preludes_and_examples()
    test_unreached_loop_else_keeps_logical_numbers()
