"""Packet A. A read carries the identity of its actual source even for a known value."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256

from refmodel import histories as h
from refmodel.objects import check_publish, decode_history, encode_history

G, R, E = h.Generation(1), h.Root(1), h.Epoch(1)
V0, S0, READ = h.Version(0), h.Source(0), h.Event(1)


def _node(raw: object, *path: str | int) -> dict[str, object]:
    for key in path:
        if isinstance(key, int):
            assert isinstance(raw, tuple)
            raw = raw[key]
        else:
            assert isinstance(raw, dict)
            raw = raw[key]
    assert isinstance(raw, dict)
    return raw


def _reader() -> h.History:
    x = 7
    observed = x
    binding = h.Binding(R, "x", V0, S0, x)
    graph = h.Graph(live=(G,), bindings=(binding,), aliases=(), resources=(), strong=(),
                    weak=(), debits=(), grants=(), pending=(), obligations=())
    read = h.Read(R, "x", V0, S0, observed, "visible")
    event = h.Step(event=READ, generation=G, epoch=E, sequence=0, po=0, invocation=1,
                   start=0, end=1, phase="return", substep=0, operation="read",
                   arguments=("x",), roots=(R,), reads=(read,), writes=(),
                   dependencies=(), cause=None, callback=None, resource=None, grant=None,
                   wait=None, outcome=None, result=observed, error=None, ownership=(),
                   cleanup=(), completion=None)
    fixture = h.Fixture(name="binding-read", mode="pin", digest=sha256(b"x = 7\nobserved = x\n").hexdigest(),
                        allowed=(), branches=(), target="x86-64", variant="cpython-3.15.2",
                        epoch=E, initial=graph, inputs=())
    return h.History(fixture, (event,), graph, polls=(), cuts=(), complete=True, tick=1)


def test_source_required() -> None:
    history = _reader()
    raw = encode_history(history)
    accepted = decode_history(raw, history.fixture)
    assert accepted.verdict == "VALID"

    missing = deepcopy(raw)
    del _node(missing, "events", 0, "reads", 0)["source"]
    result = decode_history(missing, history.fixture)
    assert result.verdict == "HELD"
    assert (result.event, result.reason) == (READ, "missing source")

    fabricated = deepcopy(raw)
    _node(fabricated, "events", 0, "reads", 0)["source"] = h.Source(9)
    result = decode_history(fabricated, history.fixture)
    assert result.verdict == "INVALID"
    assert (result.event, result.reason) == (READ, "fabricated source S9")
    assert accepted.history is not None
    assert decode_history(encode_history(accepted.history), history.fixture) == accepted


def _round_trip(history: h.History, verdict: h.Verdict) -> h.Result:
    raw = encode_history(history)
    result = decode_history(raw, history.fixture)
    assert result.verdict == verdict, result.reason
    assert result.history == history
    assert encode_history(result.history) == raw
    assert decode_history(encode_history(result.history), history.fixture) == result
    assert hash(result.history) == hash(history)
    return result


def test_domains_and_freezing() -> None:
    ids = (h.Generation, h.Epoch, h.Resource, h.Root, h.Version, h.Source, h.Event,
           h.Edge, h.Claim, h.Reservation, h.Grant)
    assert len({domain(0) for domain in ids}) == len(ids)
    history = _reader()
    raw = encode_history(history)
    read = _node(raw, "events", 0, "reads", 0)
    for domain in ids:
        if domain is not h.Source:
            read["source"] = domain(0)
            result = decode_history(raw, history.fixture)
            assert result.verdict == "INVALID" and result.event == READ
            assert result.reason == "invalid events[0].reads[0].source"
    decoded = _round_trip(history, "VALID").history
    assert decoded is not None
    for target, field in ((decoded, "events"), (decoded.events[0].reads[0], "source"), (S0, "value")):
        try:
            setattr(target, field, None)
        except FrozenInstanceError:
            pass
        else:
            raise AssertionError(field)
    raw = encode_history(history)
    arguments = ["x"]
    _node(raw, "events", 0)["arguments"] = arguments
    result = decode_history(raw, history.fixture)
    arguments.append("y")
    _node(raw, "events", 0, "reads", 0)["source"] = h.Source(9)
    assert result.history == history
    assert decode_history(encode_history(result.history), history.fixture) == result


def test_required_evidence() -> None:
    history = _reader()
    raw = encode_history(history)
    for path in ((), ("fixture",), ("fixture", "initial"), ("final",), ("events", 0),
                 ("events", 0, "reads", 0)):
        node = _node(raw, *path)
        for field in tuple(node):
            value = node.pop(field)
            result = decode_history(raw, history.fixture)
            assert result.verdict == "HELD" and field in result.reason, (path, field, result)
            node[field] = value
    _node(raw, "events", 0, "reads", 0)["source"] = h.MISSING
    assert decode_history(raw, history.fixture).reason == "missing source"
    for field, change in (("end", -1), ("result", 8), ("generation", h.Generation(2))):
        broken = deepcopy(raw)
        _node(broken, "events", 0)[field] = change
        result = decode_history(broken, history.fixture)
        assert result.verdict == "INVALID", field
        assert f"events[0].{field}" in result.reason and result.event == READ

    for field, value in (("version", h.Version(1)), ("value", 8), ("root", h.Root(2)),
                         ("key", "y"), ("source", h.Source(9))):
        raw = encode_history(history)
        del _node(raw, "fixture")["branches"]
        _node(raw, "events", 0, "reads", 0)[field] = value
        result = decode_history(raw, history.fixture)
        assert result.verdict == "INVALID" and result.event == READ, field

        if field == "source":
            assert result.reason == "fabricated source S9"
        else:
            assert f"events[0].reads[0].{field}" in result.reason

    raw = encode_history(history)
    _node(raw, "fixture")["variant"] = "other"
    result = decode_history(raw, history.fixture)
    assert result.verdict == "INVALID"
    assert result.reason == "fixture mismatch at fixture.variant"
    unknown = replace(history, fixture=replace(history.fixture, name="unclassified"))
    assert "unclassified fixture" in _round_trip(unknown, "HELD").reason


def test_contradiction_precedence() -> None:
    history = _reader()
    for field, change in (("roots", (h.Root(9),)), ("arguments", ("z",)), ("end", None)):
        raw = encode_history(history)
        step = _node(raw, "events", 0)
        del _node(step, "reads", 0)["source"]
        step[field] = change
        result = decode_history(raw, history.fixture)
        assert result.verdict == "INVALID" and result.event == READ, field
        assert f"events[0].{field}" in result.reason
    raw = encode_history(history)
    del _node(raw, "fixture")["target"]
    _node(raw, "final", "bindings", 0)["value"] = 8
    result = decode_history(raw, history.fixture)
    assert result.verdict == "INVALID"
    assert result.reason == "changed final graph at final.bindings[0].value"
    assert result.event is None


def test_forward_without_store() -> None:
    history = _reader()
    raw = encode_history(history)
    _node(raw, "events", 0, "reads", 0)["kind"] = "forward"
    result = decode_history(raw, history.fixture)
    assert (result.verdict, result.reason, result.event) == ("INVALID", "no pending store", READ)


def test_closed_read() -> None:
    history = _reader()
    step = history.events[0]
    for unproved in (replace(step, dependencies=(h.Dependency("data", READ),)),
                     replace(step, operation="opaque")):
        result = _round_trip(replace(history, events=(unproved,)), "HELD")
        field = "dependencies[0]" if unproved.dependencies else "operation"
        assert result.reason == f"unclassified events[0].{field}" and result.event == READ
    grant = h.GrantState(h.Grant(1), h.Resource(2), G, READ, "committed")
    for graph in (replace(history.final, grants=(grant,)),
                  replace(history.final, obligations=(h.Obligation("cleanup", G, READ),))):
        raw = encode_history(replace(history, final=graph))
        result = decode_history(raw, history.fixture)
        assert result.verdict == "INVALID" and result.event == READ
        field = "grants" if graph.grants else "obligations"
        assert f"final.{field}[0]" in result.reason
    raw = encode_history(history)
    _node(raw, "events", 0)["reads"] = ()
    result = decode_history(raw, history.fixture)
    assert result.verdict == "HELD"
    assert result.reason == "unclassified events[0].reads" and result.event == READ


def _prefix() -> h.History:
    history = _reader()
    resource = h.Resource(2)
    wait = h.Wait(G, resource, attempt=3, deadline=25)
    event = replace(history.events[0], operation="wait", phase="armed", end=None,
                    resource=resource, wait=wait, arguments=(), roots=(), reads=(), result=None)
    graph = replace(history.final, resources=(h.ResourceState(resource, "lock", "held", G),))
    fixture = replace(history.fixture, name="live-wait", initial=graph,
                      digest=sha256(b"lock held, attempt 3 armed, deadline 25").hexdigest())
    return h.History(fixture, (event,), graph, (), (), complete=False, tick=2)


def test_live_wait_and_debits() -> None:
    history = _prefix()
    result = _round_trip(history, "PREFIX")
    wait = h.Obligation("armed", G, READ)
    assert result.obligations == (wait,)
    event = history.events[0]
    assert event.wait is not None
    for broken in (replace(event, wait=replace(event.wait, generation=h.Generation(2))),
                   replace(event, wait=replace(event.wait, resource=h.Resource(3)))):
        raw = encode_history(replace(history, events=(broken,)))
        result = decode_history(raw, history.fixture)
        assert result.verdict == "INVALID"
        assert broken.wait is not None
        field = "generation" if broken.wait.generation != G else "resource"
        assert f"events[0].wait.{field}" in result.reason and result.event == READ
    raw = encode_history(history)
    raw["complete"] = True
    result = decode_history(raw, history.fixture)
    assert result.verdict == "INVALID"
    assert result.reason == "unfinished armed at events[0].end" and result.event == READ

    debit = h.Debit(4, h.Edge(2), R, V0, h.Root(3), G, READ, due=3)
    graph = replace(history.final, debits=(debit,))
    pending = replace(history, fixture=replace(history.fixture, initial=graph), final=graph)
    result = _round_trip(pending, "PREFIX")
    assert result.obligations == (wait, h.Obligation("debit", G, READ))
    raw = encode_history(pending)
    raw["tick"] = 4
    for node, field in ((_node(raw), "polls"), (_node(raw, "final"), "aliases")):
        value = node.pop(field)
        result = decode_history(raw, pending.fixture)
        assert (result.verdict, result.reason, result.event) == ("INVALID", "overdue debit 4", READ)
        node[field] = value


def _pending() -> h.History:
    history = _reader()
    binding = h.Binding(R, "x", h.Version(1), h.Source(1), 8)
    issue = replace(history.events[0], operation="store", phase="issue", arguments=("x", 8),
                    reads=(), writes=(h.Write(V0, binding, "issue"),), result=None)
    read = h.Read(R, "x", binding.version, binding.source, 8, "forward")
    own = replace(history.events[0], event=h.Event(2), sequence=1, po=1, invocation=2,
                  start=1, end=2, reads=(read,), result=8, dependencies=(h.Dependency("data", READ),))
    fixture = replace(history.fixture, name="pending-store", mode="compiled", allowed=(74,),
                      variant="model", digest=sha256(b"x = 7; x = 8; observed = x").hexdigest())
    final = replace(history.final, pending=(h.PendingStore(READ, G, binding),))
    return h.History(fixture, (issue, own), final, (), (), complete=False, tick=2)


def test_issue_and_own_read() -> None:
    history = _reader()
    pending = _pending()
    fixture = pending.fixture
    issue, own = pending.events
    binding = issue.writes[0].after
    result = _round_trip(pending, "PREFIX")
    assert result.obligations == (h.Obligation("publication", G, READ),)
    assert result.history is not None
    assert result.history.final.bindings == fixture.initial.bindings
    publication = replace(issue, event=h.Event(3), sequence=2, po=2, phase="publish",
                          start=2, end=3, cause=READ, writes=(h.Write(V0, binding, "publish"),))
    # Preserve the three separate points. Whole-history ordering belongs to 3c.
    finished = h.History(fixture, (issue, own, publication), replace(history.final, bindings=(binding,)),
                         (), (), complete=True, tick=3)
    result = _round_trip(finished, "HELD")
    assert result.reason == "unclassified events[2]" and result.event == publication.event


def test_owned_error_and_domains() -> None:
    history = _reader()
    edge, context, target = h.Edge(4), h.Edge(5), h.Root(2)
    owned = h.Owned(edge, G)
    error = h.Error(owned, "lookup", "KeyError", ("y",), context, (context,), False)
    resource = h.Resource(1)
    grant = h.Grant(3)
    graph = replace(history.final, aliases=(h.Alias(R, ("module", "globals")),),
                    strong=(h.Strong(owned, R, target), h.Strong(h.Owned(context, G), R, R)),
                    weak=(h.Weak(h.Edge(6), target, "live", G),),
                    grants=(h.GrantState(grant, resource, G, READ, "delivered"),),
                    resources=(h.ResourceState(resource, "lock", "held", G),))
    fixture = replace(history.fixture, name="owned-error", initial=graph,
                      digest=sha256(b"lookup missing key y with owned context").hexdigest(),
                      inputs=(h.Input("keys", ("x", "y")),), branches=("lookup-miss",))
    event = replace(history.events[0], operation="lookup", arguments=("y",), result=None,
                    phase="raise", reads=(), error=error, ownership=(h.Change("take", owned),),
                    cleanup=(context,), completion="exception")
    poll = h.Poll(G, "loop", "steps", 7, 32, (READ,), (READ,), (READ,))
    cut = h.Cut(READ, (G,), (R,), (target, target), (R, target), (edge, context), (1, 2))
    record = h.History(fixture, (event,), graph, (poll,), (cut,), True, 1)
    # This exercises the wire format only. No classifier for lookup, polls or cuts yet.
    _round_trip(record, "HELD")


def _publish() -> h.History:
    """One successful schedule of C-7-146. List contents use roots for references."""
    worker, nested = h.Generation(2), h.Root(2)
    gate, go, handle = h.Resource(1), h.Resource(2), h.Resource(3)
    first, second = h.Grant(1), h.Grant(2)
    initial = h.Graph(live=(G,), bindings=(), aliases=(), strong=(), weak=(), debits=(),
                      grants=(), pending=(), obligations=(), resources=(
                          h.ResourceState(gate, "lock", "free", None),
                          h.ResourceState(go, "event", "clear", None),
                          h.ResourceState(handle, "thread", "new", None)))
    fixture = h.Fixture("C-7-146", "pin", sha256(b"C-7-146: parent 7, nested [3,5], reply 8, end 11").hexdigest(),
                        (), (), "x86-64", "cpython-3.15.2", E, initial, ())
    contents = (("parent", 7), nested)
    values = h.Binding(nested, "items", h.Version(1), h.Source(1), (3, 5))
    installed = h.Binding(R, "items", h.Version(1), h.Source(2), contents)
    reply = h.Binding(R, "items", h.Version(2), h.Source(3), (*contents, ("reply", 8)))
    end = h.Binding(R, "items", h.Version(3), h.Source(4), (*contents, ("reply", 8), ("end", 11)))
    link = h.Owned(h.Edge(1), G)
    child_ref = h.Owned(h.Edge(2), worker)
    events: list[h.Step] = []

    def step(actor: h.Generation, op: str, *, cause: h.Event | None = None,
             resource: h.Resource | None = None, grant: h.Grant | None = None,
             roots: h.Roots = (), reads: tuple[h.Binding, ...] = (), writes: tuple[h.Write, ...] = (),
             arguments: tuple[h.Value, ...] = (), result: h.Value = None,
             dependencies: tuple[h.Dependency, ...] = (), ownership: tuple[h.Change, ...] = (),
             cleanup: tuple[h.Edge, ...] = (), completion: str | None = None) -> h.Event:
        i = len(events)
        po = sum(s.generation == actor for s in events)
        seen = tuple(h.Read(b.root, b.key, b.version, b.source, b.value, "visible") for b in reads)
        event = h.Event(i + 1)
        events.append(h.Step(event, actor, E, po, po, i + 1, i, i + 1, "return", 0, op,
                             arguments, roots, seen, writes, dependencies, cause, None, resource,
                             grant, None, None, result, None, ownership, cleanup, completion))
        return event

    held = step(G, "acquire", resource=gate, grant=first, result=True)
    init = step(G, "install", roots=(nested, R), writes=(h.Write(V0, values, "store"),
                h.Write(V0, installed, "store")), ownership=(h.Change("take", link),))
    launch = step(G, "launch", resource=handle, cause=init, roots=(R, nested),
                  ownership=(h.Change("take", child_ref),))
    entry = step(worker, "entry", resource=handle, cause=launch)
    seen = step(worker, "observe", cause=entry, roots=(R, nested), reads=(installed, values),
                dependencies=(h.Dependency("identity", init),), result=True)
    append = step(worker, "reply", cause=seen, roots=(R,), arguments=(("reply", 8),),
                  dependencies=(h.Dependency("data", seen),),
                  writes=(h.Write(installed.version, reply, "store"),))
    unlock = step(worker, "release", cause=append, resource=gate,
                  dependencies=(h.Dependency("lock", held),))
    grant = step(G, "reacquire", cause=unlock, resource=gate, grant=second, result=True)
    read = step(G, "read-reply", cause=grant, roots=(R,), reads=(reply,), result=reply.value)
    live = step(G, "live", cause=entry, resource=handle, result=(True, True, True),
                dependencies=(h.Dependency("control", read),))
    signal = step(G, "set", cause=live, resource=go)
    wait = step(worker, "wait", cause=signal, resource=go, result=True)
    last = step(worker, "end", cause=wait, roots=(R,), arguments=(("end", 11),),
                writes=(h.Write(reply.version, end, "store"),))
    clean = step(worker, "cleanup", cause=last, ownership=(h.Change("drop", child_ref),),
                 cleanup=(child_ref.edge,))
    exit_event = step(worker, "exit", resource=handle, cause=clean, completion="actual")
    joined = step(G, "join", resource=handle, cause=exit_event)
    step(G, "read-end", cause=joined, roots=(R,), reads=(end,), result=(("end", 11), False))
    final = replace(initial, bindings=(values, end), aliases=(h.Alias(nested, ("nested", "box[1]")),),
                    strong=(h.Strong(link, R, nested),),
                    grants=(h.GrantState(second, gate, G, grant, "delivered"),),
                    resources=(h.ResourceState(gate, "lock", "held", G),
                               h.ResourceState(go, "event", "set", None),
                               h.ResourceState(handle, "thread", "joined", None)))
    return h.History(fixture, tuple(events), final, (), (), True, len(events))


def test_foreign_release_publishes_reply() -> None:
    history = _publish()
    raw = encode_history(history)
    positive = check_publish(raw, history.fixture)
    assert (positive.verdict, positive.reason, positive.history) == ("VALID", "complete", history)
    assert positive.history is not None
    assert check_publish(encode_history(positive.history), history.fixture) == positive

    # The parent can already be trying to acquire when the worker releases.
    # Likewise, go.wait and join can span their respective causes.
    waiting = deepcopy(raw)
    for index, start in ((7, 3), (11, 7), (15, 11)):
        _node(waiting, "events", index)["start"] = start
    overlap = check_publish(waiting, history.fixture)
    assert overlap.verdict == "VALID"
    assert overlap.history is not None
    assert check_publish(encode_history(overlap.history), history.fixture) == overlap

    stale = deepcopy(raw)
    parent = _node(stale, "events", 8)
    earlier = _node(stale, "events", 4, "reads", 0)
    parent["reads"] = (earlier,)
    parent["result"] = earlier["value"]
    assert decode_history(stale, history.fixture).history is not None
    result = check_publish(stale, history.fixture)
    assert result.verdict == "INVALID"
    assert (result.reason, result.event) == ("stale reply after publication", h.Event(9))

    def reject(index: int, reason: str, **changes: object) -> None:
        altered = deepcopy(raw)
        _node(altered, "events", index).update(changes)
        verdict = check_publish(altered, history.fixture)
        assert (verdict.verdict, verdict.reason, verdict.event) == (
            "INVALID", reason, history.events[index].event
        ), (index, changes, verdict.reason)

    reject(6, "wrong release resource", resource=h.Resource(2))
    reject(6, "wrong release generation", generation=G)
    for index, step in enumerate(history.events):
        if step.cause is not None:
            # Even an existing event of the right thread need not be the cause.
            wrong_cause = history.events[0].event
            assert wrong_cause != step.cause
            reject(index, f"wrong {step.operation} cause", cause=wrong_cause)

    reject(3, "entry reused live generation", generation=G)
    # Keep the observation and its source consistent while replacing the
    # embedded list reference. Equal contents cannot repair a broken alias.
    detached = deepcopy(raw)
    for binding in (_node(detached, "events", 1, "writes", 1, "after"), _node(detached, "events", 4, "reads", 0)):
        binding["value"] = (("parent", 7), h.Root(3))
    result = check_publish(detached, history.fixture)
    assert (result.verdict, result.reason, result.event) == ("INVALID", "wrong install identity", h.Event(2))

    broken = deepcopy(_node(raw, "events", 1, "writes", 0))
    broken["before"] = h.Version(9)
    reject(1, "wrong install writes", writes=(broken, h.MISSING))

    reject(4, "wrong observe dependencies", dependencies=())
    reject(4, "wrong observe result", result=False)
    reject(5, "wrong reply arguments", arguments=(("reply", 7),))
    reject(7, "wrong reacquire resource", resource=h.Resource(2))
    reject(7, "absent grant", grant=None)
    reject(7, "duplicate grant", grant=h.Grant(1))
    reject(7, "wrong reacquire result", result=False)
    for flag in range(3):
        reject(9, "wrong live result", result=tuple(i != flag for i in range(3)))
    reject(9, "wrong live result", result=(1, True, True))
    future = _node(raw, "events", 16)["reads"]
    reject(8, "premature end before go", reads=future, result=_node(future, 0)["value"])
    reject(10, "wrong set po", po=0)
    reject(11, "wrong wait order", start=1, end=2)
    reject(12, "duplicate invocation", invocation=12)
    reject(13, "wrong cleanup edges", cleanup=())
    reject(14, "wrong exit completion", completion="synthetic")
    reject(16, "stale end after join", reads=_node(raw, "events", 8)["reads"], result=(("reply", 8), False))
    reject(16, "wrong read-end result", result=(("end", 11), True))

    missing = deepcopy(raw)
    del _node(missing, "events", 8, "reads", 0)["source"]
    result = check_publish(missing, history.fixture)
    assert (result.verdict, result.reason, result.event) == ("HELD", "missing source", h.Event(9))
    _node(missing, "events", 6)["resource"] = h.Resource(2)
    result = check_publish(missing, history.fixture)
    assert (result.verdict, result.reason, result.event) == ("INVALID", "wrong release resource", h.Event(7))

    for index, step in enumerate(history.events):
        for slot in range(len(step.reads)):
            altered = deepcopy(raw)
            _node(altered, "events", index, "reads", slot)["source"] = h.MISSING
            result = check_publish(altered, history.fixture)
            reason = "missing source" if len(step.reads) == 1 else f"missing events[{index}].reads[{slot}].source"
            assert (result.verdict, result.reason, result.event) == ("HELD", reason, step.event)
    malformed = deepcopy(raw)
    _node(malformed, "events", 8, "reads", 0)["source"] = h.Source(99)
    result = check_publish(malformed, history.fixture)
    assert (result.verdict, result.reason, result.event) == ("INVALID", "fabricated source S99", h.Event(9))

    wrong = deepcopy(raw)
    _node(wrong, "final")["bindings"] = (_node(wrong, "final", "bindings", 0), _node(wrong, "events", 5, "writes", 0, "after"))
    result = check_publish(wrong, history.fixture)
    assert (result.verdict, result.reason) == ("INVALID", "wrong final graph")


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
