"""Partial and changing evidence at the packet A decoder boundary."""

from collections.abc import Iterator, Mapping, MutableMapping
from dataclasses import make_dataclass, replace
from typing import cast
from unittest.mock import patch

import pytest

from refmodel import histories as h
from refmodel.tests.test_history_controls import _debit
from refmodel.tests.test_threads_a_publish import G, READ, _node, _pending, _prefix, _publish, _reader


class _Feed(Mapping[str, object]):
    """Give a different answer on a repeated lookup, including inside a Step."""

    def __init__(self, data: Mapping[str, object], key: str, later: object) -> None:
        self.data = data
        self.key = key
        self.later = later
        self.counts: dict[str, int] = {}

    def __iter__(self) -> Iterator[str]:
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, key: str) -> object:
        self.counts[key] = self.counts.get(key, 0) + 1
        if key == self.key and self.counts[key] > 1:
            return self.later
        return self.data[key]


def test_issue_id_captured_once() -> None:
    p = _pending()
    raw = h.encode_history(p)
    issue = _Feed(_node(raw, "events", 0), "event", h.Event(2))
    result = h.decode_history(dict(raw, events=(issue, _node(raw, "events", 1))), p.fixture)
    assert result.verdict == "PREFIX" and result.history == p
    assert h.decode_history(h.encode_history(result.history), p.fixture) == result
    assert issue.counts == dict.fromkeys(issue, 1)


def test_control_assignment() -> None:
    b = _reader()
    other = replace(b, fixture=replace(b.fixture, digest="unlisted"))
    raw = h.encode_history(other)
    before = h.decode_history(raw, other.fixture)
    assert before.verdict == "HELD"
    table = cast(MutableMapping[str, h.History], h._LOCAL_FIXTURES)
    original = table[b.fixture.name]
    try:
        with pytest.raises(TypeError):
            table[b.fixture.name] = other
        assert h.decode_history(raw, other.fixture) == before
    finally:
        if table[b.fixture.name] is not original:
            table[b.fixture.name] = original


def test_registered_schema() -> None:
    b = _reader()
    f = replace(b.fixture, name="next")
    raw = h.encode_history(replace(b, fixture=f))
    extended = make_dataclass("Extended", [("extra", int, 0)], bases=(h.History,), frozen=True, slots=True)
    with patch.object(h, "_HISTORY_SCHEMAS", {f.name: extended}):
        assert h.decode_history(raw, f) == h.Result("HELD", "missing extra")
        record = dict(raw, extra=99)
        result = h.decode_history(record, f)
        assert result.verdict == "HELD" and result.reason == "unclassified fixture next"
        assert result.history is not None and type(result.history) is extended
        assert h.encode_history(result.history) == record
        assert h.decode_history(h.encode_history(result.history), f) == result
        other = make_dataclass("Other", [], bases=(extended,), frozen=True, slots=True)
        with pytest.raises(TypeError, match="Result.history"):
            replace(result, history=other(f, b.events, b.final, (), (), True, 1, 99))


@pytest.mark.parametrize("pending_id", [h.Event(2), h.MISSING])
def test_issue_references_cannot_name_the_reader(pending_id: object) -> None:
    p = _pending()
    raw = h.encode_history(p)
    del _node(raw, "events", 0)["event"]
    pending = _node(raw, "final", "pending", 0)
    pending["event"] = h.MISSING
    assert h.decode_history(raw, p.fixture).verdict == "HELD"
    pending["event"] = pending_id
    _node(raw, "events", 1, "dependencies", 0)["event"] = h.Event(2)
    assert h.decode_history(raw, p.fixture).verdict == "INVALID"


def test_pending_owner_without_own_read() -> None:
    p = _pending()
    raw = h.encode_history(replace(p, events=p.events[:1]))
    assert h.decode_history(raw, p.fixture).verdict == "HELD"
    _node(raw, "final", "pending", 0)["owner"] = h.Generation(42)
    result = h.decode_history(raw, p.fixture)
    assert result.verdict == "INVALID" and "final.pending[0].owner" in result.reason


@pytest.mark.parametrize("history", [_reader(), _pending(), _prefix(), _debit()])
def test_negative_start_with_extra_step(history: h.History) -> None:
    first = history.events[0]
    extra = replace(first, event=h.Event(43), operation="extra", reads=(), writes=())
    raw = h.encode_history(replace(history, events=(*history.events, extra)))
    _node(raw, "events", 0)["start"] = -1
    result = h.decode_history(raw, history.fixture)
    assert result.verdict == "INVALID" and "events[0].start" in result.reason


def test_deadline_belongs_to_the_armed_control() -> None:
    for history in (_prefix(), _debit()):
        step, = history.events
        assert step.wait
        actual = replace(history, tick=26)
        assert h.decode_history(h.encode_history(actual), actual.fixture).verdict == "INVALID"
        extension = replace(actual, events=(replace(step, wait=replace(step.wait, deadline=None)),))
        result = h.decode_history(h.encode_history(extension), extension.fixture)
        if history.final.debits:
            assert (result.verdict, result.reason) == ("INVALID", "overdue debit 4")
        else:
            assert result.verdict == "HELD" and result.history == extension
            assert "events[0].wait.deadline" in result.reason


def test_inserted_event_location() -> None:
    for history in (_reader(), _pending()):
        extra = replace(_reader().events[0], event=h.Event(12), sequence=12, invocation=12,
                        po=12, start=2, end=3)
        for i in range(len(history.events) + 1):
            events = (*history.events[:i], extra, *history.events[i:])
            raw = h.encode_history(replace(history, events=events, tick=3))
            result = h.decode_history(raw, history.fixture)
            assert result.verdict == "HELD"
            assert (result.reason, result.event) == (f"unclassified events[{i}]", extra.event)
    b = _reader()
    ambiguous = replace(b, events=(replace(b.events[0], event=h.Event(12)), *b.events))
    result = h.decode_history(h.encode_history(ambiguous), b.fixture)
    assert result.verdict == "HELD" and "events count" in result.reason and result.event is None


def test_debit_event_location() -> None:
    history = _debit()
    raw = h.encode_history(history)
    _node(raw, "events", 0)["event"] = h.Event(9)
    result = h.decode_history(raw, history.fixture)
    assert result.verdict == "INVALID" and result.event == h.Event(9)
    assert "events[0].event" in result.reason and "E1" in result.reason


def test_nested_unexpected_key() -> None:
    b = _reader()
    raw = h.encode_history(b)
    _node(raw, "events", 0, "reads", 0)["extra"] = 0
    result = h.decode_history(raw, b.fixture)
    assert result.verdict == "INVALID" and result.event == READ
    assert "events[0].reads[0].extra" in result.reason


def _check(raw: Mapping[str, object], fixture: h.Fixture) -> h.Result:
    result = h.check_publish(raw, fixture)
    if result.verdict == "VALID":
        assert result.history is not None
        assert h.check_publish(h.encode_history(result.history), fixture) == result
    return result


def _bad_publish(case: str) -> dict[str, object]:
    raw = _node(h.encode_history(_publish()))
    if case == "stale":
        earlier = _node(raw, "events", 4, "reads", 0)
        _node(raw, "events", 8).update(reads=(earlier,), result=earlier["value"])
    elif case == "parent release":
        _node(raw, "events", 6)["generation"] = G
    else:
        assert case == "duplicate grant"
        _node(raw, "events", 7)["grant"] = h.Grant(1)
    return raw


@pytest.mark.parametrize("case", ["stale", "parent release", "duplicate grant"])
def test_publish_changing_input(case: str) -> None:
    b = _publish()
    good = h.encode_history(b)
    bad = _bad_publish(case)
    feed = _Feed(bad, "events", good["events"])
    assert _check(feed, b.fixture).verdict == "INVALID"
    assert feed.counts == dict.fromkeys(feed, 1)
    assert _check(_Feed(good, "events", bad["events"]), b.fixture).verdict == "VALID"
    release = _Feed(_node(bad, "events", 6), "generation", h.Generation(2))
    if case == "parent release":
        steps = bad["events"]
        assert isinstance(steps, tuple)
        bad["events"] = (*steps[:6], release, *steps[7:])
        assert _check(bad, b.fixture).verdict == "INVALID"
        assert release.counts == dict.fromkeys(release, 1)


@pytest.mark.parametrize("field", ["polls", "cuts", "events"])
def test_publish_omission_matches_marker(field: str) -> None:
    b = _publish()
    raw = _node(h.encode_history(b))
    del raw[field]
    expected = h.Result("HELD", f"missing {field}")
    assert _check(raw, b.fixture) == expected
    assert _check(dict(raw, **{field: h.MISSING}), b.fixture) == expected


@pytest.mark.parametrize("case", ["stale", "parent release", "duplicate grant"])
def test_publish_conflict_with_other_holes_and_extensions(case: str) -> None:
    b = _publish()
    raw = _bad_publish(case)
    conflict = _check(raw, b.fixture)
    assert conflict.verdict == "INVALID"
    for field in ("polls", "cuts"):
        partial = raw.copy()
        del partial[field]
        assert _check(partial, b.fixture) == conflict
        partial[field] = h.MISSING
        assert _check(partial, b.fixture) == conflict
    steps = raw["events"]
    assert isinstance(steps, tuple)
    extra = dict(steps[-1], operation="extra", event=h.Event(42), invocation=42)
    for events in ((*steps[:-1], h.MISSING), steps[:-1], (extra, *steps), (*steps, extra)):
        assert _check(dict(raw, events=events), b.fixture).verdict == "INVALID"


def test_publish_missing_worker() -> None:
    raw = _bad_publish("parent release")
    del _node(raw, "events", 3)["generation"]
    assert _check(raw, _publish().fixture) == h.Result("INVALID", "wrong release generation", h.Event(7))
    _node(raw, "events", 6)["generation"] = h.Generation(42)
    assert _check(raw, _publish().fixture).verdict == "INVALID"


def test_publish_missing_predecessor_ids() -> None:
    b = _publish()
    for i, step in enumerate(b.events):
        raw = h.encode_history(b)
        if step.cause is not None:
            del _node(raw, "events", step.cause.value - 1)["event"]
            assert _check(raw, b.fixture).verdict == "HELD"
        _node(raw, "events", i)["cause"] = READ
        assert _check(raw, b.fixture) == h.Result("INVALID", f"wrong {step.operation} cause", step.event)
    raw = h.encode_history(b)
    del _node(raw, "events", 3)["event"]
    _node(raw, "events", 4)["cause"] = h.Event(42)
    assert _check(raw, b.fixture).verdict == "INVALID"  # live still names E4
    del _node(raw, "events", 9)["cause"]
    assert _check(raw, b.fixture).verdict == "HELD"


def test_publish_missing_grant() -> None:
    b = _publish()
    raw = h.encode_history(b)
    del _node(raw, "events", 7)["grant"]
    assert _check(raw, b.fixture).verdict == "HELD"
    _node(raw, "final", "grants", 0)["grant"] = h.Grant(1)
    assert _check(raw, b.fixture).verdict == "INVALID"


def test_publish_extra_successful_grant() -> None:
    b = _publish()
    extra = replace(b.events[7], event=h.Event(100), grant=h.Grant(3))
    raw = h.encode_history(replace(b, events=(*b.events[:8], extra, *b.events[8:])))
    result = _check(raw, b.fixture)
    assert result.verdict == "INVALID" and result.event == extra.event and "grant" in result.reason


def test_publish_tick_without_response() -> None:
    b = _publish()
    raw = h.encode_history(b)
    del _node(raw, "events", 16)["end"]
    assert _check(dict(raw, tick=15), b.fixture).verdict == "INVALID"
    _node(raw, "events", 16)["start"] = 18
    assert _check(raw, b.fixture).verdict == "INVALID"


def test_publish_digest() -> None:
    b = _publish()
    f = replace(b.fixture, digest="other")
    raw = h.encode_history(replace(b, fixture=f))
    assert _check(raw, b.fixture).verdict == "INVALID"
    assert _check(raw, f).verdict == "HELD"


def test_multi_read_diagnostics() -> None:
    history = _publish()
    for slot in (0, 1):
        raw = h.encode_history(history)
        read = _node(raw, "events", 4, "reads", slot)
        del read["source"]
        missing = _check(raw, history.fixture)
        assert missing.verdict == "HELD" and missing.event == h.Event(5)
        assert f"events[4].reads[{slot}].source" in missing.reason
        read["source"] = h.MISSING
        assert _check(raw, history.fixture) == missing
        read["source"] = h.Source(99)
        fabricated = _check(raw, history.fixture)
        assert fabricated.verdict == "INVALID" and fabricated.event == h.Event(5)
        assert f"events[4].reads[{slot}].source" in fabricated.reason


def test_publish_overlaps_and_local_invocations() -> None:
    b = _publish()
    for i, start in ((7, 3), (11, 7), (15, 11)):
        raw = h.encode_history(b)
        _node(raw, "events", i)["start"] = start
        assert _check(raw, b.fixture).verdict == "VALID"
        steps = raw["events"]
        assert isinstance(steps, tuple)
        swapped = (*steps[:i-1], steps[i], steps[i-1], *steps[i+1:])
        assert _check(dict(raw, events=swapped), b.fixture).verdict == "INVALID"
    for i in (0, 1, 2, 3, 7, 8, 15, 16):
        raw = h.encode_history(b)
        _node(raw, "events", i)["invocation"] = 0
        assert _check(raw, b.fixture).verdict == "VALID"
    _node(raw, "events", 16)["invocation"] = -1
    assert _check(raw, b.fixture).verdict == "VALID"
    raw = h.encode_history(b)
    _node(raw, "events", 7).update(start=3, end=5)
    assert _check(raw, b.fixture).verdict == "INVALID"


def test_publish_consistent_renamings() -> None:
    def rename(x: h.Wire, domain: type[h.Event] | type[h.Grant]) -> h.Wire:
        if isinstance(x, domain):
            return domain(x.value + 100)
        if isinstance(x, dict):
            return {k: rename(v, domain) for k, v in x.items()}
        if isinstance(x, tuple):
            return tuple(rename(v, domain) for v in x)
        return x

    b = _publish()
    for domain in (h.Event, h.Grant):
        raw = rename(h.encode_history(b), domain)
        assert isinstance(raw, dict)
        assert _check(raw, b.fixture).verdict == "VALID"


def test_shared_mapping_is_one_snapshot() -> None:
    b = _reader()
    raw = _node(h.encode_history(b))
    graph = _Feed(_node(raw, "final"), "live", ())
    _node(raw, "fixture")["initial"] = raw["final"] = graph
    result = h.decode_history(raw, b.fixture)
    assert graph.counts == dict.fromkeys(graph, 1)
    assert result.verdict == "VALID" and result.history == b
    assert h.decode_history(h.encode_history(result.history), b.fixture) == result


def test_publish_extra_grant_without_first_grant() -> None:
    b = _publish()
    raw = _node(h.encode_history(b))
    steps = raw["events"]
    assert isinstance(steps, tuple)
    extra = dict(steps[7], event=h.Event(100), grant=h.Grant(3))
    raw["events"] = (h.MISSING, *steps[1:8], extra, *steps[8:])
    result = _check(raw, b.fixture)
    assert result.verdict == "INVALID" and result.event == h.Event(100)


def test_publish_multi_read_wrong_kind() -> None:
    b = _publish()
    for slot in (0, 1):
        raw = h.encode_history(b)
        _node(raw, "events", 4, "reads", slot)["kind"] = "forward"
        result = _check(raw, b.fixture)
        assert result.verdict == "INVALID" and result.event == h.Event(5)
        assert f"events[4].reads[{slot}].kind" in result.reason


def test_pending_extra_step_cannot_supply_issue_id() -> None:
    p = _pending()
    extra = replace(p.events[1], event=h.Event(42), operation="extra", reads=(), dependencies=())
    raw = h.encode_history(replace(p, events=(*p.events, extra)))
    del _node(raw, "events", 0)["event"]
    _node(raw, "final", "pending", 0)["event"] = extra.event
    _node(raw, "events", 1, "dependencies", 0)["event"] = extra.event
    assert h.decode_history(raw, p.fixture).verdict == "INVALID"


def test_pending_invented_source_with_partial_writes() -> None:
    p = _pending()
    raw = h.encode_history(p)
    _node(raw, "events", 1, "reads", 0)["source"] = h.Source(9)
    for writes in (None, (), h.MISSING):
        _node(raw, "events", 0)["writes"] = writes
        assert h.decode_history(raw, p.fixture).verdict == "INVALID"


def test_sequence_markers() -> None:
    """Replace each tuple member once, including nested Values and entire steps."""
    def holes(value: object, path: str) -> Iterator[tuple[str, object]]:
        if isinstance(value, tuple):
            for i, item in enumerate(value):
                name = f"{path}[{i}]"
                yield name, (*value[:i], h.MISSING, *value[i+1:])
                for location, child in holes(item, name):
                    yield location, (*value[:i], child, *value[i+1:])
        if isinstance(value, dict):
            for key, item in value.items():
                for location, child in holes(item, f"{path}.{key}"):
                    yield location, {**value, key: child}

    for history in (_reader(), _pending(), _prefix(), _publish()):
        check = _check if history.fixture.name == "C-7-146" else h.decode_history
        for path, raw in holes(h.encode_history(history), ""):
            assert isinstance(raw, dict)
            result = check(raw, history.fixture)
            assert result.verdict == "HELD" and result.reason == f"missing {path[1:]}", (path, result)


def test_publication_extension_missing_step_fields() -> None:
    p = _pending()
    issue, own = p.events
    binding = issue.writes[0].after
    publish = replace(issue, event=h.Event(3), sequence=2, po=2, phase="publish",
                      start=2, end=3, cause=READ, writes=(h.Write(issue.writes[0].before, binding, "publish"),))
    record = replace(p, events=(issue, own, publish), complete=True, tick=3,
                     final=replace(p.final, pending=(), bindings=(binding,)))
    raw = h.encode_history(record)
    for i, step in enumerate(record.events):
        node = _node(raw, "events", i)
        for key in tuple(node):
            value = node.pop(key)
            missing = h.decode_history(raw, p.fixture)
            assert missing == h.Result("HELD", f"missing events[{i}].{key}", None if key == "event" else step.event)
            node[key] = h.MISSING
            assert h.decode_history(raw, p.fixture) == missing
            node[key] = value


def test_multiple_insertions_locate_first_extra() -> None:
    b = _reader()
    first = replace(b.events[0], event=h.Event(12), sequence=12)
    last = replace(first, event=h.Event(13), sequence=13)
    for events, index in (((first, *b.events, last), 0), ((*b.events, first, last), 1)):
        result = h.decode_history(h.encode_history(replace(b, events=events)), b.fixture)
        assert result.verdict == "HELD" and result.event == first.event
        assert result.reason == f"unclassified events[{index}]"
