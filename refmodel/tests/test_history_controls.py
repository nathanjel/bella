"""The model-only controls of CONTRACT section 1 have closed scripts."""
from __future__ import annotations

from dataclasses import replace

from refmodel import histories as h
from refmodel.tests.test_threads_a_publish import G, R, READ, V0, _node, _pending, _prefix, _reader


def _check(history: h.History, verdict: h.Verdict, reason: str = "") -> h.Result:
    result = h.decode_history(h.encode_history(history), history.fixture)
    assert result.verdict == verdict and reason in result.reason, (history, result)
    if verdict != "INVALID":
        assert result.history == history
        assert h.decode_history(h.encode_history(result.history), history.fixture) == result
    return result


def _graph(history: h.History, graph: h.Graph) -> h.History:
    return replace(history, fixture=replace(history.fixture, initial=graph), final=graph)


def test_controls_bind_authority() -> None:
    for history in (_reader(), _prefix(), _pending()):
        f = history.fixture
        for other in (replace(f, digest="other"), replace(f, target="other"),
                      replace(f, variant="other"), replace(f, allowed=(*f.allowed, 999)),
                      replace(f, mode="other"), replace(f, epoch=h.Epoch(2))):
            events = tuple(replace(step, epoch=other.epoch) for step in history.events)
            _check(replace(history, fixture=other, events=events), "HELD")
    b = _reader()
    graph = b.final
    for extra in (replace(graph, live=(G, h.Generation(2))),
                  replace(graph, resources=(h.ResourceState(h.Resource(3), "lock", "held", G),)),
                  replace(graph, aliases=(h.Alias(R, ("y",)),)),
                  replace(graph, grants=(h.GrantState(h.Grant(1), h.Resource(2), G, READ, "delivered"),))):
        _check(_graph(b, extra), "HELD")
    x = graph.bindings[0]
    _check(_graph(b, replace(graph, bindings=(x, replace(x, source=h.Source(8), value=8)))), "INVALID")
    step = b.events[0]
    for key in ("y", True, 1, None, b"x"):
        changed = replace(x, key=key, value=999)
        read = replace(step.reads[0], key=key, value=999)
        other_step = replace(step, reads=(read,), arguments=(key,), result=999)
        _check(_graph(replace(b, events=(other_step,)), replace(graph, bindings=(changed,))), "HELD")


def test_closed_scripts_and_times() -> None:
    b = _reader()
    r = b.events[0]
    for step in (replace(r, end=5), replace(r, start=-1), replace(r, sequence=-5),
                 replace(r, substep=-2), replace(r, po=-1), replace(r, invocation=-1)):
        _check(replace(b, events=(step,)), "INVALID")
    _check(replace(b, events=(replace(r, start=3, end=4, event=h.Event(7)),), tick=5), "VALID")
    w = _prefix()
    wait = w.events[0]
    assert wait.wait is not None
    _check(replace(w, events=(replace(wait, phase="prepared"),)), "HELD")
    _check(replace(w, events=(replace(wait, wait=replace(wait.wait, deadline=None)),)), "HELD")
    _check(replace(w, tick=26), "INVALID")
    _check(replace(w, tick=25), "PREFIX")
    _check(replace(w, events=(replace(wait, start=3),)), "INVALID")
    _check(replace(w, events=(replace(wait, roots=(R,), arguments=("foo",)),)), "HELD")
    for obligation in (h.Obligation("armed", G, READ), h.Obligation("alien", h.Generation(42), h.Event(42))):
        _check(_graph(w, replace(w.final, obligations=(obligation,))), "INVALID")
    debit = h.Debit(4, h.Edge(2), R, V0, h.Root(3), G, h.Event(7), due=3)
    renamed = replace(w, events=(replace(wait, event=debit.event),), tick=3)
    _check(_graph(renamed, replace(w.final, debits=(debit,))), "PREFIX")


def test_closed_issue() -> None:
    p = _pending()
    issue, own = p.events
    store = p.final.pending[0]
    for first, last in ((replace(issue, result="invented"), own), (issue, replace(own, sequence=0)),
                        (issue, replace(own, po=0)), (issue, replace(own, start=0)),
                        (issue, replace(own, dependencies=())), (issue, replace(own, dependencies=(
                            h.Dependency("data", own.event),))),
                        (issue, replace(own, reads=(replace(own.reads[0], kind="visible"),)))):
        _check(replace(p, events=(first, last)), "INVALID")
    _check(replace(p, final=replace(p.final, pending=(replace(store, owner=h.Generation(2)),))), "INVALID")
    _check(replace(p, events=(issue, replace(own, reads=()))), "HELD")
    event = h.Event(42)
    renamed = replace(p, events=(replace(issue, event=event, end=2),
                      replace(own, event=h.Event(9), start=2, end=4,
                              dependencies=(h.Dependency("data", event),))),
                      final=replace(p.final, pending=(replace(store, event=event),)), tick=4)
    assert _check(renamed, "PREFIX").obligations == (h.Obligation("publication", G, event),)
    for version, key, initial in ((V0, "x", "x"), (h.Version(1), True, 1)):
        public = replace(p.final.bindings[0], key=initial)
        post = replace(store.binding, key=key, version=version)
        first = replace(issue, arguments=(key, 8), writes=(h.Write(V0, post, "issue"),))
        last = replace(own, arguments=(key,), reads=(replace(own.reads[0], key=key, version=version),))
        graph = replace(p.fixture.initial, bindings=(public,))
        _check(replace(p, fixture=replace(p.fixture, initial=graph), events=(first, last),
                       final=replace(graph, pending=(replace(store, binding=post),))), "INVALID")


def test_constructor_domains() -> None:
    """Populate even optional and repeated slots, then substitute each other domain."""
    from dataclasses import is_dataclass
    from types import UnionType
    from typing import Literal, TypeAliasType, get_args, get_origin, get_type_hints

    class Subint(int):
        pass

    domains = (h.Generation, h.Epoch, h.Resource, h.Root, h.Version, h.Source, h.Event,
               h.Edge, h.Claim, h.Reservation, h.Grant)

    def sample(hint: object) -> object:
        if hint is h.Value:
            return R
        if isinstance(hint, TypeAliasType):
            return sample(hint.__value__)
        if get_origin(hint) is tuple:
            return (sample(get_args(hint)[0]),)
        if get_origin(hint) is Literal:
            return get_args(hint)[0]
        if get_origin(hint) is UnionType:
            return sample(get_args(hint)[0])
        assert isinstance(hint, type)
        if hint in domains or hint in (str, bool, int):
            return hint(1)
        return hint(**{k: sample(t) for k, t in get_type_hints(hint).items()})

    def bad(hint: object) -> list[object]:
        if hint is h.Value:
            return [*(cls(1) for cls in domains if cls is not h.Root), Subint(1), (("x", []),)]
        if isinstance(hint, TypeAliasType):
            return bad(hint.__value__)
        if get_origin(hint) is tuple:
            return [[], *((x,) for x in bad(get_args(hint)[0]))]
        if get_origin(hint) is UnionType:
            return bad(get_args(hint)[0])
        if hint is int:
            return [True, Subint(1), None]
        if hint in domains:
            return [*(cls(1) for cls in domains if cls is not hint), 1, True, Subint(1)]
        return [[], h.MISSING]

    for cls in vars(h).values():
        if isinstance(cls, type) and is_dataclass(cls) and not issubclass(cls, h._Id):
            obj = sample(cls)
            assert is_dataclass(obj) and not isinstance(obj, type)
            for name, hint in get_type_hints(cls).items():
                for wrong in bad(hint):
                    if wrong is None and type(None) in get_args(getattr(hint, "__value__", hint)):
                        continue
                    try:
                        replace(obj, **{name: wrong})
                    except TypeError:
                        continue
                    raise AssertionError((cls, name, wrong))


def test_publish_incomplete_steps() -> None:
    from refmodel.tests.test_threads_a_publish import _publish

    published = _publish()
    raw = h.encode_history(published)
    for index in range(len(published.events)):
        step = _node(raw, "events", index)
        for name in tuple(step):
            saved = step.pop(name)
            result = h.check_publish(raw, published.fixture)
            assert result.verdict == "HELD" and name in result.reason, (step, name, result)
            step[name] = saved


def _debit() -> h.History:
    w = _prefix()
    debit = h.Debit(4, h.Edge(2), R, V0, h.Root(3), G, READ, due=3)
    return _graph(w, replace(w.final, debits=(debit,)))


def test_partial_contradictions() -> None:
    step = ("events", 0)
    access = (*step, "reads", 0)
    wait = (*step, "wait")
    for history, path, key, change, reason in (
        (_reader(), step, "end", -1, "end"),
        (_reader(), step, "end", None, "unfinished"),
        (_reader(), step, "result", 8, "result"),
        (_reader(), step, "roots", (h.Root(9),), "roots"),
        (_reader(), step, "arguments", ("z",), "arguments"),
        (_reader(), access, "source", h.Source(9), "fabricated source S9"),
        (_reader(), access, "version", h.Version(1), "version"),
        (_reader(), ("final", "bindings", 0), "value", 8, "final.bindings[0].value"),
        (_prefix(), wait, "resource", h.Resource(3), "resource"),
        (_prefix(), wait, "generation", h.Generation(2), "generation"),
        (_prefix(), (), "complete", True, "unfinished"),
        (_debit(), (), "tick", 4, "overdue debit"),
    ):
        raw = h.encode_history(history)
        for parent in ((), step, access, ("final",), ("final", "bindings", 0), wait, ("final", "debits", 0)):
            if (parent == wait and history.fixture.name != "live-wait"
                    or parent == access and history.fixture.name != "binding-read"
                    or parent == ("final", "debits", 0) and not history.final.debits):
                continue
            node = _node(raw, *parent)
            for name in tuple(node):
                deleted = (*parent, name)
                if (*path, key)[:len(deleted)] == deleted:
                    continue
                old = node.pop(name)
                missing = h.decode_history(raw, history.fixture)
                assert missing.verdict == "HELD" and name in missing.reason
                changed = _node(raw, *path)
                saved, changed[key] = changed[key], change
                result = h.decode_history(raw, history.fixture)
                if key == "complete" and name == "events":
                    assert result.verdict == "HELD" and "events" in result.reason
                else:
                    assert result.verdict == "INVALID" and reason in result.reason, (key, deleted, result)
                changed[key], node[name] = saved, old


def test_partial_obligations() -> None:
    b = _reader()
    for graph, field in (
        (replace(b.final, grants=(h.GrantState(h.Grant(1), h.Resource(2), G, READ, "committed"),)), "grants"),
        (replace(b.final, obligations=(h.Obligation("cleanup", G, READ),)), "obligations"),
    ):
        raw = h.encode_history(replace(b, final=graph))
        node = _node(raw, "final", field, 0)
        for name in tuple(node):
            value = node.pop(name)
            result = h.decode_history(raw, b.fixture)
            assert result.verdict == "INVALID" and f"final.{field}" in result.reason, (name, result)
            node[name] = value


def test_nearest_event() -> None:
    b = _reader()
    event = h.Event(8)
    graph = replace(b.final, grants=(h.GrantState(h.Grant(3), h.Resource(2), G, event, "delivered"),),
                    obligations=(h.Obligation("cleanup", G, event),))
    step = replace(b.events[0], dependencies=(h.Dependency("data", event),))
    other = replace(_graph(b, graph), fixture=replace(b.fixture, initial=graph, name="unclassified"),
                    events=(step,), cuts=(h.Cut(event, (), (), (), (), (), ()),), complete=False)
    for history in (_debit(), _pending(), other):
        raw = h.encode_history(history)
        for parent in (("fixture", "initial"), ("final",), ()):
            for field in (("debits", "pending", "grants", "obligations") if parent else ("cuts",)):
                if not _node(raw, *parent)[field]:
                    continue
                path = (*parent, field, 0)
                associated = _node(raw, *path)["event"]
                for tail in ((), ("binding",)) if field == "pending" else ((),):
                    node = _node(raw, *path, *tail)
                    for key in tuple(node):
                        value = node.pop(key)
                        result = h.decode_history(raw, history.fixture)
                        assert result.verdict == "HELD" and result.event == (None if key == "event" else associated)
                        assert f"{field}[0]." + ("binding." if tail else "") + key in result.reason
                        node[key] = value
    raw = h.encode_history(other)
    del _node(raw, "events", 0, "dependencies", 0)["kind"]
    assert h.decode_history(raw, other.fixture).event == READ


def test_original_wire() -> None:
    """Frozen wire spellings from 1a, independent of reflection and encoder changes."""
    from dataclasses import make_dataclass
    from unittest.mock import patch

    from refmodel.tests.test_threads_a_publish import E, S0

    x = dict(root=R, key="x", version=V0, source=S0, value=7)
    graph: dict[str, object] = dict(live=(G,), bindings=(x,), aliases=(), resources=(), strong=(), weak=(),
                                    debits=(), grants=(), pending=(), obligations=())
    fixture: dict[str, object] = dict(name="binding-read", mode="pin", allowed=(), branches=(), target="x86-64",
                                     variant="cpython-3.15.2", epoch=E, initial=graph, inputs=(),
                                     digest="43c842f9ae8eb53d3ceaae8bd706b2d85596a5bef55b08809bf20192acc5b834")
    read: dict[str, object] = dict(event=READ, generation=G, epoch=E, sequence=0, po=0, invocation=1,
                                   start=0, end=1, phase="return", substep=0, operation="read",
                                   arguments=("x",), roots=(R,), reads=(dict(x, kind="visible"),), writes=(),
                                   dependencies=(), cause=None, callback=None, resource=None, grant=None,
                                   wait=None, outcome=None, result=7, error=None, ownership=(), cleanup=(), completion=None)
    reader = dict(fixture=fixture, events=(read,), final=graph, polls=(), cuts=(), complete=True, tick=1)
    lock = h.Resource(2)
    held = dict(graph, resources=(dict(resource=lock, kind="lock", state="held", owner=G),))
    armed = dict(read, operation="wait", phase="armed", end=None, resource=lock, result=None,
                 reads=(), arguments=(), roots=(), wait=dict(generation=G, resource=lock, attempt=3, deadline=25))
    wait = dict(fixture, name="live-wait", initial=held,
                digest="6bfeac11556fcfd6e8e3627fc3147131812c2de1f115f827f55772037362f765")
    waiting = dict(reader, fixture=wait, events=(armed,), final=held, complete=False, tick=2)
    debt = dict(number=4, edge=h.Edge(2), root=R, version=V0, target=h.Root(3), payer=G, event=READ, due=3)
    unpaid = dict(held, debits=(debt,))
    debit = dict(waiting, fixture=dict(wait, initial=unpaid), final=unpaid)
    compiled = dict(fixture, name="pending-store", mode="compiled", allowed=(74,), variant="model",
                    digest="12b1569d8b30c02f592ce7418e525f7d838f7f6b6c5e08b93597010949629295")
    post = dict(x, version=h.Version(1), source=h.Source(1), value=8)
    issue = dict(read, operation="store", phase="issue", arguments=("x", 8), reads=(), result=None,
                 writes=(dict(before=V0, after=post, kind="issue"),))
    own = dict(read, event=h.Event(2), sequence=1, po=1, invocation=2, start=1, end=2, result=8,
               reads=(dict(post, kind="forward"),), dependencies=(dict(kind="data", event=READ),))
    pending = dict(waiting, fixture=compiled, events=(issue, own),
                   final=dict(graph, pending=(dict(event=READ, owner=G, binding=post),)))

    extension = make_dataclass("NextHistory", [("extra", int, 0)], bases=(h.History,), frozen=True, slots=True)
    for raw, history, verdict in ((reader, _reader(), "VALID"), (waiting, _prefix(), "PREFIX"),
                                  (debit, _debit(), "PREFIX"), (pending, _pending(), "PREFIX")):
        with patch.object(h, "History", extension):
            result = h.decode_history(raw, history.fixture)
            assert result.verdict == verdict and result.history == history
            assert h.decode_history(h.encode_history(result.history), history.fixture) == result
            assert h.decode_history(dict(raw, extra=99), history.fixture).verdict == "INVALID"


def test_paths_and_extensions() -> None:
    b = _reader()
    step = b.events[0]
    for f, path in ((replace(b.fixture, inputs=(h.Input("a", None),)), "fixture.inputs[0]"),
                    (replace(b.fixture, branches=("new",)), "fixture.branches[0]"),
                    (replace(b.fixture, mode="compiled"), "fixture.mode"),
                    (replace(b.fixture, digest="other"), "fixture.digest")):
        _check(replace(b, fixture=f), "HELD", path)
    for changed, path in ((replace(step, cleanup=(h.Edge(2),)), "cleanup[0]"),
                          (replace(step, completion="other"), "completion"),
                          (replace(step, cause=READ), "cause"), (replace(step, callback=READ), "callback"),
                          (replace(step, ownership=(h.Change("take", h.Owned(h.Edge(1), G)),)), "ownership[0]"),
                          (replace(step, grant=h.Grant(1)), "grant"),
                          (replace(step, dependencies=(h.Dependency("data", READ),)), "dependencies[0]")):
        result = _check(replace(b, events=(changed,)), "HELD", f"events[0].{path}")
        assert result.event == READ
    empty = _check(replace(b, events=()), "HELD", "empty events")
    assert empty.event is None
    _check(replace(b, polls=(h.Poll(G, "loop", "steps", 7, 32, (), (), ()),)), "HELD", "polls[0]")
    cut = h.Cut(READ, (), (), (), (), (), ())
    assert _check(replace(b, cuts=(cut,)), "HELD", "cuts[0]").event == READ
    for location in (("fixture", "initial", "bindings", 0), ("events", 0, "reads", 0), ("final", "bindings", 0)):
        raw = h.encode_history(b)
        del _node(raw, *location)["value"]
        result = h.decode_history(raw, b.fixture)
        assert result.reason == f"missing {'.'.join(str(k) for k in location).replace('.0', '[0]')}.value"
    w = _prefix()
    duplicate = replace(w.final, obligations=(h.Obligation("armed", G, READ),))
    assert _check(_graph(w, duplicate), "INVALID", "duplicate obligation at final.obligations[0]").event == READ


def test_conflicts_in_extensions_and_partial_forward() -> None:
    b = _reader()
    step = b.events[0]
    for payload, wrong in ((1, True), (True, 1), ((1,), (True,))):
        graph = replace(b.final, bindings=(replace(b.final.bindings[0], value=payload),))
        read = replace(step.reads[0], value=payload)
        changed = replace(step, reads=(read,), result=payload)
        _check(_graph(replace(b, events=(changed,)), graph), "HELD")
        _check(_graph(replace(b, events=(replace(changed, result=wrong),)), graph), "INVALID", "result")

    p = _pending()
    for dependencies in ((), (h.Dependency("data", h.Event(8)),), (h.Dependency("other", READ),)):
        raw = h.encode_history(p)
        del _node(raw, "events", 0)["event"]
        _node(raw, "events", 1)["dependencies"] = tuple(h._encode(d) for d in dependencies)
        result = h.decode_history(raw, p.fixture)
        assert result.verdict == "INVALID" and "dependencies" in result.reason
    issue, own = p.events
    visible = replace(own, reads=b.events[0].reads, result=7)
    _check(replace(p, events=(issue, visible)), "INVALID", "events[1].reads[0].version")
