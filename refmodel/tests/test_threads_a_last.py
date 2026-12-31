"""Packet A, Last. The deleting generation owes the whole acyclic disposal."""

import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from hashlib import sha256
from itertools import combinations

from refmodel import histories as h
from refmodel.objects import check_last, decode_history, encode_history
from refmodel.tests.test_threads_a_publish import _node

CREATOR, WORKER = h.Generation(1), h.Generation(2)
BOX, MARKER = h.Root(1), h.Root(2)
EPOCH, THREAD = h.Epoch(1), h.Resource(1)
LINK = h.Owned(h.Edge(1), CREATOR)
PAYER = h.Owned(LINK.edge, WORKER)
NUMBER = 17


def _last(*, clear: bool = False) -> h.History:
    full = h.Binding(BOX, "items", h.Version(0), h.Source(0), (MARKER,))
    live = h.Binding(MARKER, "weak", h.Version(0), h.Source(1), "live")
    empty = h.Binding(BOX, "items", h.Version(1), h.Source(2), ())
    dead = h.Binding(MARKER, "weak", h.Version(1), h.Source(3), "dead")
    weak = tuple(h.Weak(h.Edge(i), MARKER, "live", CREATOR) for i in ((3, 4) if clear else (2, 3, 4)))
    initial = h.Graph((CREATOR,), (full, live), (), (h.ResourceState(THREAD, "thread", "new", None),),
                      (h.Strong(LINK, BOX, MARKER),), weak, (), (), (), ())
    evidence = (b"AZ 8: clear, del, new, old, successor, local, joined" if clear else
                b"C-9-31: del sole[0], del, newer, older, plain")
    fixture = h.Fixture("AZ 8" if clear else "C-9-31", "pin", sha256(evidence).hexdigest(),
                        (), (), "x86-64", "cpython-3.15.2", EPOCH, initial, ())
    steps: list[h.Step] = []

    def step(op: str, actor: h.Generation = WORKER, *, roots: h.Roots = (),
             args: tuple[h.Value, ...] = (), read: h.Binding | None = None,
             write: h.Binding | None = None, changes: tuple[h.Change, ...] = (),
             result: h.Value = None, callback: h.Event | None = None,
             resource: h.Resource | None = None, completion: str | None = None,
             substep: int = 0, cleanup: tuple[h.Edge, ...] = ()) -> h.Event:
        i = len(steps)
        po = sum(s.generation == actor for s in steps)
        event = h.Event(i + 1)
        cause = steps[-1].event if steps else None
        tick = 3 if op in ("pay", "zero") else i
        reads = () if read is None else (h.Read(read.root, read.key, read.version, read.source, read.value, "visible"),)
        writes = () if write is None else (h.Write(h.Version(0), write, "store"),)
        steps.append(h.Step(event, actor, EPOCH, po, po, i + 1 - substep, tick, tick, "return",
                            substep, op, args, roots, reads, writes, (), cause, callback, resource,
                            None, None, None, result, None, changes, cleanup, completion))
        return event

    step("launch", CREATOR, resource=THREAD)
    step("entry", resource=THREAD)
    local = h.Owned(h.Edge(5), WORKER)
    if clear:
        step("local-set", changes=(h.Change("take", local),))
    else:
        step("before")
    step("clear" if clear else "delete", roots=(BOX, MARKER), args=(NUMBER,) if clear else (0, NUMBER), read=full, write=empty,
         changes=(h.Change("remove", LINK), h.Change("debit", PAYER)))
    step("pay", roots=(BOX, MARKER), args=(NUMBER, 1), changes=(h.Change("pay", PAYER),), substep=1)
    zero = step("zero", roots=(MARKER,), args=(NUMBER,), substep=2)
    step("del", roots=(MARKER,), result=True, callback=zero, substep=3)
    step("disconnect", roots=(MARKER,), write=dead, substep=4)
    step("new" if clear else "newer", roots=(MARKER,), args=(4,), read=dead, result=(True, True), callback=zero, substep=5)
    step("old" if clear else "older", roots=(MARKER,), args=(3,), read=dead, result=(True, True), callback=zero, substep=6)
    step("successor", roots=(MARKER,), args=(3, 4) if clear else (2,), read=dead, result=True)
    if clear:
        step("local", changes=(h.Change("drop", local),), cleanup=(local.edge,), result=(True, False, True, 0))
    step("cleanup")
    step("exit", resource=THREAD, completion="actual")
    step("join", CREATOR, resource=THREAD)
    step("joined", CREATOR, resource=THREAD, result=False)
    final = replace(initial, bindings=(empty, dead), strong=(), weak=tuple(replace(w, phase="dead") for w in weak),
                    resources=(h.ResourceState(THREAD, "thread", "joined", None),))
    return h.History(fixture, tuple(steps), final, (), (), True, len(steps))


def test_deleting_worker_pays() -> None:
    history = _last()
    positive = _both(history, history.fixture)
    assert positive == h.Result("VALID", "complete", history=history)
    steps = list(history.events)
    steps[6] = replace(steps[6], generation=CREATOR)
    wrong = _both(replace(history, events=tuple(steps)), history.fixture)
    assert wrong.verdict == "INVALID"
    assert wrong.reason == "wrong destructor payer"
    assert wrong.event == h.Event(7)


def test_callback_before_destruction() -> None:
    history = _last()
    steps = list(history.events)
    steps.insert(6, steps.pop(8))
    early = _both(replace(history, events=tuple(steps)), history.fixture)
    assert (early.verdict, early.reason) == ("INVALID", "callback before destructor")
    assert early.event == h.Event(9)


def _reject(history: h.History, step: h.Step, reason: str) -> None:
    events = tuple(step if s.event == step.event else s for s in history.events)
    result = _both(replace(history, events=events), history.fixture)
    assert (result.verdict, result.reason, result.event) == ("INVALID", reason, step.event), result


def test_clear_and_local_cleanup() -> None:
    history = _last(clear=True)
    assert _both(history, history.fixture) == h.Result("VALID", "complete", history=history)
    local = history.events[11]
    for i, value in enumerate((False, True, False, 1)):
        observed = [True, False, True, 0]
        observed[i] = value
        _reject(history, replace(local, result=tuple(observed)), f"wrong local result[{i}]")
    _reject(history, replace(local, cleanup=()), "wrong local cleanup")
    steps = list(history.events)
    steps.insert(10, steps.pop(11))
    early = _both(replace(history, events=tuple(steps)), history.fixture)
    assert (early.verdict, early.reason) == ("INVALID", "local before successor")


def test_debit() -> None:
    for history in (_last(), _last(clear=True)):
        removal, pay, zero = history.events[3:6]
        op = removal.operation
        _reject(history, replace(removal, ownership=removal.ownership[:1]), f"wrong {op} ownership")
        _reject(history, replace(removal, ownership=(removal.ownership[0], h.Change("debit", LINK))),
                f"wrong {op} ownership[1].owned.generation")
        _reject(history, replace(pay, generation=CREATOR), "wrong pay generation")
        _reject(history, replace(pay, arguments=(18, 1)), "wrong pay arguments[0]")
        _reject(history, replace(pay, arguments=(NUMBER, 2)), "wrong pay arguments[1]")
        _reject(history, replace(pay, roots=(BOX, h.Root(3))), "wrong pay roots[1]")
        _reject(history, replace(pay, ownership=(h.Change("pay", h.Owned(h.Edge(2), WORKER)),)),
                "wrong pay ownership[0].owned.edge")
        _reject(history, replace(pay, ownership=(h.Change("pay", LINK),)), "wrong pay ownership[0].owned.generation")
        _reject(history, replace(pay, ownership=pay.ownership * 2), "duplicate payment")
        _reject(history, replace(pay, start=4, end=4), "deferred payment")
        _reject(history, replace(zero, arguments=(18,)), "wrong zero arguments[0]")
        _reject(history, replace(zero, cause=removal.event), "wrong zero cause")
        _reject(history, replace(zero, start=4, end=4), "deferred zero")
        steps = history.events
        duplicate = replace(pay, event=h.Event(99))
        result = _both(replace(history, events=(*steps[:5], duplicate, *steps[5:])), history.fixture)
        assert result == h.Result("INVALID", "duplicate payment", duplicate.event)
        result = _both(replace(history, events=(*steps[:4], *steps[5:])), history.fixture)
        assert result == h.Result("INVALID", "missing payment", zero.event)
        later = replace(pay, generation=CREATOR)
        result = _both(replace(history, events=(*steps[:4], *steps[5:], later)), history.fixture)
        assert result == h.Result("INVALID", "deferred payment", pay.event)


def test_typed_replay() -> None:
    for history in (_last(), _last(clear=True)):
        decoded = decode_history(encode_history(history), history.fixture)
        assert decoded.verdict == "HELD" and decoded.history == history
        assert _both(decoded.history, history.fixture) == h.Result("VALID", "complete", history=history)
        fixture = history.fixture
        for field, alternate in (
            ("name", replace(fixture, name="other")), ("mode", replace(fixture, mode="compiled")),
            ("target", replace(fixture, target="other")), ("variant", replace(fixture, variant="other")),
            ("digest", replace(fixture, digest="other")), ("allowed", replace(fixture, allowed=(10,))),
            ("branches", replace(fixture, branches=("W1",))), ("inputs", replace(fixture, inputs=(h.Input("x", 1),))),
        ):
            changed = replace(history, fixture=alternate)
            assert _both(changed, history.fixture).verdict == "INVALID"
            held = _both(changed, alternate)
            assert (held.verdict, held.reason) == ("HELD", f"unclassified fixture.{field}")
        incomplete = replace(history, complete=False)
        held = _both(incomplete, history.fixture)
        assert (held.verdict, held.reason) == ("HELD", "missing completion")
        _reject(incomplete, replace(history.events[6], generation=CREATOR), "wrong destructor payer")


def test_phase_sweep() -> None:
    for history in (_last(), _last(clear=True)):
        steps = history.events
        for i, step in enumerate(steps):
            op = step.operation
            other = CREATOR if step.generation == WORKER else WORKER
            reason = {"entry": "entry reused live generation", "del": "wrong destructor payer"}.get(op, f"wrong {op} generation")
            _reject(history, replace(step, generation=other), reason)
            _reject(history, replace(step, cause=h.Event(99)), f"wrong {op} cause")
            _reject(history, replace(step, po=step.po + 1), f"wrong {op} po")
            _reject(history, replace(step, callback=h.Event(99)), f"wrong {op} callback")
            _reject(history, replace(step, substep=step.substep + 1), f"wrong {op} substep")
            # No phase can be elided, repeated or moved past its successor.
            missing = (*steps[:i], *steps[i + 1:])
            repeated = (*steps, replace(step, event=h.Event(99)))
            for events in (missing, repeated):
                result = _both(replace(history, events=events), history.fixture)
                assert result.verdict == "INVALID", (op, result.reason)
            if i + 1 < len(steps):
                swapped = (*steps[:i], steps[i + 1], step, *steps[i + 2:])
                assert _both(replace(history, events=swapped), history.fixture).verdict == "INVALID"


def test_dead_observations_and_join() -> None:
    for history in (_last(), _last(clear=True)):
        for step in history.events[8:10]:
            for i, result in enumerate(((False, True), (True, False))):
                _reject(history, replace(step, result=result), f"wrong {step.operation} result[{i}]")
            _reject(history, replace(step, arguments=(2,)), f"wrong {step.operation} arguments[0]")
        for step in history.events[8:11]:
            stale = replace(step.reads[0], version=h.Version(0), source=h.Source(1), value="live")
            _reject(history, replace(step, reads=(stale,)), f"wrong {step.operation} reads[0].version")
        successor = history.events[10]
        _reject(history, replace(successor, result=False), "wrong successor result")
        _reject(history, replace(successor, result=1), "wrong successor result")
        exit_step, join, joined = history.events[-3:]
        _reject(history, replace(exit_step, completion="synthetic"), "wrong exit completion")
        _reject(history, replace(join, resource=h.Resource(2)), "wrong join resource")
        _reject(history, replace(joined, result=True), "wrong joined result")
        _reject(history, replace(joined, result=0), "wrong joined result")
        _reject(history, replace(join, start=1, end=2), "wrong join interval")


def test_sole_edge_and_final_graph() -> None:
    for history in (_last(), _last(clear=True)):
        initial, final = history.fixture.initial, history.final
        for links in ((), initial.strong * 2):
            fixture = replace(history.fixture, initial=replace(initial, strong=links))
            result = _both(replace(history, fixture=fixture), fixture)
            assert result == h.Result("INVALID", "wrong initial.strong")
        for graph, path in (
            (replace(final, strong=initial.strong), "strong"),
            (replace(final, weak=initial.weak), "weak[0].phase"),
            (replace(final, live=(CREATOR, WORKER)), "live"),
            (replace(final, resources=initial.resources), "resources[0].state"),
            (replace(final, bindings=initial.bindings), "bindings[0].version"),
        ):
            result = _both(replace(history, final=graph), history.fixture)
            assert result == h.Result("INVALID", f"wrong final.{path}")
        for due, reason in ((3, "overdue"), (history.tick, "unpaid")):
            debit = h.Debit(NUMBER, LINK.edge, BOX, h.Version(1), MARKER, WORKER, h.Event(4), due)
            result = _both(replace(history, final=replace(final, debits=(debit,))), history.fixture)
            assert result == h.Result("INVALID", f"{reason} debit {NUMBER}", debit.event)


def _renamed(history: h.History) -> h.History:
    def rename(event: h.Event | None) -> h.Event | None:
        return None if event is None else h.Event(100 - event.value)

    steps: list[h.Step] = []
    for s in history.events:
        args = tuple(97 if a == NUMBER else a for a in s.arguments)
        actor = h.Generation(41) if s.generation == WORKER else CREATOR
        changes = tuple(replace(c, owned=h.Owned(c.owned.edge, actor)) if c.owned.generation == WORKER else c
                        for c in s.ownership)
        steps.append(replace(s, event=h.Event(100 - s.event.value), cause=rename(s.cause),
                             callback=rename(s.callback), generation=actor, ownership=changes,
                             arguments=args, start=1 if s.operation == "join" else s.start))
    return replace(history, events=tuple(steps))


def test_actual_ids_and_overlap() -> None:
    # None of the event, worker or debit numbers is an ordering convention.
    for history in (_last(), _last(clear=True)):
        renamed = _renamed(history)
        assert _both(renamed, history.fixture) == h.Result("VALID", "complete", history=renamed)


def test_unclassified_boundary() -> None:
    history = _last()
    steps = history.events
    extra = replace(steps[-1], operation="extension", event=h.Event(99), invocation=99,
                    sequence=3, po=3, start=history.tick, end=history.tick, cause=steps[-1].event)
    extended = replace(history, events=(*steps, extra))
    held = _both(extended, history.fixture)
    assert (held.verdict, held.reason, held.event) == ("HELD", "unclassified events.operation extension G1 PO3", extra.event)
    _reject(extended, replace(steps[6], generation=CREATOR), "wrong destructor payer")
    duplicate = replace(extra, ownership=steps[4].ownership)
    _reject(extended, duplicate, "duplicate payment")
    _reject(extended, replace(extra, ownership=steps[3].ownership[1:]), "duplicate debit")
    partial = replace(history, events=steps[:-1], complete=False)
    held = _both(partial, history.fixture)
    assert (held.verdict, held.reason) == ("HELD", "missing events.joined G1 PO2")
    poll = h.Poll(WORKER, "loop", "step", 1, 32, (), (), ())
    cut = h.Cut(steps[0].event, (CREATOR,), (), (), (), (), ())
    for extension, field in ((replace(history, polls=(poll,)), "polls"), (replace(history, cuts=(cut,)), "cuts")):
        held = _both(extension, history.fixture)
        assert (held.verdict, held.reason) == ("HELD", f"unclassified {field}")
        _reject(extension, replace(steps[6], generation=CREATOR), "wrong destructor payer")


def _open_join(history: h.History) -> h.History:
    waiting = replace(history.events[-2], end=None, phase="pending")
    final = replace(history.final, resources=(h.ResourceState(THREAD, "thread", "exited", None),), obligations=())
    return replace(history, events=(*history.events[:-2], waiting), final=final, complete=False)


def test_open_join() -> None:
    history = _last()
    partial = _open_join(history)
    waiting = partial.events[-1]
    held = _both(partial, history.fixture)
    assert (held.verdict, held.reason, held.event) == ("HELD", "missing events[13].end join G1 PO1", waiting.event)
    _reject(partial, replace(history.events[6], generation=CREATOR), "wrong destructor payer")
    completed = replace(partial, complete=True)
    _reject(completed, waiting, "unfinished join")


def test_open_join_entry() -> None:
    def check(opened: h.History, step: h.Step) -> tuple[h.Verdict, str, h.Event | None]:
        record = replace(opened, events=(*opened.events[:-1], step))
        result = _both(record, opened.fixture)
        if result.verdict == "HELD":
            assert decode_history(encode_history(record), opened.fixture).verdict == result.verdict
        return result.verdict, result.reason, result.event

    for history in (_last(), _last(clear=True)):
        opened = _open_join(history)
        prefix, join = opened.events[:-1], opened.events[-1]
        missing = ("HELD", f"missing events[{len(prefix)}].end join G1 PO1", join.event)
        assert check(opened, join) == missing
        assert check(opened, replace(join, cause=None)) == missing
        assert check(opened, replace(join, invocation=37)) == missing
        wrong = {
            "wrong join epoch": replace(join, epoch=h.Epoch(2)),
            "wrong join resource": replace(join, resource=h.Resource(41)),
            "wrong join po": replace(join, po=0),
            "wrong join cause": replace(join, cause=join.event),
            "wrong join generation": replace(join, generation=WORKER),
            "duplicate join invocation": replace(join, invocation=prefix[0].invocation),
            "wrong join sequence": replace(join, sequence=0),
            "wrong join substep": replace(join, substep=1),
            "wrong join interval": replace(join, start=opened.tick + 1),
        }
        assert {k: check(opened, s) for k, s in wrong.items()} == {k: ("INVALID", k, join.event) for k in wrong}


def _open_pay(history: h.History) -> h.History:
    pay = replace(history.events[4], end=None, phase="pending", ownership=(), cause=None)
    removal = history.events[3]
    number = removal.arguments[-1]
    assert type(number) is int and removal.end is not None
    worker = removal.generation
    initial = history.fixture.initial
    debit = h.Debit(number, LINK.edge, BOX, h.Version(1), MARKER, worker, removal.event, removal.end)
    graph = replace(initial, live=(CREATOR, worker), bindings=(removal.writes[0].after, initial.bindings[1]),
                    resources=(h.ResourceState(THREAD, "thread", "running", worker),), strong=(), debits=(debit,))
    return replace(history, events=(*history.events[:4], pay), tick=3, final=graph, complete=False)


def test_open_substep_invocation() -> None:
    for history in (_last(), _last(clear=True)):
        opened = _open_pay(history)
        pay = opened.events[-1]
        held = _both(opened, history.fixture)
        assert (held.verdict, held.reason, held.event) == ("HELD", "missing events[4].end pay G2 PO3", pay.event)
        _reject(opened, replace(pay, invocation=37), "wrong pay invocation")


def test_open_obligations() -> None:
    # The single edits of complete scripts cannot both open a step and copy its obligation.
    for history in (_last(), _last(clear=True)):
        for base in (history, _renamed(history)):
            for opened in (_open_join(base), _open_pay(base)):
                step = opened.events[-1]
                obligation = h.Obligation(step.phase, step.generation, step.event)
                assert opened.final.obligations == ()
                decoded = decode_history(encode_history(opened), base.fixture)
                held = _both(opened, base.fixture)
                assert held.verdict == decoded.verdict == "HELD"
                debts = tuple(h.Obligation("debit", d.payer, d.event) for d in opened.final.debits)
                assert decoded.obligations == (obligation, *debts)
                assert (held.reason, held.event) == (_response(opened, step), step.event)
                for copies in (1, 2):
                    final = replace(opened.final, obligations=(obligation,) * copies)
                    duplicate = replace(opened, final=final)
                    decoded = decode_history(encode_history(duplicate), base.fixture)
                    result = _both(duplicate, base.fixture)
                    assert result.verdict == decoded.verdict == "INVALID"
                    assert (result.reason, result.event) == ("duplicate obligation", step.event)
                    _reject(duplicate, replace(step, epoch=h.Epoch(2)), f"wrong {step.operation} epoch")


def _unclassified(history: h.History) -> h.History:
    other = replace(history, fixture=replace(history.fixture, digest=""))
    assert _both(other, history.fixture) == h.Result("INVALID", "wrong fixture.digest")
    assert _both(other, other.fixture) == h.Result("HELD", "unclassified fixture.digest", history=other)
    return other


def test_unclassified_debt() -> None:
    debit = h.Debit(NUMBER, LINK.edge, BOX, h.Version(1), MARKER, WORKER, h.Event(1), 0)
    for history in (_last(), _last(clear=True)):
        other = _unclassified(history)
        for base in (history, other):
            owed = replace(base, final=replace(base.final, debits=(debit,)))
            for record in (owed, replace(owed, complete=False, events=owed.events[:1])):
                assert _both(record, base.fixture) == h.Result("INVALID", "overdue debit 17", debit.event)


def test_unclassified_payment() -> None:
    for history in (_last(), _last(clear=True)):
        pay = history.events[4]
        for base in (history, _unclassified(history)):
            _reject(base, replace(pay, ownership=pay.ownership * 2), "duplicate payment")


def test_distinct_payments() -> None:
    # Start with two debts due now. The list still owns its live edge
    # throughout, so neither of these payments entails destruction.
    history = _last()
    graph = history.fixture.initial
    debts = tuple(h.Debit(i, h.Edge(i), BOX, h.Version(0), MARKER, CREATOR, h.Event(i), 0)
                  for i in (17, 18))
    initial = replace(graph, debits=debts)
    fixture = replace(history.fixture, initial=initial, digest="")
    on_time = h.History(fixture, (), initial, (), (), False, 0)
    assert _both(on_time, fixture) == h.Result("HELD", "unclassified fixture.digest", history=on_time)
    overdue = replace(on_time, tick=1)
    assert _both(overdue, fixture) == h.Result("INVALID", "overdue debit 17", debts[0].event)
    terminal = replace(on_time, complete=True)
    assert _both(terminal, fixture) == h.Result("INVALID", "unpaid debit 17", debts[0].event)

    def payment(i: int, debt: h.Debit) -> h.Step:
        return replace(history.events[4], event=h.Event(i + 1), generation=CREATOR, po=i, sequence=i,
                       invocation=i, substep=0, start=0, end=0, cause=None, arguments=(debt.number, 0),
                       ownership=(h.Change("pay", h.Owned(debt.edge, CREATOR)),))

    first, second = payment(0, debts[0]), payment(1, debts[1])
    distinct = replace(terminal, events=(first, second), final=graph)
    assert _both(distinct, fixture) == h.Result("HELD", "unclassified fixture.digest", history=distinct)
    _reject(distinct, payment(1, debts[0]), "duplicate payment")
    _reject(distinct, replace(second, arguments=(18, 1)), "wrong pay arguments[1]")
    forged = replace(debts[0], payer=WORKER)
    wrong = replace(on_time, final=replace(initial, debits=(forged, debts[1])))
    assert _both(wrong, fixture) == h.Result("INVALID", "wrong final.debits[0].payer", forged.event)
    repeated = replace(distinct, events=(first, replace(second, event=first.event)))
    assert _both(repeated, fixture) == h.Result("INVALID", "duplicate event", first.event)


def test_unknown_effect_positions() -> None:
    for history in (_last(), _last(clear=True)):
        steps = history.events
        extra = replace(steps[-1], operation="unknown", event=h.Event(90), invocation=71,
                        sequence=80, po=80, resource=None, cause=None, result=None, start=history.tick, end=history.tick)
        overlapping = replace(extra, start=0)
        overlap = replace(history, events=(*steps, overlapping))
        _reject(overlap, overlapping, "wrong unknown interval")
        for i in (0, len(steps) // 2, len(steps)):
            changed = replace(history, events=(*steps[:i], extra, *steps[i:]))
            result = _both(changed, history.fixture)
            if i == len(steps):
                assert result == h.Result("HELD", "unclassified events.operation unknown G1 PO80", extra.event, history=changed)
            else:
                assert result == h.Result("INVALID", f"expected {steps[i].operation} before unknown", extra.event)


def test_debit_diagnostic() -> None:
    # Debit numbers are integers, including outside the host's default
    # decimal conversion limit. A diagnostic must still carry a verdict.
    history = _last()
    debit = h.Debit(10**5000, LINK.edge, BOX, h.Version(1), MARKER, WORKER, h.Event(4), 3)
    final = replace(history.final, debits=(debit,))
    result = _both(replace(history, final=final), history.fixture)
    assert result.verdict == "INVALID" and result.event == debit.event
    assert result.reason.startswith("overdue debit ")


def test_removal_deadline() -> None:
    for history in (_last(), _last(clear=True)):
        removal = history.events[3]
        # The removal itself fixes the deadline, even when the final
        # graph fails to mention the pending debit.
        partial = replace(history, events=history.events[:4], complete=False, tick=4)
        assert _both(partial, history.fixture) == h.Result("INVALID", "overdue debit 17", removal.event)
        pending = replace(history.events[4], phase="pending", end=None, ownership=())
        partial = replace(partial, events=(*partial.events, pending))
        assert _both(partial, history.fixture) == h.Result("INVALID", "overdue debit 17", removal.event)
        write, = removal.writes
        for changed, path in (
            (replace(write, before=h.Version(1)), "before"),
            (replace(write, after=replace(write.after, version=h.Version(2))), "after.version"),
            (replace(write, after=replace(write.after, value=(MARKER,))), "after.value"),
        ):
            _reject(history, replace(removal, writes=(changed,)), f"wrong {removal.operation} writes[0].{path}")


# A272 single edits. Supply a typed representative for each empty slot,
# including collections with no element to copy in either positive.
_WAIT = h.Wait(CREATOR, THREAD, 0, None)
_OPTIONAL: dict[str, object] = {
    "cause": h.Event(111), "callback": h.Event(111), "resource": h.Resource(2),
    "grant": h.Grant(1), "wait": _WAIT, "outcome": h.Outcome(_WAIT, h.Event(111), "timeout", None),
    "completion": "actual", "result": False, "error": h.Error(PAYER, "site", "Exception", (), None, (), False),
}
_EXTRA: dict[str, object] = {
    "roots": BOX, "aliases": h.Alias(BOX, ("stray",)), "strong": h.Strong(LINK, BOX, MARKER),
    "resources": h.ResourceState(h.Resource(2), "lock", "free", None),
    "weak": h.Weak(h.Edge(17), MARKER, "live", CREATOR),
    "debits": h.Debit(NUMBER, LINK.edge, BOX, h.Version(1), MARKER, WORKER, h.Event(4), 0),
    "grants": h.GrantState(h.Grant(1), THREAD, CREATOR, h.Event(1), "committed"),
    "obligations": h.Obligation("cleanup", WORKER, h.Event(1)),
    "pending": h.PendingStore(h.Event(1), CREATOR, h.Binding(BOX, "x", h.Version(1), h.Source(10), 1)),
    "polls": h.Poll(CREATOR, "loop", "step", 1, 32, (), (), ()),
    "cuts": h.Cut(h.Event(1), (CREATOR,), (), (), (), (), ()),
    "inputs": h.Input("x", 1), "branches": "extra", "allowed": 10, "arguments": 9, "cleanup": h.Edge(11),
    "ownership": h.Change("reclaim", PAYER), "dependencies": h.Dependency("cleanup", h.Event(1)),
    "reads": h.Read(BOX, "x", h.Version(0), h.Source(0), 0, "visible"),
    "writes": h.Write(h.Version(0), h.Binding(BOX, "x", h.Version(1), h.Source(111), 1), "store"),
}
type _Path = tuple[str | int, ...]


def _edits(value: object, key: str = "", path: _Path = ()) -> Iterator[tuple[_Path, object]]:
    if isinstance(value, h._Id):
        for n in (1, 2, 3, 111):
            if n != value.value:
                yield path, type(value)(n)
        if isinstance(value, (h.Event, h.Source, h.Root)):
            yield path, type(value)(10**5000)
        if key in _OPTIONAL or key == "owner":
            yield path, None
    elif is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            name = field.name
            for where, edit in _edits(getattr(value, name), name, (*path, name)):
                try:
                    changed = replace(value, **{name: edit})
                except TypeError:
                    # The frozen constructor excludes this edit from the typed domain.
                    continue
                yield where, changed
    elif isinstance(value, tuple):
        if key in _EXTRA:
            yield path, (*value, _EXTRA[key])
        if key == "events":
            unknown = replace(value[-1], operation="unknown", event=h.Event(111), sequence=99,
                              po=99, invocation=211, cause=None, resource=None, result=None, start=0, end=0)
            for i in range(len(value) + 1):
                yield (*path, i, "insert"), (*value[:i], unknown, *value[i:])
        for i, j in combinations(range(len(value)), 2):
            if value[i] != value[j]:
                yield (*path, i, j), (*value[:i], value[j], *value[i + 1:j], value[i], *value[j + 1:])
        for i, item in enumerate(value):
            before, after = value[:i], value[i + 1:]
            yield (*path, i, "drop"), (*before, *after)
            yield (*path, i, "copy"), (*before, item, item, *after)
            if key == "events":
                yield (*path, i, "repeat"), (*before, item, replace(item, event=h.Event(111)), *after)
            for where, edit in _edits(item, key, (*path, i)):
                yield where, (*before, edit, *after)
        if key == "result":
            yield path, None
    else:
        options: tuple[object, ...]
        if value is None:
            options = (_OPTIONAL.get(key, True),)
        elif type(value) is bool:
            options = (not value, int(value), None)
        elif type(value) is int:
            options = (-1, 0, value + 1, 111, bool(value), None)
        elif key == "kind":
            options = ("other", "forward", "publish", "issue")
        else:
            options = ("other", None)
        for option in options:
            if type(option) is not type(value) or option != value:
                yield path, option


def _check_survivor(base: h.History, changed: h.History, path: _Path) -> None:
    """Only unused names and feasible timing can change in one field."""
    if path != ("tick",):
        assert len(path) == 3 and path[0] == "events" and isinstance(path[1], int), path
        old, new = base.events[path[1]], changed.events[path[1]]
        if path[2] == "invocation":
            calls = [s.invocation for s in base.events if s.generation == old.generation]
            assert calls.count(old.invocation) == 1 and new.invocation not in calls
            return
        if path[2] == "event":
            for step in base.events:
                assert step.event != new.event and old.event not in (step.cause, step.callback)
                assert all(d.event != old.event for d in step.dependencies)
            return
        assert path[2] in ("start", "end"), path
    returned: dict[h.Generation, int] = {}
    point = 0
    for step in changed.events:
        assert step.end is not None
        assert returned.get(step.generation, 0) <= step.start <= step.end <= changed.tick
        returned[step.generation] = step.end
        point = max(point, step.start)
        assert point <= step.end
    removal, pay, zero = changed.events[3:6]
    assert removal.end == pay.end == zero.end


def test_last_single_edits() -> None:
    counts: Counter[str] = Counter()
    for history in (_last(), _last(clear=True)):
        for base in (history, _renamed(history)):
            assert check_last(base, base.fixture) == h.Result("VALID", "complete", history=base)
            for path, changed in _edits(base):
                assert isinstance(changed, h.History)
                result = check_last(changed, base.fixture)
                assert result.verdict in ("INVALID", "HELD", "VALID") and result.reason, path
                if path == ("events", len(base.events), "insert"):
                    # This generated tail is wholly before its predecessor.
                    assert result == h.Result("INVALID", "wrong unknown interval", h.Event(111))
                counts[result.verdict] += 1
                if result.verdict == "VALID":
                    assert result.history == changed
                    _check_survivor(base, changed, path)
    assert counts == {"INVALID": 6439 + 4, "HELD": 16 - 4, "VALID": 196}


WRITER, READER = CREATOR, WORKER
TEMP = h.Owned(h.Edge(3), READER)
SAVED = h.Owned(h.Edge(4), READER)
HOLDER = h.Owned(h.Edge(5), WRITER)
SLOT = h.Root(3)


def _w1(branch: str = "no-rescue") -> h.History:
    """Independent transcripts, from two running actors through join."""
    pin = branch in ("skip", "dead")
    held = branch == "holder"
    full = h.Binding(BOX, "items", h.Version(0), h.Source(0), (MARKER,))
    live = h.Binding(MARKER, "weak", h.Version(0), h.Source(1), "live")
    installed = h.Binding(BOX, "items", h.Version(1), h.Source(2), (None,))
    dead = h.Binding(MARKER, "weak", h.Version(1), h.Source(3), "dead")
    unset = h.Binding(SLOT, "s", h.Version(0), h.Source(4), None)
    tested = h.Binding(SLOT, "s", h.Version(1), h.Source(5), True)
    edges: tuple[h.Strong, ...] = (h.Strong(LINK, BOX, MARKER),)
    if held:
        edges += (h.Strong(HOLDER, h.Root(4), MARKER),)
    plain = h.Weak(h.Edge(2), MARKER, "live", WRITER)
    running = h.ResourceState(THREAD, "thread", "running", READER)
    initial = h.Graph((WRITER, READER), (full, live, unset), (), (running,), edges, (plain,), (), (), (), ())
    evidence = f"W1/{branch}: a=[X()]; w=weakref.ref(a[0]); a[0]=None"
    fixture = h.Fixture("W1", "pin" if pin else "compiled", sha256(evidence.encode()).hexdigest(),
                        () if pin or held else (10,), (branch,), "x86-64", "cpython-3.15.2" if pin else "model",
                        EPOCH, initial, (h.Input("writer-bound", (3, 8)),))
    steps: list[h.Step] = []

    def step(op: str, tick: int, actor: h.Generation = READER, *, roots: h.Roots = (),
             args: tuple[h.Value, ...] = (), read: h.Binding | None = None,
             write: h.Binding | None = None, changes: tuple[h.Change, ...] = (),
             result: h.Value = None, sub: int = 0, cause: h.Event | None = None,
             resource: h.Resource | None = None, completion: str | None = None) -> h.Event:
        po = sum(s.generation == actor for s in steps)
        event = h.Event(len(steps) + 1)
        reads = () if read is None else (h.Read(read.root, read.key, read.version, read.source, read.value, "visible"),)
        writes = () if write is None else (h.Write(h.Version(0), write, "store"),)
        if cause is None and steps:
            cause = steps[-1].event
        steps.append(h.Step(event, actor, EPOCH, po, po, po + 1 - sub, tick, tick, "return", sub, op,
                            args, roots, reads, writes, (), cause, None, resource, None, None, None,
                            result, None, changes, (), completion))
        return event

    if branch == "skip":
        step("slot", 1, roots=(BOX,), args=(0,), read=full, result=MARKER, changes=(h.Change("take", TEMP),))
        step("is-none", 2, args=(MARKER,), result=False, changes=(h.Change("drop", TEMP),))
    if branch == "speculative":
        step("probe", 1, roots=(BOX,), read=full)
    removal = step("replace", 3, WRITER, roots=(BOX, MARKER), args=(0, None, NUMBER),
                   read=full, write=installed, changes=(h.Change("remove", LINK), h.Change("debit", LINK)))

    def read_slot(tick: int) -> None:
        step("slot", tick, roots=(BOX,), args=(0,), read=installed)
        step("is-none", tick, args=(None,), result=True)

    def upgrade(tick: int) -> None:
        step("weak", tick, roots=(MARKER,), args=(2,), read=live, result=MARKER, changes=(h.Change("take", SAVED),))

    if branch == "rescue":
        read_slot(4)
        upgrade(5)
    step("pay", 3 if pin or held else 6, WRITER, sub=1, cause=removal, args=(NUMBER, 1),
         roots=(BOX, MARKER), changes=(h.Change("pay", LINK),), write=None if branch == "rescue" or held else dead)
    step("return", 8, WRITER, sub=2)
    if branch == "speculative":
        step("validate", 9, roots=(BOX,), read=installed, result=False)
    if branch not in ("skip", "rescue"):
        read_slot(10)
        if held:
            upgrade(11)
        else:
            step("weak", 11, roots=(MARKER,), args=(2,), read=dead, result=None)
            step("test", 12, roots=(SLOT,), args=(None,), write=tested, result=True)
    if held or branch == "rescue":
        step("release", 13, roots=(MARKER,), changes=(h.Change("drop", SAVED),), write=None if held else dead)
    step("exit", 14, resource=THREAD, completion="actual")
    step("join", 15, WRITER, resource=THREAD)
    if held:
        step("drop-holder", 16, WRITER, roots=(MARKER,), changes=(h.Change("drop", HOLDER),), write=dead)
    s = unset if branch in ("skip", "rescue", "holder") else tested
    step("observe", 17, WRITER, roots=(SLOT,), read=s, result=s.value)
    final = replace(initial, live=(WRITER,), bindings=(installed, dead, s), strong=(),
                    weak=(replace(plain, phase="dead"),), resources=(replace(running, state="joined", owner=None),))
    return h.History(fixture, tuple(steps), final, (), (), True, 17)


def _change(history: h.History, step: h.Step) -> h.History:
    assert any(s.event == step.event for s in history.events)
    return replace(history, events=tuple(step if s.event == step.event else s for s in history.events))


def _both(record: h.History, authority: h.Fixture, *, competing: bool = False) -> h.Result:
    direct = check_last(record, authority)
    _agree(record, authority, direct, competing=competing)
    return direct


def _agree(record: h.History, authority: h.Fixture, direct: h.Result, *, competing: bool) -> None:
    wire = encode_history(record)
    decoded = decode_history(wire, authority)
    if decoded.history is None:
        assert direct.verdict == decoded.verdict == "INVALID", (direct.reason, decoded.reason)
        if not competing:
            assert direct.event == decoded.event, (direct.reason, decoded.reason)
        else:
            assert "writes" in direct.reason and "source" in decoded.reason
            assert direct.event is not None and decoded.event is not None
    else:
        assert decoded.verdict == "HELD" and decoded.reason == f"unclassified fixture {authority.name}"
        live = [h.Obligation(s.phase, s.generation, s.event) for s in record.events if s.end is None]
        live.extend(h.Obligation("debit", d.payer, d.event) for d in record.final.debits)
        live.extend(h.Obligation("publication", p.owner, p.event) for p in record.final.pending)
        live.extend(h.Obligation("grant", g.owner, g.event) for g in record.final.grants if g.phase == "committed")
        assert decoded.obligations == (*live, *record.final.obligations)
        assert decoded.history == record
        assert encode_history(decoded.history) == wire
        replay = check_last(decoded.history, authority)
        assert replay == direct
        if direct.verdict == "VALID":
            assert direct == h.Result("VALID", "complete", history=record)
            assert h._same(decoded.history, record)
            assert check_last(record, authority) == direct


def test_w1_dead_after_payment() -> None:
    history = _w1()
    assert _both(history, history.fixture).verdict == "VALID"
    weak = history.events[5]
    assert weak.operation == "weak" and weak.result is None and weak.reads[0].value == "dead"
    bad = _both(_change(history, replace(weak, result=MARKER)), history.fixture)
    assert (bad.verdict, bad.reason, bad.event) == ("INVALID", "upgrade after unrescued payment", weak.event), (
        "expected INVALID upgrade after unrescued payment at weak E6", bad.verdict, bad.reason, bad.event)


_BRANCHES = ("skip", "dead", "no-rescue", "rescue", "holder", "speculative")
_HUGE = 10**5000


def _at(record: h.History, op: str) -> h.Step:
    return next(s for s in record.events if s.operation == op)


def _bad(record: h.History, step: h.Step, reason: str) -> None:
    result = _both(_change(record, step), record.fixture)
    assert (result.verdict, result.reason, result.event) == ("INVALID", reason, step.event), result.reason


def test_pin_w1_skip_or_dead() -> None:
    skip, dead = _w1("skip"), _w1("dead")
    for row in (skip, dead):
        assert row.fixture.mode == "pin" and not row.fixture.allowed
        assert _both(row, row.fixture).verdict == "VALID"
    slot, test, removal = skip.events[:3]
    assert slot.result == MARKER and slot.ownership == (h.Change("take", TEMP),)
    assert test.result is False and test.ownership == (h.Change("drop", TEMP),)
    assert removal.operation == "replace" and all(s.operation != "weak" for s in skip.events)
    assert skip.events[-1].result is None
    for s in (slot, test):
        _bad(skip, replace(s, ownership=()), f"wrong {s.operation} ownership")
    _bad(skip, replace(skip.events[-1], result=False), "wrong observe result")
    weak, compare = dead.events[5:7]
    assert weak.operation == "weak" and weak.result is None
    assert compare.operation == "test" and compare.result is dead.events[-1].result is True
    _bad(dead, replace(compare, result=1), "wrong test result")
    _bad(dead, replace(weak, result=MARKER), "upgrade after unrescued payment")
    _bad(dead, replace(dead.events[1], end=4), "deferred payment")


def test_model_w1_rescue() -> None:
    rescue = _w1("rescue")
    assert rescue.fixture.allowed == (10,) and _both(rescue, rescue.fixture).verdict == "VALID"
    weak, pay, returned, release = rescue.events[3:7]
    assert weak.result == MARKER and weak.ownership == (h.Change("take", SAVED),)
    assert pay.operation == "pay" and not pay.writes
    assert release.ownership == (h.Change("drop", SAVED),) and release.writes[0].after.value == "dead"
    _bad(rescue, replace(weak, result=None), "wrong weak result")
    _bad(rescue, replace(weak, result=h.Root(99)), "wrong weak result")
    _bad(rescue, replace(weak, ownership=()), "wrong weak ownership")
    reused = h.Change("take", h.Owned(LINK.edge, READER))
    _bad(rescue, replace(weak, ownership=(reused,)), "weak take reuses charged edge")
    # The premature disconnect also duplicates the source declared at release.
    early = _change(rescue, replace(pay, writes=release.writes))
    decoded = decode_history(encode_history(early), rescue.fixture)
    assert decoded == h.Result("INVALID", "duplicate source S3", release.event)
    assert _both(early, rescue.fixture, competing=True) == h.Result("INVALID", "wrong pay writes", pay.event)
    _bad(rescue, replace(release, generation=WRITER), "wrong release generation")
    _bad(rescue, replace(release, ownership=(h.Change("drop", LINK),)), "wrong release ownership[0].owned.edge")
    _bad(rescue, replace(release, writes=()), "wrong release writes")
    _bad(rescue, replace(returned, invocation=91), "wrong return invocation")
    held = _w1("holder")
    assert held.fixture.allowed == () and _both(held, held.fixture).verdict == "VALID"
    assert _at(held, "weak").result == MARKER and not _at(held, "release").writes
    _bad(held, replace(_at(held, "weak"), ownership=()), "wrong weak ownership")
    _bad(held, replace(_at(held, "drop-holder"), generation=READER), "wrong drop-holder generation")
    _bad(held, replace(_at(held, "pay"), end=4), "deferred payment")
    failed = _w1("speculative")
    assert _both(failed, failed.fixture).verdict == "VALID"
    assert _at(failed, "weak").result is None
    for op in ("probe", "validate"):
        step = _at(failed, op)
        assert not step.ownership
        _bad(failed, replace(step, ownership=(h.Change("take", TEMP),)), f"wrong {op} ownership")


def test_w1_payment_and_order() -> None:
    row = _w1("rescue")
    removal, slot, test, weak, pay, returned = row.events[:6]
    for s, why in (
        (replace(pay, invocation=77), "wrong pay invocation"),
        (replace(pay, arguments=(NUMBER + 1, 1)), "wrong pay arguments[0]"),
        (replace(pay, arguments=(NUMBER, 2)), "wrong pay arguments[1]"),
        (replace(pay, generation=READER), "wrong pay generation"),
        (replace(pay, ownership=(h.Change("pay", PAYER),)), "wrong pay ownership[0].owned.generation"),
        (replace(pay, ownership=pay.ownership * 2), "duplicate payment"),
        (replace(pay, cause=weak.event), "wrong pay cause"),
        (replace(pay, roots=(BOX, SLOT)), "wrong pay roots[1]"),
        (replace(pay, end=9), "deferred payment"),
        (replace(returned, end=9), "wrong return interval"),
        (replace(test, invocation=slot.invocation), "duplicate is-none invocation"),
    ):
        _bad(row, s, why)
    for n in (-17, _HUGE):
        steps = tuple(replace(s, invocation=n) if s in (removal, pay, returned) else s for s in row.events)
        assert _both(replace(row, events=steps), row.fixture).verdict == "VALID"
        _bad(row, replace(pay, invocation=n), "wrong pay invocation")
        # A writer and a reader may use the same local number.
        other = _change(replace(row, events=steps), replace(weak, invocation=n))
        assert _both(other, row.fixture).verdict == "VALID"
    tied = _change(row, replace(pay, start=8, end=8))
    assert _both(tied, row.fixture).verdict == "VALID"
    for events, why, event in (
        ((pay, *row.events[1:4], removal, *row.events[5:]), "expected replace before pay", pay.event),
        ((*row.events[:4], returned, pay, *row.events[6:]), "deferred payment", pay.event),
        ((*row.events[:4], *row.events[5:]), "missing payment", returned.event),
    ):
        result = _both(replace(row, events=events), row.fixture)
        assert result == h.Result("INVALID", why, event)
    wrong = replace(row.final, weak=row.fixture.initial.weak)
    assert _both(replace(row, final=wrong), row.fixture) == h.Result("INVALID", "wrong final.weak[0].phase")


def _owing(*, opened: bool = False, rescued: bool = False) -> h.History:
    row = _w1("rescue" if rescued else "no-rescue")
    events = row.events[:4] if rescued else row.events[:1]
    initial = row.fixture.initial
    removal = events[0]
    debit = h.Debit(NUMBER, LINK.edge, BOX, h.Version(1), MARKER, WRITER, removal.event, 8)
    final = replace(initial, bindings=(removal.writes[0].after, *initial.bindings[1:]),
                    strong=(h.Strong(SAVED, h.Root(6), MARKER),) if rescued else (), debits=(debit,))
    if opened:
        pay = replace(_at(row, "pay"), phase="pending", end=None, writes=(), ownership=())
        events = (*events, pay)
    return replace(row, events=events, final=final, tick=8, complete=False)


def _paid_rescue() -> h.History:
    row = _owing(rescued=True)
    pay = _at(_w1("rescue"), "pay")
    return replace(row, events=(*row.events, pay), tick=pay.start, final=replace(row.final, debits=()))


def _disconnect_at_pay(row: h.History) -> h.History:
    # Give payment the no-rescue write and its matching graph, so no
    # surviving owner in the graph alone can explain the rejection.
    dead = _w1()
    writes = _at(dead, "pay").writes
    paid = _change(row, replace(_at(row, "pay"), writes=writes))
    items, _, slot = row.final.bindings
    final = replace(row.final, strong=(), weak=dead.final.weak, bindings=(items, writes[0].after, slot))
    return replace(paid, final=final)


def test_unsigned_weak_results() -> None:
    for branch in ("rescue", "holder"):
        row = _w1(branch)
        weak = _at(row, "weak")
        assert weak.result == MARKER and weak.ownership == (h.Change("take", SAVED),)
        for base in (row, _unclassified(row)):
            _bad(base, replace(weak, result=None), "wrong weak result")


def test_unsigned_pending_weak_take() -> None:
    paid = _paid_rescue()
    weak = replace(_at(paid, "weak"), end=None, phase="pending", result=None)
    pending = _change(paid, weak)
    _gap(pending, weak)
    pay = _at(paid, "pay")
    for row in (paid, pending):
        wrong = _disconnect_at_pay(row)
        assert _both(wrong, row.fixture) == h.Result("INVALID", "wrong pay writes", pay.event)
        unsigned = _unclassified(row)
        wrong = _disconnect_at_pay(unsigned)
        assert _both(wrong, unsigned.fixture) == h.Result("INVALID", "wrong pay writes[0]", pay.event)


def test_pending_weak_target_evidence() -> None:
    dead = _disconnect_at_pay(_paid_rescue())
    weak = replace(_at(dead, "weak"), end=None, phase="pending", result=None)
    # Neither a live sample alone nor an unattributed edge identifies an owner.
    for incomplete in (replace(weak, ownership=()), replace(weak, reads=(), roots=())):
        _unclassified(_change(dead, incomplete))

    # Two distinct live targets leave the take ambiguous. The order of
    # the reads cannot decide which target is still owned at payment.
    initial = dead.fixture.initial
    other = replace(initial.bindings[1], root=h.Root(90), source=h.Source(90))
    sample = replace(weak.reads[0], root=other.root, source=other.source)
    fixture = replace(dead.fixture, initial=replace(initial, bindings=(*initial.bindings, other)))
    row = replace(dead, fixture=fixture, final=replace(dead.final, bindings=(*dead.final.bindings, other)))
    for reads in ((sample, *weak.reads), (*weak.reads, sample)):
        _unclassified(_change(row, replace(weak, reads=reads, roots=(MARKER, other.root))))


def test_w1_cut_and_debit() -> None:
    for rescued in (False, True):
        for opened in (False, True):
            row = _owing(opened=opened, rescued=rescued)
            debit, = row.final.debits
            assert debit.due == row.tick
            expected: tuple[h.Obligation, ...] = (h.Obligation("debit", WRITER, debit.event),)
            if opened:
                pay = row.events[-1]
                expected = (h.Obligation("pending", WRITER, pay.event), *expected)
                _bad(row, replace(pay, invocation=-1), "wrong pay invocation")
                _bad(row, replace(pay, ownership=(h.Change("pay", PAYER),)), "wrong pay ownership[0].owned.generation")
            held = _both(row, row.fixture)
            assert held.verdict == "HELD" and "pay G1 PO1" in held.reason
            unknown = replace(row, fixture=replace(row.fixture, digest="unclassified"))
            assert _both(unknown, row.fixture).reason == "wrong fixture.digest"
            for record in (row, unknown):
                authority = record.fixture
                assert _both(record, authority).verdict == "HELD"
                assert decode_history(encode_history(record), authority).obligations == expected
                late = replace(record, tick=9)
                assert _both(late, authority) == h.Result("INVALID", "overdue debit 17", debit.event)
                for obligation in expected:
                    copied = replace(record, final=replace(record.final, obligations=(obligation,)))
                    result = _both(copied, authority)
                    assert result.verdict == "INVALID" and "duplicate obligation" in result.reason
                    assert result.event == obligation.event
            for key, changed in (
                ("number", replace(debit, number=19)), ("version", replace(debit, version=h.Version(2))),
                ("event", replace(debit, event=h.Event(2))), ("edge", replace(debit, edge=h.Edge(2))),
                ("root", replace(debit, root=SLOT)), ("target", replace(debit, target=SLOT)),
                ("payer", replace(debit, payer=READER)), ("due", replace(debit, due=10)),
            ):
                altered = replace(row, final=replace(row.final, debits=(changed,)))
                bad = _both(altered, row.fixture)
                assert bad.verdict == "INVALID" and f"final.debits[0].{key}" in bad.reason
            # Neither a forged final deadline nor a missing final debit extends the operation.
            for debts in ((), (replace(debit, due=20),)):
                overdue = replace(row, tick=9, final=replace(row.final, debits=debts))
                assert _both(overdue, row.fixture) == h.Result("INVALID", "overdue debit 17", debit.event)


def test_last_shared_boundary() -> None:
    for base in (_last(), _last(clear=True), _w1()):
        opened = _owing(opened=True) if base.fixture.name == "W1" else _open_join(base)
        for name in (base.fixture.name, "new-row"):
            authority = replace(base.fixture, name=name)
            row = replace(opened, fixture=authority)
            assert _both(row, authority).verdict == "HELD"
            last = row.events[-1]
            debt = h.Obligation(last.phase, last.generation, last.event)
            for record, reason in (
                (replace(row, complete=True), "unfinished"),
                (replace(row, final=replace(row.final, obligations=(debt,))), "duplicate obligation"),
                (_change(row, replace(last, epoch=h.Epoch(2))), "epoch"),
                (_change(row, replace(last, end=-1)), "interval"),
                (_change(row, replace(last, wait=h.Wait(h.Generation(99), THREAD, 1, None))), "wait"),
                (_change(row, replace(last, result=True, error=h.Error(PAYER, "site", "E", (), None, (), False))), "result"),
                (_change(row, replace(last, reads=(h.Read(BOX, "items", h.Version(0), h.Source(_HUGE),
                                                          (MARKER,), "visible"),))), "source"),
            ):
                answer = _both(record, authority)
                assert answer.verdict == "INVALID" and answer.event == last.event
                decoded = decode_history(encode_history(record), authority)
                assert reason in decoded.reason
            complete = replace(base, fixture=authority)
            step = _at(complete, "pay")
            _bad(complete, replace(step, ownership=step.ownership * 2), "duplicate payment")
            pending = h.PendingStore(step.event, step.generation, base.fixture.initial.bindings[0])
            grant = h.GrantState(h.Grant(1), THREAD, step.generation, step.event, "committed")
            for final, phase in ((replace(complete.final, pending=(pending,)), "publication"),
                                 (replace(complete.final, grants=(grant,)), "grant")):
                bad = _both(replace(complete, final=final), authority)
                assert bad.verdict == "INVALID" and bad.event == step.event and phase in bad.reason
                copy = h.Obligation(phase, step.generation, step.event)
                final = replace(final, obligations=(copy,))
                duplicate = _both(replace(complete, final=final, complete=False), authority)
                assert duplicate.event == step.event and "duplicate obligation" in duplicate.reason
            # A common source fault remains decisive without the last response.
            read_step = next(s for s in row.events if s.reads)
            read = replace(read_step.reads[0], value=(h.Root(42),))
            bad = _both(_change(row, replace(read_step, reads=(read,))), authority)
            assert bad.verdict == "INVALID" and bad.event == read_step.event
            assert "reads[0].value" in bad.reason or "disagrees with value" in bad.reason


def test_w1_raw_gaps_and_identity() -> None:
    row = _w1()
    weak = _at(row, "weak")
    for path, key, why in ((("events", 5), "result", "missing events[5].result"),
                           (("events", 5, "reads", 0), "source", "missing source")):
        raw = encode_history(row)
        node = _node(raw, *path)
        del node[key]
        missing = decode_history(raw, row.fixture)
        assert missing == h.Result("HELD", why, weak.event)
        node[key] = h.MISSING
        assert decode_history(raw, row.fixture) == missing
        _node(raw, "events", 5)["epoch"] = h.Epoch(99)
        bad = decode_history(raw, row.fixture)
        assert bad.verdict == "INVALID" and "epoch" in bad.reason and bad.event == weak.event
    raw = encode_history(row)
    _node(raw, "fixture")["digest"] = "stray"
    assert decode_history(raw, row.fixture) == h.Result("INVALID", "fixture mismatch at fixture.digest")
    other = replace(row.fixture, name="new-row")
    assert _both(replace(row, fixture=other), other).verdict == "HELD"
    # Same integer, another identity domain. Raw input alone can contain this error.
    raw = encode_history(row)
    _node(raw, "events", 5, "reads", 0)["source"] = h.Event(3)
    bad = decode_history(raw, row.fixture)
    assert bad == h.Result("INVALID", "invalid events[5].reads[0].source", weak.event)
    for branch in _BRANCHES:
        base = _w1(branch)
        for field in fields(h.Fixture):
            changed = next(item for path, item in _edits(base.fixture) if path[0] == field.name)
            assert isinstance(changed, h.Fixture)
            result = _both(replace(base, fixture=changed), base.fixture)
            assert result.verdict == "INVALID" and f"fixture.{field.name}" in result.reason


def test_w1_scope() -> None:
    rescue = _w1("rescue")
    for branch in ("clear", "delete", "callback", "finalizer", "cycle", "other-container", "cut-two", "holder"):
        authority = replace(rescue.fixture, branches=(branch,))
        result = _both(replace(rescue, fixture=authority), authority)
        assert result == h.Result("INVALID", f"item 10 outside W1 at fixture.branches[0] ({branch})")
        other = replace(authority, allowed=())
        held = _both(replace(rescue, fixture=other), other)
        assert held.verdict == "HELD" and "fixture." in held.reason
        combined = replace(authority, branches=("rescue", branch))
        denied = _both(replace(rescue, fixture=combined), combined)
        assert denied == h.Result("INVALID", f"item 10 outside W1 at fixture.branches[1] ({branch})")
    for clear in (True, False):
        base = _last(clear=clear)
        assert _both(base, base.fixture).verdict == "VALID"
        # Supposed take in the gap after a clear or delete, before the queued debit.
        step = replace(_at(rescue, "weak"), event=h.Event(51), generation=CREATOR,
                       start=3, end=3, cause=base.events[3].event)
        delayed = replace(base, events=(*base.events[:4], step, *base.events[4:]))
        assert _both(delayed, base.fixture) == h.Result("INVALID", "deferred payment", base.events[4].event)


def test_last_expanded_depth() -> None:
    row = _w1()
    # Build under a higher limit. The record itself must pass its constructor.
    limit = sys.getrecursionlimit()
    deep: h.Value = True
    try:
        sys.setrecursionlimit(limit * 3)
        for _ in range(limit // 2 + 5):
            deep = (deep,)
        step = replace(row.events[5], result=deep)
        record = _change(row, step)
        raw = encode_history(record)
    finally:
        sys.setrecursionlimit(limit)
    for result in (check_last(record, row.fixture), decode_history(raw, row.fixture)):
        assert result.verdict == "INVALID" and result.event == step.event
        assert "events[5].result" in result.reason


def _w1_edits(base: h.History) -> Iterator[tuple[_Path, h.History]]:
    for path, changed in _edits(base):
        assert isinstance(changed, h.History)
        yield path, changed
    for i, step in enumerate(base.events):
        # _edits tries 1, 2, 3 and 111 on occupied references.
        if step.cause is None or step.event.value not in (1, 2, 3, 111):
            yield ("events", i, "cause"), _change(base, replace(step, cause=step.event))
        for number in (-_HUGE, _HUGE, *(s.invocation for s in base.events if s.generation == step.generation)):
            if number != step.invocation:
                yield ("events", i, "invocation"), _change(base, replace(step, invocation=number))
        renamed = replace(step, event=h.Event(-19))
        events = (*base.events[:i], renamed, *base.events[i + 1:])
        yield ("events", i, "event"), replace(base, events=events)
        if step.operation == "weak":
            other = None if step.result is not None else MARKER
            yield ("events", i, "result"), _change(base, replace(step, result=other))
            yield ("events", i, "result"), _change(base, replace(step, result=MARKER.value))
            for owned in (PAYER, TEMP, SAVED, HOLDER):
                taken = (h.Change("take", owned),)
                if taken != step.ownership:
                    yield ("events", i, "ownership"), _change(base, replace(step, ownership=taken))


def _unsigned_weak_edits(base: h.History) -> Iterator[tuple[h.History, h.Result]]:
    """Vary the recorded edge independently of the response and payment."""
    weak, release = _at(base, "weak"), _at(base, "release")
    fixture = replace(base.fixture, digest="?")
    held = "unclassified fixture.digest"
    for edge in (SAVED.edge, h.Edge(-77), h.Edge(_HUGE)):
        owned = replace(SAVED, edge=edge)
        take = replace(weak, ownership=(h.Change("take", owned),))
        drop = replace(release, ownership=(h.Change("drop", owned),))
        row = _change(_change(replace(base, fixture=fixture), take), drop)
        yield row, h.Result("HELD", held, history=row)
        yield _change(row, replace(take, result=None)), h.Result("INVALID", "wrong weak result", weak.event)

        pay = _at(base, "pay")
        if pay.start < weak.start:
            continue
        # With the reader still pending, payment releases only the list edge.
        cut = replace(_paid_rescue(), fixture=fixture)
        saved, = cut.final.strong
        graph = replace(cut.final, strong=(replace(saved, owned=owned),))
        for reads in (take.reads, take.reads * 2):
            pending = replace(take, end=None, phase="pending", result=None, reads=reads)
            live = _change(replace(cut, final=graph), pending)
            yield live, h.Result("HELD", held, history=live)
            dead = _disconnect_at_pay(live)
            yield dead, h.Result("INVALID", "wrong pay writes[0]", pay.event)


def _ledger(row: h.History) -> None:
    """Independent account by edge ID. Inspect reads before applying any changes."""
    initial = row.fixture.initial
    owners = {link.owned.edge: link.owned.generation for link in initial.strong}
    pending: h.Step | None = None
    paid = zero = returned = False
    points = 0
    ends: dict[h.Generation, int] = {}
    calls: set[tuple[h.Generation, int]] = set()
    seen: set[h.Event] = set()
    bindings = {b.root: b for b in initial.bindings}
    previous = None
    for s in row.events:
        assert s.event not in seen and s.end is not None
        seen.add(s.event)
        assert ends.get(s.generation, 0) <= s.start <= s.end <= row.tick
        points = max(points, s.start)
        assert points <= s.end
        ends[s.generation] = s.end
        if not s.substep:
            call = (s.generation, s.invocation)
            assert call not in calls
            calls.add(call)
        if s.operation != "pay":
            assert s.cause == previous
        previous = s.event
        for read in s.reads:
            assert read.value == bindings[read.root].value and read.source == bindings[read.root].source
        before = len(owners)
        if s.operation == "weak":
            assert (s.result == MARKER) == bool(before)
            assert s.reads[0].value == ("live" if before else "dead")
            assert len(s.ownership) == int(bool(before))
            if before:
                assert s.ownership == (h.Change("take", SAVED),)
                assert (pending is not None) == (row.fixture.allowed == (10,))
            else:
                assert s.result is None and zero and paid
        if s.operation in ("probe", "validate"):
            assert not s.ownership
        for change in s.ownership:
            key, owner = change.owned.edge, change.owned.generation
            assert owner == s.generation
            if change.action == "take":
                assert key not in owners and before and not zero
                owners[key] = owner
            elif change.action == "remove":
                assert s.operation == "replace" and owners[key] == WRITER and s.start == 3
                assert len(owners) == 1 + int(HOLDER.edge in owners)
                pending = s  # remains charged
            elif change.action == "debit":
                assert pending is s and owners[key] == WRITER
            elif change.action == "pay":
                assert pending and not paid and pending.end is not None
                assert s.cause == pending.event and change.owned == pending.ownership[0].owned
                assert s.arguments == (pending.arguments[-1], pending.writes[0].after.version.value)
                assert pending.end <= s.end <= (8 if row.fixture.allowed else pending.end)
                assert owners.pop(key) == owner
                pending = None
                paid = True
            else:
                assert change.action == "drop" and owners.pop(key) == owner
        if s.operation == "return":
            assert paid and s.end == 8
            returned = True
        if s.substep:
            removal = _at(row, "replace")
            assert (s.generation, s.invocation) == (removal.generation, removal.invocation)
        disconnects = [w for w in s.writes if w.after.root == MARKER]
        if before and not owners:
            assert not zero and len(disconnects) == 1 and disconnects[0].after.value == "dead"
            zero = True
        else:
            assert not disconnects
        for write in s.writes:
            bindings[write.after.root] = write.after
        assert (bindings[MARKER].value == "live") == bool(owners)
    assert returned and zero and not owners and not row.final.strong and not row.final.debits
    assert row.final.weak[0].phase == "dead" and tuple(bindings.values()) == row.final.bindings


def _expected_edit(base: h.History, row: h.History, path: _Path) -> h.Verdict:
    """One change to a complete transcript. Only unused names and slack are free."""
    if path in (("polls",), ("cuts",), ("complete",)):
        return "HELD"
    if path == ("tick",):
        return "VALID" if row.tick >= 17 else "INVALID"
    if len(path) != 3 or path[0] != "events" or path[2] not in ("event", "invocation", "start", "end"):
        return "INVALID"
    i = path[1]
    assert isinstance(i, int)
    before, after = base.events[i], row.events[i]
    if path[2] == "event":
        free = all(s.cause != before.event and s.event != after.event for s in base.events)
        return "VALID" if free else "INVALID"
    if path[2] == "invocation":
        occupied = any(s is not before and s.generation == before.generation
                       and s.invocation in (before.invocation, after.invocation) for s in base.events)
        return "INVALID" if occupied else "VALID"
    # Each effect must fit between earlier entries and later responses.
    for j, s in enumerate(row.events):
        if s.end is None or not 0 <= s.start <= s.end <= row.tick:
            return "INVALID"
        for earlier in row.events[:j]:
            assert earlier.end is not None
            if earlier.start > s.end or earlier.generation == s.generation and earlier.end > s.start:
                return "INVALID"
    removal, pay, returned = (_at(row, name) for name in ("replace", "pay", "return"))
    if removal.start != 3 or returned.end != 8 or not row.fixture.allowed and removal.end != pay.end:
        return "INVALID"
    return "VALID"


def test_w1_single_edits() -> None:
    start = time.process_time()
    wall = time.perf_counter()
    totals: Counter[str] = Counter()
    routes: Counter[str] = Counter()
    unsigned: Counter[str] = Counter()
    for branch in _BRANCHES:
        base = _w1(branch)
        authority = base.fixture
        assert _both(base, authority).verdict == "VALID"
        _ledger(base)
        counts: Counter[str] = Counter()
        for path, changed in _w1_edits(base):
            assert changed != base or not h._same(changed, base), path
            result = check_last(changed, authority)
            verdict = result.verdict
            assert verdict == _expected_edit(base, changed, path) and result.reason, (branch, path, result.reason)
            negative_event = False
            if len(path) == 3 and path[-1] == "event":
                index = path[1]
                assert isinstance(index, int)
                negative_event = changed.events[index].event.value < 0
                if negative_event:
                    old = base.events[index].event
                    referenced = any(s.cause == old for s in base.events)
                    assert verdict == ("INVALID" if referenced else "VALID")
            self_cause = False
            if len(path) == 3 and path[-1] == "cause":
                index = path[1]
                assert isinstance(index, int)
                actor = changed.events[index]
                self_cause = actor.cause == actor.event
                if self_cause:
                    assert result == h.Result("INVALID", f"wrong {actor.operation} cause", actor.event)
            counts[verdict] += 1
            if verdict == "VALID":
                assert result.history == changed
                assert path == ("tick",) or (len(path) == 3 and path[0] == "events"
                                              and path[2] in ("event", "invocation", "start", "end")), path
                _ledger(changed)
            # Both routes for every survivor and hold, plus the shared
            # boundary representatives below on each script.
            if (verdict != "INVALID" or negative_event or self_cause
                    or path in (("fixture", "name"), ("final", "pending"), ("final", "obligations"), ("final", "grants"))
                    or (path[0] == "events" and path[-1] in ("wait", "epoch", "source"))):
                _agree(changed, authority, result, competing="writes" in path)
                routes[verdict] += 1
        totals.update(counts)
        print(branch, counts)
        if branch in ("rescue", "holder"):
            for record, expected in _unsigned_weak_edits(base):
                actual = _both(record, record.fixture)
                assert actual == expected, (branch, actual.verdict, actual.reason, actual.event)
                unsigned[actual.verdict] += 1
    print("W1 unsigned both", unsigned)
    print("W1 direct", totals, "both", routes, "CPU", time.process_time() - start, "elapsed", time.perf_counter() - wall)
    # Six time-reversed opaque tails now fail. 49 fresh self-causes
    # supplement the 12 already generated. Pair all 61.
    assert totals == {"INVALID": 7526 + 6 + 49, "VALID": 304, "HELD": 24 - 6}
    assert routes == {"INVALID": 499 + 61, "VALID": 304, "HELD": 24 - 6}
    assert unsigned == {"INVALID": 12, "HELD": 12}


def test_w1_recording_gaps() -> None:
    base = _w1()
    # With the operation still open, even an empty graph debt tuple
    # cannot authorize a returned call that skipped payment.
    pay, returned = base.events[1:3]
    partial = replace(base, events=(base.events[0], returned), complete=False, tick=8)
    assert _both(partial, base.fixture) == h.Result("INVALID", "missing payment", returned.event)
    after_pay = replace(base.fixture.initial, bindings=(*base.final.bindings[:2], base.fixture.initial.bindings[2]),
                        strong=(), weak=base.final.weak)
    waiting = replace(returned, phase="pending", end=None)
    gap = replace(base, events=(*base.events[:2], waiting), final=after_pay, complete=False, tick=8)
    held = _both(gap, base.fixture)
    assert held == h.Result("HELD", "missing events[2].end return G1 PO2", waiting.event, history=gap)
    _bad(replace(gap, tick=9), replace(waiting, start=9), "wrong return interval")
    # Already recorded effects on a pending payment constrain the graph.
    paying = replace(pay, phase="pending", end=None)
    gap = replace(gap, events=(base.events[0], paying))
    assert _both(gap, base.fixture).verdict == "HELD"
    wrong = replace(gap, final=replace(after_pay, weak=base.fixture.initial.weak))
    assert _both(wrong, base.fixture) == h.Result("INVALID", "wrong final.weak[0].phase")
    weak = replace(_at(base, "weak"), phase="pending", end=None)
    gap = replace(gap, events=(*base.events[:5], weak), tick=11)
    assert _both(gap, base.fixture).verdict == "HELD"
    _bad(gap, replace(weak, result=MARKER), "upgrade after unrescued payment")
    _bad(gap, replace(weak, ownership=(h.Change("take", SAVED),)), "wrong weak ownership")
    _bad(gap, replace(weak, arguments=(True,)), "wrong weak arguments[0]")
    _bad(gap, replace(weak, invocation=1), "duplicate weak invocation")
    _bad(gap, replace(weak, cause=weak.event), "wrong weak cause")
    _bad(gap, replace(weak, substep=2), "wrong weak substep")
    _bad(gap, replace(weak, sequence=0), "wrong weak sequence")
    _bad(gap, replace(weak, po=0), "wrong weak po")
    _bad(gap, replace(weak, generation=WRITER), "wrong weak generation")
    _bad(gap, replace(weak, callback=pay.event), "wrong weak callback")

    before = _owing(rescued=True)
    taking = replace(before.events[-1], phase="pending", end=None)
    pending = _change(before, taking)
    assert _both(pending, before.fixture).verdict == "HELD"
    _bad(pending, replace(taking, result=SLOT), "wrong weak result")
    missed = replace(before, events=before.events[:-1], final=replace(before.final, strong=()))
    answer = _both(missed, before.fixture)
    assert answer.verdict == "HELD" and answer.reason == "missing events.weak G2 PO2"
    assert _both(replace(missed, tick=9), before.fixture) == h.Result("INVALID", "overdue debit 17", h.Event(1))


def test_w1_extension_and_names() -> None:
    row = _w1()
    for number in (-77, _HUGE):
        removal, pay = row.events[:2]
        renamed_removal = replace(removal, event=h.Event(number), arguments=(0, None, number))
        renamed_pay = replace(pay, arguments=(number, 1), cause=h.Event(number))
        renamed = replace(row, events=(renamed_removal, renamed_pay, *row.events[2:]))
        assert _both(renamed, row.fixture).verdict == "VALID"
    extra = replace(row.events[-1], event=h.Event(51), operation="opaque", po=5, sequence=5,
                    invocation=_HUGE, cause=row.events[-1].event)
    extension = replace(row, events=(*row.events, extra))
    held = _both(extension, row.fixture)
    assert held.verdict == "HELD" and held.event == extra.event
    assert "opaque G1 PO5" in held.reason
    _bad(extension, replace(extra, invocation=row.events[-1].invocation), "duplicate opaque invocation")
    unknown = replace(row.fixture, digest="unsigned")
    other = replace(row, fixture=unknown)
    assert _both(other, unknown).verdict == "HELD"
    _bad(other, replace(_at(row, "weak"), invocation=1), "duplicate weak invocation")
    # Repeating a payment in a fresh call is invalid even with a pending last response.
    repeated = replace(extra, operation="settle", arguments=pay.arguments, ownership=pay.ownership,
                       phase="pending", end=None)
    for fixture in (row.fixture, unknown):
        duplicate = replace(row, fixture=fixture, events=(*row.events, repeated), complete=False)
        assert _both(duplicate, fixture) == h.Result("INVALID", "duplicate payment", repeated.event)


def test_w1_immediate_cut() -> None:
    for branch in ("skip", "dead", "holder"):
        row = _w1(branch)
        initial = row.fixture.initial
        removal = _at(row, "replace")
        due = h.Debit(NUMBER, LINK.edge, BOX, h.Version(1), MARKER, WRITER, removal.event, 8)
        final = replace(initial, bindings=(removal.writes[0].after, *initial.bindings[1:]),
                        strong=initial.strong[1:], debits=(due,))
        cut = replace(row, events=row.events[:row.events.index(removal) + 1], final=final,
                      complete=False, tick=3)
        held = _both(cut, row.fixture)
        assert held.verdict == "HELD" and held.reason == "missing events.pay G1 PO1"
        # Even with a later writer response bound, these scripts owe an
        # immediate logical drop at the removal effect.
        late = _both(replace(cut, tick=4), row.fixture)
        assert late == h.Result("INVALID", "deferred payment", removal.event)


def _response(row: h.History, step: h.Step) -> str:
    return f"missing events[{row.events.index(step)}].end {step.operation} G{step.generation.value} PO{step.po}"


def _gap(row: h.History, step: h.Step) -> None:
    assert _both(row, row.fixture) == h.Result("HELD", _response(row, step), step.event, history=row)


def test_retained_cut_graphs() -> None:
    for row in (_last(), _last(clear=True)):
        initial = row.fixture.initial
        joining = _open_join(row)
        for graph, field in ((replace(joining.final, weak=initial.weak), "weak[0].phase"),
                             (replace(joining.final, strong=initial.strong), "strong")):
            assert _both(replace(joining, final=graph), row.fixture) == h.Result("INVALID", f"wrong final.{field}")
        for graph in (joining.final, row.final):
            _gap(replace(joining, final=graph), joining.events[-1])
        paying = _open_pay(row)
        _gap(paying, paying.events[-1])
        assert _both(replace(paying, final=row.final), row.fixture) == h.Result("INVALID", "wrong final.live")
        unpaid = replace(paying.final, debits=())
        assert _both(replace(paying, final=unpaid), row.fixture) == h.Result("INVALID", "wrong final.debits", h.Event(4))
        paid = _change(paying, replace(row.events[4], end=None, phase="pending"))
        _gap(replace(paid, final=unpaid), paid.events[-1])
        assert _both(paid, row.fixture) == h.Result("INVALID", "wrong final.debits[0]", h.Event(4))
        # Effects through each closed substep determine the cut, including
        # the live links during the destructor and the actual exit before join.
        running = replace(unpaid, bindings=row.final.bindings, weak=row.final.weak)
        for i in range(2, len(row.events)):
            next_step = row.events[i]
            last = row.events[i - 1]
            assert last.end is not None
            if i < 4:
                graph = replace(initial, live=paying.final.live, resources=paying.final.resources)
            elif i == 4:
                graph = paying.final
            elif i < 8:
                graph = unpaid
            elif next_step.operation == "join":
                graph = joining.final
            elif next_step.operation == "joined":
                graph = row.final
            else:
                graph = running
            cut = replace(row, events=row.events[:i], final=graph, tick=last.end, complete=False)
            reason = f"missing events.{next_step.operation} G{next_step.generation.value} PO{next_step.po}"
            assert _both(cut, row.fixture) == h.Result("HELD", reason, history=cut)
            # A supplied effect with only its response pending has the same graph.
            waiting = replace(last, phase="pending", end=None)
            _gap(_change(cut, waiting), waiting)
            wrong = replace(cut, final=replace(graph, weak=initial.weak if i >= 8 else row.final.weak))
            assert _both(wrong, row.fixture) == h.Result("INVALID", "wrong final.weak[0].phase")


def test_retained_extension_slots_and_exclusions() -> None:
    for row in (_last(), _last(clear=True)):
        last = row.events[-1]
        copied = replace(last, operation="extension", event=h.Event(99))
        extra = replace(copied, invocation=99, sequence=3, po=3, cause=last.event)
        extension = replace(row, events=(*row.events, extra))
        why = "unclassified events.operation extension G1 PO3"
        assert _both(extension, row.fixture) == h.Result("HELD", why, extra.event, history=extension)
        for reused in (copied, replace(extra, invocation=last.invocation)):
            _bad(extension, reused, "duplicate extension invocation")
        _bad(extension, replace(extra, po=last.po), "wrong extension po")
        _bad(extension, replace(extra, sequence=last.sequence), "wrong extension sequence")
        _bad(extension, replace(extra, start=0, end=0), "wrong extension interval")
        claim = row.events[3].operation
        authority = replace(row.fixture, branches=(claim,))
        assert _both(replace(row, fixture=authority), authority).reason == "unclassified fixture.branches"
        denied = replace(authority, allowed=(10,))
        expected = f"item 10 outside W1 at fixture.branches[0] ({claim})"
        assert _both(replace(row, fixture=denied), denied) == h.Result("INVALID", expected)


def test_unsigned_slots_and_bounds() -> None:
    for row in (_last(), _last(clear=True), *(_w1(b) for b in _BRANCHES)):
        unsigned = _unclassified(row)
        first = unsigned.events[0]
        _bad(unsigned, replace(first, start=-3), f"wrong {first.operation} interval")
        _bad(unsigned, replace(first, cause=first.event), f"wrong {first.operation} cause")
        _bad(unsigned, replace(first, callback=first.event), f"wrong {first.operation} callback")
        self_dep = h.Dependency("data", first.event)
        _bad(unsigned, replace(first, dependencies=(self_dep,)), f"wrong {first.operation} dependencies[0].event")
        _bad(unsigned, replace(first, phase="pending"), f"wrong {first.operation} phase")
        short = replace(unsigned, tick=0)
        late = next(s for s in row.events if s.start > 0)
        assert _both(short, short.fixture) == h.Result("INVALID", f"wrong {late.operation} interval", late.event)
        last = row.events[-1]
        extra = replace(last, operation="opaque", event=h.Event(90), invocation=71, sequence=80, po=80,
                        reads=(), result=None, start=row.tick, end=row.tick, cause=last.event)
        for base in (row, unsigned):
            extended = replace(base, events=(*base.events, extra))
            assert _both(extended, base.fixture).verdict == "HELD"
            _bad(extended, replace(extra, start=row.tick + 1, end=row.tick + 1), "wrong opaque interval")
            _bad(extended, replace(extra, cause=extra.event), "wrong opaque cause")
            _bad(extended, replace(extra, invocation=last.invocation), "duplicate opaque invocation")
            for action in ("detach", "join"):
                _bad(extended, replace(extra, ownership=(h.Change(action, LINK),) * 2), f"duplicate {action}")


def test_unsigned_ledger() -> None:
    row = _unclassified(_owing(opened=True))
    debt, = row.final.debits
    pay = _at(_w1(), "pay")
    _bad(row, replace(row.events[-1], arguments=(18, 1)), "wrong pay arguments[0]")
    for changed, field in ((replace(debt, payer=READER), "payer"), (replace(debt, number=18), "number"),
                           (replace(debt, root=SLOT), "root"), (replace(debt, version=h.Version(2)), "version"),
                           (replace(debt, target=SLOT), "target"), (replace(debt, edge=SAVED.edge), "edge")):
        wrong = replace(row, final=replace(row.final, debits=(changed,)))
        assert _both(wrong, row.fixture) == h.Result("INVALID", f"wrong final.debits[0].{field}", debt.event)
    settled = _change(row, replace(pay, phase="pending", end=None))
    assert _both(settled, row.fixture) == h.Result("INVALID", "paid final.debits[0]", debt.event)
    graph = replace(row.final, debits=(), weak=_w1().final.weak,
                    bindings=(*_w1().final.bindings[:2], row.final.bindings[2]))
    paid = replace(settled, final=graph)
    assert _both(paid, row.fixture).verdict == "HELD"
    revived = replace(paid, final=replace(graph, weak=row.final.weak))
    assert _both(revived, row.fixture) == h.Result("INVALID", "wrong final.weak[0].phase", pay.event)
    unknown = _unclassified(_w1())
    weak = _at(unknown, "weak")
    _bad(unknown, replace(weak, result=MARKER), "upgrade after unrescued payment")
    _bad(unknown, replace(weak, ownership=(h.Change("take", SAVED),)), "wrong weak ownership")
    # Even absent a classifying fixture, the recorded disconnect rules
    # out an edge still present at the cut.
    revived = replace(unknown, final=replace(unknown.final, strong=unknown.fixture.initial.strong))
    assert _both(revived, unknown.fixture) == h.Result("INVALID", "wrong final.strong[0].target", pay.event)
    # Removal alone does not discharge the reference.
    removal = row.events[0]
    early = replace(removal, writes=(*removal.writes, *pay.writes))
    _bad(row, early, "wrong replace writes[1]")
    # Numbered repeated payment remains decisive even in a fresh call.
    again = replace(pay, event=h.Event(123), po=80, sequence=80, invocation=77,
                    start=unknown.tick, end=unknown.tick, writes=())
    repeated = replace(unknown, events=(*unknown.events, again))
    assert _both(repeated, unknown.fixture) == h.Result("INVALID", "duplicate payment", again.event)
    # The unsigned extension may supply an independent debt due now.
    extra = replace(debt, number=67, edge=TEMP.edge, due=unknown.tick)
    one = replace(unknown, complete=False, final=replace(unknown.final, debits=(extra,)))
    for base in (row, one):
        assert _both(base, base.fixture).verdict == "HELD"
        duplicate = replace(base, final=replace(base.final, debits=base.final.debits * 2))
        assert _both(duplicate, base.fixture) == h.Result("INVALID", "duplicate debit at final.debits[1]", debt.event)


def test_pending_join_and_progress() -> None:
    for branch in _BRANCHES:
        row = _w1(branch)
        join = _at(row, "join")
        graph = row.final
        if branch == "holder":
            initial = row.fixture.initial
            graph = replace(graph, strong=initial.strong[1:], weak=initial.weak,
                            bindings=(graph.bindings[0], *initial.bindings[1:]))
        waiting = replace(join, end=None, phase="pending")
        cut = replace(row, events=(*row.events[:row.events.index(join)], waiting), tick=join.start,
                      complete=False, final=graph)
        _gap(cut, waiting)
        _gap(replace(cut, final=replace(graph, resources=(replace(graph.resources[0], state="exited"),))), waiting)
        bad = replace(cut, final=replace(graph, resources=row.fixture.initial.resources))
        assert _both(bad, row.fixture) == h.Result("INVALID", "wrong final.resources[0].state")
        # A supplied join effect still cannot release the same actor for its next call.
        _bad(replace(row, complete=False), waiting, "unfinished join")

    owing = _owing(rescued=True)
    paid = _paid_rescue()
    for base, i, next_op in ((owing, 0, "pay G1 PO1"), (paid, 3, "return G1 PO2")):
        assert _both(base, base.fixture).reason == f"missing events.{next_op}"
        opened = replace(base.events[i], phase="pending", end=None)
        progress = _change(base, opened)
        _gap(progress, opened)
        peer = progress.events[-1]
        _bad(progress, replace(peer, cause=peer.event), f"wrong {peer.operation} cause")
        wrong = replace(progress, final=replace(progress.final, strong=()))
        assert _both(wrong, progress.fixture) == h.Result("INVALID", "wrong final.strong")


def test_authority_entry_locations() -> None:
    for row in (_last(), _last(clear=True), _renamed(_last()), _renamed(_last(clear=True)),
                *(_w1(b) for b in _BRANCHES)):
        assert _both(row, row.fixture).verdict == "VALID"
        for key in ("debits", "grants", "pending", "obligations"):
            item = _EXTRA[key]
            assert isinstance(item, h.Debit | h.GrantState | h.PendingStore | h.Obligation)
            initial = row.fixture.initial
            if isinstance(item, h.Debit):
                graph = replace(initial, debits=(item,))
            elif isinstance(item, h.GrantState):
                graph = replace(initial, grants=(item,))
            elif isinstance(item, h.PendingStore):
                graph = replace(initial, pending=(item,))
            else:
                graph = replace(initial, obligations=(item,))
            changed = replace(row, fixture=replace(row.fixture, initial=graph))
            result = _both(changed, row.fixture)
            assert result == h.Result("INVALID", f"wrong fixture.initial.{key}[0]", item.event)

def test_debit_identity_and_consumption() -> None:
    for row in (_owing(), _open_pay(_last()), _open_pay(_last(clear=True))):
        debt, = row.final.debits
        for base in (row, _unclassified(row)):
            assert _both(base, base.fixture).verdict == "HELD"
            repeated = replace(base, final=replace(row.final, debits=(debt, debt)))
            assert _both(repeated, base.fixture) == h.Result("INVALID", "duplicate debit at final.debits[1]", debt.event)
            moved = replace(debt, event=h.Event(71))
            wrong = replace(base, final=replace(row.final, debits=(moved,)))
            assert _both(wrong, base.fixture) == h.Result("INVALID", "wrong final.debits[0].event", debt.event)

    rescue = _unclassified(_w1("rescue"))
    weak, pay = rescue.events[3:5]
    _bad(rescue, replace(pay, cause=weak.event), "wrong pay cause")
    _bad(rescue, replace(pay, arguments=(NUMBER, True)), "wrong pay arguments[1]")
    _bad(rescue, replace(weak, ownership=(h.Change("take", PAYER),)), "weak take reuses charged edge")
    _bad(rescue, replace(weak, ownership=()), "wrong weak ownership")
    # Disconnection while a real owner remains is not explained by an unknown digest.
    paid = replace(_paid_rescue(), fixture=rescue.fixture)
    assert _both(paid, paid.fixture).verdict == "HELD"
    _bad(paid, replace(pay, writes=_at(rescue, "release").writes), "wrong pay writes[0]")
    dead = _unclassified(_w1())
    call = _at(dead, "weak")
    _bad(dead, replace(call, reads=(), result=MARKER), "upgrade after unrescued payment")
    unpaid = replace(dead, events=(dead.events[0], dead.events[2]), complete=False, tick=8)
    assert _both(unpaid, dead.fixture) == h.Result("INVALID", "missing payment", dead.events[2].event)


def test_open_effect_boundaries() -> None:
    for base in (_last(), _last(clear=True)):
        row = _open_pay(base)
        removal = row.events[3]
        cut = replace(row, events=(*row.events[:3], replace(removal, phase="pending", end=None)))
        _gap(cut, cut.events[-1])
        pre = replace(cut.final, bindings=base.fixture.initial.bindings, strong=base.fixture.initial.strong, debits=())
        entering = _change(replace(cut, final=pre), replace(cut.events[-1], ownership=(), writes=(), reads=()))
        _gap(entering, entering.events[-1])
        exited = _open_join(base)
        exiting = replace(exited, events=exited.events[:-1])
        step = replace(exiting.events[-1], phase="pending", end=None, completion=None)
        _gap(_change(exiting, step), step)
        running = replace(exiting.final, live=row.final.live, resources=row.final.resources)
        _gap(_change(replace(exiting, final=running), step), step)
        late = replace(base, events=base.events[:5], complete=False, tick=4, final=replace(row.final, debits=()))
        assert _both(late, base.fixture) == h.Result("INVALID", "deferred zero", base.events[4].event)

    for branch in _BRANCHES:
        row = _w1(branch)
        join = _at(row, "join")
        i = row.events.index(join)
        for index in (i, len(row.events) - 1):
            omitted = replace(row, events=(*row.events[:index], *row.events[index + 1:]))
            if index == i:
                after = row.events[i + 1]
                expected = h.Result("INVALID", f"expected join before {after.operation}", after.event)
            else:
                expected = h.Result("INVALID", f"missing events.observe G1 PO{row.events[-1].po}")
            assert _both(omitted, row.fixture) == expected

if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
