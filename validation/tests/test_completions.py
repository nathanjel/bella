"""Reject individual changes to the native exception and completion graph."""
from dataclasses import replace
from typing import Any

import pytest

from pipeline.l4 import control as C, operations
from pipeline.l4.layout import layout
from validation.control import InvalidControl, check
from validation.tests.test_control_plan import plans

SOURCE = """for x in a:
    try:
        @b
        @c()
        def g(): pass
        if b: break
        if c: continue
        return a
    except b() as e:
        if b: return c
        if c: raise
    except TypeError:
        pass
    else:
        c()
    finally:
        b()
else:
    c()"""


def test_dispatch() -> None:
    (inputs, p), *_ = plans(SOURCE)
    n = p.native
    assert n
    key, = n.tries
    t = n.tries[key]
    h, other = t.handlers
    assert h.normal and h.failure and h.match and t.cancel and len(t.dispatch) >= 3

    def reject(**kwargs: Any) -> None:
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, native=replace(n, tries={key: replace(t, **kwargs)})))

    reject(handlers=(other, h))
    reject(handlers=(replace(h, normal=()), other))
    reject(handlers=(replace(h, failure=h.failure[:-2]), other))
    reject(handlers=(replace(h, match=h.match[::-1]), other))
    reject(handlers=(replace(h, match=h.match[:1]), other))
    reject(catch=t.catch[::-1])
    reject(catch=(t.catch[1], t.catch[0], *t.catch[2:]))
    reject(exceptional=t.normal)
    reject(cancel=t.cancel[:-2] + t.cancel[-1:])
    reject(dispatch=tuple(zip((k for k, _ in t.dispatch), (v for _, v in reversed(t.dispatch)), strict=True)))
    reject(otherwise="exception")
    reject(otherwise="break")
    for site, route in n.unwind.items():
        if "match" in site[0]:
            with pytest.raises(InvalidControl):
                check(inputs, replace(p, native=replace(n, unwind=n.unwind | {site: (*route, C.Event("next"))})))


def test_loop_cleanup() -> None:
    (inputs, p), *_ = plans("for i in a:\n    @b\n    @c()\n    def g(): pass")
    n = p.native
    assert n
    key, = n.loops
    edge = n.loops[key]
    drops = edge.cleanup
    assert len(drops) >= 3
    for bad in (drops[:-1], (*drops, drops[-1]), (*drops[:-2], drops[-1], drops[-2]), (*drops[:-1], True)):
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, native=replace(n, loops={key: replace(edge, cleanup=bad)})))


def test_marks() -> None:
    (inputs, p), = plans("if a: return b", BELLA_ENTRIES="on")
    # The frontend normally adds an explicit Return(None). Also exercise
    # the printer's implicit exit with a falling-through L2 function.
    code = replace(inputs.context.code, body=inputs.context.code.body[:-1])
    ctx = replace(inputs.context, code=code, frame=code, layout=layout(code))
    inputs = replace(inputs, context=ctx, operations=operations.operations(ctx))
    p = C.control(inputs)
    check(inputs, p)
    n = p.native
    assert n and n.fall[0].kind == "mark"
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, native=replace(n, fall=n.fall[1:])))


@pytest.mark.parametrize("exit_stmt", ["return a", "break", "continue", "raise", "raise c from None"])
def test_nested(exit_stmt: str) -> None:
    (inputs, p), = plans(f"""for i in b:
    try:
        try: raise ValueError
        except ValueError as e:
            {exit_stmt}
        finally: b()
    finally: c()""")
    n = p.native
    assert n
    for key, route in n.jumps.items():
        for i in range(len(route)):
            missing = route[:i] + route[i+1:]
            with pytest.raises(InvalidControl):
                check(inputs, replace(p, native=replace(n, jumps=n.jumps | {key: missing})))


def test_handler_failure_and_star() -> None:
    (inputs, p), = plans("""try:
    try: a()
    except b() as target: c()
    except ValueError: pass
except* TypeError: pass""")
    n = p.native
    assert n and n.stars
    for use, owner in n.stars.items():
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, native=replace(n, stars=n.stars | {use: (*owner, "body")})))
    target, = n.targets
    pair = n.targets[target]
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, native=replace(n, targets={target: replace(pair, delete=pair.store)})))
    match = (*target, "match"), ()
    unwind = n.unwind[match]
    # The enclosing handler, never the catch whose first test has just thrown.
    wrong = C.Event("handlers", target[:-2])
    assert unwind[-1] != wrong
    with pytest.raises(InvalidControl):
        check(inputs, replace(p, native=replace(n, unwind=n.unwind | {match: (*unwind[:-1], wrong)})))


def test_reverse_declaration_order() -> None:
    (inputs, p), = plans("try: a(b(), c())\nfinally: b()")
    n = p.native
    assert n
    for path, refs in n.destroy.items():
        for i in range(len(refs)-1):
            swapped = (*refs[:i], refs[i+1], refs[i], *refs[i+2:])
            with pytest.raises(InvalidControl):
                check(inputs, replace(p, native=replace(n, destroy=n.destroy | {path: swapped})))


def test_nested_copies() -> None:
    (inputs, p), = plans("""try: return a
finally:
    try: b()
    finally:
        for i in c:
            if i: break
            continue""")
    n = p.native
    assert n and {site[1] for site in n.loops} == {(False, False), (False, True), (True, False), (True, True)}
    for site, loop in n.loops.items():
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, native=replace(n, loops=n.loops | {site: replace(loop, looking=not loop.looking)})))


def test_native_record_shapes() -> None:
    from validation.tests.test_layout_inputs import _damage
    (inputs, p), = plans("try: raise a\nexcept b as c: return a\nfinally: b()")
    assert p.native
    for wrong in _damage(p.native):
        with pytest.raises(InvalidControl):
            check(inputs, replace(p, native=wrong))
