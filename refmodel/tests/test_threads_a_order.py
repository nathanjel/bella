"""Packet A, step 3. Root projections of fixed, expanded binding accesses."""

import subprocess
import sys
import time
import types
from collections import Counter
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from functools import lru_cache
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256
from itertools import combinations, pairwise, permutations, product
from pathlib import Path
from typing import Protocol, cast

from refmodel import histories as h
from refmodel import thread_order as order
from refmodel.tests.test_threads_a_publish import _node, _publish
from refmodel.thread_order import accepts_order

A, B = h.Generation(1), h.Generation(2)
X, Y = h.Root(1), h.Root(2)
EPOCH = h.Epoch(1)
V0, V1, V2 = h.Version(0), h.Version(1), h.Version(2)
HUGE = 10**5000


def _step(number: int, actor: h.Generation, po: int, binding: h.Binding,
          before: h.Version | None = None) -> h.Step:
    key, value = binding.key, binding.value
    read = h.Read(binding.root, key, binding.version, binding.source, value, "visible")
    return h.Step(event=h.Event(number), generation=actor, epoch=EPOCH, sequence=po, po=po,
                  invocation=po + 1, start=po, end=po + 1, phase="return", substep=0,
                  operation="read" if before is None else "store",
                  arguments=(key,) if before is None else (key, value), roots=(binding.root,),
                  reads=(read,) if before is None else (),
                  writes=() if before is None else (h.Write(before, binding, "store"),),
                  dependencies=(), cause=None, callback=None, resource=None, grant=None,
                  wait=None, outcome=None, result=value if before is None else None,
                  error=None, ownership=(), cleanup=(), completion=None)


def _cross(*, shared: bool, r: int = 0, s: int = 0, y_first: bool = False) -> h.History:
    y = X if shared else Y
    x0 = h.Binding(X, "x", V0, h.Source(0), 0)
    y0 = h.Binding(y, "y", V0, h.Source(1), 0)
    # The second mutation of a shared root advances the version left by the first.
    x_before, y_before = V0, V0
    if shared:
        if y_first:
            x_before = V1
        else:
            y_before = V1
    x1 = h.Binding(X, "x", V2 if x_before == V1 else V1, h.Source(2), 1)
    y1 = h.Binding(y, "y", V2 if y_before == V1 else V1, h.Source(3), 1)
    aliases = ((h.Alias(X, ("left", "right")),) if shared else
               (h.Alias(X, ("left",)), h.Alias(Y, ("right",))))
    initial = h.Graph((A, B), (x0, y0), aliases, (), (), (), (), (), (), ())
    fixture = h.Fixture("C3", "compiled", sha256(b"A: x=1; r=y / B: y=1; s=x").hexdigest(),
                        (8, 73, 74, 75), (), "x86-64", "model", EPOCH, initial, ())
    events = (_step(1, A, 0, x1, x_before), _step(2, A, 1, y1 if r else y0),
              _step(3, B, 0, y1, y_before), _step(4, B, 1, x1 if s else x0))
    return h.History(fixture, events, replace(initial, bindings=(x1, y1)), (), (), True, 2)


def _conditional() -> h.History:
    x0 = h.Binding(X, "x", V0, h.Source(0), 1)
    y0 = h.Binding(Y, "y", V0, h.Source(1), 0)
    x1 = h.Binding(X, "x", V1, h.Source(2), 1)
    y1 = h.Binding(Y, "y", V1, h.Source(3), 1)
    graph = h.Graph((A, B), (x0, y0), (h.Alias(X, ("left",)), h.Alias(Y, ("right",))),
                    (), (), (), (), (), (), ())
    program = b"A: if right.y: left.x=1 / B: if left.x: right.y=1"
    fixture = h.Fixture("conditional", "compiled", sha256(program).hexdigest(),
                        (73,), ("Ay true", "Bx true"), "x86-64", "model", EPOCH, graph, ())
    ay = replace(_step(1, A, 0, y1), start=2, end=3)
    ax = replace(_step(2, A, 1, x1, V0), start=3, end=4,
                 dependencies=(h.Dependency("control", ay.event),))
    bx = _step(3, B, 0, x0)
    by = replace(_step(4, B, 1, y1, V0), dependencies=(h.Dependency("control", bx.event),))
    return h.History(fixture, (ay, ax, bx, by), replace(graph, bindings=(x1, y1)), (), (), True, 4)


def _circle(history: h.History) -> h.History:
    _, ax, bx, _ = history.events
    observed = _step(3, B, 0, ax.writes[0].after).reads
    return _edit(history, 2, replace(bx, reads=observed))


def _local_witness(history: h.History) -> h.Result:
    assert order._sources(history) is None
    for initial, final in zip(history.fixture.initial.bindings, history.final.bindings, strict=True):
        steps = [s for s in history.events if s.roots == (initial.root,)]
        images = order._images(initial.root, [initial], steps, [final])
        assert isinstance(images, dict)
        choices = order._orders(tuple((s.generation.value, s.po) for s in steps))
        assert any(order._replay(images, initial.version, steps, choice) is None for choice in choices)
    return h.Result("VALID", "local replay", history=history)


def _both(history: h.History, *, competing: bool = False) -> h.Result:
    direct = accepts_order(history)
    decoded = h.decode_history(h.encode_history(history), history.fixture)
    if decoded.verdict == "INVALID":
        assert direct.verdict == "INVALID" and direct.reason, direct.reason
        if not competing:
            assert direct.event == decoded.event, (direct.reason, decoded.reason)
        assert accepts_order(decoded) == decoded
    else:
        assert (decoded.verdict, decoded.reason) == (
            "HELD", f"unclassified fixture {history.fixture.name}")
        assert decoded.history is not None and h._same(decoded.history, history)
        assert accepts_order(decoded) == direct == accepts_order(decoded.history)
        if direct.verdict == "VALID":
            assert direct.history == history and direct.obligations == decoded.obligations == ()
            assert accepts_order(direct) == direct
    return direct


def test_conditional_stores_cannot_justify_each_other() -> None:
    base = _conditional()
    cycle = _circle(base)
    assert _local_witness(base).verdict == _local_witness(cycle).verdict == "VALID"
    for events in permutations(base.events):
        assert _both(replace(base, events=events)).verdict == "VALID"
    for events in permutations(cycle.events):
        result = _both(replace(cycle, events=events))
        assert (result.verdict, result.reason, result.event) == (
            "INVALID", "justification cycle at Bx source", h.Event(3)
        ), "expected INVALID justification cycle at Bx source E3"


C = h.Generation(3)


def _relay(observed: int = 7) -> h.History:
    """A later store by A is outside the chain A -> B -> C."""
    one, two = h.Resource(1), h.Resource(2)
    x0 = h.Binding(X, "x", V0, h.Source(0), 0)
    x1 = h.Binding(X, "x", V1, h.Source(1), 7)
    x2 = h.Binding(X, "x", V2, h.Source(2), 9)
    locks = (h.ResourceState(one, "lock", "held", B), h.ResourceState(two, "lock", "held", C))
    graph = h.Graph((A, B, C), (x0,), (), locks, (), (), (), (), (), ())
    program = b"A: x=7; release L; x=9 / B: acquire L; release M / C: acquire M; read x"
    fixture = h.Fixture("relay", "compiled", sha256(program).hexdigest(),
                        (12,), (), "x86-64", "model", EPOCH, graph, ())

    def lock(i: int, actor: h.Generation, po: int, resource: h.Resource,
             cause: h.Event | None = None) -> h.Step:
        return replace(_step(i, actor, po, x0), arguments=(), roots=(), reads=(),
                       operation="acquire" if cause else "release", resource=resource,
                       grant=h.Grant(resource.value) if cause else None, cause=cause,
                       result=True if cause else None)

    release = lock(2, A, 1, one)
    grant = lock(4, B, 0, one, release.event)
    forward = lock(5, B, 1, two)
    take = lock(6, C, 0, two, forward.event)
    read = replace(_step(7, C, 1, {0: x0, 7: x1, 9: x2}[observed]),
                   dependencies=(h.Dependency("control", take.event),))
    # All effects can meet at the same tick. The stale observation is
    # locally feasible even with the two successive stores in A's PO.
    events = (_step(1, A, 0, x1, V0), release, _step(3, A, 2, x2, V1),
              grant, forward, take, read)
    final = replace(graph, bindings=(x2,), grants=(
        h.GrantState(h.Grant(1), one, B, grant.event, "delivered"),
        h.GrantState(h.Grant(2), two, C, take.event, "delivered")))
    return h.History(fixture, tuple(replace(s, start=0, end=0) for s in events), final, (), (), True, 0)


def _rendezvous(cycle: bool = False) -> h.History:
    initial = h.Binding(X, "x", V0, h.Source(0), 0)
    graph = h.Graph((A, B, C), (initial,), (), (), (), (), (), (), (), ())
    program = b"A: wait B1; read x twice / B: read x; wait C0 or A1; read x / C: read x"
    fixture = h.Fixture("rendezvous", "compiled", sha256(program).hexdigest(),
                        (73,), (), "x86-64", "model", EPOCH, graph,
                        (h.Input("A0 after", "B1"), h.Input("B1 after", ("C0", "A1"))))
    a0, a1 = _step(1, A, 0, initial), _step(2, A, 1, initial)
    b0, b1 = _step(3, B, 0, initial), _step(4, B, 1, initial)
    c0 = _step(5, C, 0, initial)
    a0 = replace(a0, dependencies=(h.Dependency("external", b1.event),))
    b1 = replace(b1, dependencies=(h.Dependency("external", (a1 if cycle else c0).event),))
    events = tuple(replace(s, start=0, end=0) for s in (a0, a1, b0, b1, c0))
    return h.History(fixture, events, graph, (), (), True, 0)


def _rename(history: h.History, old: h.Event, new: h.Event) -> h.History:
    events = tuple(replace(
        s, event=new if s.event == old else s.event, cause=new if s.cause == old else s.cause,
        dependencies=tuple(replace(d, event=new) if d.event == old else d for d in s.dependencies))
        for s in history.events)
    grants = tuple(replace(g, event=new) if g.event == old else g for g in history.final.grants)
    return replace(history, events=events, final=replace(history.final, grants=grants))


def test_model_causal_orders() -> None:
    assert _both(_cross(shared=False)).verdict == "VALID"
    assert _both(_cross(shared=True)) == h.Result("INVALID", "root-order cycle R1")
    for value in (7, 9):
        assert _both(_relay(value)).verdict == "VALID"
    stale = _relay(0)
    assert _local_witness(stale).verdict == "VALID"
    assert _both(stale) == h.Result("INVALID", "HB reversal R1", h.Event(7))
    assert _both(replace(stale, fixture=replace(stale.fixture, digest="?"))) == _both(stale)
    assert _both(replace(stale, events=stale.events[:2] + stale.events[3:])) == _both(stale)

    base = _rendezvous()
    assert _both(base).verdict == "VALID"
    # The first local linearization puts A first and fails. Two survive.
    candidates = order._causal_orders(base)
    assert isinstance(candidates, tuple)
    assert {tuple(e.value for e in c.roots[0][1]) for c in candidates} == {
        (3, 5, 4, 1, 2), (5, 3, 4, 1, 2)}
    cycle = _rendezvous(True)
    assert _local_witness(cycle).verdict == "VALID"
    # B1 -> A0 -> A1 -> B1 independently of any reads-from edges.
    assert _both(cycle) == h.Result("INVALID", "HB cycle at external", h.Event(4))
    assert _both(replace(cycle, events=cycle.events[:-1])) == _both(cycle)
    for history in (_relay(), _conditional(), _circle(_conditional()), base, cycle):
        original = _both(history)
        for step in history.events:
            renamed = _rename(history, step.event, h.Event(-HUGE))
            result = _both(replace(renamed, events=renamed.events[::-1]))
            assert result.verdict == original.verdict
            assert result.event == (h.Event(-HUGE) if original.event == step.event else original.event)


def test_partial_causal_cuts() -> None:
    for history in (_conditional(), _relay(), _rendezvous()):
        empty = replace(history, complete=False, events=(), final=history.fixture.initial)
        result = _both(empty)
        assert result.verdict == "HELD" and "missing events for" in result.reason
    relay = _relay()
    w, release, later, grant, _, _, _ = relay.events
    cut = replace(relay, events=(w, release, later, grant), complete=False,
                  final=replace(relay.final, grants=relay.final.grants[:1]))
    assert _both(cut).verdict == "HELD"
    committed = replace(cut.final.grants[0], phase="committed")
    waiting = replace(grant, end=None, phase="pending", result=None)
    owing = _edit(replace(cut, final=replace(cut.final, grants=(committed,))), 3, waiting)
    assert _both(owing) == h.Result("HELD", "missing end for acquire G2 po 0", grant.event)
    d = h.decode_history(h.encode_history(owing), relay.fixture)
    assert d.obligations == (h.Obligation("pending", B, grant.event), h.Obligation("grant", B, grant.event))
    bad = replace(cut.final.grants[0], owner=C)
    assert _both(replace(cut, final=replace(cut.final, grants=(bad,)))) == h.Result(
        "INVALID", "wrong final.grants[0].owner", grant.event)


def test_external_interval() -> None:
    base = replace(_rendezvous(), tick=5)
    c0 = replace(base.events[4], end=5)
    assert _both(_edit(base, 4, c0)).verdict == "VALID"
    late = _edit(base, 4, replace(c0, start=5))
    for row in (late, replace(late, fixture=replace(late.fixture, digest="?"))):
        assert _both(row) == h.Result(
            "INVALID", "wrong external interval", h.Event(4)
        ), "expected INVALID wrong external interval E4 waiting for E5"
    # Each adjacent pair can meet, but no single point for B1 works
    # between late C0 and early A0.
    b1 = replace(base.events[3], end=5)
    assert _both(_edit(late, 3, b1)) == h.Result("INVALID", "wrong external interval", h.Event(1))


def test_external_gap() -> None:
    # Missing B1 cannot wait for A1: A1 itself needs A0 after B1.
    # C0 is the only other possible cause of that wait.
    base = replace(_rendezvous(), tick=5)
    a0, a1, b0, _, c0 = base.events
    gap = replace(base, events=(a0, a1, b0, replace(c0, end=5)))
    assert _both(gap) == h.Result("HELD", "missing events for read G2 po 1")
    assert _both(_edit(gap, 3, replace(c0, start=5, end=5))) == h.Result(
        "INVALID", "wrong external interval", a0.event)
    circular = _rendezvous(True)
    assert _both(replace(circular, events=circular.events[1:])) == h.Result(
        "INVALID", "HB cycle at external", h.Event(4))


def test_unclassified_initial_causality() -> None:
    # Unclassified input data does not alter the recorded waits, grants,
    # dependencies or store sources.
    for base, bad, reason, event in (
        (_relay(), _relay(0), "HB reversal R1", 7),
        (_conditional(), _circle(_conditional()), "justification cycle at Bx source", 3),
        (_rendezvous(), _rendezvous(True), "HB cycle at external", 4),
    ):
        graph = replace(base.fixture.initial, weak=(h.Weak(h.Edge(17), Y, "live", A),))
        unsigned = replace(base.fixture, initial=graph)
        assert _both(replace(base, fixture=unsigned)) == h.Result("HELD", "unclassified fixture.initial")
        assert _both(replace(bad, fixture=unsigned)) == h.Result("INVALID", reason, h.Event(event))


def test_relay_gaps() -> None:
    for index, location in ((1, "release G1 po 1"), (3, "acquire G2 po 0"),
                            (4, "release G2 po 1"), (5, "acquire G3 po 0")):
        for value in (7, 9, 0):
            base = _relay(value)
            gap = replace(base, events=base.events[:index] + base.events[index + 1:])
            expected = (h.Result("HELD", f"missing events for {location}") if value else
                        h.Result("INVALID", "HB reversal R1", h.Event(7)))
            assert _both(gap) == expected
            assert _both(_rename(gap, base.events[index].event, h.Event(-HUGE))) == expected

    # Even an absent E1 must have advanced x before the first release.
    # Keep E7's source declared in both rows.
    for value in (9, 0):
        base = _relay(value)
        gap = replace(base, events=base.events[1:])
        expected = (h.Result("HELD", "missing events for store G1 po 0") if value else
                    h.Result("INVALID", "HB reversal R1", h.Event(7)))
        assert _both(gap) == expected


def test_missing_relay_intervals() -> None:
    base = replace(_relay(), tick=5)
    first, release, later, grant, forward, take, read = base.events
    # The missing release must start after the first store has returned.
    gap = replace(base, events=(first, grant, forward, take, read))
    assert _both(gap).verdict == "HELD"
    assert _both(_edit(gap, 0, replace(first, end=5))) == h.Result(
        "INVALID", "wrong acquire interval", grant.event)
    # The missing grant must have returned by the next call's start.
    gap = replace(base, events=(first, release, replace(later, start=5, end=5),
                                replace(forward, end=5), take, read))
    assert _both(gap) == h.Result("HELD", "missing events for acquire G2 po 0")
    assert _both(_edit(gap, 1, replace(release, start=5, end=5))) == h.Result(
        "INVALID", "wrong acquire interval", forward.event)


def test_pending_acquire_entry() -> None:
    base = _relay()
    initial = base.fixture.initial
    step = replace(base.events[3], phase="pending", end=None, grant=None, cause=None, result=None)
    cut = replace(base, events=(step,), final=initial, complete=False)
    assert _both(cut) == h.Result("HELD", "missing end for acquire G2 po 0", step.event)
    d = h.decode_history(h.encode_history(cut), base.fixture)
    assert d.obligations == (h.Obligation("pending", B, step.event),)
    for changed, field in ((replace(step, resource=h.Resource(2)), "resource"),
                           (replace(step, cause=h.Event(2)), "grant"),
                           (replace(step, result=True), "grant")):
        assert _both(_edit(cut, 0, changed)) == h.Result("INVALID", f"wrong acquire {field}", step.event)
    assert _both(replace(cut, final=replace(initial, grants=base.final.grants[:1]))) == h.Result(
        "INVALID", "wrong final.grants[0].event", step.event)


def test_relay_lock_cut() -> None:
    base = _relay()
    held, other = base.fixture.initial.resources
    free = replace(held, state="free", owner=None)
    after = replace(base, events=base.events[:4], complete=False,
                    final=replace(base.final, grants=base.final.grants[:1]))
    before = replace(after, events=after.events[:3],
                     final=replace(after.final, resources=(free, other), grants=()))
    for cut in (before, after):
        assert _both(cut) == h.Result("HELD", "missing events for acquire G3 po 0")
    for cut, graph, reason, event in (
        (after, replace(after.final, grants=()), "wrong final.grants[0]", h.Event(4)),
        (after, replace(after.final, resources=()), "wrong final.resources[0]", h.Event(4)),
        (after, replace(after.final, resources=(free, other)), "wrong final.resources[0].state", h.Event(4)),
        (before, replace(before.final, resources=(held, other)), "wrong final.resources[0].state", h.Event(2)),
    ):
        for fixture in (cut.fixture, replace(cut.fixture, digest="?")):
            assert _both(replace(cut, final=graph, fixture=fixture)) == h.Result("INVALID", reason, event)


def test_pending_store_entry() -> None:
    base = _conditional()
    ax = replace(base.events[1], end=None, phase="pending")
    effect = replace(_edit(base, 1, ax), complete=False)
    initial = base.fixture.initial.bindings[0]
    entry = _edit(replace(effect, final=replace(base.final, bindings=(initial, base.final.bindings[1]))),
                  1, replace(ax, writes=()))
    for cut in (entry, effect):
        assert _both(cut) == h.Result("HELD", "missing end for store G1 po 1", ax.event)
        assert _both(_edit(cut, 1, replace(cut.events[1], arguments=("x", True)))) == h.Result(
            "INVALID", "wrong store arguments", ax.event)
    assert _both(replace(entry, final=base.final)) == h.Result(
        "INVALID", "wrong final bindings R1 x.version, x.source")
    assert _both(_edit(effect, 1, replace(ax, phase="return"))) == h.Result(
        "INVALID", "wrong store phase", ax.event)


def test_pending_predecessor() -> None:
    base = _conditional()
    ay, ax, bx, by = base.events
    cut = replace(base, complete=False,
                  final=replace(base.final, bindings=(base.fixture.initial.bindings[0], base.final.bindings[1])))
    for step in (ay, replace(ay, reads=(), result=None)):
        pending = replace(step, end=None, phase="pending")
        assert _both(replace(cut, events=(pending, bx, by))) == h.Result(
            "HELD", "missing end for read G1 po 0", ay.event)
        for fixture in (base.fixture, replace(base.fixture, digest="?")):
            changed = replace(base, events=(ax, bx, by, pending), complete=False, fixture=fixture)
            assert _both(changed) == h.Result("INVALID", "successor of open read", ax.event)


def test_unclassified_pending() -> None:
    base = _twice()
    extra = replace(_unknown(base), end=None, phase="armed")
    pending = replace(base, complete=False, events=(*base.events, extra))
    for fixture in (base.fixture, replace(base.fixture, name="?")):
        cut = replace(pending, fixture=fixture)
        assert _both(cut) == h.Result("HELD", "missing end for unknown G1 po 80", extra.event)
        assert _both(_edit(cut, 3, replace(extra, phase="return"))) == h.Result(
            "INVALID", "wrong unknown phase", extra.event)
        later = replace(extra, po=81, sequence=81, invocation=72, event=h.Event(91),
                        phase="return", end=cut.tick)
        assert _both(replace(cut, events=(*cut.events, later))) == h.Result(
            "INVALID", "successor of open unknown", later.event)


def test_opaque_preimage() -> None:
    for base in (_conditional(), _relay()):
        writer = next(s for s in base.events if s.writes)
        write, = writer.writes
        fresh = replace(write, after=replace(write.after, source=h.Source(82)))
        extra = replace(_unknown(base), event=h.Event(-82), operation="opaque",
                        dependencies=(), roots=writer.roots)
        assert _both(replace(base, events=(*base.events, extra))) == h.Result(
            "HELD", "unclassified operation opaque at G1 po 80", extra.event)
        conflict = replace(extra, writes=(fresh,))
        for events in ((*base.events, conflict), (conflict, *base.events)):
            assert _both(replace(base, events=events)) == h.Result("INVALID", "wrong preimage", extra.event)


def test_displaced_roles() -> None:
    for base, index, actors in ((_relay(), 2, (B, C)), (_relay(9), 2, (B, C)),
                                (_rendezvous(), 1, (C,)), (_reread(0, 0), 2, (A,))):
        step = base.events[index]
        assert _both(base).verdict == "VALID"
        for actor in actors:
            assert _both(_edit(base, index, replace(step, generation=actor))) == h.Result(
                "INVALID", f"wrong {step.operation} generation", step.event)
        for po in (-1, 80):
            assert _both(_edit(base, index, replace(step, po=po))) == h.Result(
                "INVALID", "wrong program order", step.event)
        gap = replace(base, events=base.events[:index] + base.events[index + 1:])
        if not any(r.source == w.after.source for s in gap.events for r in s.reads for w in step.writes):
            assert _both(gap) == h.Result(
                "HELD", f"missing events for {step.operation} G{step.generation.value} po {step.po}")


def test_self_references_and_consumption() -> None:
    base = _twice()
    read = base.events[2]
    for fixture in (base.fixture, replace(base.fixture, digest="?"), replace(base.fixture, name="?")):
        row = replace(base, fixture=fixture)
        assert _both(row).verdict == ("VALID" if fixture is base.fixture else "HELD")
        for changed, reason in (
            (replace(read, cause=read.event), "self cause"),
            (replace(read, dependencies=(h.Dependency("data", read.event),)), "self dependencies[0].event"),
        ):
            assert _both(_edit(row, 2, changed)) == h.Result("INVALID", reason, read.event)
        for action in ("pay", "join", "detach"):
            owned = h.Owned(h.Edge(3), A) if action == "pay" else h.Owned(h.Edge(2), B)
            change = h.Change(action, owned)
            assert _both(_edit(row, 2, replace(read, ownership=(change,)))).verdict == "HELD"
            assert _both(_edit(row, 2, replace(read, ownership=(change, change)))) == h.Result(
                "INVALID", f"duplicate {action} at ownership[1]", read.event)
    relay = _relay()
    last = relay.events[-1]
    assert _both(relay).verdict == "VALID"
    assert _both(_edit(relay, 6, replace(last, cause=last.event))) == h.Result(
        "INVALID", "wrong read cause", last.event)


def test_duplicate_live_debit() -> None:
    base = _relay()
    debt = h.Debit(67, h.Edge(3), X, V1, Y, A, h.Event(1), base.tick)
    cut = replace(base, complete=False, fixture=replace(base.fixture, digest="?"),
                  final=replace(base.final, debits=(debt,)))
    assert _both(cut) == h.Result("HELD", "unclassified fixture.digest")
    assert _both(replace(cut, final=replace(cut.final, debits=(debt, debt)))) == h.Result(
        "INVALID", "duplicate debit at final.debits[1]", debt.event)


def test_carried_debit() -> None:
    base = _relay()
    debt = h.Debit(67, h.Edge(670), X, V1, Y, A, h.Event(-670), base.tick)
    graph = replace(base.fixture.initial, debits=(debt,))
    fixture = replace(base.fixture, digest="?", initial=graph)
    cut = replace(base, fixture=fixture, events=(), final=graph, complete=False)
    assert _both(cut) == h.Result("HELD", "unclassified fixture.initial")

    twice = replace(graph, debits=(debt, debt))
    assert _both(replace(cut, final=twice)) == h.Result(
        "INVALID", "duplicate debit at final.debits[1]", debt.event)
    assert _both(replace(cut, fixture=replace(fixture, initial=twice))) == h.Result(
        "INVALID", "duplicate debit at fixture.initial.debits[1]", debt.event)

    # The number alone identifies the duplicate. Locate the later event.
    other = replace(debt, number=68, edge=h.Edge(680), event=h.Event(-680))
    repeated = replace(debt, edge=h.Edge(671), event=h.Event(-671))
    initial = replace(graph, debits=(debt, other, repeated))
    assert _both(replace(cut, fixture=replace(fixture, initial=initial))) == h.Result(
        "INVALID", "duplicate debit at fixture.initial.debits[2]", repeated.event)


def test_consumption_across_entries() -> None:
    base = _twice()
    initial = _unknown(base)
    for action, second in (("pay", "pay"), ("join", "detach"), ("detach", "join")):
        first = replace(initial, operation=action, arguments=(67,), ownership=(h.Change(action, _OWNED),))
        following = replace(first, po=81, sequence=81, invocation=72, event=h.Event(91),
                            operation=second, ownership=(h.Change(second, _OWNED),))
        assert _both(replace(base, events=(*base.events, first))) == h.Result(
            "HELD", f"unclassified operation {action} at G1 po 80", first.event)
        assert _both(replace(base, events=(*base.events, first, following))) == h.Result(
            "INVALID", f"duplicate {second} at ownership[0]", following.event)


def test_fixed_endpoints() -> None:
    history = _conditional()
    ay, ax, bx, by = history.events
    bad = replace(ax, dependencies=(h.Dependency("control", ax.event),))
    assert _both(_edit(history, 1, bad)) == h.Result(
        "INVALID", "wrong store dependencies[0].event", ax.event)
    assert _both(replace(history, events=(bad, bx, by))) == h.Result(
        "INVALID", "wrong store dependencies[0].event", ax.event)
    assert _both(replace(history, events=(ax, bx, by))) == h.Result(
        "HELD", "missing events for read G1 po 0")
    false = _step(1, A, 0, history.fixture.initial.bindings[1])
    assert _both(_edit(history, 0, false)) == h.Result("INVALID", "wrong conditional branch", ay.event)

    relay = _relay()
    w, release, later, grant, forward, take, read = relay.events
    for marker in (False, True):
        raw = h.encode_history(relay)
        node = _node(raw, "events", 5)
        if marker:
            node["cause"] = h.MISSING
        else:
            del node["cause"]
        d = h.decode_history(raw, relay.fixture)
        assert d == accepts_order(d) == h.Result("HELD", "missing events[5].cause", take.event)

    wrong = replace(take, cause=release.event)
    for changed, field in ((wrong, "cause"), (replace(take, cause=None), "cause"),
                           (replace(take, resource=release.resource), "resource"),
                           (replace(take, grant=grant.grant), "grant"),
                           (replace(take, result=1), "result")):
        result = _both(_edit(relay, 5, changed))
        assert result == h.Result("INVALID", f"wrong acquire {field}", take.event)
        gap = replace(relay, events=(w, release, later, grant, forward, changed))
        assert _both(gap) == result
        assert _both(replace(gap, fixture=replace(gap.fixture, digest="?"))) == result
    assert _both(replace(relay, events=(w, release, later, grant, take, read))) == h.Result(
        "HELD", "missing events for release G2 po 1")
    assert _both(replace(relay, events=(w, release, later, grant, wrong, read))) == h.Result(
        "INVALID", "wrong acquire cause", take.event)
    # A missing grant is constrained both by read.control and by the
    # delivered grant in the graph. They must still name one fresh event.
    gap = replace(relay, events=relay.events[:5] + (read,))
    assert _both(gap) == h.Result("HELD", "missing events for acquire G3 po 0")
    bad_read = replace(read, dependencies=(h.Dependency("control", h.Event(-21)),))
    assert _both(_edit(gap, 5, bad_read)) == h.Result(
        "INVALID", "wrong final.grants[1].event", take.event)
    assert _both(_rename(gap, take.event, h.Event(-21))).verdict == "HELD"


class _Module(Protocol):
    x: int
    y: int


def test_pin_c3_observations() -> None:
    # Transcribe the two sampled whole-role schedules on the interpreter.
    # No claim about the absence of other observations follows from a sample.
    for a_first, expected in ((True, (0, 1)), (False, (1, 0))):
        left, right = cast(_Module, types.ModuleType("l")), cast(_Module, types.ModuleType("r"))
        left.x = right.y = 0
        d = {0: 0, 1: 0}
        if a_first:
            left.x = 1
            r = right.y
            right.y = 1
            s = left.x
            d[0] = 1
            u = d[1]
            d[1] = 1
            v = d[0]
        else:
            right.y = 1
            s = left.x
            left.x = 1
            r = right.y
            d[1] = 1
            v = d[0]
            d[0] = 1
            u = d[1]
        assert (r, s) == (u, v) == expected

    path = Path(__file__).resolve().parents[2] / "conformance/cases/C-7-146_publish.py"
    run = subprocess.run([sys.executable, "-P", "-s", str(path)], capture_output=True)
    live = b"[('parent', 7), [3, 5], ('reply', 8)] True True True\n"
    end = b"('end', 11) False\n"
    assert (run.returncode, run.stderr, run.stdout) == (0, b"", live + end)
    # Publishing the acquiring parent's box instead yields this first
    # line. The final join observes end in either case.
    wrong = b"[('parent', 7), [3, 5]] True True True\n" + end
    assert run.stdout != wrong


def test_publish_causal_edges() -> None:
    pin = _publish()
    original = pin.events[8]
    earlier = pin.events[4].reads[0]
    stale = _edit(pin, 8, replace(original, reads=(earlier,), result=earlier.value))
    for history in (pin, stale):
        assert _both(history).verdict == "HELD"
        raw = h.encode_history(history)
        decoded = h.decode_history(raw, pin.fixture)
        assert decoded.verdict == "HELD" and decoded.history == history
        assert decoded.reason == "unclassified fixture C-7-146"
        result = h.check_publish(raw, pin.fixture)
        if history is pin:
            assert result == h.Result("VALID", "complete", history=pin)
        else:
            assert result == h.Result("INVALID", "stale reply after publication", original.event)
        assert result == h.check_publish(h.encode_history(decoded.history), pin.fixture)
        for record in (history, decoded.history):
            # Independently validate the endpoints, even for the stale
            # payload. No serialization or reply verdict is a graph edge.
            steps = {s.operation: s for s in record.events}
            edges = []
            for source, target, actor, peer, resource in (
                ("launch", "entry", A, B, 3), ("release", "reacquire", B, A, 1),
                ("set", "wait", A, B, 2), ("exit", "join", B, A, 3),
            ):
                before, after = steps[source], steps[target]
                assert before.resource == after.resource == h.Resource(resource)
                assert before.generation == actor and after.generation == peer
                assert before.event == after.cause
                edges.append(order._Edge("handoff", before.event, after.event))
            assert steps["acquire"].grant == h.Grant(1)
            assert steps["reacquire"].grant == h.Grant(2)
            assert steps["reacquire"].result is steps["wait"].result is True
            assert steps["exit"].completion == "actual"
            assert record.final.grants == (h.GrantState(
                h.Grant(2), h.Resource(1), A, steps["reacquire"].event, "delivered"),)
            graph = order._edges(record.events, record.final.aliases, tuple(edges), (steps["install"],))
            for name in ("launch", "observe", "reply", "read-reply", "end", "read-end"):
                assert order._Edge("initialization", steps["install"].event, steps[name].event) in graph
            assert order._Edge("dependency:identity", h.Event(2), h.Event(5)) in graph
            assert order._Edge("dependency:data", h.Event(5), h.Event(6)) in graph
            assert order._Edge("initialization", h.Event(6), original.event) not in graph
            # The payload projection is supplied explicitly. Install and
            # observe each occur once on both lists, with one event ID.
            box = (2, 5, 6, 9, 13, 17) if history is pin else (2, 5, 9, 6, 13, 17)
            witness = order._check_causality(record.events, graph, [
                [(X, tuple(map(h.Event, box)))], [(Y, (h.Event(2), h.Event(5)))]])
            if history is pin:
                assert isinstance(witness, tuple) and len(witness) == 1
            else:
                assert witness == h.Result("INVALID", "HB reversal R1", original.event)


def test_reachable_initialization() -> None:
    # Unit inputs to the graph after endpoint validation. An initializing
    # payload Y escapes through X and then a copy into Z. Only the declared
    # prefix travels. There is no order verdict for a general copy API.
    z = h.Root(3)
    payload = h.Binding(Y, "first", V1, h.Source(1), 7)
    link = h.Binding(X, "link", V1, h.Source(2), (Y,))
    copied = h.Binding(z, "copy", V1, h.Source(3), X)
    later = h.Binding(Y, "second", V2, h.Source(4), 9)
    first, second = _step(1, A, 0, payload, V0), _step(2, A, 1, later, V1)
    install = _step(3, B, 0, link, V0)
    copy = _step(4, B, 1, copied, V0)
    read = _step(5, C, 0, copied)
    steps = (read, second, copy, first, install)
    roots: list[list[order._Order]] = [
        [(X, (install.event,))], [(Y, (first.event, second.event))], [(z, (copy.event, read.event))]]
    edges = order._edges(steps, (), installs=(first, install))
    assert order._Edge("initialization", first.event, read.event) in edges
    assert order._Edge("initialization", first.event, copy.event) in edges
    assert not any(e.source == second.event for e in edges)
    assert isinstance(order._check_causality(steps, edges, roots), tuple)
    # A dependency back from the observing use to the allocation cannot
    # be justified. This cycle does not need any reads-from edge.
    for kind in ("data", "identity", "control", "allocation", "lifetime"):
        bad = replace(first, dependencies=(h.Dependency(kind, read.event),))
        changed = (read, second, copy, bad, install)
        graph = order._edges(changed, (), installs=(bad, install))
        assert order._check_causality(changed, graph, roots) == h.Result(
            "INVALID", f"justification cycle at dependency:{kind}", first.event)


def _decoded(history: h.History) -> h.History:
    result = h.decode_history(h.encode_history(history), history.fixture)
    assert result.verdict == "HELD" and result.history == history
    return result.history


def test_same_dict_cycle() -> None:
    modules = _decoded(_cross(shared=False))
    result = _both(modules)
    assert result.verdict == "VALID"
    assert result.reason == "root projections R1 (init < E4 < E1), R2 (init < E2 < E3)"
    assert result.history == modules

    # PO supplies Wx < Ry and Wy < Rx. The two initial sources require
    # Ry < Wy and Rx < Wx, which closes a cycle only on the common backing.
    result = _both(_decoded(_cross(shared=True)))
    assert result.verdict == "INVALID"
    assert result.reason == "root-order cycle R1"


def test_cross_read_orders() -> None:
    # Each record fixes *one* version chain. The oracle below lists the
    # observations for that chain. Event tuple order has no ordering force.
    for shared, y_first, outcomes in (
        (False, False, {(0, 0), (0, 1), (1, 0), (1, 1)}),
        (True, False, {(0, 1), (1, 1)}),
        (True, True, {(1, 0), (1, 1)}),
    ):
        for r, s in product(range(2), repeat=2):
            history = _decoded(_cross(shared=shared, r=r, s=s, y_first=y_first))
            expected = "VALID" if (r, s) in outcomes else "INVALID"
            for events in permutations(history.events):
                result = _both(replace(history, events=events))
                assert result.verdict == expected, (shared, y_first, r, s, events, result)
                if expected == "INVALID":
                    assert result.reason == "root-order cycle R1"


def _aliased(r: int, s: int) -> h.History:
    history = _cross(shared=False, r=r, s=s)
    aliases = (h.Alias(X, ("left", "d")), h.Alias(Y, ("right", "view")),
               h.Alias(h.Root(3), ("view", "d")))
    initial = replace(history.fixture.initial, aliases=aliases)
    x1, y1 = history.final.bindings
    y1 = replace(y1, version=V2)
    final = replace(history.final, bindings=(x1, y1), aliases=aliases)
    wx, ry, _, rx = history.events
    if r:
        ry = _step(2, A, 1, y1)
    events = (wx, ry, _step(3, B, 0, y1, V1), rx)
    return replace(history, fixture=replace(history.fixture, initial=initial),
                   final=final, events=events)


def test_backing_aliases() -> None:
    # Keep both access paths. Only the alias classes identify the common
    # backing. An intermediate alias also has to collapse transitively.
    for r, s in product(range(2), repeat=2):
        result = _both(_decoded(_aliased(r, s)))
        assert result.verdict == ("VALID" if s else "INVALID")
        if not s:
            assert result.reason == "root-order cycle R1"


def _twice(root: h.Root = X) -> h.History:
    x = 0
    initial = h.Binding(root, "x", V0, h.Source(0), x)
    x = 7
    first = h.Binding(root, "x", V1, h.Source(1), x)
    x = 7
    second = h.Binding(root, "x", V2, h.Source(2), x)
    graph = h.Graph((A,), (initial,), (), (), (), (), (), (), (), ())
    fixture = h.Fixture("twice", "compiled", sha256(b"A: x=7; x=7; r=x").hexdigest(),
                        (), (), "x86-64", "model", EPOCH, graph, ())
    events = (_step(1, A, 0, first, V0), _step(2, A, 1, second, V1), _step(3, A, 2, second))
    return h.History(fixture, events, replace(graph, bindings=(second,)), (), (), True, 3)


def test_same_value_sources() -> None:
    history = _decoded(_twice())
    result = _both(history)
    assert result.verdict == "VALID"
    assert result.reason == "root projections R1 (init < E1 < E2 < E3)"
    first, second, read = history.events
    earlier = _step(3, A, 2, first.writes[0].after)
    assert earlier.result == read.result == 7
    stale = _decoded(replace(history, events=(first, second, earlier)))
    for events in permutations(stale.events):
        result = _both(replace(stale, events=events))
        assert (result.verdict, result.reason, result.event) == (
            "INVALID", "stale source S1, latest S2", read.event)

    invented = replace(read, reads=(replace(read.reads[0], source=h.Source(9)),))
    broken = replace(history, events=(first, second, invented))
    for events in permutations(broken.events):
        result = _both(replace(broken, events=events))
        assert (result.verdict, result.reason, result.event) == (
            "INVALID", "fabricated source S9", read.event)

    # A missing source has no typed Read. Carry the decoder's hold through.
    for events in permutations(history.events):
        changed = replace(history, events=events)
        assert _both(changed).verdict == "VALID"
        for marker in (False, True):
            raw = h.encode_history(changed)
            node = _node(raw, "events", events.index(read), "reads", 0)
            if marker:
                node["source"] = h.MISSING
            else:
                del node["source"]
            decoded = h.decode_history(raw, history.fixture)
            assert accepts_order(decoded) == decoded == h.Result("HELD", "missing source", read.event)


def _reread(r: int, s: int) -> h.History:
    history = _twice()
    old, = history.fixture.initial.bindings
    write = history.events[0]
    new = write.writes[0].after
    graph = replace(history.fixture.initial, live=(A, B))
    fixture = replace(history.fixture, name="reread", initial=graph,
                      digest=sha256(b"A: x=7 / B: r=x; s=x").hexdigest())
    events = (write, _step(2, B, 0, new if r else old), _step(3, B, 1, new if s else old))
    return h.History(fixture, events, replace(graph, bindings=(new,)), (), (), True, 2)


def test_read_backwards() -> None:
    for r, s in product(range(2), repeat=2):
        result = _both(_decoded(_reread(r, s)))
        if (r, s) == (1, 0):
            assert (result.verdict, result.reason) == ("INVALID", "root-order cycle R1")
        else:
            assert result.verdict == "VALID"


def test_versions_and_payloads() -> None:
    history = _twice()
    first, second, read = history.events
    write, = second.writes
    for changed, reason in (
        (replace(write, before=V0), "wrong preimage"),
        (replace(write, after=replace(write.after, version=V1)), "version did not advance"),
        (replace(write, after=replace(write.after, source=h.Source(1))), "duplicate source S1"),
    ):
        bad = replace(second, writes=(changed,))
        changed_history = replace(history, events=(first, bad, read))
        # A nonadvancing V1 at E2 also disagrees with E3's recorded V2.
        competing = reason == "version did not advance"
        if competing:
            decoded = h.decode_history(h.encode_history(changed_history), history.fixture)
            assert decoded.event == read.event and "disagrees with version" in decoded.reason
        result = _both(changed_history, competing=competing)
        assert (result.verdict, result.reason, result.event) == ("INVALID", reason, second.event)
    seen, = read.reads
    for wrong, field in ((replace(seen, version=V1), "version"),
                         (replace(seen, value=8), "value"),
                         (replace(seen, key="y"), "key"),
                         (replace(seen, root=Y), "root")):
        bad = replace(read, reads=(wrong,))
        result = _both(replace(history, events=(first, second, bad)))
        assert (result.verdict, result.reason, result.event) == (
            "INVALID", f"source S2 disagrees with {field}", read.event)
    bad = replace(read, result=8)
    result = _both(replace(history, events=(first, second, bad)))
    assert (result.verdict, result.reason, result.event) == ("INVALID", "wrong read result", read.event)
    final = replace(history.final, bindings=(first.writes[0].after,))
    result = _both(replace(history, final=final))
    assert (result.verdict, result.reason) == ("INVALID", "wrong final bindings R1 x.version, x.source")


def test_projection_scope() -> None:
    history = _twice()
    first, second, read = history.events
    f = history.fixture
    for name, fixture in (
        ("name", replace(f, name="unknown")), ("target", replace(f, target="arm64")),
        ("digest", replace(f, digest="other")), ("variant", replace(f, variant="binary")),
        ("mode", replace(f, mode="pin")), ("allowed", replace(f, allowed=(74,))),
    ):
        result = _both(replace(history, fixture=fixture))
        assert result.verdict == "HELD" and f"fixture.{name}" in result.reason
    for record, field in (
        (replace(history, events=(first, second)), "events"),
        (replace(history, complete=False), "complete"),
        (replace(history, events=(first, second, replace(read, reads=()))), "reads"),
        (replace(history, events=(first, second, replace(read, operation="callback"))), "operation"),
        (replace(history, events=(first, second, replace(read, reads=(
            replace(read.reads[0], kind="forward"),)))), "kind"),
        (replace(history, events=(first, replace(second, writes=(
            replace(second.writes[0], kind="issue"),)), read)), "kind"),
    ):
        result = _both(record)
        assert result.verdict == "HELD" and field in result.reason


def test_root_diagnostics() -> None:
    history = _cross(shared=True, r=1, s=1)
    wx, ry, wy, rx = history.events
    actual = h.decode_history(h.encode_history(history), history.fixture)
    assert accepts_order(actual) == _both(history)
    # No total order can give both stores the very same preimage.
    bad = replace(wy, writes=(replace(wy.writes[0], before=V0),))
    result = _both(replace(history, events=(wx, ry, bad, rx)))
    assert (result.verdict, result.reason, result.event) == ("INVALID", "wrong preimage", wy.event)

    x, y = history.final.bindings
    for value in (True, 0):
        final = replace(history.final, bindings=(replace(x, value=value), y))
        result = _both(replace(history, final=final))
        assert (result.verdict, result.reason) == ("INVALID", "wrong final bindings R1 x.value")
    # Renumber the events and put the two threads in nonoverlapping log
    # intervals. Issue times impose no cross-thread order on plain accesses.
    result = _both(_offset())
    assert result.verdict == "VALID"
    assert result.reason == "root projections R1 (init < E6 < E9), R2 (init < E8 < E7)"


def _offset() -> h.History:
    modules = _cross(shared=False)
    events = tuple(replace(step, event=h.Event(10 - step.event.value),
                           start=step.po + offset, end=step.po + offset + 1)
                   for step, offset in zip(modules.events, (2, 2, 0, 0), strict=True))
    return replace(modules, events=events, tick=4)


def test_contradiction_precedence() -> None:
    history = _twice()
    first, second, read = history.events
    invented = replace(read, reads=(replace(read.reads[0], source=h.Source(9)),))
    for changed in (replace(history, complete=False),
                    replace(history, fixture=replace(history.fixture, name="other"))):
        result = _both(replace(changed, events=(first, second, invented)))
        assert (result.verdict, result.reason, result.event) == (
            "INVALID", "fabricated source S9", read.event)
    # Missing classification of the authority cannot excuse a root contradiction.
    cross = _cross(shared=True)
    result = _both(replace(cross, fixture=replace(cross.fixture, digest="other")))
    assert (result.verdict, result.reason) == ("INVALID", "root-order cycle R1")


def test_closed_access_evidence() -> None:
    history = _cross(shared=False)
    wx, ry, wy, rx = history.events
    for changed, reason in (
        (replace(ry, event=wx.event), "duplicate event"),
        (replace(ry, po=wx.po), "duplicate program order"),
        (replace(ry, sequence=0), "wrong sequence"),
        (replace(ry, substep=1), "wrong substep"),
        (replace(ry, invocation=1), "wrong invocation"),
        (replace(ry, start=0), "interval violates program order"),
        (replace(ry, arguments=("x",)), "wrong read arguments"),
        (replace(ry, result=False), "wrong read result"),
    ):
        result = _both(replace(history, events=(wx, changed, wy, rx)))
        assert (result.verdict, result.reason, result.event) == ("INVALID", reason, changed.event)

    # The C3 receivers have to be bound independently of the read sources.
    graph = history.fixture.initial
    for aliases in ((), (h.Alias(X, ("right",)), h.Alias(Y, ("left",)))):
        fixture = replace(history.fixture, initial=replace(graph, aliases=aliases))
        record = replace(history, fixture=fixture, final=replace(history.final, aliases=aliases))
        result = _both(record)
        assert result.verdict == "HELD" and "fixture.initial.aliases" in result.reason


def _edit(history: h.History, index: int, step: h.Step) -> h.History:
    events = history.events
    return replace(history, events=events[:index] + (step,) + events[index + 1:])


def _large_event() -> h.History:
    history = _twice()
    return _edit(history, 2, replace(history.events[2], event=h.Event(HUGE)))


def _large_initial() -> h.History:
    # In log order 2341 the first candidate sees the large initial x source.
    # Its stale-read diagnostic is discarded when a later candidate succeeds.
    history = _cross(shared=False, s=1)
    graph = history.fixture.initial
    x, y = graph.bindings
    graph = replace(graph, bindings=(replace(x, source=h.Source(HUGE)), y))
    return replace(history, fixture=replace(history.fixture, initial=graph),
                   events=history.events[1:] + history.events[:1])


def _digits(number: int) -> str:
    try:
        return str(number)
    except ValueError:
        return hex(number)


def test_large_event() -> None:
    history = _large_event()
    result = _both(history)
    assert (result.verdict, result.reason) == (
        "VALID", f"root projections R1 (init < E1 < E2 < E{_digits(HUGE)})")
    repeated = replace(history, events=history.events + history.events[-1:])
    assert _both(repeated) == h.Result("INVALID", "duplicate event", h.Event(HUGE))


def test_large_source() -> None:
    history = _twice()
    read = history.events[2]
    assert _both(history).verdict == "VALID"
    bad = replace(read, reads=(replace(read.reads[0], source=h.Source(HUGE)),))
    assert _both(_edit(history, 2, bad)) == h.Result(
        "INVALID", f"fabricated source S{_digits(HUGE)}", read.event)

    graph = history.fixture.initial
    old = replace(graph.bindings[0], source=h.Source(HUGE))
    fixture = replace(history.fixture, initial=replace(graph, bindings=(old,)))
    stale = _edit(replace(history, fixture=fixture), 2, _step(3, A, 2, old))
    assert _both(stale) == h.Result(
        "INVALID", f"stale source S{_digits(HUGE)}, latest S2", read.event)


def test_large_discarded_candidate() -> None:
    history = _large_initial()
    assert _both(history).verdict == "VALID"
    store = history.events[3]
    write = store.writes[0]
    duplicate = replace(write, after=replace(write.after, source=h.Source(HUGE)))
    assert _both(_edit(history, 3, replace(store, writes=(duplicate,)))) == h.Result(
        "INVALID", f"duplicate source S{_digits(HUGE)}", store.event)


def test_large_root() -> None:
    history = _twice(h.Root(HUGE))
    result = _both(history)
    assert (result.verdict, result.reason) == (
        "VALID", f"root projections R{_digits(HUGE)} (init < E1 < E2 < E3)")
    final = replace(history.final, bindings=(replace(history.final.bindings[0], version=V1),))
    assert _both(replace(history, final=final)) == h.Result(
        "INVALID", f"wrong final bindings R{_digits(HUGE)} x.version")


def _calls(numbers: tuple[int, int, int]) -> h.History:
    history = _twice()
    return replace(history, events=tuple(replace(step, invocation=n)
                                         for step, n in zip(history.events, numbers, strict=True)))


def test_call_identity() -> None:
    for calls in ((1, 2, 37), (11, 10, 9), (1, 2, -1)):
        history = _calls(calls)
        assert _both(history).verdict == "VALID"
        assert _both(_calls((calls[0], calls[1], calls[1]))) == h.Result(
            "INVALID", "wrong invocation", h.Event(3))


def test_missing_slots() -> None:
    history = _twice()
    first, second, read = history.events
    assert _both(replace(history, events=(second, read))) == h.Result(
        "HELD", "missing events for store G1 po 0")
    assert _both(replace(history, events=(first, read))) == h.Result(
        "INVALID", "fabricated source S2", read.event)
    assert _both(replace(history, events=(first, second))) == h.Result(
        "HELD", "missing events for read G1 po 2")
    assert _both(_edit(history, 2, replace(read, generation=h.Generation(9)))) == h.Result(
        "INVALID", "non-live actor G9", read.event)


def test_final_fields() -> None:
    history = _twice()
    assert _both(history).verdict == "VALID"
    binding, = history.final.bindings
    for changed, field in ((replace(binding, version=V1), "version"),
                           (replace(binding, source=h.Source(9)), "source")):
        final = replace(history.final, bindings=(changed,))
        assert _both(replace(history, final=final)) == h.Result(
            "INVALID", f"wrong final bindings R1 x.{field}")


_DEBIT = h.Debit(17, h.Edge(1), X, V1, Y, B, h.Event(4), 0)


def test_outstanding_debits() -> None:
    history = _twice()
    for record, verdict in (
        (history, "VALID"),
        (replace(history, events=history.events[:1], complete=False), "HELD"),
        (replace(history, fixture=replace(history.fixture, digest="")), "HELD"),
        (replace(history, fixture=replace(history.fixture, name="unknown")), "HELD"),
    ):
        assert _both(record).verdict == verdict
        for due in (0, record.tick, record.tick + 1):
            final = replace(record.final, debits=(replace(_DEBIT, due=due),))
            result = _both(replace(record, final=final))
            if due < record.tick:
                assert result == h.Result("INVALID", "overdue debit 17", _DEBIT.event)
            elif record.complete:
                assert result == h.Result("INVALID", "unpaid debit 17", _DEBIT.event)
            else:
                assert result.verdict == "HELD"
    debit = replace(_DEBIT, event=history.events[0].event, number=HUGE)
    record = replace(history, fixture=replace(history.fixture, digest=""),
                     final=replace(history.final, debits=(debit,)))
    assert _both(record) == h.Result("INVALID", f"overdue debit {_digits(HUGE)}", debit.event)


def _unknown(history: h.History) -> h.Step:
    return replace(history.events[-1], operation="unknown", event=h.Event(90), invocation=71,
                   sequence=80, po=80, generation=A, reads=(), writes=(), roots=(), arguments=(),
                   result=None, start=history.tick, end=history.tick)


def test_unknown_slot_and_duplicate() -> None:
    history = _twice()
    events = history.events
    unknown = _unknown(history)
    for i in range(len(events) + 1):
        extra = replace(history, events=events[:i] + (unknown,) + events[i:])
        assert _both(extra) == h.Result(
            "HELD", "unclassified operation unknown at G1 po 80", unknown.event)
        doubled = replace(extra, events=extra.events + events[-1:])
        assert _both(doubled) == h.Result("INVALID", "duplicate event", h.Event(3))
    # The review's original extra slot also reuses the call of the read.
    # A collision in event IDs is independent of either slot's classification.
    extra_read = replace(events[-1], operation="unknown", event=h.Event(21), po=8)
    doubled = replace(history, events=(extra_read,) + events + events[-1:])
    assert _both(doubled) == h.Result("INVALID", "duplicate event", h.Event(3))
    # An unclassified operation bracketed by the entire recording has no
    # plain-access issue time. Its supplied interval must still be possible.
    for extension in (replace(unknown, start=0), replace(unknown, start=4)):
        record = replace(history, events=(extension,) + events)
        if extension.start == 0:
            assert _both(record) == h.Result(
                "HELD", "unclassified operation unknown at G1 po 80", extension.event)
        else:
            assert _both(record) == h.Result("INVALID", "wrong interval", extension.event)


def _open_read(history: h.History) -> h.History:
    step = replace(history.events[-1], end=None, phase="pending")
    return replace(_edit(history, len(history.events) - 1, step), complete=False)


def test_missing_end_and_duplicate() -> None:
    history = _twice()
    opened = _edit(history, 0, replace(history.events[0], end=None))
    assert _both(opened) == h.Result("INVALID", "unfinished store at events[0].end", h.Event(1))
    repeated = replace(opened, events=opened.events + opened.events[-1:])
    assert _both(repeated, competing=True) == h.Result("INVALID", "duplicate event", h.Event(3))
    bad = replace(opened.events[0], start=-1)
    assert _both(_edit(opened, 0, bad)) == h.Result("INVALID", "wrong interval", bad.event)

    partial = _open_read(history)
    event = partial.events[-1].event
    owed = h.Obligation("pending", A, event)
    decoded = h.decode_history(h.encode_history(partial), partial.fixture)
    assert decoded.obligations == (owed,)
    assert _both(partial) == h.Result("HELD", "missing end for read G1 po 2", event)
    assert _both(replace(partial, complete=True)) == h.Result(
        "INVALID", "unfinished read at events[2].end", event)
    copied = replace(partial, final=replace(partial.final, obligations=(owed,)))
    assert _both(copied) == h.Result("INVALID", "duplicate obligation at final.obligations[0]", event)
    assert _both(replace(partial, events=partial.events + partial.events[-1:])) == h.Result(
        "INVALID", "duplicate event", event)
    assert _both(_edit(partial, 2, replace(partial.events[-1], start=-1))) == h.Result(
        "INVALID", "wrong interval", event)


def test_open_read_entry() -> None:
    for base in (_twice(), _relay()):
        partial = _open_read(base)
        step = partial.events[-1]
        for reads in ((), step.reads):
            pending = replace(step, reads=reads, result=None)
            record = _edit(partial, len(partial.events) - 1, pending)
            assert _both(record) == h.Result(
                "HELD", f"missing end for read G{step.generation.value} po {step.po}", step.event)
            for changed, reason in ((replace(pending, arguments=("other",)), "wrong read arguments"),
                                    (replace(pending, roots=(Y,)), "wrong roots")):
                assert _both(_edit(record, len(record.events) - 1, changed)) == h.Result(
                    "INVALID", reason, step.event)
        answer = replace(step, result=True)
        assert _both(_edit(partial, len(partial.events) - 1, answer)) == h.Result(
            "INVALID", "wrong read result", step.event)


def test_typed_source_leaves() -> None:
    # Unknown authority does not hide a source contradiction inside a tuple.
    base = _twice()
    first, second, read = base.events
    after = replace(second.writes[0].after, value=(1, (True,)))
    second = replace(second, writes=(replace(second.writes[0], after=after),))
    read = replace(read, reads=(replace(read.reads[0], value=(1, (1,))),))
    record = replace(base, events=(first, second, read), fixture=replace(base.fixture, name="unknown"))
    assert _both(record) == h.Result("INVALID", "source S2 disagrees with value", read.event)
    # The call number is independent of whether the operation is classified.
    another = _unknown(base)
    record = replace(record, events=(first, replace(another, invocation=first.invocation)))
    assert _both(record) == h.Result("INVALID", "wrong invocation", another.event)


def test_common_boundary() -> None:
    base = _twice()
    read = base.events[2]
    error = h.Error(h.Owned(h.Edge(1), A), "read", "KeyError", (), None, (), False)
    wait = h.Wait(A, h.Resource(1), 0, None)
    for history in (base, replace(base, fixture=replace(base.fixture, digest="?")),
                    replace(base, fixture=replace(base.fixture, name="unknown")),
                    replace(base, events=base.events[1:])):
        assert _both(history).verdict == ("VALID" if history is base else "HELD")
        for changed, reason in (
            (replace(read, error=error), "both result and error"),
            (replace(read, wait=wait), "wrong wait resource"),
            (replace(read, resource=wait.resource, wait=replace(wait, generation=B)),
             "wrong wait generation"),
            (replace(read, end=None), "unfinished read"),
        ):
            result = _both(_edit(history, len(history.events) - 1, changed))
            assert result.verdict == "INVALID" and result.event == read.event
            assert reason in result.reason
        graph = history.final
        committed = h.GrantState(h.Grant(1), wait.resource, A, read.event, "committed")
        pending = h.PendingStore(read.event, A, base.final.bindings[0])
        for final, phase, owner in (
            (replace(graph, grants=(committed,)), "grant", A),
            (replace(graph, pending=(pending,)), "publication", A),
            (replace(graph, obligations=(h.Obligation("cleanup", B, read.event),)), "cleanup", B),
            (replace(graph, debits=(replace(_DEBIT, event=read.event, due=history.tick),)), "debit", B),
        ):
            terminal = replace(history, final=final)
            result = _both(terminal)
            assert result.verdict == "INVALID" and result.event == read.event
            assert phase in result.reason
            partial = replace(terminal, complete=False)
            owed = h.Obligation(phase, owner, read.event)
            assert _both(partial).verdict == "HELD"
            assert h.decode_history(h.encode_history(partial), history.fixture).obligations == (owed,)
            copied = replace(final, obligations=final.obligations + (owed,))
            result = _both(replace(partial, final=copied))
            assert result.verdict == "INVALID" and result.event == read.event
            assert "duplicate obligation" in result.reason

    raw = h.encode_history(base)
    _node(raw, "fixture")["digest"] = "?"
    d = h.decode_history(raw, base.fixture)
    assert d.verdict == "INVALID" and "fixture" in d.reason and "digest" in d.reason
    assert accepts_order(d) == d


def test_expanded_depth() -> None:
    history = _twice()
    # Build once with ample stack, then submit the same tail both shallow
    # and too deep. Only its second occurrence exceeds the supported depth.
    limit = sys.getrecursionlimit()
    try:
        sys.setrecursionlimit(limit * 3)
        tail: h.Value = 7
        for _ in range(limit // 4):
            tail = (tail,)
        deep = tail
        for _ in range(limit // 3):
            deep = (deep,)
        step = replace(history.events[-1], arguments=(tail, deep))
        record = _edit(history, 2, step)
        raw = h.encode_history(record)
        _node(raw, "events", 2)["arguments"] = (tail, deep)
    finally:
        sys.setrecursionlimit(limit)
    d = h.decode_history(raw, history.fixture)
    for result in (d, accepts_order(d), accepts_order(record)):
        assert result.verdict == "INVALID" and result.event == step.event
        assert "events[2].arguments[1]" in result.reason


def test_retained_evidence() -> None:
    history = _twice()
    gap = h.Result("HELD", "unclassified evidence", history=history)
    assert accepts_order(gap) == gap
    doubled = replace(history, events=history.events + history.events[-1:])
    assert accepts_order(replace(gap, history=doubled)) == h.Result(
        "INVALID", "duplicate event", h.Event(3))


def test_partial_chains() -> None:
    history = _cross(shared=False)
    wx, ry, _, rx = history.events
    # Missing Wy prevents replay of y, but leaves x completely known.
    partial = replace(history, events=(wx, ry, rx))
    assert _both(partial) == h.Result("HELD", "missing events for store G2 po 0")
    x, y = history.final.bindings
    final = replace(history.final, bindings=(replace(x, source=h.Source(9)), y))
    assert _both(replace(partial, final=final)) == h.Result(
        "INVALID", "wrong final bindings R1 x.source")
    wrong = replace(wx, writes=(replace(wx.writes[0], before=h.Version(-1)),))
    assert _both(_edit(partial, 0, wrong)) == h.Result("INVALID", "wrong preimage", wx.event)

    # Even on the incomplete backing, the last store in PO is known.
    history = _twice()
    _, second, read = history.events
    partial = replace(history, events=(second, read))
    assert _both(partial).verdict == "HELD"
    initial, = history.fixture.initial.bindings
    stale = _step(3, A, 2, initial)
    assert _both(_edit(partial, 1, stale)) == h.Result(
        "INVALID", "stale source S0, latest S2", read.event)
    final = replace(history.final, bindings=(replace(history.final.bindings[0], version=V1),))
    assert _both(replace(partial, final=final)) == h.Result(
        "INVALID", "wrong final bindings R1 x.version")


def test_occupied_slots_before_holds() -> None:
    history = _twice()
    first, second, read = history.events
    graph = history.fixture.initial
    assert _both(replace(history, events=(first, second, replace(read, end=None)))) == h.Result(
        "INVALID", "unfinished read at events[2].end", read.event)
    for record in (
        replace(history, events=(first, second)),
        replace(history, fixture=replace(history.fixture, digest="?")),
        replace(history, fixture=replace(history.fixture, name="unknown")),
        replace(history, fixture=replace(history.fixture, initial=replace(graph, bindings=()))),
        replace(history, events=(first, second, replace(read, operation="callback"))),
        replace(history, events=(first, second, replace(read, reads=()))),
        _open_read(history),
        replace(history, events=(_unknown(history), first, second, read)),
    ):
        assert _both(record).verdict == "HELD"
        pos = record.events.index(second)
        for changed, reason in (
            (replace(second, writes=(replace(second.writes[0], before=V0),)), "wrong preimage"),
            (replace(second, event=first.event), "duplicate event"),
            (replace(second, invocation=first.invocation), "wrong invocation"),
            (replace(second, po=first.po), "duplicate program order"),
            (replace(second, generation=h.Generation(9)), "non-live actor G9"),
            (replace(second, epoch=h.Epoch(2)), "wrong epoch"),
            (replace(second, end=0), "wrong interval"),
            (replace(second, start=0), "interval violates program order"),
        ):
            assert _both(_edit(record, pos, changed)) == h.Result(
                "INVALID", reason, changed.event)


def _positives() -> Iterator[h.History]:
    # A272's 199 distinct controls, followed by the new legal renamings.
    for shared, y_first, outcomes in (
        (False, False, ("00", "01", "10", "11")),
        (True, False, ("01", "11")),
        (True, True, ("10", "11")),
    ):
        for pair in outcomes:
            history = _cross(shared=shared, y_first=y_first, r=int(pair[0]), s=int(pair[1]))
            for events in permutations(history.events):
                yield replace(history, events=events)
    yield _aliased(0, 1)
    yield _aliased(1, 1)
    yield _offset()
    yield _twice()
    for a, b in ((0, 0), (0, 1), (1, 1)):
        yield _reread(a, b)
    yield _large_event()
    yield _large_initial()
    yield _twice(h.Root(HUGE))
    for calls in ((1, 2, 37), (11, 10, 9), (1, 2, -1)):
        yield _calls(calls)


_WAIT = h.Wait(A, h.Resource(1), 0, None)
_OWNED = h.Owned(h.Edge(1), B)
_OPTIONAL: dict[str, object] = {
    "cause": h.Event(111), "callback": h.Event(111), "resource": h.Resource(2),
    "grant": h.Grant(1), "wait": _WAIT, "outcome": h.Outcome(_WAIT, h.Event(111), "timeout", None),
    "completion": "actual", "result": False,
    "error": h.Error(_OWNED, "site", "Exception", (), None, (), False),
}
_EXTRA: dict[str, object] = {
    "roots": X, "aliases": h.Alias(X, ("stray",)),
    "strong": h.Strong(h.Owned(h.Edge(1), A), X, Y),
    "resources": h.ResourceState(h.Resource(2), "lock", "free", None),
    "weak": h.Weak(h.Edge(17), Y, "live", A), "debits": _DEBIT,
    "grants": h.GrantState(h.Grant(1), h.Resource(1), A, h.Event(1), "committed"),
    "obligations": h.Obligation("cleanup", B, h.Event(1)),
    "pending": h.PendingStore(h.Event(1), A, h.Binding(X, "x", V1, h.Source(10), 1)),
    "polls": h.Poll(A, "loop", "step", 1, 32, (), (), ()),
    "cuts": h.Cut(h.Event(1), (A,), (), (), (), (), ()),
    "inputs": h.Input("x", 1), "branches": "extra", "allowed": 10, "arguments": 9,
    "cleanup": h.Edge(11), "ownership": h.Change("reclaim", _OWNED),
    "dependencies": h.Dependency("cleanup", h.Event(1)),
    "reads": h.Read(X, "x", V0, h.Source(0), 0, "visible"),
    "writes": h.Write(V0, h.Binding(X, "x", V1, h.Source(111), 1), "store"),
}


@lru_cache(maxsize=64)
def _variants(value: h.Step | h.Fixture | h.Graph) -> tuple[tuple[str, object], ...]:
    # Reuse the same frozen subrecords across all 24 serializations.
    return tuple(_mutations(value))


def _mutations(value: object, key: str = "") -> Iterator[tuple[str, object]]:
    """One edit at a time. Only changes accepted by the frozen constructors reach the reader."""
    if isinstance(value, h._Id):
        for n in (1, 2, 3, 111, HUGE):
            if n == HUGE and not isinstance(value, h.Event | h.Source | h.Root):
                continue
            if value.value != n:
                yield key, type(value)(n)
    elif is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            for edit, changed in _mutations(getattr(value, field.name), field.name):
                try:
                    parent = replace(value, **{field.name: changed})
                except TypeError:
                    continue
                yield edit, parent
    elif isinstance(value, tuple):
        if key in _EXTRA:
            yield "extra", value + (_EXTRA[key],)
        if key == "events":
            unknown = replace(value[-1], generation=A, operation="unknown", event=h.Event(111),
                              po=99, sequence=99, invocation=211, start=0, end=0, result=None,
                              reads=(), writes=(), arguments=(), roots=())
            for i in range(len(value) + 1):
                yield "unknown", value[:i] + (unknown,) + value[i:]
        for i, j in combinations(range(len(value)), 2):
            items = list(value)
            items[i], items[j] = items[j], items[i]
            if tuple(items) != value:
                yield "swap " + key, tuple(items)
        for i, item in enumerate(value):
            before, after = value[:i], value[i + 1:]
            yield "drop", before + after
            yield "copy", before + (item, item) + after
            if key == "events":
                yield "repeat", before + (item, replace(item, event=h.Event(111))) + after
            for edit, changed in _variants(item) if isinstance(item, h.Step) else _mutations(item, key):
                yield edit, before + (changed,) + after
    else:
        choices: tuple[object, ...]
        if value is None:
            choices = (_OPTIONAL.get(key, True),)
        elif type(value) is bool:
            choices = (not value, int(value), None)
        elif type(value) is int:
            choices = (-1, 0, value + 1, 111, bool(value), None)
        elif key == "kind":
            choices = ("other", "forward", "publish", "issue")
        else:
            choices = ("other", None)
        for choice in choices:
            if type(choice) is not type(value) or choice != value:
                yield key, choice


def _histories(base: h.History) -> Iterator[tuple[str, h.History]]:
    # Construct every changed history, sharing the immutable fixture,
    # graph and event variants between permutations of the same script.
    for edit, fixture in _variants(base.fixture):
        assert isinstance(fixture, h.Fixture)
        yield edit, h.History(fixture, base.events, base.final, (), (), True, base.tick)
    for edit, final in _variants(base.final):
        assert isinstance(final, h.Graph)
        yield edit, h.History(base.fixture, base.events, final, (), (), True, base.tick)
    for edit, events in _mutations(base.events, "events"):
        assert isinstance(events, tuple)
        yield edit, h.History(base.fixture, events, base.final, (), (), True, base.tick)
    for edit, polls in _mutations(base.polls, "polls"):
        assert isinstance(polls, tuple)
        yield edit, replace(base, polls=polls)
    for edit, cuts in _mutations(base.cuts, "cuts"):
        assert isinstance(cuts, tuple)
        yield edit, replace(base, cuts=cuts)
    yield "complete", replace(base, complete=False)
    for edit, tick in _mutations(base.tick, "tick"):
        if type(tick) is int:
            yield edit, replace(base, tick=tick)


def _lawful_change(edit: str, record: h.History) -> bool:
    """Recount the possible survivors independently of the projection algorithm."""
    events = record.events
    if edit == "swap events":
        return True
    if edit == "event":
        # No event in any baseline is referenced.
        return len({s.event for s in events}) == len(events)
    if edit == "invocation":
        return len({(s.generation, s.invocation) for s in events}) == len(events)
    if edit == "source":
        bindings = list(record.fixture.initial.bindings)
        bindings.extend(w.after for s in events for w in s.writes)
        if len({b.source for b in bindings}) != len(bindings):
            return False
        # Only a fresh name on an unused declaration may survive. The fixed
        # version identifies exactly one declaration per key in these scripts.
        used = list(record.final.bindings)
        used.extend(r for s in events for r in s.reads)
        return all(any((b.key, b.version, b.source) == (u.key, u.version, u.source)
                       for b in bindings) for u in used)
    if edit in ("start", "end", "tick"):
        last: dict[h.Generation, int] = {}
        for step in sorted(events, key=lambda s: s.po):
            if step.end is None or not last.get(step.generation, 0) <= step.start <= step.end <= record.tick:
                return False
            last[step.generation] = step.end
        return True
    return False


def test_single_field_changes() -> None:
    counts: Counter[str] = Counter()
    for index, base in enumerate(_positives(), 1):
        baseline = accepts_order(base)
        assert baseline.verdict == "VALID" and baseline.history == base
        for edit, record in _histories(base):
            result = accepts_order(record)
            assert result.verdict in ("INVALID", "HELD", "VALID") and result.reason
            if result.verdict == "VALID":
                assert result.history == record
            assert (result.verdict == "VALID") == _lawful_change(edit, record), (
                index, edit, result.verdict, result.reason)
            counts[result.verdict] += 1
        if index == 199:
            assert (counts.total(), counts["VALID"]) == (117896, 7638)
    assert (index, counts.total(), counts["VALID"]) == (205, 120416, 7829)
    print(index, "histories", counts.total(), "edits", counts)


def _causal_edits(base: h.History) -> Iterator[tuple[str, h.History]]:
    yield from _histories(base)
    for i, step in enumerate(base.events):
        yield "self cause", _edit(base, i, replace(step, cause=step.event))
        yield "rename", _rename(base, step.event, h.Event(-HUGE))
        for number in (-HUGE, -1, HUGE):
            yield "invocation", _edit(base, i, replace(step, invocation=number))
            if number < 0:
                yield "event", _edit(base, i, replace(step, event=h.Event(number)))
        for peer in base.events:
            if peer.generation == step.generation and peer.invocation != step.invocation:
                yield "invocation", _edit(base, i, replace(step, invocation=peer.invocation))
            if step.cause and step.cause != peer.event:
                yield "cause", _edit(base, i, replace(step, cause=peer.event))
            if step.dependencies and step.dependencies[0].event != peer.event:
                dep = replace(step.dependencies[0], event=peer.event)
                yield "dependency", _edit(base, i, replace(step, dependencies=(dep,)))
        for read in step.reads:
            for peer in base.events:
                for write in peer.writes:
                    after = write.after
                    if (after.source != read.source and after.root == read.root
                            and after.key == read.key and after.value == read.value):
                        yield "same value", _edit(base, i, replace(
                            step, reads=(replace(read, source=after.source, version=after.version),)))


def _times_fit(record: h.History) -> bool:
    """Try effect points at the interval starts (including earlier events'
    starts propagated to their successors). Only PO and explicit waits
    constrain the clock. A reads-from choice alone adds no clock edge.
    """
    times: dict[h.Event, int] = {}
    for step in record.events:
        if step.end is None or not 0 <= step.start <= step.end <= record.tick:
            return False
        times[step.event] = step.start
    for _ in record.events:
        for step in record.events:
            parents = [d.event for d in step.dependencies if d.kind == "external"]
            if step.cause:
                parents.append(step.cause)
            for parent in parents:
                times[step.event] = max(times[step.event], times[parent])
            if step.end is None or times[step.event] > step.end:
                return False
            for prior in record.events:
                if prior.generation == step.generation and prior.po < step.po:
                    if prior.end is None or prior.end > step.start:
                        return False
    return True


def _legal_edit(base: h.History, edit: str, record: h.History) -> bool:
    # The four fixed baselines have no single-field value alternative.
    # Bx could choose the equal 1 and B1 could wait on A1, but each closes
    # a cycle. Distinct outcomes of the relay require changing result too.
    if edit not in ("event", "rename", "swap events", "invocation", "start", "end", "tick"):
        return False
    if len({s.event for s in record.events}) != len(record.events):
        return False
    if len({(s.generation, s.invocation) for s in record.events}) != len(record.events):
        return False
    canonical = base
    for original in base.events:
        step = next(s for s in record.events if (s.generation, s.po) == (original.generation, original.po))
        if original.event != step.event:
            canonical = _rename(base, original.event, step.event)
    if record.final != canonical.final:
        return False
    for step in record.events:
        source = next(s for s in canonical.events if s.event == step.event)
        if step.dependencies != source.dependencies or step.cause != source.cause:
            return False
    return _times_fit(record)


type _Assignment = tuple[tuple[h.Root, tuple[h.Event, ...]], ...]
type _Relation = tuple[str, h.Root | h.Event, h.Event]


def _oracle(record: h.History) -> tuple[set[_Assignment], set[_Relation], Counter[h.Event]]:
    """Independently enumerate every compatible assignment for the new
    scripts. TopologicalSorter uses predecessors. No model graph helper
    supplies any part of the expected relations or of the local replay.
    """
    steps = record.events
    assert _times_fit(record)
    writers = {w.after.source: s.event for s in steps for w in s.writes}
    hb: dict[h.Event, set[h.Event]] = {}
    for step in steps:
        before = {s.event for s in steps if s.generation == step.generation and s.po < step.po}
        if step.cause is not None:
            before.add(step.cause)
        before.update(d.event for d in step.dependencies if d.kind == "external")
        hb[step.event] = before
    for event in TopologicalSorter(hb).static_order():
        for prior in tuple(hb[event]):
            hb[event].update(hb[prior])
    justification = {e: set(pred) for e, pred in hb.items()}
    for step in steps:
        justification[step.event].update(d.event for d in step.dependencies)
        justification[step.event].update(writers[r.source] for r in step.reads if r.source in writers)
    try:
        assert len(tuple(TopologicalSorter(justification).static_order())) == len(steps)
    except CycleError as exc:
        raise AssertionError("circular survivor") from exc

    choices = []
    for initial, final in zip(record.fixture.initial.bindings, record.final.bindings, strict=True):
        root = initial.root
        allowed = []
        for sequence in permutations(s for s in steps if root in s.roots):
            head = initial
            prefix: set[h.Event] = set()
            for step in sequence:
                if any(step.event in hb[previous] for previous in prefix):
                    break
                prefix.add(step.event)
                if step.reads:
                    if step.reads != (h.Read(root, head.key, head.version, head.source, head.value, "visible"),):
                        break
                else:
                    write, = step.writes
                    if write.before != head.version:
                        break
                    head = write.after
            else:
                if head == final:
                    allowed.append((root, tuple(step.event for step in sequence)))
        choices.append(allowed)
    edges: set[_Relation] = set()
    for step in steps:
        earlier = [s for s in steps if s.generation == step.generation and s.po < step.po]
        if earlier:
            edges.add(("po", max(earlier, key=lambda s: s.po).event, step.event))
        for root in step.roots:
            edges.add(("initialization", root, step.event))
        for read in step.reads:
            edges.add(("reads-from", writers.get(read.source, read.root), step.event))
        if step.cause:
            edges.add(("handoff", step.cause, step.event))
        for dep in step.dependencies:
            label = "external" if dep.kind == "external" else "dependency:" + dep.kind
            edges.add((label, dep.event, step.event))
    return set(product(*choices)), edges, Counter(writers.values())


def _check_candidates(record: h.History) -> None:
    expected, edges, stores = _oracle(record)
    actual = order._causal_orders(record)
    assert expected and isinstance(actual, tuple) and len(actual) == len(expected)
    assert {candidate.roots for candidate in actual} == expected
    for candidate in actual:
        assert Counter(candidate.stores) == stores
        links = {("root", a, b) for _, path in candidate.roots for a, b in pairwise(path)}
        assert set(candidate.edges) == edges | links


def _relay_cuts() -> Iterator[tuple[str, h.History, str]]:
    """Compare every subset of completed calls through the second grant
    with an independent table of reachable cuts. Store 9 is optional
    after the first release. No omitted read is assigned a source.
    """
    relay = _relay()
    graph = relay.fixture.initial
    seven = relay.events[0].writes[0].after
    # Binding index, L, M and the set of calls that may have returned.
    reachable: list[tuple[int, str, str, set[int]]] = [
        (0, "held", "held", set()),
        (1, "held", "held", {1}),
    ]
    for version in (1, 2):
        prefix = {1, 2} if version == 1 else {1, 2, 3}
        reachable.extend((
            (version, "free", "held", prefix),
            (version, "committed", "held", prefix),
            (version, "delivered", "held", prefix | {4}),
            (version, "delivered", "free", prefix | {4, 5}),
            (version, "delivered", "committed", prefix | {4, 5}),
            (version, "delivered", "delivered", prefix | {4, 5, 6}),
        ))
    phases = ("held", "free", "committed", "delivered")
    for index, binding in enumerate((graph.bindings[0], seven, relay.final.bindings[0])):
        for left, right in product(phases, repeat=2):
            resources = tuple(replace(r, state="free", owner=None) if phase == "free" else r
                              for r, phase in zip(graph.resources, (left, right), strict=True))
            grants = tuple(replace(g, phase=phase)
                           for g, phase in zip(relay.final.grants, (left, right), strict=True)
                           if phase in ("committed", "delivered"))
            final = replace(graph, bindings=(binding,), resources=resources, grants=grants)
            for mask in range(64):
                supplied = {i + 1 for i in range(6) if mask & (1 << i)}
                events = tuple(s for s in relay.events if s.event.value in supplied)
                possible = any((index, left, right) == (v, first, second) and supplied <= calls
                               for v, first, second, calls in reachable)
                cut = replace(relay, events=events, final=final, complete=False)
                yield "lock cut", cut, "HELD" if possible else "INVALID"


def _review_edits() -> Iterator[tuple[str, h.History, str]]:
    yield from _relay_cuts()
    # Leave room for each endpoint independently of PO. In the last
    # row A0 still has to meet B1 at zero, even when B1 has slack.
    for base, source, target, suffix in (
        (_relay(), 2, 4, (3, 5, 6, 7)), (_relay(), 5, 6, (7,)),
        (_rendezvous(), 4, 1, (2,)), (_rendezvous(), 5, 4, (1, 2)),
        (_rendezvous(), 5, 4, ()),
    ):
        events = tuple(replace(s, start=5, end=5) if s.event.value in suffix else s for s in base.events)
        slack = _edit(replace(base, tick=5, events=events), source - 1, replace(events[source - 1], end=5))
        for end in (0, 2, 5):
            row = _edit(slack, target - 1, replace(events[target - 1], end=end))
            for start in (0, 2, 5):
                changed = _edit(row, source - 1, replace(row.events[source - 1], start=start))
                yield "timing", changed, "VALID" if _times_fit(changed) else "INVALID"

    # An entire missing segment of the lock relay still lies on the
    # only path to the recorded grants. No read is filled in.
    for value in (0, 7, 9):
        base = _relay(value)
        for size in range(1, 5):
            for absent in combinations((1, 3, 4, 5), size):
                gap = replace(base, events=tuple(s for i, s in enumerate(base.events) if i not in absent))
                yield "relay gaps", gap, "HELD" if value else "INVALID"

    for base in _positives():
        for i, step in enumerate(base.events):
            yield "self cause", _edit(base, i, replace(step, cause=step.event)), "INVALID"
            for po in (-1, 80):
                yield "displaced", _edit(base, i, replace(step, po=po)), "INVALID"
            for actor in base.fixture.initial.live:
                if actor != step.generation:
                    yield "actor", _edit(base, i, replace(step, generation=actor)), "INVALID"
    for base in (_conditional(), _relay(), _relay(9), _rendezvous(), _twice(), _reread(0, 0)):
        graph = base.fixture.initial
        carried = replace(_DEBIT, event=h.Event(-670), payer=graph.live[0], due=base.tick)
        final = replace(base.final, debits=(carried,))
        for n in (1, 2):
            initial = replace(graph, debits=(carried,) * n)
            fixture = replace(base.fixture, digest="?", initial=initial)
            cut = replace(base, fixture=fixture, final=final, complete=False)
            yield "initial debit", cut, "HELD" if n == 1 else "INVALID"
        for i, step in enumerate(base.events):
            debt = replace(_DEBIT, event=step.event, payer=step.generation, due=base.tick)
            for n in (1, 2):
                cut = replace(base, complete=False, fixture=replace(base.fixture, digest="?"),
                              final=replace(base.final, debits=(debt,) * n))
                yield "debit", cut, "HELD" if n == 1 else "INVALID"
            for write in step.writes:
                extra = replace(_unknown(base), dependencies=(), operation="opaque", roots=step.roots)
                duplicate = replace(write, after=replace(write.after, source=h.Source(-82)))
                yield "extension", replace(base, events=(*base.events, extra)), "HELD"
                conflict = replace(extra, writes=(duplicate,))
                yield "extension", replace(base, events=(*base.events, conflict)), "INVALID"
            opened = replace(step, end=None, phase="pending")
            later = any(s.generation == step.generation and s.po > step.po for s in base.events)
            cut = replace(_edit(base, i, opened), complete=False)
            yield "pending", cut, "INVALID" if later else "HELD"
            yield "return", _edit(cut, i, replace(opened, phase="return")), "INVALID"
            if not later:
                owed = h.Obligation("pending", step.generation, step.event)
                for n in (1, 2):
                    yield "copy", replace(cut, final=replace(cut.final, obligations=(owed,) * n)), "INVALID"
            for action in ("pay", "join", "detach"):
                change = h.Change(action, _OWNED)
                yield action, _edit(base, i, replace(step, ownership=(change, change))), "INVALID"
            dep = h.Dependency("data", step.event)
            yield "self dependency", _edit(base, i, replace(step, dependencies=(dep,))), "INVALID"


def test_causal_single_edits() -> None:
    start, wall = time.process_time(), time.perf_counter()
    counts: Counter[str] = Counter()
    paired: Counter[str] = Counter()
    wire = 0
    for base in (_conditional(), _relay(), _relay(9), _rendezvous()):
        assert _both(base).verdict == "VALID"
        _check_candidates(base)
        # One generated representative per edit class and verdict per
        # baseline plus every survivor. Test fixture edits on the wire
        # against the unchanged authority as a separate experiment.
        seen: set[tuple[str, str]] = set()
        for edit, record in _causal_edits(base):
            result = accepts_order(record)
            assert result.reason and result.verdict in ("INVALID", "HELD", "VALID")
            if edit in ("po", "generation", "self cause"):
                assert result.verdict == "INVALID", (edit, result.reason)
            assert (result.verdict == "VALID") == _legal_edit(base, edit, record), (
                base.fixture.name, edit, result.verdict, result.reason)
            counts[result.verdict] += 1
            if result.verdict == "VALID":
                assert result.history == record
                _check_candidates(record)
            if result.verdict == "VALID" or (edit, result.verdict) not in seen:
                seen.add((edit, result.verdict))
                assert _both(record, competing=True) == result
                paired[result.verdict] += 1
            if record.fixture is not base.fixture:
                d = h.decode_history(h.encode_history(record), base.fixture)
                assert d.verdict == "INVALID" and accepts_order(d) == d
                wire += 1
    seen.clear()
    for edit, record, expected in _review_edits():
        result = accepts_order(record)
        assert result.reason and result.verdict == expected, (edit, expected, result.reason)
        counts[result.verdict] += 1
        if expected == "VALID":
            assert result.history == record
            _check_candidates(record)
        if expected == "VALID" or (edit, expected) not in seen:
            seen.add((edit, expected))
            assert _both(record, competing=True) == result
            paired[result.verdict] += 1
    print("causal", counts.total(), counts, "paired", paired.total(), paired,
          "wire", wire, "CPU", time.process_time() - start, "elapsed", time.perf_counter() - wall)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
