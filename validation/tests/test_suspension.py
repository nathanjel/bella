"""Refute wrong switch entries, persistent owners and generator cleanup."""
from dataclasses import replace
from typing import Any
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.l4 import control as C
from validation.control import InvalidControl, check
from validation.tests.test_layout_inputs import _damage

SOURCE = """def f(a, /, *args, k=1, **kw):
    try:
        try:
            print(a, (yield k))
            return (yield from a)
        except LookupError as e:
            yield e
            raise
    finally:
        print(kw)
        yield 4
"""


def capture(source: str = SOURCE) -> tuple[C.Inputs, C.Plan]:
    seen = []
    real = C.control

    def observe(inputs: C.Inputs) -> C.Plan:
        result: C.Plan = real(inputs)
        if inputs.context.code.kind == "generator":
            seen.append((inputs, result))
        return result

    with patch.dict("os.environ", BELLA_CHECK_LAYOUT="on"), patch.object(C, "control", observe):
        build.to_cpp(source, "suspension.py", "bella::m_main")
    pair, = seen
    return pair


def test_switch() -> None:
    inp, p = capture()
    m = p.machine
    assert m

    def reject(**kwargs: Any) -> None:
        with pytest.raises(InvalidControl):
            check(inp, replace(p, machine=replace(m, **kwargs)))

    a, b, h, hot, cold = m.points
    x, y = m.points[a], m.points[b]
    assert x.live and y.delegate and x.label.parents and m.points[h].label.handling
    reject(points=m.points | {a: replace(x, label=replace(x.label, pc=y.label.pc)),
                              b: replace(y, label=replace(y.label, pc=x.label.pc))})
    for wrong in (replace(x, live=x.live[:-1]), replace(x, live=(*x.live, 999)),
                  replace(x, line=x.line+1), replace(x, send=x.send[1:]),
                  replace(x, label=replace(x.label, parents=x.label.parents[:-1])),
                  replace(x, label=replace(x.label, scopes=(("body",),))),
                  replace(x, throw=m.start.throw), replace(x, close=m.start.close)):
        reject(points=m.points | {a: wrong})
    reject(start=replace(m.start, throw=m.start.send))
    reject(finished=replace(m.finished, close=x.close))
    reject(fields=m.fields[:-1])
    reject(fields=(*m.fields, 999))
    reject(factory=m.factory[::-1])
    for key in (h, cold):
        r = m.points[key]
        reject(points=m.points | {key: replace(r, label=replace(r.label, handling=()))})
    reject(points=m.points | {hot: m.points[cold]})
    for wrong_delegate in (replace(y.delegate, end=()), replace(y.delegate, failure=()),
                           replace(y.delegate, repeat=y.delegate.end)):
        reject(points=m.points | {b: replace(y, delegate=wrong_delegate)})
    for i, row in enumerate(m.rows):
        def damage(i: int = i, row: C.Row = row, **kwargs: Any) -> None:
            reject(rows=(*m.rows[:i], replace(row, **kwargs), *m.rows[i+1:]))
        if row.clears:
            damage(clears=row.clears[1:])
        if len(row.clears) >= 2:
            damage(clears=row.clears[::-1])
        if row.label.parents:
            damage(label=replace(row.label, parents=()))
        if row.flags:
            damage(flags=())


def test_each_transfer() -> None:
    inp, p = capture()
    n = p.native
    assert n
    for site, t in n.tries.items():
        for name in ("catch", "unmatched", "final", "rethrow", "cancel"):
            route = getattr(t, name)
            for i in range(len(route)):
                bad = replace(t, **{name: route[:i] + route[i+1:]})
                with pytest.raises(InvalidControl):
                    check(inp, replace(p, native=replace(n, tries=n.tries | {site: bad})))
    for site, events in n.jumps.items():
        for i in range(len(events)):
            with pytest.raises(InvalidControl):
                check(inp, replace(p, native=replace(n, jumps=n.jumps | {site: events[:i] + events[i+1:]})))


def test_sibling_folds() -> None:
    inp, p = capture("""def f(it, cond):
    if cond:
        for i in it:
            with i:
                yield i
    else:
        for j in it:
            with j:
                yield j
""")
    m = p.machine
    assert m
    escape, *rest = m.rows
    assert escape.loops
    for wrong in (escape.loops[1:], escape.loops[::-1], (*escape.loops, 1)):
        with pytest.raises(InvalidControl):
            check(inp, replace(p, machine=replace(m, rows=(replace(escape, loops=wrong), *rest))))


def test_exact_types() -> None:
    inp, p = capture("def f(x):\n    try: yield from x\n    finally: yield 1")
    assert p.machine
    for wrong in _damage(p.machine):
        with pytest.raises(InvalidControl):
            check(inp, replace(p, machine=wrong))


def test_inherited_line() -> None:
    for source, line in (("def f(x):\n    if x: yield x", 2),
                         ("def f(x):\n    for i in x: yield i", 2),
                         ("g = (x for x in it)", 1),
                         ("def f():\n    try: yield 1\n    except ValueError: yield 2", 2)):
        inp, p = capture(source)
        m = p.machine
        assert m
        point = next(iter(m.points.values()))
        assert point.line == line


def test_persistent_conditions() -> None:
    inp, p = capture("""def f(it):
    for x in it:
        try:
            return x
        finally:
            yield x
    else:
        yield 1
""")
    m = p.machine
    assert m
    hot, cold, other = m.points
    assert m.points[hot].flags and m.points[other].flags == ()
    assert m.points[hot].pending and not m.points[cold].pending
    for site in m.points:
        pt = m.points[site]
        for wrong in (replace(pt, flags=(*pt.flags, 100)), replace(pt, bindings=())):
            with pytest.raises(InvalidControl):
                check(inp, replace(p, machine=replace(m, points=m.points | {site: wrong})))


@pytest.mark.parametrize("inner", [
    "with item:\n    yield item",
    "@item\n@(yield item)\ndef g(): pass",
    "try:\n    return item\nfinally:\n    with item:\n        yield item",
    "with item:\n    return (yield item)",
])
def test_folded_exits(inner: str) -> None:
    from textwrap import indent
    body = indent(inner, "        ")
    inp, p = capture(f"""def f(xs):
    for item in xs:
{body}
    for item in xs:
{body}
""")
    check(inp, p)


def test_protocol() -> None:
    inp, p = capture("def f(x):\n    return (yield from x)")
    m = p.machine
    assert m
    site, = m.points
    r = m.points[site]
    d = r.delegate
    assert d
    for bad in (replace(d, pending_stop=d.failure), replace(d, exit=d.forwarded),
                replace(d, lookup_error=d.failure), replace(d, install=d.install[:-1])):
        with pytest.raises(InvalidControl):
            check(inp, replace(p, machine=replace(m, points={site: replace(r, delegate=bad)})))
    for damaged in (replace(m, returned=m.close_result), replace(m, arrived=()), replace(m, resume=m.resume[::-1])):
        with pytest.raises(InvalidControl):
            check(inp, replace(p, machine=damaged))
