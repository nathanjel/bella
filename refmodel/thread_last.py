"""Foreign last release and the W1 list replacement (packet A, 2a and 2b).

The list item starts on the creator's account. Removing it transfers that
one edge to the deleting generation as a debit. Payment and zero are
substeps of the same visible effect for delete and clear. Only a W1
replacement can keep the displaced edge charged across a weak upgrade.
"""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
from operator import attrgetter
from typing import cast

from refmodel import histories as h

_DELETE = sha256(b"C-9-31: del sole[0], del, newer, older, plain").hexdigest()
_CLEAR = sha256(b"AZ 8: clear, del, new, old, successor, local, joined").hexdigest()


# Both scripts have the same two roots and the same visible transitions.
_BOX, _TARGET = h.Root(1), h.Root(2)
_FULL = h.Binding(_BOX, "items", h.Version(0), h.Source(0), (_TARGET,))
_LIVE = h.Binding(_TARGET, "weak", h.Version(0), h.Source(1), "live")
_EMPTY = h.Binding(_BOX, "items", h.Version(1), h.Source(2), ())
_DEAD = h.Binding(_TARGET, "weak", h.Version(1), h.Source(3), "dead")
_REMOVE = h.Write(_FULL.version, _EMPTY, "store")
_DISCONNECT = h.Write(_LIVE.version, _DEAD, "store")


def _read(binding: h.Binding) -> h.Read:
    return h.Read(binding.root, binding.key, binding.version, binding.source, binding.value, "visible")


_ITEMS = _read(_FULL)
_DISCONNECTED = _read(_DEAD)


@lru_cache(maxsize=16)
def _graphs(parent: h.Generation, handle: h.Resource, clear: bool) -> tuple[h.Graph, h.Graph]:
    """Only these names and the choice of handles vary in the expected graphs."""
    link = h.Owned(h.Edge(1), parent)
    weak = tuple(h.Weak(h.Edge(i), _TARGET, "live", parent) for i in ((3, 4) if clear else (2, 3, 4)))
    initial = h.Graph((parent,), (_FULL, _LIVE), (), (h.ResourceState(handle, "thread", "new", None),),
                      (h.Strong(link, _BOX, _TARGET),), weak, (), (), (), ())
    final = replace(initial, bindings=(_EMPTY, _DEAD), weak=tuple(replace(w, phase="dead") for w in weak),
                    strong=(), resources=(h.ResourceState(handle, "thread", "joined", None),))
    return initial, final


def _difference(actual: object, expected: object, path: str) -> str | None:
    """Locate a changed typed leaf. In particular 0 and False differ."""
    if actual is expected:
        return None
    if type(actual) is not type(expected):
        return path
    if isinstance(expected, tuple) and isinstance(actual, tuple):
        if len(actual) != len(expected):
            return path
        for i, (a, b) in enumerate(zip(actual, expected, strict=True)):
            if (diff := _difference(a, b, f"{path}[{i}]")) is not None:
                return diff
    elif isinstance(expected, h._Record):
        for key in h._hints(type(expected)):
            if (diff := _difference(getattr(actual, key), getattr(expected, key), f"{path}.{key}")) is not None:
                return diff
    elif actual != expected:
        return path
    return None


class _Stop(Exception):
    def __init__(self, reason: str, step: h.Step | h.Debit | None = None) -> None:
        self.result = h.Result("INVALID", reason, step.event if step else None)


def _unpaid(debit: h.Debit, tick: int) -> h.Result:
    status = "overdue" if tick > debit.due else "unpaid"
    return h.Result("INVALID", f"{status} debit {h._number(debit.number)}", debit.event)


def _outstanding(history: h.History) -> h.Result | None:
    if history.complete:
        for step in history.events:
            if step.end is None:
                return h.Result("INVALID", f"unfinished {step.operation}", step.event)
    for path, graph in (("fixture.initial", history.fixture.initial), ("final", history.final)):
        numbers: set[int] = set()
        edges: set[h.Edge] = set()
        for i, debit in enumerate(graph.debits):
            if debit.number in numbers or debit.edge in edges:
                raise _Stop(f"duplicate debit at {path}.debits[{i}]", debit)
            numbers.add(debit.number)
            edges.add(debit.edge)

    for debit in history.final.debits:
        if history.complete or history.tick > debit.due:
            return _unpaid(debit, history.tick)
    return None


def _check_slots(history: h.History) -> None:
    """Check occupied positions without assuming a particular script or deadline."""
    events = {step.event: i for i, step in enumerate(history.events)}
    slots: set[tuple[h.Generation, int, int]] = set()
    previous: dict[h.Generation, h.Step] = {}
    point = 0
    for i, step in enumerate(history.events):
        actor, op = step.generation, step.operation
        last = previous.get(actor)
        slot = (actor, step.invocation, step.substep)
        if slot in slots:
            raise _Stop(f"duplicate {op} invocation", step)
        slots.add(slot)
        if last is not None and last.end is None:
            raise _Stop(f"unfinished {last.operation}", last)
        point = max(point, step.start)
        if (step.start < 0 or step.start > history.tick
                or step.end is not None and not point <= step.end <= history.tick
                or last and last.end is not None and last.end > step.start):
            raise _Stop(f"wrong {op} interval", step)
        if step.po < 0 or last and step.po <= last.po:
            raise _Stop(f"wrong {op} po", step)
        if step.sequence < 0 or last and step.sequence <= last.sequence:
            raise _Stop(f"wrong {op} sequence", step)
        if step.substep < 0 or last and step.invocation == last.invocation and step.substep < last.substep:
            raise _Stop(f"wrong {op} substep", step)
        if step.end is None and step.phase == "return" or step.end is not None and step.phase == "pending":
            raise _Stop(f"wrong {op} phase", step)
        # Last is serialized in effect order. An absent endpoint is not
        # evidence, but an occupied one cannot be its own or a later effect.
        if step.cause is not None and events.get(step.cause, -1) >= i:
            raise _Stop(f"wrong {op} cause", step)
        if step.callback is not None and events.get(step.callback, -1) >= i:
            raise _Stop(f"wrong {op} callback", step)
        for j, dep in enumerate(step.dependencies):
            if events.get(dep.event, -1) >= i:
                raise _Stop(f"wrong {op} dependencies[{j}].event", step)
        previous[actor] = step


def _unclassified(history: h.History, field: str) -> h.Result:
    if unpaid := _outstanding(history):
        return unpaid
    seen: set[h.Event] = set()
    for step in history.events:
        if step.event in seen:
            raise _Stop("duplicate event", step)
        seen.add(step.event)
    return h.Result("HELD", f"unclassified fixture.{field}", history=history)


def _check_ledger(history: h.History) -> None:
    """Reconcile supplied evidence even when the script cannot be selected."""
    initial, final = history.fixture.initial, history.final
    inherited = {d.number: d for d in initial.debits}
    paid: set[tuple[int, h.Edge]] = set()
    consumed: set[h.Edge] = set()
    removals: dict[tuple[h.Generation, int], h.Step] = {}
    by_number: dict[int, h.Step] = {}
    charged: dict[h.Edge, h.Step] = {}
    owners = {link.owned.edge: link.target for link in initial.strong}
    owners.update((d.edge, d.target) for d in initial.debits)
    disconnected: dict[h.Root, h.Step] = {}
    for step in history.events:
        call = (step.generation, step.invocation)
        origin = removals.get(call)
        if step.operation == "return" and origin is not None and origin in charged.values():
            raise _Stop("missing payment", step)
        if step.operation == "weak":
            target = _check_weak(step, charged, disconnected)
        else:
            target = step.result if isinstance(step.result, h.Root) else None
        here: set[h.Change] = set()
        for change in step.ownership:
            action, owned = change.action, change.owned
            if action in ("detach", "join"):
                if owned.edge in consumed:
                    raise _Stop(f"duplicate {action}", step)
                consumed.add(owned.edge)
            if change in here:
                raise _Stop("duplicate payment" if action == "pay" else f"duplicate {action}", step)
            here.add(change)
            if action == "take" and target is not None:
                owners[owned.edge] = target
            # A remove paired with a debit keeps the displaced edge
            # charged, even when it changes payer. Only pay releases it.
            if action == "drop" or action == "remove" and not any(
                c.action == "debit" and c.owned.edge == owned.edge for c in step.ownership
            ):
                owners.pop(owned.edge, None)
            if action == "debit":
                if owned.edge in charged:
                    raise _Stop("duplicate debit", step)
                charged[owned.edge] = step
                if step.operation in ("replace", "delete", "clear"):
                    removals[call] = step
                    if step.arguments and type(number := step.arguments[-1]) is int:
                        if number in by_number:
                            raise _Stop("duplicate debit", step)
                        by_number[number] = step
                if owned.generation != step.generation:
                    raise _Stop(f"wrong {step.operation} debit payer", step)
            if action == "pay":
                if step.arguments and type(number := step.arguments[0]) is int:
                    key = (number, owned.edge)
                    if key in paid:
                        raise _Stop("duplicate payment", step)
                    paid.add(key)
                    if number in inherited:
                        _check_carried_payment(step, owned, inherited[number])
                if owned.generation != step.generation:
                    raise _Stop("wrong pay generation", step)
                charged.pop(owned.edge, None)
                owners.pop(owned.edge, None)

        if step.operation == "pay":
            if origin is None and step.arguments and type(step.arguments[0]) is int:
                origin = by_number.get(step.arguments[0])
            if origin is not None:
                _check_payment(step, origin)
        for i, write in enumerate(step.writes):
            if write.after.key == "weak" and write.after.value == "dead":
                if write.after.root in owners.values():
                    raise _Stop(f"wrong {step.operation} writes[{i}]", step)
                disconnected[write.after.root] = step

    for i, debt in enumerate(final.debits):
        path = f"final.debits[{i}]"
        if (debt.number, debt.edge) in paid:
            raise _Stop(f"paid {path}", debt)
        if debt.number in inherited and (diff := _difference(debt, inherited[debt.number], path)):
            raise _Stop(f"wrong {diff}", debt)
        origin = by_number.get(debt.number) or charged.get(debt.edge)
        if origin is not None:
            _check_debit(debt, origin, path)
    for i, link in enumerate(final.strong):
        if link.target in disconnected:
            raise _Stop(f"wrong final.strong[{i}].target", disconnected[link.target])
    for i, weak in enumerate(final.weak):
        if weak.target in disconnected and weak.phase != "dead":
            raise _Stop(f"wrong final.weak[{i}].phase", disconnected[weak.target])
    for i, binding in enumerate(final.bindings):
        if binding.root in disconnected and binding.key == "weak" and binding.value != "dead":
            raise _Stop(f"wrong final.bindings[{i}].value", disconnected[binding.root])


def _check_weak(step: h.Step, charged: dict[h.Edge, h.Step], disconnected: dict[h.Root, h.Step]) -> h.Root | None:
    """Return the target established by the response or a pending counted upgrade."""
    takes = [c.owned for c in step.ownership if c.action == "take"]
    for i, read in enumerate(step.reads):
        if read.key == "weak" and read.value == "live" and read.root in disconnected:
            raise _Stop(f"wrong weak reads[{i}].value", step)
    dead = any(r.key == "weak" and r.value == "dead" for r in step.reads)
    if dead or any(root in disconnected for root in step.roots):
        if step.result is not None:
            raise _Stop("upgrade after unrescued payment", step)
        if takes:
            raise _Stop("wrong weak ownership", step)
    if isinstance(step.result, h.Root):
        if any(r.key == "weak" and r.root != step.result for r in step.reads):
            raise _Stop("wrong weak result", step)
        if any(owned.edge in charged for owned in takes):
            raise _Stop("weak take reuses charged edge", step)
        if step.end is not None and (len(takes) != 1 or takes[0].generation != step.generation):
            raise _Stop("wrong weak ownership", step)
        return step.result
    if step.result is None and takes:
        if step.end is not None:
            raise _Stop("wrong weak result", step)
        # A pending response may omit the result even after the take.
        # Charge only a target identified by the recorded live reads.
        live = {r.root for r in step.reads if r.key == "weak" and r.value == "live"}
        if len(live) == 1:
            return live.pop()
    return None


def _check_debit(debt: h.Debit, origin: h.Step, path: str) -> None:
    """Only match the debit being described, never borrow a missing deadline."""
    if origin.operation not in ("replace", "delete", "clear"):
        return
    changes = [c.owned for c in origin.ownership if c.action == "debit"]
    if len(changes) != 1:
        return
    number = origin.arguments[-1] if origin.arguments else None
    if debt.event != origin.event:
        raise _Stop(f"wrong {path}.event", origin)
    expected = replace(debt, edge=changes[0].edge, payer=changes[0].generation)
    if type(number) is int:
        expected = replace(expected, number=number)
    if len(origin.roots) == 2:
        expected = replace(expected, root=origin.roots[0], target=origin.roots[1])
    if len(origin.writes) == 1:
        expected = replace(expected, version=origin.writes[0].after.version)
    if diff := _difference(debt, expected, path):
        raise _Stop(f"wrong {diff}", debt)


def _check_carried_payment(step: h.Step, owned: h.Owned, debt: h.Debit) -> None:
    if owned.edge != debt.edge:
        raise _Stop("wrong pay ownership", step)
    if step.generation != debt.payer:
        raise _Stop("wrong pay generation", step)
    if len(step.arguments) > 1 and not h._same(step.arguments[1], debt.version.value):
        raise _Stop("wrong pay arguments[1]", step)
    if step.start > debt.due:
        raise _Stop("deferred payment", step)


def _check_payment(step: h.Step, origin: h.Step) -> None:
    if step.cause is not None and step.cause != origin.event:
        raise _Stop("wrong pay cause", step)
    if step.generation != origin.generation:
        raise _Stop("wrong pay generation", step)
    if step.invocation != origin.invocation:
        raise _Stop("wrong pay invocation", step)
    if origin.arguments and step.arguments and not h._same(step.arguments[0], origin.arguments[-1]):
        raise _Stop("wrong pay arguments[0]", step)
    if len(origin.writes) == 1 and len(step.arguments) > 1:
        if not h._same(step.arguments[1], origin.writes[0].after.version.value):
            raise _Stop("wrong pay arguments[1]", step)
    if step.roots and origin.roots and (diff := _difference(step.roots, origin.roots, "roots")):
        raise _Stop(f"wrong pay {diff}", step)
    charges = [c.owned for c in origin.ownership if c.action == "debit"]
    for i, change in enumerate(step.ownership):
        if change.action == "pay" and change.owned not in charges:
            raise _Stop(f"wrong pay ownership[{i}].owned.edge", step)


def _facts(value: object, path: str, event: h.Event | None, depth: int) -> h._Fact:
    """Project frozen constructor records onto the decoder's common checks.

    Walk each use of a tuple, including shared subtrees, at its own depth.
    No wire mappings, missing markers or supplier code enter this path.
    """
    try:
        if depth < 0:
            raise h._Contradiction(f"invalid {path}", event)
        if isinstance(value, h._Record):
            if isinstance(value, (h.Step, h.Debit, h.GrantState, h.PendingStore, h.Obligation, h.Cut)):
                event = value.event
            record = h._Fields(type(value), path, event)
            for name in h._hints(type(value)):
                item = getattr(value, name)
                if depth and (not item or not isinstance(item, (tuple, h._Record))):
                    record.data[name] = item
                else:
                    record.data[name] = _facts(item, record.location(name), event, depth - 1)
            return record
        if isinstance(value, tuple):
            return tuple(_facts(item, f"{path}[{i}]", event, depth - 1) for i, item in enumerate(value))
        return cast(h._Fact, value)
    except RecursionError:
        raise h._Contradiction(f"invalid {path}", event) from None


def check_last(history: h.History, fixture: h.Fixture) -> h.Result:
    """Check a typed History against an independently bound Fixture.

    Pass frozen records built by the decoder or their constructors. Raw
    mappings and absent wire fields belong to decode_history.
    """
    if type(history) is not h.History or type(fixture) is not h.Fixture:
        return h.Result("HELD", "missing typed History or Fixture")
    limit = h._depth_limit()
    try:
        if history.fixture is not fixture:
            _facts(fixture, "fixture", None, limit)
        facts = _facts(history, "", None, limit)
        assert isinstance(facts, h._Fields)
        if diff := _difference(history.fixture, fixture, "fixture"):
            # Extra graph entries carry a more precise location than their collection.
            path, event = next(h._differences(facts["fixture"], fixture, "fixture", None), (diff, None))
            return h.Result("INVALID", f"wrong {path if event else diff}", event)
        if history.tick < 0:
            return h.Result("INVALID", "negative tick")
        try:
            result = _dispatch(history, fixture)
        except _Incomplete as gap:
            result = h.Result("HELD", gap.reason, gap.event, history=history)
        except _Stop as error:
            result = error.result
        # Preserve script-specific event diagnostics. An otherwise unlocated
        # graph error, or any hold, still needs the shared boundary checks.
        if result.verdict != "INVALID" or result.event is None:
            h._boundary(facts, fixture)
            h._sources(facts, fixture, False)
        if result.verdict == "HELD":
            # A classified replay already diagnoses its own fields. Before
            # withholding judgment, also cover every unconsumed entry.
            _check_slots(history)
            _check_ledger(history)
    except _Stop as error:
        return error.result
    except h._Contradiction as error:
        return error.result
    return result


def _dispatch(history: h.History, fixture: h.Fixture) -> h.Result:
    if 10 in fixture.allowed:
        for i, claim in enumerate(fixture.branches):
            if claim in ("clear", "delete", "callback", "finalizer", "cycle", "other-container", "cut-two", "holder"):
                raise _Stop(f"item 10 outside W1 at fixture.branches[{i}] ({claim})")
    if fixture.name == "W1":
        return _replay_w1(history, fixture)
    clear = fixture.name == "AZ 8"
    for field, expected in (
        ("name", "AZ 8" if clear else "C-9-31"), ("mode", "pin"),
        ("digest", _CLEAR if clear else _DELETE), ("target", "x86-64"),
        ("variant", "cpython-3.15.2"), ("allowed", ()), ("branches", ()), ("inputs", ()),
    ):
        if getattr(fixture, field) != expected:
            return _unclassified(history, field)
    return _replay(history, clear)


class _Incomplete(Exception):
    """The recording stopped before this closed script could finish."""

    def __init__(self, reason: str, event: h.Event | None = None) -> None:
        self.reason = reason
        self.event = event


# Event, actor, invocation, interval and operation are checked separately.
_FIELDS = ("epoch", "sequence", "po", "phase", "substep", "arguments", "roots", "reads", "writes",
           "dependencies", "cause", "callback", "resource", "grant", "wait", "outcome", "result",
           "error", "ownership", "cleanup", "completion")
_observed = attrgetter(*_FIELDS)


class _Script:
    """Consume the two actors' recorded substeps in effect order."""

    def __init__(self, history: h.History) -> None:
        self.history = history
        self.pos = self.point = 0
        self.returned: dict[h.Generation, int] = {}
        self.counts: dict[h.Generation, int] = {}
        self.invocations: set[tuple[h.Generation, int]] = set()
        self.call: dict[h.Generation, int] = {}
        self.window = history.fixture.name == "W1"
        self.pending: _Incomplete | None = None
        events: set[h.Event] = set()
        operations: set[str] = set()
        payments = debits = 0
        for step in history.events:
            for change in step.ownership:
                payments += change.action == "pay"
                debits += change.action == "debit"
            if payments > 1 or step.operation == "pay" and "pay" in operations:
                raise _Stop("duplicate payment", step)
            if debits > 1:
                raise _Stop("duplicate debit", step)
            if step.event in events:
                raise _Stop("duplicate event", step)
            if step.operation in operations:
                raise _Stop(f"duplicate {step.operation}", step)
            events.add(step.event)
            operations.add(step.operation)

    def current(self, op: str, actor: h.Generation | None = None) -> h.Step:
        steps = self.history.events
        if self.pos == len(steps):
            if self.pending:
                raise self.pending
            if actor is not None and (self.window or not self.history.complete):
                op = f"{op} G{h._number(actor.value)} PO{self.counts.get(actor, 0)}"
            if self.history.complete:
                raise _Stop(f"missing events.{op}")
            if op == "entry":
                op += " worker PO0"
            raise _Incomplete(f"missing events.{op}")
        s = steps[self.pos]
        if s.operation == op:
            return s
        if op == "pay":
            later = next((p for p in steps[self.pos:] if p.operation == "pay"), None)
            if later is not None:
                raise _Stop("deferred payment", later)
            raise _Stop("missing payment", s)
        if op == "del" and s.operation in ("newer", "older", "new", "old"):
            raise _Stop("callback before destructor", s)
        if op == "successor" and s.operation == "local":
            raise _Stop("local before successor", s)
        raise _Stop(f"expected {op} before {s.operation}", s)

    def expect(self, op: str, actor: h.Generation, *, roots: h.Roots = (),
               arguments: tuple[h.Value, ...] = (), read: h.Read | None = None,
               write: h.Write | None = None, ownership: tuple[h.Change, ...] = (),
               result: h.Value = None, callback: h.Event | None = None, substep: int = 0,
               resource: h.Resource | None = None, cleanup: tuple[h.Edge, ...] = (),
               completion: str | None = None, cause: h.Event | None = None) -> h.Step:
        s = self.current(op, actor)
        if s.generation != actor:
            raise _Stop("wrong destructor payer" if op == "del" else f"wrong {op} generation", s)
        if s.start < self.returned.get(actor, 0) or s.start > self.history.tick:
            raise _Stop(f"wrong {op} interval", s)
        steps = self.history.events
        self.point = max(self.point, s.start)
        if s.end is None:
            if self.history.complete or any(t.generation == actor for t in steps[self.pos + 1:]):
                raise _Stop(f"unfinished {op}", s)
        else:
            # A join can start before worker exit, but cannot return before it.
            if self.point > s.end or s.end > self.history.tick:
                raise _Stop(f"wrong {op} interval", s)
            self.returned[actor] = s.end
        if substep:
            if s.invocation != self.call.get(actor):
                raise _Stop(f"wrong {op} invocation", s)
        elif (actor, s.invocation) in self.invocations:
            raise _Stop(f"duplicate {op} invocation", s)
        self.invocations.add((actor, s.invocation))
        self.call[actor] = s.invocation
        po = self.counts.get(actor, 0)
        self.counts[actor] = po + 1
        if cause is None and self.pos:
            cause = steps[self.pos - 1].event
        reads = () if read is None else (read,)
        writes = () if write is None else (write,)
        # An open substep already fixes its call slot and operands. Its
        # effects, result and cause may be absent until the response.
        phase = "return"
        if s.end is None:
            phase = "pending"
            if s.cause is None:
                cause = None
            if s.result is None:
                result = None
            if s.completion is None:
                completion = None
            if not s.reads:
                reads = ()
            if not s.writes:
                writes = ()
            if not s.ownership:
                ownership = ()
            if not s.cleanup:
                cleanup = ()
        expected = (self.history.fixture.epoch, po, po, phase, substep, arguments, roots, reads, writes,
                    (), cause, callback, resource, None, None, None, result, None, ownership, cleanup, completion)
        actual = _observed(s)
        if actual != expected:
            for key, got, want in zip(_FIELDS, actual, expected, strict=True):
                if diff := _difference(got, want, key):
                    raise _Stop(f"wrong {op} {diff}", s)
        else:
            # Equality alone would accept 0 for False. W1 also writes
            # and observes a Boolean binding.
            if diff := _difference(s.arguments, arguments, "arguments") or _difference(s.result, result, "result"):
                raise _Stop(f"wrong {op} {diff}", s)
            if self.window:
                if diff := _difference(s.reads, reads, "reads") or _difference(s.writes, writes, "writes"):
                    raise _Stop(f"wrong {op} {diff}", s)
        if s.end is None:
            # The open step already supplies this obligation.
            if h.Obligation(s.phase, s.generation, s.event) in self.history.final.obligations:
                raise _Stop("duplicate obligation", s)
            reason = f"missing events[{self.pos}].end {op} G{h._number(actor.value)} PO{po}"
            if self.pending is None:
                self.pending = _Incomplete(reason, s.event)
            # The response is outstanding even if the operation has
            # committed. Join consumes its right without returning a value.
            if op == "entry":
                if actor not in self.history.final.live:
                    raise self.pending
            elif op == "join" or op == "exit" and s.completion is None:
                after = ("joined",) if op == "join" else ("exited", "joined")
                if not any(r.resource == resource and r.state in after for r in self.history.final.resources):
                    raise self.pending
            elif not (s.ownership or s.writes or s.result is not None or s.completion):
                # An entry alone cannot supply an ownership change or
                # write. A read-only peer may still have recorded a sample.
                if not s.reads or ownership or write is not None:
                    raise self.pending
        self.pos += 1
        return s

    def finish(self) -> h.Result:
        history = self.history
        if self.pending:
            raise self.pending
        if self.pos < len(history.events):
            extra = history.events[self.pos]
            reason = "unclassified events.operation"
            reason += f" {extra.operation} G{h._number(extra.generation.value)} PO{h._number(extra.po)}"
            return h.Result("HELD", reason, extra.event, history=history)
        if history.polls or history.cuts:
            return h.Result("HELD", "unclassified polls" if history.polls else "unclassified cuts", history=history)
        if not history.complete:
            return h.Result("HELD", "missing completion", history=history)
        return h.Result("VALID", "complete", history=history)


def _replay(history: h.History, clear: bool) -> h.Result:
    initial = history.fixture.initial
    if len(initial.live) != 1:
        raise _Stop("wrong initial.live")
    if len(initial.resources) != 1:
        raise _Stop("wrong initial.resources")
    parent, = initial.live
    handle = initial.resources[0].resource
    expected, final = _graphs(parent, handle, clear)
    # Neither closed graph has numeric Value leaves. Use the full path
    # comparison only to locate a mismatch.
    if initial != expected and (diff := _difference(initial, expected, "initial")):
        raise _Stop(f"wrong {diff}")
    if unpaid := _outstanding(history):
        return unpaid

    script = _Script(history)
    try:
        _run_last(script, clear, parent, handle)
    except _Incomplete:
        _check_cut(script, final)
        raise
    if history.final != final and (diff := _difference(history.final, final, "final")):
        raise _Stop(f"wrong {diff}")
    return script.finish()


def _check_cut(script: _Script, terminal: h.Graph) -> None:
    """Compare the graph after exactly the retained effects consumed so far."""
    history = script.history
    initial = history.fixture.initial
    graph = initial
    thread, = initial.resources
    # The worker's private local has no binding or target in these graphs.
    # Its take and cleanup are checked in the substep transcript.
    for step in history.events[:script.pos]:
        match step.operation:
            case "entry":
                thread = replace(thread, state="running", owner=step.generation)
                graph = replace(graph, live=(*initial.live, step.generation), resources=(thread,))
            case "delete" | "clear":
                number = step.arguments[-1]
                assert type(number) is int
                link, = initial.strong
                due = step.end
                if due is None:
                    # An open removal supplies an interval, not a response
                    # tick. Immediate payment is due at the removal effect.
                    due = history.tick
                    if history.final.debits and history.final.debits[0].due < step.start:
                        raise _Stop("wrong final.debits[0].due", step)
                debit = h.Debit(number, link.owned.edge, link.root, _EMPTY.version, link.target,
                                step.generation, step.event, due)
                graph = replace(graph, strong=(), bindings=(_EMPTY, _LIVE), debits=(debit,))
            case "pay":
                graph = replace(graph, debits=())
            case "disconnect":
                graph = replace(graph, bindings=terminal.bindings, weak=terminal.weak)
            case "exit":
                thread = replace(thread, state="exited", owner=None)
                graph = replace(graph, live=initial.live, resources=(thread,))
            case "join":
                graph = replace(graph, resources=terminal.resources)
    if diff := _difference(history.final, graph, "final"):
        if diff.startswith("final.debits"):
            if graph.debits:
                raise _Stop(f"wrong {diff}", graph.debits[0])
            raise _Stop("wrong final.debits[0]", history.final.debits[0])
        raise _Stop(f"wrong {diff}")


def _run_last(script: _Script, clear: bool, parent: h.Generation, handle: h.Resource) -> None:
    # objects also re-exports check_last.
    from refmodel.objects import Heap, RefClass, RefObject, RefWeak, decref, incref, weak_ref

    history = script.history
    initial = history.fixture.initial
    expect = script.expect
    strong, = initial.strong
    expect("launch", parent, resource=handle)
    entry = script.current("entry")
    worker = entry.generation
    if worker == parent:
        raise _Stop("entry reused live generation", entry)
    expect("entry", worker, resource=handle)
    local = h.Owned(h.Edge(5), worker)
    if clear:
        expect("local-set", worker, ownership=(h.Change("take", local),))
    else:
        expect("before", worker)

    # The last argument of either removal is the recorder's debit ID.
    # Charge the postimage version to the actor that removed the edge.
    op = "clear" if clear else "delete"
    recorded = script.current(op, worker)
    if not recorded.arguments or type(number := recorded.arguments[-1]) is not int:
        raise _Stop(f"missing {op} debit number", recorded)
    payer = h.Owned(strong.owned.edge, worker)
    removal = expect(op, worker, roots=(strong.root, strong.target), arguments=(number,) if clear else (0, number),
                     read=_ITEMS, write=_REMOVE,
                     ownership=(h.Change("remove", strong.owned), h.Change("debit", payer)))
    if removal.end is None:
        assert script.pending is not None
        raise script.pending
    debt = h.Debit(number, strong.owned.edge, strong.root, removal.writes[0].after.version,
                   strong.target, removal.generation, removal.event, removal.end)
    try:
        pay = expect("pay", debt.payer, roots=(debt.root, debt.target), arguments=(debt.number, debt.version.value),
                     ownership=(h.Change("pay", h.Owned(debt.edge, debt.payer)),), substep=1)
    except _Incomplete:
        if history.tick > debt.due:
            raise _Stop(f"overdue debit {h._number(debt.number)}", debt) from None
        raise
    if pay.start > debt.due or pay.end is not None and pay.end != debt.due:
        raise _Stop("deferred payment", pay)

    if history.tick > debt.due and script.pos == len(history.events):
        raise _Stop("deferred zero", pay)

    handles: dict[int, RefWeak] = {}
    zero: h.Step

    # Instrument the actual zero and weak clearing inside decref -> _dealloc.
    # RefObject still controls whether the finalizer and each callback run.
    class Marker(RefObject):
        def dealloc(self) -> None:
            nonlocal zero
            assert self.refs == 0
            zero = expect("zero", debt.payer, roots=(debt.target,), arguments=(debt.number,), substep=2)
            if zero.start > debt.due or zero.end is not None and zero.end != debt.due:
                raise _Stop("deferred zero", zero)
            super().dealloc()

        def clear_weakrefs(self) -> None:
            expect("disconnect", debt.payer, roots=(debt.target,), write=_DISCONNECT, substep=4)
            super().clear_weakrefs()

    def finalize(obj: RefObject) -> None:
        expect("del", debt.payer, roots=(debt.target,), result=True, callback=zero.event, substep=3)

    def callback(ref: RefWeak) -> None:
        assert all(w.target is None for w in handles.values())
        edge = next(i for i, handle in handles.items() if handle is ref)
        newer, older = ("new", "old") if clear else ("newer", "older")
        expect(newer if edge == 4 else older, debt.payer, roots=(debt.target,), arguments=(edge,), read=_DISCONNECTED,
               result=(True, ref() is None), callback=zero.event, substep=5 if edge == 4 else 6)

    heap = Heap()
    marker = Marker(RefClass("Marker", attrs={"__del__": finalize}, heap=heap))
    incref(marker)  # the sole counted edge
    for w in initial.weak:
        handles[w.edge.value] = weak_ref(marker, None if w.edge.value == 2 else callback)
    decref(marker)
    assert marker.finalized and not marker.alive and not heap.delete_later
    observed = (3, 4) if clear else (2,)
    expect("successor", worker, roots=(debt.target,), arguments=observed, read=_DISCONNECTED,
           result=all(handles[i]() is None for i in observed))
    if clear:
        # AZ 8 measured same ident, different current Thread, original
        # still alive, and native thread count zero, in that order.
        expect("local", worker, ownership=(h.Change("drop", local),), cleanup=(local.edge,), result=(True, False, True, 0))
    expect("cleanup", worker)
    expect("exit", worker, resource=handle, completion="actual")
    expect("join", parent, resource=handle)
    expect("joined", parent, resource=handle, result=False)


_WRITER, _READER = h.Generation(1), h.Generation(2)
_THREAD = h.Resource(1)
_RUNNING = h.ResourceState(_THREAD, "thread", "running", _READER)
_LINK = h.Strong(h.Owned(h.Edge(1), _WRITER), _BOX, _TARGET)
_PLAIN = h.Weak(h.Edge(2), _TARGET, "live", _WRITER)
_TEMP = h.Strong(h.Owned(h.Edge(3), _READER), h.Root(5), _TARGET)
_SAVED = h.Strong(h.Owned(h.Edge(4), _READER), h.Root(6), _TARGET)
_HOLDER = h.Strong(h.Owned(h.Edge(5), _WRITER), h.Root(4), _TARGET)
_REPLACED = replace(_EMPTY, value=(None,))
_UNSET = h.Binding(h.Root(3), "s", h.Version(0), h.Source(4), None)
_TESTED = h.Binding(_UNSET.root, "s", h.Version(1), h.Source(5), True)
_WRITER_BOUND = (3, 8)


@lru_cache(maxsize=6)
def _w1_fixture(branch: str) -> h.Fixture:
    """One bounded witness per branch. No hidden target, edges or writer deadline."""
    pin = branch in ("skip", "dead")
    strong = (_LINK, _HOLDER) if branch == "holder" else (_LINK,)
    initial = h.Graph((_WRITER, _READER), (_FULL, _LIVE, _UNSET), (), (_RUNNING,),
                      strong, (_PLAIN,), (), (), (), ())
    evidence = f"W1/{branch}: a=[X()]; w=weakref.ref(a[0]); a[0]=None"
    return h.Fixture("W1", "pin" if pin else "compiled", sha256(evidence.encode()).hexdigest(),
                     () if pin or branch == "holder" else (10,), (branch,), "x86-64",
                     "cpython-3.15.2" if pin else "model", h.Epoch(1), initial,
                     (h.Input("writer-bound", _WRITER_BOUND),))


def _replay_w1(history: h.History, fixture: h.Fixture) -> h.Result:
    from refmodel.objects import Heap, RefClass, RefObject, decref, incref, weak_ref

    branch = fixture.branches[0] if len(fixture.branches) == 1 else ""
    if branch not in ("skip", "dead", "no-rescue", "rescue", "speculative", "holder"):
        return _unclassified(history, "branches")
    canonical = _w1_fixture(branch)
    if diff := _difference(fixture, canonical, "fixture"):
        return _unclassified(history, diff.removeprefix("fixture."))
    if unpaid := _outstanding(history):
        return unpaid

    script = _Script(history)
    expect = script.expect
    heap = Heap()
    target = RefObject(RefClass("X", heap=heap))
    initial = canonical.initial
    strong = list(initial.strong)
    for _ in strong:
        incref(target)
    weak = weak_ref(target)
    debt: h.Debit | None = None
    immediate: int | None = None
    items, slot = _FULL, _UNSET
    thread = _RUNNING
    live = initial.live

    def load() -> None:
        old = items is _FULL
        value = _TARGET if old else None
        expect("slot", _READER, roots=(_BOX,), arguments=(0,), read=_read(items), result=value,
               ownership=(h.Change("take", _TEMP.owned),) if old else ())
        if old:
            incref(target)
            strong.append(_TEMP)
        expect("is-none", _READER, arguments=(value,), result=value is None,
               ownership=(h.Change("drop", _TEMP.owned),) if old else ())
        if old:
            strong.remove(_TEMP)
            decref(target)

    def call_weak() -> None:
        nonlocal slot
        call = script.current("weak", _READER)
        found = weak()
        if found is None and call.result is not None:
            raise _Stop("upgrade after unrescued payment", call)
        if found is not None:
            assert found is target
            if debt and any(c.action == "take" and c.owned.edge == debt.edge for c in call.ownership):
                raise _Stop("weak take reuses charged edge", call)
        expect("weak", _READER, roots=(_TARGET,), arguments=(_PLAIN.edge.value,),
               read=_DISCONNECTED if found is None else _read(_LIVE),
               result=None if found is None else _TARGET,
               ownership=() if found is None else (h.Change("take", _SAVED.owned),))
        if found is not None:
            # RefWeak.__call__ alone has no counted effect in the model.
            incref(found)
            strong.append(_SAVED)
        else:
            expect("test", _READER, roots=(_UNSET.root,), arguments=(None,),
                   write=h.Write(_UNSET.version, _TESTED, "store"), result=True)
            slot = _TESTED

    def drop(op: str, edge: h.Strong) -> None:
        expect(op, edge.owned.generation, roots=(_TARGET,), ownership=(h.Change("drop", edge.owned),),
               write=_DISCONNECT if target.refs == 1 else None)
        strong.remove(edge)
        decref(target)

    def run() -> None:
        nonlocal debt, immediate, items, live, thread
        if branch == "skip":
            load()
        if branch == "speculative":
            expect("probe", _READER, roots=(_BOX,), read=_ITEMS)

        start, bound = _WRITER_BOUND
        removal = script.current("replace", _WRITER)
        if len(removal.arguments) != 3 or type(number := removal.arguments[2]) is not int:
            raise _Stop("missing replace debit number", removal)
        if removal.start != start or removal.end is not None and removal.end > bound:
            raise _Stop("wrong replace interval", removal)
        expect("replace", _WRITER, roots=(_BOX, _TARGET), arguments=(0, None, number),
               read=_ITEMS, write=h.Write(_FULL.version, _REPLACED, "store"),
               ownership=(h.Change("remove", _LINK.owned), h.Change("debit", _LINK.owned)))
        # Removal changes the account, not the count. The immediate rows
        # have no exception for an intervening observation.
        items = _REPLACED
        strong.remove(_LINK)
        if not canonical.allowed:
            immediate = removal.end
        debt = h.Debit(number, _LINK.owned.edge, _BOX, items.version, _TARGET,
                       removal.generation, removal.event, bound)
        if branch == "rescue":
            load()
            call_weak()

        pay = script.current("pay", debt.payer)
        latest = debt.due if immediate is None else immediate
        if pay.start > latest or pay.end is not None and pay.end > latest:
            raise _Stop("deferred payment", pay)
        expect("pay", debt.payer, roots=(debt.root, debt.target), substep=1, cause=debt.event,
               arguments=(debt.number, debt.version.value),
               ownership=(h.Change("pay", h.Owned(debt.edge, debt.payer)),),
               write=_DISCONNECT if target.refs == 1 else None)
        debt = None
        decref(target)
        assert target.refs == len(strong) and (weak.target is target) == bool(strong)
        returned = script.current("return", _WRITER)
        if returned.start > bound or returned.end is not None and returned.end != bound:
            raise _Stop("wrong return interval", returned)
        expect("return", _WRITER, substep=2)

        if branch == "speculative":
            expect("validate", _READER, roots=(_BOX,), read=_read(items), result=False)
        if branch not in ("skip", "rescue"):
            load()
            call_weak()
        if _SAVED in strong:
            drop("release", _SAVED)
        expect("exit", _READER, resource=_THREAD, completion="actual")
        live = (_WRITER,)
        thread = replace(thread, state="exited", owner=None)
        expect("join", _WRITER, resource=_THREAD)
        thread = replace(thread, state="joined")
        if _HOLDER in strong:
            drop("drop-holder", _HOLDER)
        expect("observe", _WRITER, roots=(slot.root,), read=_read(slot), result=slot.value)

    gap: _Incomplete | None = None
    try:
        run()
    except _Incomplete as missing:
        gap = missing
    if debt and history.tick > debt.due:
        return _unpaid(debt, history.tick)
    if debt and immediate is not None and history.tick > immediate:
        raise _Stop("deferred payment", debt)
    assert target.refs == len(strong) + int(debt is not None)
    assert (weak.target is target) == target.alive == bool(target.refs) and not heap.delete_later
    phase = _LIVE if target.alive else _DEAD
    final = replace(initial, live=live, bindings=(items, phase, slot), resources=(thread,),
                    strong=tuple(strong), weak=(replace(_PLAIN, phase="live" if target.alive else "dead"),),
                    debits=(debt,) if debt else ())
    if diff := _difference(history.final, final, "final"):
        raise _Stop(f"wrong {diff}", debt if diff.startswith("final.debits") else None)
    if gap:
        raise gap
    return script.finish()
