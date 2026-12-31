"""Packet A 7a. Public shutdown lookup, ordinary snapshots and the final fence."""

import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from hashlib import sha256
from typing import Any, cast

from refmodel import histories as h
from refmodel.thread_exit import check_shutdown

MAIN, WORKER = h.Generation(1), h.Generation(2)
EXIT, GATE, HANDLE = h.Resource(1), h.Resource(2), h.Resource(3)
MODULE, FIRST, SECOND, LIST, LAST = map(h.Root, range(1, 6))
OLD = h.Binding(MODULE, "_shutdown", h.Version(0), h.Source(0), FIRST)
NEW = h.Binding(MODULE, "_shutdown", h.Version(1), h.Source(1), SECOND)
STATE = h.Owned(h.Edge(1), WORKER)
RIGHT = h.Owned(h.Edge(2), WORKER)
SOLE = h.Owned(h.Edge(3), MAIN)
AZ = "AZ-12"
POST = "post-clear"
EMPTY = "empty-tail"
MANUAL = "handler"
REFUSAL = ("no thread launch in exit handler",)
PATHS = ("direct", "helper", "saved", "alias", "raw")


def _fixture(row: str) -> h.Fixture:
    az = row == AZ
    stack = ("ordinary", "start") if az else ("ordinary",)
    resources: tuple[h.ResourceState, ...] = (h.ResourceState(EXIT, "shutdown", (False, ("pre1", "pre2"), stack, False), MAIN),)
    if az:
        resources += (h.ResourceState(GATE, "event", False, None),)
    strong = (h.Strong(SOLE, LIST, LAST),) if row == POST else ()
    initial = h.Graph((MAIN,), (OLD,), (), resources, strong, (), (), (), (), ())
    digest = ("301c68e62fd9df7d4b012680ed61c3e5403287fc6ceef91cd13864e84195bec1" if az else
              "b78ff19cd3481fb5d3a027057b4f40fdd84e6a77e986d9cac413cd4e5a54e049")
    inputs: tuple[h.Input, ...] = (h.Input("pending calls", 0), h.Input("subinterpreters", 0), h.Input("guards", 0))
    if row == EMPTY:
        digest = sha256(b"empty-tail: ordinary and no registration").hexdigest()
    if row == MANUAL:
        digest = sha256(b"D-83: direct helper saved alias raw argument invalid finalizing").hexdigest()
        inputs += (h.Input("handler error arguments", REFUSAL), h.Input("existing daemon", True),
                   h.Input("captured _thread.start_new_thread", h.Root(9)))
        initial = replace(initial, live=(MAIN, WORKER), strong=(h.Strong(STATE, h.Root(6), h.Root(7)),),
                          resources=(*resources, h.ResourceState(HANDLE, "thread", ("live", "joinable"), WORKER)))
    return h.Fixture(row, "pin" if az else "compiled", digest, () if az else (76,), (row,),
                     "x86-64", "cpython-3.15.2" if az else "manual-P", h.Epoch(1), initial, inputs)


class _Trace:
    def __init__(self, row: str) -> None:
        self.fixture = _fixture(row)
        self.events: list[h.Step] = []

    def step(self, op: str, result: h.Value = None, *, actor: h.Generation = MAIN,
             args: tuple[h.Value, ...] = (), roots: h.Roots = (), reads: tuple[h.Read, ...] = (),
             writes: tuple[h.Write, ...] = (), cause: h.Event | None = None,
             parent: h.Event | None = None, resource: h.Resource = EXIT,
             completion: str | None = None, changes: tuple[h.Change, ...] = (),
             cleanup: tuple[h.Edge, ...] = (), dependencies: tuple[h.Dependency, ...] = (),
             error: h.Error | None = None) -> h.Event:
        i = len(self.events)
        po = sum(s.generation == actor for s in self.events)
        event = h.Event(i + 1)
        self.events.append(h.Step(event, actor, self.fixture.epoch, po, po, i, i, i + 1, "return",
                                  0, op, args, roots, reads, writes, dependencies, cause, parent,
                                  resource, None, None, None, result, error, changes, cleanup, completion))
        return event

    def lookup(self, number: int, binding: h.Binding, label: str) -> h.Event:
        read = h.Read(MODULE, "_shutdown", binding.version, binding.source, binding.value, "visible")
        lookup = self.step(f"lookup{number}", binding.value, args=(number,), roots=(MODULE,), reads=(read,))
        return self.step(f"shutdown{number}", False, args=(binding.value, label), cause=lookup)

    def hooks(self, body: h.Event) -> None:
        self.step("pre2", True, parent=body)
        self.step("pre1", True, parent=body)
        self.step("main-done", parent=body, completion="synthetic")
        self.step("native1", (), parent=body, args=(1,))

    def join(self, leaving: h.Event, parent: h.Event) -> None:
        clean = self.step("cleanup", actor=WORKER, cause=leaving, resource=HANDLE,
                          cleanup=(STATE.edge,), changes=(h.Change("reclaim", STATE),))
        exited = self.step("exit", actor=WORKER, cause=clean, completion="actual", resource=HANDLE)
        self.step("join", parent=parent, cause=exited, resource=HANDLE, completion="actual",
                  changes=(h.Change("join", RIGHT),), dependencies=(h.Dependency("cleanup", clean),))

    def finish(self, binding: h.Binding, *extra: h.ResourceState) -> h.History:
        fence = self.step("fence")
        if self.fixture.name == MANUAL:
            error = h.Error(h.Owned(h.Edge(17), MAIN), "final-start", "PythonFinalizationError",
                            ("can't create new thread at interpreter shutdown",), None, (), False)
            denied = self.step("final-start", cause=fence, error=error)
            self.step("catch-final", "PythonFinalizationError", cause=denied,
                      changes=(h.Change("drop", error.exception),))
        final = h.Graph((MAIN,), (binding,), (), (
            h.ResourceState(EXIT, "shutdown", (True, (), (), True), MAIN), *extra,
        ), (), (), (), (), (), ())
        return h.History(self.fixture, tuple(self.events), final, (), (), True, len(self.events))


def _az12() -> h.History:
    """Ordered AZ 12 prints, plus a chosen schedule where native2 selects G2."""
    t = _Trace(AZ)
    t.hooks(t.lookup(1, OLD, "shutdown1"))
    snapshot = t.step("snapshot1", ("start", "ordinary"), args=(1,))
    start = t.step("start", parent=snapshot)
    launch = t.step("launch", args=(False,), resource=HANDLE, parent=start,
                    changes=(h.Change("take", STATE), h.Change("take", RIGHT)))
    entry = t.step("entry", actor=WORKER, cause=launch, resource=HANDLE)
    started = t.step("started", actor=WORKER, cause=entry, resource=HANDLE)
    t.step("late", (False, False), parent=start, cause=started)
    t.step("ordinary", True, parent=snapshot)
    t.step("clear1", (), args=(1,), cause=snapshot)
    second = t.lookup(2, OLD, "shutdown2")
    gate = t.step("gate", True, parent=second, resource=GATE)
    native = t.step("native2", ("worker",), args=(2,), parent=second)
    wait = t.step("wait", True, actor=WORKER, cause=gate, resource=GATE)
    reg = t.step("register", actor=WORKER, args=("later",), cause=wait, parent=entry)
    released = t.step("released", False, actor=WORKER, cause=reg)
    t.join(released, native)
    later = t.step("snapshot2", ("later",), args=(2,))
    t.step("later", False, parent=later, cause=reg)
    t.step("clear2", (), args=(2,), cause=later)
    return t.finish(OLD, h.ResourceState(GATE, "event", True, None),
                    h.ResourceState(HANDLE, "thread", ("exited", "joined"), WORKER))


def _post_clear() -> h.History:
    """again.py drops the last Last at clear. No thread is started."""
    t = _Trace(POST)
    body = t.lookup(1, OLD, "first lookup")
    t.step("replace", parent=body, roots=(MODULE,), writes=(h.Write(OLD.version, NEW, "store"),))
    t.hooks(body)
    snapshot = t.step("snapshot1", ("ordinary",), args=(1,))
    t.step("ordinary", True, parent=snapshot)
    clear = t.step("clear1", (), args=(1, 1), roots=(LIST,), cause=snapshot,
                   changes=(h.Change("remove", SOLE), h.Change("pay", SOLE)))
    destructor = t.step("destructor", True, parent=clear, cause=clear)
    reg = t.step("register", args=("later",), parent=destructor, cause=destructor)
    second = t.lookup(2, NEW, "second lookup")
    t.step("native2", (), args=(2,), parent=second)
    later = t.step("snapshot2", ("later",), args=(2,))
    t.step("later", True, parent=later, cause=reg)
    t.step("clear2", (), args=(2,), cause=later)
    return t.finish(NEW)


def _at(x: h.History, op: str) -> h.Step:
    return next(s for s in x.events if s.operation == op)


def _edit(x: h.History, op: str, **fields: Any) -> h.History:
    return replace(x, events=tuple(replace(s, **fields) if s.operation == op else s for s in x.events))


def test_shutdown_looks_up_replacement() -> None:
    assert _both(_az12(), _fixture(AZ)).verdict == "VALID"
    x = _post_clear()
    assert _both(x, _fixture(POST)).verdict == "VALID"
    stale = _edit(x, "lookup2", result=FIRST)
    event = _at(x, "lookup2").event
    result = _both(stale, _fixture(POST))
    assert result == h.Result("INVALID", "stale lookup2 selection", event), (
        f"expected INVALID stale lookup2 selection at E{event.value}, got {result.verdict}")


def _single(row: str = EMPTY, *, inside: bool = False) -> h.History:
    t = _Trace(row)
    t.hooks(t.lookup(1, OLD, "first lookup"))
    snapshot = t.step("snapshot1", ("ordinary",), args=(1,))
    handler = t.step("ordinary", True, parent=snapshot)
    if inside:
        t.step("register-in-handler", args=("later",), parent=handler, cause=handler)
    if row == MANUAL:
        t.step("construct", h.Root(8), parent=handler)
        t.step("save", h.Root(10), args=(h.Root(8),), parent=handler)
        leaving = t.step("leaving", actor=WORKER, resource=HANDLE)
        t.join(leaving, handler)
        for i, path in enumerate((*PATHS, "argument", "invalid")):
            owned = h.Owned(h.Edge(10 + i), MAIN)
            if path == "argument":
                error = h.Error(owned, "evaluate-argument", "ValueError", ("argument",), None, (), False)
                failed = t.step("evaluate-argument", parent=handler, error=error)
            else:
                target: h.Value = {"saved": h.Root(10), "alias": h.Root(9), "invalid": None,
                                   "raw": "_thread.start_new_thread"}.get(path, h.Root(8))
                evaluated = t.step("evaluate-" + path, target, parent=handler)
                parent = t.step("helper", parent=handler, cause=evaluated) if path == "helper" else handler
                if path == "invalid":
                    error = h.Error(owned, "validate-invalid", "TypeError",
                                    ("first arg must be callable",), None, (), False)
                    failed = t.step("validate-invalid", args=(None, ()), cause=evaluated,
                                    parent=parent, error=error)
                else:
                    valid = t.step("validate-" + path, True, parent=parent, cause=evaluated, args=(target,))
                    error = h.Error(owned, "start-" + path, "RuntimeError", REFUSAL, None, (), False)
                    failed = t.step("start-" + path, parent=parent, cause=valid, error=error)
            t.step("catch-" + path, error.type_name, parent=handler, cause=failed,
                   changes=(h.Change("drop", owned),))
    t.step("clear1", (), args=(1,), cause=snapshot)
    if row == MANUAL:
        return t.finish(OLD, h.ResourceState(HANDLE, "thread", ("exited", "joined"), WORKER))
    return t.finish(OLD)


def _both(x: h.History, f: h.Fixture) -> h.Result:
    direct = check_shutdown(x, f)
    d = h.decode_history(h.encode_history(x), f)
    if d.history is None:
        assert d.verdict == "INVALID" and direct.verdict == d.verdict
        assert d.event == direct.event and d.reason and direct.reason
        return direct
    assert (d.verdict, d.reason) == ("HELD", f"unclassified fixture {f.name}")
    assert h._same(d.history, x)
    assert d.obligations == (
        *(h.Obligation(s.phase, s.generation, s.event) for s in x.events if s.end is None),
        *(h.Obligation("debit", b.payer, b.event) for b in x.final.debits),
        *(h.Obligation("publication", p.owner, p.event) for p in x.final.pending),
        *(h.Obligation("grant", g.owner, g.event) for g in x.final.grants if g.phase == "committed"),
        *x.final.obligations,
    )
    replay = check_shutdown(d.history, f)
    assert replay == direct
    if direct.verdict == "VALID":
        assert direct.history == x and not direct.obligations
        assert check_shutdown(x, f) == direct
    return direct


def _reject(x: h.History, op: str, reason: str) -> None:
    result = _both(x, _fixture(x.fixture.name))
    event = next(s.event for s in reversed(x.events) if s.operation == op)
    assert result == h.Result("INVALID", reason, event)


def _insert(x: h.History, after: str, op: str, actor: h.Generation = MAIN) -> h.History:
    prior = _at(x, after)
    index = x.events.index(prior) + 1
    po = sum(s.generation == actor for s in x.events[:index])
    step = h.Step(h.Event(100), actor, x.fixture.epoch, po, po, 99, prior.start + 1, prior.start + 1,
                  "return", 0, op, (), (), (), (), (), prior.event, None, HANDLE, None, None, None,
                  None, None, (), (), None)
    if op == "launch":
        phantom = h.Generation(3)
        step = replace(step, callback=prior.callback, arguments=(False,), resource=h.Resource(4),
                       ownership=(h.Change("take", h.Owned(h.Edge(30), phantom)),
                                  h.Change("take", h.Owned(h.Edge(31), phantom))))
    tail = tuple(replace(s, po=s.po + 1, sequence=s.sequence + 1) if s.generation == actor else s
                 for s in x.events[index:])
    return replace(x, events=(*x.events[:index], step, *tail))


def test_empty_tail() -> None:
    x = _single()
    assert _both(x, _fixture(EMPTY)).verdict == "VALID"
    _reject(_edit(x, "native1", result=("worker",)), "native1", "wrong native1 result")
    _reject(_insert(x, "fence", "entry", WORKER), "entry", "entry beyond fence")
    inside = _single(inside=True)
    held = _both(inside, _fixture(EMPTY))
    assert held == h.Result("HELD", "unclassified register-in-handler at G1 po 8",
                            _at(inside, "register-in-handler").event, history=inside)
    _reject(_edit(inside, "clear1", result=("later",)), "clear1", "wrong clear1 result")
    # No classification of registration can make a missing mandatory fence valid.
    no_fence = replace(inside, events=inside.events[:-1], final=replace(inside.final, resources=(
        h.ResourceState(EXIT, "shutdown", (True, (), (), False), MAIN),)))
    assert _both(no_fence, _fixture(EMPTY)) == h.Result("INVALID", "missing fence at G1 po 10")


def test_model_handler_refusal() -> None:
    x = _single(MANUAL)
    assert _both(x, _fixture(MANUAL)).verdict == "VALID"
    for path in PATHS:
        op = "start-" + path
        error = _at(x, op).error
        assert error is not None
        for key, wrong in (
            ("type_name", replace(error, type_name="PythonFinalizationError")),
            ("site", replace(error, site="argument")), ("arguments", replace(error, arguments=())),
            ("exception", replace(error, exception=STATE)), ("context", replace(error, context=h.Edge(7))),
            ("chain", replace(error, chain=(h.Edge(8),))), ("suppress_context", replace(error, suppress_context=True)),
        ):
            _reject(_edit(x, op, error=wrong), op, f"wrong {op} error.{key}")
        # A subsequent catch of exactly the stipulated error does not excuse a launch.
        _reject(_insert(x, "validate-" + path, "launch"), "launch", f"expected {op} before launch")
    for action in ("entry", "event-set", "phantom-join", "register"):
        _reject(_insert(x, "start-direct", action, h.Generation(3)), action,
                f"expected catch-direct before {action}")
    for op in ("evaluate-argument", "validate-invalid", "final-start"):
        error = _at(x, op).error
        assert error is not None
        _reject(_edit(x, op, error=replace(error, type_name="RuntimeError")), op, f"wrong {op} error.type_name")
    _reject(_edit(x, "join", error=_at(x, "start-direct").error), "join", "wrong join error")
    _reject(_edit(x, "construct", result=False), "construct", "wrong construct result")


def test_pin_az12() -> None:
    x = _az12()
    assert _both(x, _fixture(AZ)).verdict == "VALID"
    observed = ("shutdown1", "pre2", "pre1", "late", "ordinary", "shutdown2", "released", "later")
    assert tuple((s.operation, s.result) for s in x.events if s.operation in observed) == (
        ("shutdown1", False), ("pre2", True), ("pre1", True), ("late", (False, False)),
        ("ordinary", True), ("shutdown2", False), ("released", False), ("later", False))
    assert _at(x, "lookup1").result == _at(x, "lookup2").result == FIRST
    for op, value in (("late", (False, True)), ("late", (0, False)), ("released", True),
                      ("snapshot1", ("ordinary", "start")), ("later", True), ("native2", ())):
        _reject(_edit(x, op, result=value), op, f"wrong {op} result")
    for op, cause in (("join", "gate"), ("join", "main-done"), ("released", "wait"),
                      ("exit", "released"), ("later", "started")):
        _reject(_edit(x, op, cause=_at(x, cause).event), op, f"wrong {op} cause")
    for op, field, wrong in (
        ("join", "completion", "synthetic"), ("join", "dependencies", ()),
        ("join", "ownership", ()), ("join", "ownership", (h.Change("detach", RIGHT),)),
        ("exit", "completion", "synthetic"), ("cleanup", "cleanup", ()),
        ("cleanup", "generation", MAIN), ("launch", "arguments", (True,)),
        ("register", "callback", _at(x, "ordinary").event),
    ):
        _reject(_edit(x, op, **{field: wrong}), op, f"wrong {op} {field}")
    _reject(_edit(x, "fence", ownership=(h.Change("detach", RIGHT),)), "fence",
            "second native consumption at fence")
    _reject(_insert(x, "shutdown2", "pre2"), "pre2", "duplicate pre2")  # second occurrence


def test_pin_post_clear() -> None:
    x = _post_clear()
    assert _both(x, _fixture(POST)).verdict == "VALID"
    observed: list[str] = []
    for step in x.events:
        if step.operation.startswith("shutdown"):
            label = step.arguments[1]
            assert isinstance(label, str) and step.result is False
            observed.append(f"{label} {step.result}")
        elif step.operation in ("pre1", "pre2", "destructor", "ordinary", "later"):
            observed.append("clear" if step.operation == "destructor" else step.operation)
    assert observed == [
        "first lookup False", "pre2", "pre1", "ordinary", "clear", "second lookup False", "later"]
    _reject(_edit(x, "register", callback=_at(x, "ordinary").event), "register", "wrong register callback")
    _reject(_edit(x, "register", cause=_at(x, "ordinary").event), "register", "wrong register cause")
    _reject(_edit(x, "clear1", ownership=(h.Change("remove", SOLE),)), "clear1", "wrong clear1 ownership")
    _reject(_edit(x, "destructor", callback=_at(x, "ordinary").event), "destructor", "wrong destructor callback")
    _reject(_edit(x, "lookup2", reads=_at(x, "lookup1").reads), "lookup2", "wrong lookup2 reads")
    _reject(_edit(x, "shutdown2", arguments=(FIRST, "first lookup")), "shutdown2",
            "wrong shutdown2 arguments")
    _reject(_edit(x, "snapshot2", result=()), "snapshot2", "wrong snapshot2 result")
    _reject(_insert(x, "shutdown2", "main-done"), "main-done", "duplicate main-done")


def _second_cut(x: h.History, *, opened: bool = False) -> h.History:
    lookup = _at(x, "lookup2")
    az = x.fixture.name == AZ
    stack = () if az else ("later",)
    state = h.ResourceState(EXIT, "shutdown", (True, (), stack, False), MAIN)
    graph = replace(x.final, resources=(state,))
    if az:
        graph = replace(graph, live=(MAIN, WORKER), strong=(h.Strong(STATE, h.Root(6), h.Root(7)),),
                        resources=(state, h.ResourceState(GATE, "event", False, None),
                                   h.ResourceState(HANDLE, "thread", ("live", "joinable"), WORKER)))
    events = x.events[:x.events.index(lookup)]
    if opened:
        events += (replace(lookup, phase="pending", end=None),)
    return replace(x, events=events, tick=lookup.start, complete=False, final=graph)


def test_second_pass_is_owed() -> None:
    for x in (_az12(), _post_clear()):
        f = _fixture(x.fixture.name)
        partial = _second_cut(x)
        reason = f"missing lookup2 at G1 po {_at(x, 'lookup2').po}"
        assert _both(partial, f) == h.Result("HELD", reason, history=partial)
        for final in (partial.final, x.final):
            skipped = replace(partial, complete=True, final=final)
            assert _both(skipped, f) == h.Result("INVALID", reason)
        premature = _insert(partial, partial.events[-1].operation, "fence")
        _reject(premature, "fence", "expected lookup2 before fence")


def test_open_lookup() -> None:
    for x in (_post_clear(), _az12()):
        f = _fixture(x.fixture.name)
        opened = _second_cut(x, opened=True)
        s = opened.events[-1]
        debt = h.Obligation("pending", MAIN, s.event)
        for prefix in (opened, _edit(opened, "lookup2", result=None, reads=())):
            expected = h.Result("HELD", f"missing lookup2.end at G1 po {s.po}", s.event, history=prefix)
            assert _both(prefix, f) == expected
        wrong = FIRST if x.fixture.name == POST else SECOND
        _reject(_edit(opened, "lookup2", result=wrong), "lookup2", "stale lookup2 selection")
        _reject(_edit(opened, "lookup2", callback=h.Event(1)), "lookup2", "wrong lookup2 callback")
        _reject(_edit(opened, "lookup2", arguments=(1,)), "lookup2", "wrong lookup2 arguments")
        for copies in (1, 2):
            repeated = replace(opened, final=replace(opened.final, obligations=(debt,) * copies))
            _reject(repeated, "lookup2", "duplicate obligation at final.obligations[0]")
        _reject(replace(opened, complete=True), "lookup2",
                f"unfinished pending at events[{len(opened.events) - 1}].end")
        bad_graph = replace(opened.final, live=())
        assert _both(replace(opened, final=bad_graph), f) == h.Result("INVALID", "wrong final graph at final.live")


def _pending(x: h.History, op: str) -> h.History:
    return _edit(replace(x, complete=False), op, end=None, phase="pending")


def _expect(x: h.History, reason: str, step: h.Step | None = None, *, held: bool = False) -> None:
    f = _fixture(x.fixture.name)
    if x.fixture.digest == "?":
        f = replace(f, digest="?")
    got = _both(x, f)
    event = step.event if step else None
    expected = h.Result("HELD", reason, event, history=x) if held else h.Result("INVALID", reason, event)
    assert got == expected, (
        f"expected {expected.verdict} {reason} at {event}, got {got.verdict} {got.reason} at {got.event}")


def _awaiting(x: h.History, op: str) -> None:
    s = _at(x, op)
    _expect(x, f"missing {op}.end at G{s.generation.value} po {s.po}", s, held=True)


def _stack(x: h.History, *callbacks: str, fenced: bool = False) -> h.History:
    state = h.ResourceState(EXIT, "shutdown", (True, (), callbacks, fenced), MAIN)
    return replace(x, final=replace(x.final, resources=(state, *x.final.resources[1:])))


def _through_wait() -> h.History:
    x = _az12()
    graph = _second_cut(x).final
    main, gate, worker = graph.resources
    graph = replace(graph, resources=(main, replace(gate, state=True), worker))
    return replace(x, events=x.events[:19], tick=19, complete=False, final=graph)


def test_pending_register() -> None:
    post = _second_cut(_post_clear())
    wait = _through_wait()
    worker = replace(wait, events=(*wait.events, _at(_az12(), "register")), tick=20)
    for cut in (post, worker):
        x = _pending(cut, "register")
        _awaiting(_stack(x), "register")
        after = _stack(x, "later")
        _awaiting(after, "register")
        _expect(_stack(x, "ordinary"), "wrong final graph at final.resources[0].state[2][0]")
        # The "later" entry is feasible. An unrelated extra edge is not.
        bad = replace(after.final, strong=(*after.final.strong, h.Strong(SOLE, LIST, LAST)))
        _expect(replace(after, final=bad), f"wrong final graph at final.strong[{len(after.final.strong)}]")
        _reject(_edit(x, "register", cause=h.Event(1)), "register", "wrong register cause")
        _reject(_edit(x, "register", callback=h.Event(1)), "register", "wrong register callback")


def test_pending_fence() -> None:
    for x in (_az12(), _post_clear(), _single(), _single(MANUAL)):
        last = x.events[-1]
        _awaiting(_pending(x, last.operation), last.operation)
        i = x.events.index(_at(x, "fence"))
        fence = _pending(replace(x, events=x.events[:i + 1]), "fence")
        _awaiting(_stack(fence), "fence")
        _awaiting(fence, "fence")
        _expect(_stack(fence, "later", fenced=True), "wrong final graph at final.resources[0].state[2][0]")
        _reject(_edit(fence, "fence", result=True), "fence", "wrong fence result")
        _expect(_stack(replace(fence, events=x.events[:i + 1])), "wrong final graph at final.resources[0].state[3]")


def test_pending_peer() -> None:
    wait = _through_wait()
    _expect(wait, "missing register at G2 po 3", held=True)
    x = _pending(wait, "native2")
    _awaiting(x, "native2")
    _reject(_edit(x, "native2", result=()), "native2", "wrong native2 result")
    _reject(_edit(x, "wait", cause=h.Event(1)), "wait", "wrong wait cause")
    _reject(_pending(wait, "gate"), "gate", "unfinished gate")
    # The worker may also be waiting for a response. Both steps count once.
    two = _pending(x, "wait")
    _awaiting(two, "native2")
    s = _at(two, "wait")
    copy = h.Obligation(s.phase, s.generation, s.event)
    _expect(replace(two, final=replace(two.final, obligations=(copy,))),
            "duplicate obligation at final.obligations[0]", s)
    advanced = replace(two, events=(*two.events, _at(_az12(), "register")), tick=20)
    _reject(_stack(advanced, "later"), "wait", "unfinished wait")


def test_pending_exit_and_join() -> None:
    # Exit and a joining peer can both be open. The observed cause requires
    # actual exit, and consumption fixes the join state even without a return.
    for full in (_az12(), _single(MANUAL)):
        graphs = [full.fixture.initial]
        _simulate(full, graphs)
        i = full.events.index(_at(full, "exit"))
        clean, exited, joined = graphs[i:i + 3]
        cut = replace(full, events=full.events[:i + 2], final=joined)
        both = _pending(_pending(cut, "exit"), "join")
        _awaiting(both, "exit")
        _expect(replace(both, final=exited), "wrong final graph at final.resources["
                f"{len(exited.resources) - 1}].state[1]")
        observing = _edit(_edit(both, "exit", completion=None), "join", completion=None, ownership=())
        _awaiting(replace(observing, final=exited), "exit")
        _expect(replace(observing, final=clean), "wrong final graph at final.live[1]")
        waiting = _edit(observing, "join", cause=None, dependencies=())
        _awaiting(replace(waiting, final=clean), "exit")
        _awaiting(replace(waiting, final=exited), "exit")
        _awaiting(_pending(full, "exit"), "exit")
        missing_cause = _edit(_pending(full, "exit"), "exit", cause=None)
        _awaiting(missing_cause, "exit")
        _awaiting(_unsigned(missing_cause), "exit")


def test_opaque_before_fence() -> None:
    for full in (_az12(), _post_clear(), _single()):
        fence = _at(full, "fence")
        extra = replace(fence, event=h.Event(90), invocation=71, operation="unknown",
                        start=full.tick, end=None, phase="pending")
        x = _stack(replace(full, complete=False, events=(*full.events[:-1], extra)))
        _awaiting(x, "unknown")
        _expect(replace(x, final=full.final), "wrong final graph at final.resources[0].state[3]")
        for op in ("entry", "launch"):
            duplicate = full.fixture.name == AZ
            _expect(_edit(x, "unknown", operation=op),
                    f"duplicate {op}" if duplicate else f"expected fence before {op}", extra)
            _reject(_insert(full, "fence", op, WORKER if op == "entry" else MAIN), op,
                    f"duplicate {op}" if duplicate else f"{op} beyond fence")


def _unsigned(x: h.History) -> h.History:
    return replace(x, fixture=replace(x.fixture, digest="?"))


def test_unsigned_slots_and_bounds() -> None:
    for base in (_az12(), _post_clear(), _single(), _single(MANUAL)):
        x = _unsigned(base)
        _expect(x, "unclassified fixture.digest", held=True)
        first, second = x.events[:2]
        _expect(_edit(x, "shutdown1", cause=second.event), "wrong shutdown1 cause", second)
        _expect(_edit(x, "shutdown1", invocation=first.invocation), "duplicate shutdown1 invocation", second)
        for key in ("sequence", "po"):
            _expect(_edit(x, "shutdown1", **{key: 0}), f"wrong shutdown1 {key}", second)
        _expect(_edit(x, "shutdown1", sequence=0, po=0), "wrong shutdown1 sequence", second)
        repeated = replace(x.events[-1], event=h.Event(-82), invocation=-82)
        _expect(replace(x, events=(*x.events, repeated)), f"wrong {repeated.operation} sequence", repeated)
        sub = _edit(x, "lookup1", substep=1)
        shared = _edit(sub, "shutdown1", invocation=first.invocation, substep=2)
        _expect(shared, "unclassified fixture.digest", held=True)
        _expect(_edit(shared, "shutdown1", substep=1), "duplicate shutdown1 substep", second)
        _expect(_edit(x, "shutdown1", start=0, end=0), "wrong shutdown1 interval", second)
        _expect(_edit(x, "lookup1", cause=second.event), "wrong lookup1 cause", first)
        _expect(_pending(x, "lookup1"), "unfinished lookup1", first)
    # Numeric size and sign do not encode invocation or event order.
    big = 10**5000
    opened = _unsigned(_second_cut(_post_clear(), opened=True))
    changed = _edit(opened, "lookup2", invocation=-big, event=h.Event(-big), po=big, sequence=big)
    _expect(changed, f"missing lookup2.end at G1 po {h._number(big)}", changed.events[-1], held=True)


def test_unsigned_selection_and_completion() -> None:
    for full, stale in ((_az12(), SECOND), (_post_clear(), FIRST)):
        opened = _unsigned(_second_cut(full, opened=True))
        lookup = opened.events[-1]
        _awaiting(opened, "lookup2")
        _expect(_edit(opened, "lookup2", result=stale), "stale lookup2 selection", lookup)
        _expect(_edit(opened, "lookup2", result=stale, reads=()), "stale lookup2 selection", lookup)
        _expect(_edit(_unsigned(full), "lookup2", result=None), "stale lookup2 selection", lookup)
        _expect(_edit(_unsigned(full), "shutdown2", arguments=(stale, "wrong")), "wrong shutdown2 arguments",
                _at(full, "shutdown2"))
        extra = replace(full.events[-1], operation="unknown", event=h.Event(90), invocation=71,
                        po=80, sequence=80, phase="pending", start=full.tick, end=None)
        for cut in (opened, _second_cut(full, opened=True)):
            _expect(replace(cut, events=(*cut.events, extra)), "wrong unknown interval", extra)
    x = _unsigned(_az12())
    join = _at(x, "join")
    _expect(x, "unclassified fixture.digest", held=True)
    for op in ("gate", "main-done", "join"):
        _expect(_edit(x, "join", cause=_at(x, op).event), "wrong join cause", join)
    _expect(_edit(x, "join", completion="synthetic"), "wrong join completion", join)
    _expect(_edit(x, "join", cause=None), "wrong join cause", join)
    _expect(_edit(x, "join", ownership=(h.Change("join", replace(RIGHT, generation=MAIN)),)),
            "wrong join ownership", join)
    _expect(_edit(x, "join", dependencies=(h.Dependency("cleanup", _at(x, "gate").event),)),
            "wrong join dependencies", join)
    _expect(_edit(x, "fence", ownership=(h.Change("detach", RIGHT),)),
            "second native consumption at fence", _at(x, "fence"))
    overlap = _edit(x, "join", start=_at(x, "native2").end)
    _expect(overlap, "unclassified fixture.digest", held=True)
    _expect(_edit(overlap, "join", end=_at(x, "native2").end), "wrong join interval", join)


def test_unsigned_debit() -> None:
    x = _unsigned(_post_clear())
    s = x.events[0]
    debit = h.Debit(67, SOLE.edge, MODULE, NEW.version, FIRST, s.generation, s.event, x.tick)
    partial = replace(x, complete=False, final=replace(x.final, debits=(debit,)))
    _expect(partial, "unclassified fixture.digest", held=True)
    _expect(replace(partial, final=replace(x.final, debits=(debit, debit))),
            "duplicate debit at final.debits[1]", s)
    for action, reason in (("pay", "duplicate payment"), ("detach", "second native consumption")):
        _expect(_edit(x, "lookup1", ownership=(h.Change(action, SOLE),) * 2), f"{reason} at lookup1", s)


def test_names_and_intervals() -> None:
    x = _az12()
    f = _fixture(AZ)
    huge = 10**5000
    for n in (-17, huge, -huge):
        renamed = {s.event: h.Event(n + s.event.value) for s in x.events}
        events = tuple(replace(s, event=renamed[s.event], invocation=n - s.po,
                               callback=renamed[s.callback] if s.callback else None,
                               cause=renamed[s.cause] if s.cause else None,
                               dependencies=tuple(replace(d, event=renamed[d.event]) for d in s.dependencies))
                       for s in x.events)
        changed = replace(x, events=events)
        assert _both(changed, f).verdict == "VALID"
        _awaiting(_pending(changed, "fence"), "fence")
        _reject(_edit(changed, "gate", invocation=n), "gate", "duplicate gate invocation")
        bad = _edit(changed, "join", cause=_at(changed, "gate").event)
        _reject(bad, "join", "wrong join cause")
    # Native selection precedes worker completion. A join can overlap worker cleanup.
    overlap = _edit(x, "join", start=_at(x, "native2").end)
    assert _both(overlap, f).verdict == "VALID"
    _awaiting(_pending(overlap, "fence"), "fence")
    _reject(_edit(overlap, "join", end=_at(x, "native2").end), "join", "wrong join interval")
    _reject(_edit(x, "native1", start=0), "native1", "wrong native1 interval")
    _reject(replace(x, tick=x.tick - 1), "fence", "wrong fence interval")


def test_fixture_authority() -> None:
    x = _post_clear()
    f = _fixture(POST)
    for field, value in (("name", "unknown"), ("digest", "unknown"), ("mode", "pin"),
                         ("allowed", ()), ("branches", (AZ,)), ("target", "arm"),
                         ("variant", "cpython-3.15.2"), ("epoch", h.Epoch(-1)),
                         ("initial", replace(f.initial, strong=())),
                         ("inputs", (h.Input("pending calls", False), *f.inputs[1:]))):
        data: dict[str, Any] = {field: value}
        other = replace(f, **data)
        submitted = replace(x, fixture=other)
        mismatch = _both(submitted, f)
        assert mismatch.verdict == "INVALID"
        assert mismatch.reason.startswith(f"fixture mismatch at fixture.{field}")
        consistent = replace(submitted, events=tuple(replace(s, epoch=other.epoch) for s in x.events))
        held = _both(consistent, other)
        assert held == h.Result("HELD", f"unclassified fixture.{field}", history=consistent)

    wire = h.encode_history(x)
    assert isinstance(wire["fixture"], dict)
    wire["fixture"]["digest"] = "stray"
    assert h.decode_history(wire, f) == h.Result("INVALID", "fixture mismatch at fixture.digest")


def test_wire_gaps() -> None:
    x = _post_clear()
    f = _fixture(POST)
    for field in ("result", "callback", "reads", "arguments", "completion"):
        raw = h.encode_history(x)
        events = raw["events"]
        assert isinstance(events, tuple)
        lookup = cast(dict[str, object], events[12])
        assert isinstance(lookup, dict)
        del lookup[field]
        missing = h.decode_history(raw, f)
        assert missing == h.Result("HELD", f"missing events[12].{field}", h.Event(13))
        lookup[field] = h.MISSING
        assert h.decode_history(raw, f) == missing
        # A supplied contradictory result wins over the omission.
        manual = _single(MANUAL)
        steps = h.encode_history(manual)["events"]
        assert isinstance(steps, tuple)
        refusal = steps[manual.events.index(_at(manual, "start-direct"))]
        assert isinstance(refusal, dict) and isinstance(events[0], dict)
        events[0]["error"] = refusal["error"]
        del lookup[field]
        bad = h.decode_history(raw, f)
        assert bad == h.Result("INVALID", "both result and error at events[0].result", h.Event(1))
        lookup[field] = h.MISSING
        assert h.decode_history(raw, f) == bad
    _reject(_edit(x, "lookup2", result=None), "lookup2", "stale lookup2 selection")


def test_boundary_before_hold() -> None:
    x = _az12()
    huge = 10**5000
    source = h.Source(huge)
    error = h.Error(STATE, "where", "ValueError", (), None, (), False)
    first, gate = _at(x, "lookup1"), _at(x, "gate")
    gate_path = f"events[{x.events.index(gate)}]"
    lookup_path = f"events[{x.events.index(_at(x, 'lookup2'))}]"
    for authority in (_fixture(AZ), replace(_fixture(AZ), digest="unknown")):
        base = replace(x, fixture=authority)

        def invalid(mutant: h.History, reason: str, event: h.Event, f: h.Fixture = authority) -> None:
            assert _both(mutant, f) == h.Result("INVALID", reason, event)

        invalid(_edit(base, "lookup1", error=error), "both result and error at events[0].result", first.event)
        for wait, field in ((h.Wait(WORKER, EXIT, 1, None), "generation"),
                            (h.Wait(MAIN, GATE, 1, None), "resource")):
            invalid(_edit(base, "lookup1", wait=wait), f"wrong wait {field} at events[0].wait.{field}", first.event)
        invalid(_edit(base, "lookup1", reads=(replace(first.reads[0], source=source),)),
                f"fabricated source S{h._number(huge)}", first.event)
        invalid(_edit(base, "lookup1", reads=(replace(first.reads[0], value=SECOND),)),
                "source S0 disagrees with value at events[0].reads[0].value", first.event)
        invalid(_edit(base, "gate", writes=(h.Write(OLD.version, OLD, "store"),)),
                "duplicate source S0", gate.event)
        invalid(_edit(base, "gate", invocation=first.invocation), "duplicate gate invocation", gate.event)
        invalid(_edit(base, "gate", event=first.event), f"duplicate event at {gate_path}.event", first.event)
        invalid(_edit(base, "gate", end=None), f"unfinished return at {gate_path}.end", gate.event)
        invalid(_edit(base, "gate", end=0), f"reversed interval at {gate_path}.end", gate.event)
        invalid(_edit(base, "gate", epoch=h.Epoch(2)), f"wrong epoch at {gate_path}.epoch", gate.event)
        invalid(_edit(base, "fence", ownership=(h.Change("join", RIGHT),)),
                "second native consumption at fence", _at(base, "fence").event)
        debit = h.Debit(huge, STATE.edge, MODULE, OLD.version, FIRST, MAIN, first.event, x.tick)
        pending = h.PendingStore(first.event, MAIN, NEW)
        grant = h.GrantState(h.Grant(1), EXIT, MAIN, first.event, "committed")
        for graph, phase, path in (
            (replace(x.final, pending=(pending,)), "publication", "pending[0]"),
            (replace(x.final, grants=(grant,)), "grant", "grants[0].phase"),
            (replace(x.final, debits=(debit,)), "debit", "debits[0]"),
        ):
            invalid(replace(base, final=graph), f"unfinished {phase} at final.{path}", first.event)
            partial = replace(base, complete=False, final=graph)
            if authority.digest == "unknown":
                assert _both(partial, authority).verdict == "HELD"
            double = replace(graph, obligations=(h.Obligation(phase, MAIN, first.event),))
            invalid(replace(partial, final=double), "duplicate obligation at final.obligations[0]", first.event)
        invalid(replace(base, complete=False, tick=x.tick + 1, final=replace(x.final, debits=(debit,))),
                f"overdue debit {h._number(huge)}", first.event)
        opened = _second_cut(base, opened=True)
        s = opened.events[-1]
        duplicate = replace(opened.final, obligations=(h.Obligation(s.phase, MAIN, s.event),))
        invalid(replace(opened, final=duplicate), "duplicate obligation at final.obligations[0]", s.event)
        invalid(_edit(opened, "lookup2", error=error), f"both result and error at {lookup_path}.result", s.event)


def test_depth_has_a_location() -> None:
    x = _post_clear()
    f = _fixture(POST)
    value: h.Value = True
    for _ in range(sys.getrecursionlimit()):
        value = (value,)
    # Construct and encode successfully, then restore the normal limit before judgment.
    limit = sys.getrecursionlimit()
    try:
        sys.setrecursionlimit(limit * 5)
        deep = _edit(x, "lookup2", result=value)
        raw = h.encode_history(deep)
    finally:
        sys.setrecursionlimit(limit)
    for verdict in (check_shutdown(deep, f), h.decode_history(raw, f)):
        assert verdict.verdict == "INVALID" and verdict.event == h.Event(13)
        assert verdict.reason.startswith("invalid events[12].result")


_BIG = 10**5000
_WAIT = h.Wait(MAIN, EXIT, 1, None)
_EXTRA: dict[str, object] = {
    "allowed": 99, "branches": "other", "inputs": h.Input("extra", True),
    "live": WORKER, "aliases": h.Alias(LIST, ("other",)), "bindings": NEW,
    "resources": h.ResourceState(EXIT, "extra", (), None),
    "strong": h.Strong(SOLE, LIST, LAST), "weak": h.Weak(h.Edge(4), LAST, "live", MAIN),
    "debits": h.Debit(1, SOLE.edge, LIST, OLD.version, LAST, MAIN, h.Event(1), 100),
    "grants": h.GrantState(h.Grant(1), GATE, MAIN, h.Event(1), "committed"),
    "pending": h.PendingStore(h.Event(1), MAIN, NEW),
    "obligations": h.Obligation("pending", MAIN, h.Event(1)),
    "arguments": 1, "roots": LIST,
    "reads": h.Read(MODULE, "_shutdown", OLD.version, OLD.source, FIRST, "visible"),
    "writes": h.Write(OLD.version, NEW, "store"),
    "dependencies": h.Dependency("cleanup", h.Event(1)),
    "ownership": h.Change("detach", RIGHT), "cleanup": RIGHT.edge, "chain": SOLE.edge,
    "polls": h.Poll(MAIN, "loop", "unit", 1, 2, (), (), ()),
    "cuts": h.Cut(h.Event(1), (MAIN,), (), (), (), (), ()),
}
_NONE: dict[str, object] = {
    "wait": _WAIT, "outcome": h.Outcome(_WAIT, h.Event(2), "timeout", None),
    "completion": "actual", "callback": h.Event(1), "cause": h.Event(1), "grant": h.Grant(1),
    "error": h.Error(SOLE, "unexpected", "Exception", (), None, (), False),
    "owner": MAIN, "context": SOLE.edge, "result": True,
}


def _edits(item: object, key: str = "", path: str = "") -> Iterator[tuple[str, object]]:
    """One leaf or collection change, through the same frozen record constructors."""
    options: tuple[object, ...]
    if isinstance(item, h._Id):
        # Include another occupied identity even where both identities have equal observations.
        for n in (1, 2, 3, -1, _BIG):
            if n != item.value:
                yield path, type(item)(n)
        if key in ("callback", "cause", "resource", "owner", "result"):
            yield path, None
        return
    if isinstance(item, tuple):
        if not item and key in _EXTRA:
            yield path + "+extra", (_EXTRA[key],)
        for i, sub in enumerate(item):
            slot = f"{path}.{i}"
            yield slot + "-drop", item[:i] + item[i + 1:]
            yield slot + "+copy", item[:i] + (sub,) + item[i:]
            if i and item[i - 1] != sub:
                yield slot + "~swap", (*item[:i - 1], sub, item[i - 1], *item[i + 1:])
            if isinstance(sub, h.Step):
                repeat = replace(sub, event=h.Event(-7), invocation=-7)
                yield slot + "+repeat", (*item[:i + 1], repeat, *item[i + 1:])
            for location, value in _edits(sub, key, slot):
                yield location, (*item[:i], value, *item[i + 1:])
        if key == "result":
            yield path, None
        return
    if is_dataclass(item) and not isinstance(item, type):
        for field in fields(item):
            name = field.name
            for location, edit in _edits(getattr(item, name), name, f"{path}.{name}"):
                try:
                    changed = replace(item, **{name: edit})
                except TypeError:
                    # An exact typed constructor excludes, for example, bool as a PO.
                    continue
                yield location, changed
        return
    if item is None:
        options = (_NONE.get(key, True),)
    elif type(item) is bool:
        options = (not item, int(item))
    elif type(item) is int:
        options = (-1, 0, 1, item + 1, bool(item))
        if key == "invocation":
            options += (1234, _BIG)
        if key == "end":
            options += (None,)
    elif key == "kind":
        options = ("other", "forward", "issue", "publish")
    else:
        options = ("other", None)
    for value in options:
        if type(value) is not type(item) or value != item:
            yield path, value


def _legal_edit(base: h.History, x: h.History, path: str) -> bool:
    # No single edit can rename a referenced ID and all its uses.
    if path != ".tick":
        match path.split("."):
            case ["", "events", index, "invocation"]:
                return len({(s.generation, s.invocation) for s in x.events}) == len(x.events)
            case ["", "events", index, "event"]:
                old = base.events[int(index)].event
                return len({s.event for s in x.events}) == len(x.events) and all(
                    old not in (s.cause, s.callback) and all(d.event != old for d in s.dependencies)
                    for s in base.events)
            case ["", "events", index, "start" | "end"]:
                pass
            case _:
                return False
    for i, s in enumerate(x.events):
        if s.end is None or not 0 <= s.start <= s.end <= x.tick:
            return False
        for prior in x.events[:i]:
            if prior.start > s.end:
                return False
            if prior.generation == s.generation and (prior.end is None or prior.end > s.start):
                return False
    return True


def _simulate(x: h.History, graphs: list[h.Graph] | None = None) -> None:
    """Independent forward check of every survivor, driven by its submitted effects."""
    assert x.complete and not x.polls and not x.cuts
    az = x.fixture.name == AZ
    hooks = ["pre1", "pre2"]
    registrations = ["ordinary", "start"] if az else ["ordinary"]
    snapshot: list[str] = []
    binding = x.fixture.initial.bindings[0]
    outstanding = False
    selected = False
    worker = x.fixture.name == MANUAL
    gate = False
    cleaned = exited = joined = False
    lookup_due = True
    lookups = waits = clears = signals = 0
    fenced = False
    for s in x.events:
        op = s.operation
        if op.startswith("lookup"):
            assert lookup_due and not fenced and lookups == waits == clears
            lookups += 1
            assert s.result == binding.value and s.reads[0].version == binding.version
            lookup_due = False
        elif op == "replace":
            assert s.writes[0].before == binding.version
            binding = s.writes[0].after
        elif op.startswith("pre"):
            assert hooks.pop() == op and lookups == 1
        elif op == "main-done":
            assert not hooks
            signals += 1
        elif op == "gate":
            assert az and signals == 1 and lookups == 2
            gate = True
        elif op.startswith("native"):
            assert signals == 1 and waits + 1 == lookups
            waits += 1
            selected = outstanding
            assert s.result == (("worker",) if selected else ())
        elif op.startswith("snapshot"):
            assert not selected and not snapshot and waits == clears + 1
            snapshot = registrations.copy()
            assert s.result == tuple(reversed(snapshot))
        elif op in ("ordinary", "start", "later"):
            assert snapshot.pop() == op
        elif op == "launch":
            assert az and not outstanding and not fenced
            worker = outstanding = True
        elif op == "register":
            assert not registrations and not snapshot
            assert selected if az else clears == 1
            registrations.append("later")
        elif op == "cleanup":
            assert not cleaned and (selected if az else x.fixture.name == MANUAL)
            cleaned = True
        elif op == "exit":
            assert cleaned
            exited = True
        elif op == "join":
            assert exited and not joined and s.ownership == (h.Change("join", RIGHT),)
            joined = True
            outstanding = selected = False
        elif op.startswith("clear"):
            assert not snapshot
            clears += 1
            registrations.clear()
        elif op == "fence":
            assert not (outstanding or registrations or snapshot or lookup_due or fenced)
            fenced = True
        if op.startswith("clear") or op == "register":
            lookup_due = bool(registrations or outstanding) and clears == lookups
        if graphs is not None:
            resources = [h.ResourceState(EXIT, "shutdown", (bool(signals), tuple(hooks),
                                                           tuple(registrations), fenced), MAIN)]
            if az:
                resources.append(h.ResourceState(GATE, "event", gate, None))
            if worker:
                state = "exited" if exited else "clean" if cleaned else "live"
                resources.append(h.ResourceState(HANDLE, "thread", (state, "joined" if joined else "joinable"),
                                                 WORKER))
            strong = x.fixture.initial.strong if not clears else ()
            if worker:
                strong = () if cleaned else (h.Strong(STATE, h.Root(6), h.Root(7)),)
            graphs.append(replace(x.fixture.initial, bindings=(binding,), resources=tuple(resources),
                                  live=(MAIN, WORKER) if worker and not exited else (MAIN,), strong=strong))
    assert fenced and signals == 1 and clears == waits == lookups
    assert joined == (x.fixture.name in (AZ, MANUAL))
    assert x.final.bindings == (binding,)


def _cut_edits(x: h.History) -> Iterator[tuple[str, h.History, str]]:
    """A missing response at each effect boundary, and a single fault beside it."""
    graphs = [x.fixture.initial]
    _simulate(x, graphs)
    assert graphs[-1] == x.final
    for i, step in enumerate(x.events):
        opened = replace(step, phase="pending", end=None)
        cut = replace(x, complete=False, tick=step.start, events=(*x.events[:i], opened), final=graphs[i + 1])
        yield "after", cut, "HELD"
        yield "self-cause", replace(cut, events=(*x.events[:i], replace(opened, cause=step.event))), "INVALID"
        if graphs[i] != graphs[i + 1]:
            entered = replace(opened, result=None, ownership=(), writes=(), completion=None, cleanup=())
            before = replace(cut, final=graphs[i], events=(*x.events[:i], entered))
            yield "before", before, "HELD"
            if entered != opened:
                yield "lost effect", replace(cut, final=graphs[i]), "INVALID"


def _occupied_edits(base: h.History) -> Iterator[tuple[str, h.History, h.Result]]:
    """A strict predecessor cannot be the event that cites it, even on an unsigned row."""
    previous: dict[h.Generation, h.Step] = {}
    for s in base.events:
        for field in ("cause", "callback", "dependencies"):
            value = (h.Dependency("cleanup", s.event),) if field == "dependencies" else s.event
            bad = _edit(base, s.operation, **{field: value})
            yield field, bad, h.Result("INVALID", f"wrong {s.operation} {field}", s.event)
        if s.generation in previous:
            prior = previous[s.generation]
            for field in ("sequence", "po"):
                bad = _edit(base, s.operation, **{field: getattr(prior, field)})
                yield field, bad, h.Result("INVALID", f"wrong {s.operation} {field}", s.event)
        previous[s.generation] = s


def test_shutdown_single_edits() -> None:
    cpu, start = time.process_time(), time.perf_counter()
    totals: Counter[str] = Counter()
    both: Counter[str] = Counter()
    for base in (_az12(), _post_clear(), _single(), _single(MANUAL)):
        f = _fixture(base.fixture.name)
        assert _both(base, f).verdict == "VALID"
        _simulate(base)
        # One decoder representative per named path per branch, plus every named test above.
        representatives = {
            ".events.0.end", ".events.0.event", ".events.0.wait", ".events.0.error",
            ".events.0.reads.0.source", ".events.1.invocation", ".events.1+copy",
            ".fixture.digest", ".final.obligations+extra", ".final.pending+extra", ".complete",
        }
        for path, changed in _edits(base):
            assert isinstance(changed, h.History)
            if path in representatives:
                representatives.remove(path)
                result = _both(changed, f)
                both[result.verdict] += 1
            else:
                result = check_shutdown(changed, f)
            totals[result.verdict] += 1
            gap = path in (".polls+extra", ".cuts+extra", ".complete")
            verdict = "VALID" if _legal_edit(base, changed, path) else "HELD" if gap else "INVALID"
            assert result.reason and result.verdict == verdict, path
            if result.verdict == "VALID":
                assert result.history is changed
                _simulate(changed)
        assert not representatives
        for row, authority in ((base, f), (_unsigned(base), replace(f, digest="?"))):
            paired = {"cause", "callback", "dependencies", "sequence", "po"}
            for field, bad, failure in _occupied_edits(row):
                if field in paired or failure.reason == "wrong join cause":
                    paired.discard(field)
                    result = _both(bad, authority)
                    both[result.verdict] += 1
                else:
                    result = check_shutdown(bad, authority)
                totals[result.verdict] += 1
                assert result == failure, (row.fixture.name, field, failure.reason, failure.event)
            assert not paired
        paired = {"after", "before", "lost effect", "self-cause"}
        for path, cut, expected in _cut_edits(base):
            if path in paired:
                paired.remove(path)
                result = _both(cut, f)
                both[result.verdict] += 1
            else:
                result = check_shutdown(cut, f)
            totals[result.verdict] += 1
            assert result.verdict == expected, (path, cut.events[-1].operation, result.reason)
        assert not paired
    print("shutdown edits", totals, "both", both, "cpu", time.process_time() - cpu,
          "elapsed", time.perf_counter() - start)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
