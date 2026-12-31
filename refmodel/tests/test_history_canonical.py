"""One traversal of the submitted history, including keys and nested Values."""

from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from copy import deepcopy
from dataclasses import replace
from typing import Any, cast
from unittest.mock import patch

import pytest

from refmodel import histories as h
from refmodel.tests.test_history_controls import _debit, _graph
from refmodel.tests.test_threads_a_publish import _node, _pending, _prefix, _publish, _reader


def _check(raw: object, history: h.History) -> h.Result:
    fixture = history.fixture
    publish = fixture.name == "C-7-146"
    check = h.check_publish if publish else h.decode_history
    result = check(cast(Mapping[str, object], raw), fixture)
    if result.verdict in ("VALID", "PREFIX"):
        assert result.history is not None
        wire = h.encode_history(result.history)
        replay = check(wire, fixture)
        assert replay == result and repr(replay) == repr(result)
        if publish:
            # The generic decoder holds a complete but non-local script.
            assert h.decode_history(wire, fixture) == h.decode_history(h.encode_history(history), fixture)
    return result


class _Key(str):
    calls = 0
    __hash__ = str.__hash__

    def __eq__(self, other: object) -> bool:
        if not str.__eq__(self, other):
            return False
        self.calls += 1
        return self.calls != 1


@pytest.mark.parametrize("history", [_prefix(), _debit()])
def test_changing_event_key(history: h.History) -> None:
    raw = h.encode_history(history)
    step = _node(raw, "events", 0)
    del step["event"]
    key = _Key("event")
    step[key] = h.Event(9)
    result = _check(raw, history)
    assert result.verdict == "INVALID" and "events[0]" in result.reason
    assert key.calls == 0


class _HashKey(str):
    calls = 0

    def __hash__(self) -> int:
        self.calls += 1
        return str.__hash__(self) + (self.calls > 1)


def test_changing_key_hash() -> None:
    for history in (_reader(), _prefix(), _debit(), _pending(), _publish()):
        for i in range(len(history.events)):
            raw = h.encode_history(history)
            step = _node(raw, "events", i)
            key = _HashKey("event")
            step[key] = step.pop("event")
            result = _check(raw, history)
            assert result.verdict == "INVALID" and f"events[{i}]" in result.reason
            assert key.calls == 1  # insertion by this test only


class _Kind(type):
    __hash__ = type.__hash__

    def __eq__(cls, other: object) -> bool:
        return other is int


class _Payload(tuple[object, ...], metaclass=_Kind):
    calls = 0

    def __iter__(self) -> Iterator[object]:
        self.calls += 1
        return super().__iter__() if self.calls == 1 else iter((self[0], True))


def test_changing_worker_result() -> None:
    history = _publish()
    raw = h.encode_history(history)
    step = _node(raw, "events", 16)
    payload = _Payload((("end", 11), False))
    step["result"] = payload
    result = _check(raw, history)
    assert result.verdict == "VALID" and result.history == history
    assert payload.calls == 1


def test_direct_value_requires_exact_class() -> None:
    with pytest.raises(TypeError, match="Input.value"):
        h.Input("payload", cast(h.Value, _Payload((7,))))


class _Pairs:
    """Supply keys without hashing or comparing them in the test."""

    def __init__(self, pairs: list[tuple[object, object]]) -> None:
        self.pairs = pairs

    def items(self) -> Iterator[tuple[object, object]]:
        return iter(self.pairs)


def test_duplicate_key() -> None:
    history = _reader()
    raw = h.encode_history(history)
    step = _node(raw, "events", 0)
    result = _check(dict(raw, events=(_Pairs([*step.items(), ("event", h.Event(9))]),)), history)
    assert result.verdict == "INVALID" and "events[0].event" in result.reason


def test_unexpected_key_precedes_its_contents() -> None:
    history = _publish()
    raw = h.encode_history(history)
    _node(raw, "events", 0)["wait"] = _node(raw, "events", 1)
    result = _check(raw, history)
    assert result == h.Result("INVALID", "unexpected events[0].wait.event", h.Event(1))


def test_shared_and_cyclic_sequences() -> None:
    history = _reader()
    raw = h.encode_history(history)
    bindings = _node(raw, "final")["bindings"]
    assert isinstance(bindings, tuple)
    shared = _Payload(bindings)
    _node(raw, "fixture", "initial")["bindings"] = _node(raw, "final")["bindings"] = shared
    assert _check(raw, history).history == history
    assert shared.calls == 1
    raw = h.encode_history(history)
    cycle: list[object] = []
    cycle.append(cycle)
    _node(raw, "events", 0)["result"] = cycle
    result = _check(raw, history)
    assert result.verdict == "INVALID" and "events[0].result" in result.reason


def test_id_payload_is_captured_at_its_slot() -> None:
    history = _reader()
    raw = h.encode_history(history)
    step = _node(raw, "events", 0)
    event = h.Event(1)

    class Changing:
        def items(self) -> Iterator[tuple[str, object]]:
            yield "event", event
            # Even a frozen slots dataclass has a pickle restoration hook.
            cast(Any, event).__setstate__([9])
            yield from ((key, item) for key, item in step.items() if key != "event")

    assert _check(dict(raw, events=(Changing(),)), history).history == history
    cast(Any, event).__setstate__([_HashKey("1")])
    step["event"] = event
    result = _check(raw, history)
    assert result.verdict == "INVALID" and "events[0].event" in result.reason


def _seeds() -> Iterator[h.History]:
    """The ten distinct successes of the original packet A tests, in review order."""
    reader, wait, debit, pending, publish = _reader(), _prefix(), _debit(), _pending(), _publish()
    yield from (reader, wait, debit, pending, publish)
    steps = list(publish.events)
    for i, start in ((7, 3), (11, 7), (15, 11)):
        steps[i] = replace(steps[i], start=start)
    yield replace(publish, events=tuple(steps))
    event = h.Event(7)
    yield replace(reader, events=(replace(reader.events[0], event=event, start=3, end=4),), tick=5)
    yield replace(wait, tick=25)
    graph = replace(debit.final, debits=(replace(debit.final.debits[0], event=event),))
    yield _graph(replace(debit, events=(replace(debit.events[0], event=event),), tick=3), graph)
    issue, own = pending.events
    event = h.Event(42)
    yield replace(pending, tick=4, events=(
        replace(issue, event=event, end=2),
        replace(own, event=h.Event(9), start=2, end=4, dependencies=(h.Dependency("data", event),)),
    ), final=replace(pending.final, pending=(replace(pending.final.pending[0], event=event),)))


_MAPPING = ("__getitem__", "get", "keys", "items", "__iter__", "__len__", "__contains__")
_SEQUENCE = ("__iter__", "__getitem__", "__len__")


def _containers(raw: h.Wire, base: type, method: str, counts: list[int]) -> object:
    """Batch independent switches at every container of one kind in a single submission."""
    def switch(self: Any, *args: object) -> object:
        counts[self.index_in_test] += 1
        source = self if counts[self.index_in_test] == 1 else base()
        return getattr(base, method)(source, *args)

    view = type("View", (base,), {method: switch})

    def wrap(value: h.Wire) -> object:
        if isinstance(value, dict):
            node: Any = {k: wrap(v) for k, v in value.items()}
            if base is not dict:
                return node
        elif isinstance(value, tuple):
            node = tuple(wrap(v) for v in value)
            if base is dict:
                return node
        else:
            return value
        wrapped = view(node)
        wrapped.index_in_test = len(counts)
        counts.append(0)
        return wrapped

    return wrap(raw)


def _scalars(raw: h.Wire, calls: Counter[str]) -> Iterator[object]:
    """One position per trial. Each hook switches independently, none may run."""
    def switch(method: str) -> Callable[..., object]:
        def answer(self: Any, *args: object) -> object:
            calls[method] += 1
            if method == "__class__":
                return self.claimed if calls[method] == 1 else object
            if method == "__hash__":
                return calls[method]
            return calls[method] == 1

        return answer

    meta = type("Kind", (type,), {
        "__eq__": switch("meta_eq"),
        "__hash__": type.__hash__,
        "__instancecheck__": switch("__instancecheck__"),
        "__subclasscheck__": switch("__subclasscheck__"),
    })
    stand_in = meta("Scalar", (str,), {
        "__eq__": switch("__eq__"),
        "__hash__": switch("__hash__"),
        "__class__": property(switch("__class__")),
    })

    def hostile(value: object) -> object:
        item = stand_in(str(value))
        item.claimed = type(value)
        return item

    def changed(value: h.Wire) -> Iterator[object]:
        if isinstance(value, dict):
            pairs: list[tuple[object, object]] = list(value.items())
            for i, (key, child) in enumerate(value.items()):
                yield _Pairs([*pairs[:i], (hostile(key), child), *pairs[i+1:]])
                for sub in changed(child):
                    yield {**value, key: sub}
        elif isinstance(value, tuple):
            for i, child in enumerate(value):
                for sub in changed(child):
                    yield (*value[:i], sub, *value[i+1:])
        else:
            yield hostile(value)

    yield from changed(raw)


def test_canonical_sweep() -> None:
    totals: Counter[str] = Counter()
    for history in _seeds():
        raw = h.encode_history(history)
        for base, methods in ((dict, _MAPPING), (list, _SEQUENCE), (tuple, _SEQUENCE)):
            for method in methods:
                counts: list[int] = []
                result = _check(_containers(raw, base, method, counts), history)
                totals[result.verdict] += 1
                assert result.verdict in ("VALID", "PREFIX") and result.history == history
                traversal = "items" if base is dict else "__iter__"
                assert counts and all(n == int(method == traversal) for n in counts), (base, method, counts)
        calls: Counter[str] = Counter()
        for trial in _scalars(raw, calls):
            result = _check(trial, history)
            totals[result.verdict] += 1
            assert result.verdict == "INVALID" and not calls, (result, calls)
    print("canonical sweep", dict(totals))


def _nest(depth: int, value: h.Wire) -> h.Wire:
    for _ in range(depth):
        value = (value,)
    return value


_ENTRY_POINTS = (h.decode_history, h.check_publish)
type _Check = Callable[[Mapping[str, object], h.Fixture], h.Result]


@pytest.mark.parametrize("check", _ENTRY_POINTS)
@pytest.mark.parametrize("depth,extra", [(10000, 0), (320, 320)])
def test_expanded_depth(check: _Check, depth: int, extra: int) -> None:
    history = _publish() if check is h.check_publish else _reader()
    raw = h.encode_history(history)
    step = _node(raw, "events", 0)
    shared = _nest(depth, 1)
    if extra:
        step["arguments"] = (shared,)
    step["result"] = _nest(extra, shared)
    # Reject during capture, even if a field-level fallback could mask the bug.
    with patch.object(h._Decoder, "record", side_effect=AssertionError("decoded too early")):
        result = check(raw, history.fixture)
    assert result.verdict == "INVALID" and result.event == h.Event(1)
    assert "events[0].result" in result.reason


def test_field_overflow_only() -> None:
    history = _reader()
    raw = h.encode_history(history)
    field = h._Decoder.field

    def overflow(self: h._Decoder, schema: object, value: object, path: str,
                 event: h.Event | None) -> h._Fact:
        if path == "events[0].result":
            raise RecursionError
        return field(self, schema, value, path, event)

    with patch.object(h._Decoder, "field", overflow):
        result = h.decode_history(raw, history.fixture)
        assert result == h.Result("INVALID", "invalid events[0].result", h.Event(1))
    with patch.object(h, "_boundary", side_effect=RecursionError), pytest.raises(RecursionError):
        h.decode_history(raw, history.fixture)


class _Marker(Exception):
    pass


def _late_class(domain: type, calls: Counter[str]) -> type:
    def compare(self: object, other: object) -> bool:
        calls["eq"] += 1
        raise _Marker

    def hash_id(self: object) -> int:
        calls["hash"] += 1
        raise _Marker

    return type("Late", (domain,), {"__slots__": (), "__eq__": compare, "__hash__": hash_id})


class _LateFeed:
    def __init__(self, raw: Mapping[str, object], item: object, late: type) -> None:
        self.raw = raw
        self.item = item
        self.late = late

    def items(self) -> Iterator[tuple[str, object]]:
        yield from self.raw.items()
        object.__setattr__(self.item, "__class__", self.late)


class _EarlyFeed(_LateFeed):
    def items(self) -> Iterator[tuple[str, object]]:
        object.__setattr__(self.item, "__class__", self.late)
        yield from self.raw.items()


@pytest.mark.parametrize("check", _ENTRY_POINTS)
@pytest.mark.parametrize("path", ["fixture.epoch", "fixture.initial.bindings[0].source"])
def test_authority_alias(check: _Check, path: str) -> None:
    calls: Counter[str] = Counter()
    for detached in (True, False):
        history = deepcopy(_publish() if path == "fixture.epoch" and check is h.check_publish else _reader())
        raw = h.encode_history(history)
        if path == "fixture.epoch":
            item = _node(raw, "events", 0)["epoch"]
            assert item is history.fixture.epoch
            del _node(raw, "fixture")["epoch"]
        else:
            item = _node(raw, "events", 0, "reads", 0)["source"]
            assert item is history.fixture.initial.bindings[0].source
            del _node(raw, "fixture", "initial", "bindings", 0)["source"]
        fixture = deepcopy(history.fixture) if detached else history.fixture
        late = _late_class(type(item), calls)
        feed = _LateFeed(raw, item, late)
        assert check(cast(Any, feed), fixture) == h.Result("HELD", f"missing {path}")
        assert type(item) is late and not calls


def test_control_alias() -> None:
    # A caller may also be submitting a control itself. Use private test data.
    history = deepcopy(_reader())
    raw = h.encode_history(history)
    calls: Counter[str] = Counter()
    feed = _LateFeed(raw, history.fixture.epoch, _late_class(h.Epoch, calls))
    with patch.object(h, "_LOCAL_FIXTURES", {history.fixture.name: history}):
        result = h.decode_history(cast(Any, feed), history.fixture)
    assert result.history == _reader() and result.verdict == "VALID" and not calls


def test_authority_validated_before_supplier() -> None:
    history = deepcopy(_reader())
    raw = h.encode_history(_reader())
    calls: Counter[str] = Counter()
    source = history.fixture.initial.bindings[0].source
    object.__setattr__(source, "value", True)
    feed = _LateFeed(raw, history.fixture.epoch, _late_class(h.Epoch, calls))
    for check in _ENTRY_POINTS:
        result = check(cast(Any, feed), history.fixture)
        assert result.verdict == "INVALID" and "fixture" in result.reason
        assert type(history.fixture.epoch) is h.Epoch and not calls


def test_marker_detached() -> None:
    history = _reader()
    raw = h.encode_history(history)
    # Do not change the module's actual singleton.
    marker = object.__new__(type(h.MISSING))
    _node(raw, "events", 0)["epoch"] = marker
    calls: Counter[str] = Counter()
    feed = _LateFeed(raw, marker, _late_class(type("Base", (), {}), calls))
    with patch.object(h, "MISSING", marker):
        result = h.decode_history(cast(Any, feed), history.fixture)
    assert result == h.Result("HELD", "missing events[0].epoch", h.Event(1)) and not calls


def _hostile() -> object:
    """All special operations on the instance, including attribute access, raise."""
    def fail(*args: object, **kwargs: object) -> None:
        raise _Marker

    methods = {name: fail for base in (object, int, float, str, dict, list, set, type)
               for name in vars(base) if name.startswith("__") and callable(vars(base)[name])}
    methods.update(dict.fromkeys(("__next__", "__enter__", "__exit__", "__await__",
                                  "__aiter__", "__anext__", "__aenter__", "__aexit__"), fail))
    return object.__new__(type("Hostile", (), methods))


def _positions(value: h.Wire, replacement: object, path: str = "") -> Iterator[tuple[str, object]]:
    """One replacement at a time, including the root and unhashable keys."""
    yield path or "history", replacement
    if isinstance(value, dict):
        for key, item in value.items():
            rest = value.copy()
            del rest[key]
            yield path or "history", _Pairs([(replacement, item), *rest.items()])
            name = f"{path}.{key}" if path else key
            for location, child in _positions(item, replacement, name):
                yield location, {key: child, **rest}
    elif isinstance(value, tuple):
        for i, element in enumerate(value):
            for location, child in _positions(element, replacement, f"{path}[{i}]"):
                yield location, (*value[:i], child, *value[i+1:])


@pytest.mark.parametrize("check", _ENTRY_POINTS)
def test_verdict_sweep(check: _Check) -> None:
    totals: Counter[tuple[str, str]] = Counter()
    calls: Counter[str] = Counter()
    late = _late_class(h.Epoch, calls)
    shared = _nest(320, 1)
    for history in _seeds():
        raw = h.encode_history(history)
        epoch = h.Epoch(history.fixture.epoch.value)
        fixture = replace(history.fixture, epoch=epoch)
        for tag, replacement in (("depth", (shared, _nest(320, shared))),
                                 ("alias", epoch), ("hostile", _hostile())):
            for path, changed in _positions(raw, replacement):
                if replacement is epoch and path != "history":
                    # Switch on entry to the supplier in incompatible slots. In
                    # epoch slots switch on exit and leave a hole to be located.
                    if path.endswith(".epoch"):
                        changed = cast(dict[str, object], changed)
                        changed["fixture"] = dict(_node(changed, "fixture"), digest=h.MISSING)
                        changed = _LateFeed(changed, epoch, late)
                    else:
                        changed = _EarlyFeed(cast(Mapping[str, object], changed), epoch, late)
                try:
                    result = check(cast(Any, changed), fixture)
                finally:
                    object.__setattr__(epoch, "__class__", h.Epoch)
                assert type(result) is h.Result and result.verdict in ("INVALID", "HELD")
                location = "fixture.digest" if result.verdict == "HELD" else path
                assert location in result.reason and not calls, (tag, path, result, calls)
                totals[tag, result.verdict] += 1
    print("verdict sweep", check.__name__, dict(totals))


@pytest.mark.parametrize("check", _ENTRY_POINTS)
def test_large_diagnostic_integers(check: _Check) -> None:
    huge = 10**5000
    history = _reader()
    raw = h.encode_history(history)
    _node(raw, "events", 0, "reads", 0)["source"] = h.Source(huge)
    result = check(raw, history.fixture)
    assert result.verdict == "INVALID" and result.event == h.Event(1)
    assert "fabricated source" in result.reason

    debit = _debit()
    raw = h.encode_history(debit)
    _node(raw, "final", "debits", 0).update(number=huge, due=-1)
    result = check(raw, debit.fixture)
    assert result.verdict == "INVALID" and "overdue debit" in result.reason

    graph = replace(debit.final, debits=(replace(debit.final.debits[0], event=h.Event(huge)),))
    altered = _graph(debit, graph)
    result = check(h.encode_history(altered), altered.fixture)
    assert result.verdict == "INVALID" and "wrong debit event" in result.reason
