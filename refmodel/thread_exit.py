"""Finite shutdown replays. Only AZ 12 permits a launch from the handler.

The model expands each closed fixture independently of the submitted events.
Effect references below are operation names until matched to local Event IDs.
The shutdown resource records main's done signal, unused hooks, ordinary
registrations (oldest first), and the final admission fence, in that order.
"""

from dataclasses import dataclass, replace
from functools import cache
from hashlib import sha256
from types import MappingProxyType
from typing import cast

from refmodel import histories as h

_MAIN, _WORKER = h.Generation(1), h.Generation(2)
_EXIT, _GATE, _HANDLE = h.Resource(1), h.Resource(2), h.Resource(3)
_MODULE, _WRAPPER, _REPLACEMENT = h.Root(1), h.Root(2), h.Root(3)
_LIST, _LAST = h.Root(4), h.Root(5)
_PUBLIC = h.Binding(_MODULE, "_shutdown", h.Version(0), h.Source(0), _WRAPPER)
_STATE = h.Owned(h.Edge(1), _WORKER)
_RIGHT = h.Owned(h.Edge(2), _WORKER)
_SOLE = h.Owned(h.Edge(3), _MAIN)
# AZ record 12 without the newline and again.out with its final newline.
_DIGESTS = MappingProxyType({
    "AZ-12": "301c68e62fd9df7d4b012680ed61c3e5403287fc6ceef91cd13864e84195bec1",
    "post-clear": "b78ff19cd3481fb5d3a027057b4f40fdd84e6a77e986d9cac413cd4e5a54e049",
    "empty-tail": sha256(b"empty-tail: ordinary and no registration").hexdigest(),
    "handler": sha256(b"D-83: direct helper saved alias raw argument invalid finalizing").hexdigest(),
})
# Stipulated arguments for the isolated P fixture. Item 76 specifies the class only.
_REFUSAL = ("no thread launch in exit handler",)


@dataclass(frozen=True)
class _Effect:
    name: str
    actor: h.Generation
    po: int
    after: h.Graph
    arguments: tuple[h.Value, ...]
    result: h.Value
    resource: h.Resource
    roots: h.Roots
    reads: tuple[h.Read, ...]
    writes: tuple[h.Write, ...]
    cause: str | None
    callback: str | None
    completion: str | None
    ownership: tuple[h.Change, ...]
    cleanup: tuple[h.Edge, ...]
    error: h.Error | None


@cache
def _script(row: str, inside: bool = False) -> tuple[h.Fixture, tuple[_Effect, ...]]:
    """Run the closed program, recording the graph at every possible cut."""
    az = row == "AZ-12"
    manual = row == "handler"
    hooks = ["pre1", "pre2"]
    callbacks = ["ordinary"]
    if az:
        callbacks.append("start")
    binding = _PUBLIC
    main_done = gate = fenced = False
    strong = (h.Strong(_SOLE, _LIST, _LAST),) if row == "post-clear" else ()
    worker: str | None = None
    right = "joinable"
    inputs: tuple[h.Input, ...] = (h.Input("pending calls", 0), h.Input("subinterpreters", 0), h.Input("guards", 0))
    if manual:
        worker = "live"  # Existing daemon. Native shutdown waits for non-daemons only.
        strong = (h.Strong(_STATE, h.Root(6), h.Root(7)),)
        inputs += (h.Input("handler error arguments", _REFUSAL), h.Input("existing daemon", True),
                   h.Input("captured _thread.start_new_thread", h.Root(9)))

    def graph() -> h.Graph:
        live = (_MAIN, _WORKER) if worker in ("live", "clean") else (_MAIN,)
        state = (main_done, tuple(hooks), tuple(callbacks), fenced)
        resources: tuple[h.ResourceState, ...] = (h.ResourceState(_EXIT, "shutdown", state, _MAIN),)
        if az:
            resources += (h.ResourceState(_GATE, "event", gate, None),)
        if worker:
            resources += (h.ResourceState(_HANDLE, "thread", (worker, right), _WORKER),)
        return h.Graph(live, (binding,), (), resources, strong, (), (), (), (), ())

    fixture = h.Fixture(row, "pin" if az else "compiled", _DIGESTS[row], () if az else (76,),
                        (row,), "x86-64", "cpython-3.15.2" if az else "manual-P", h.Epoch(1),
                        graph(), inputs)
    effects: list[_Effect] = []
    positions = {_MAIN: 0, _WORKER: 0}

    def emit(name: str, *, actor: h.Generation = _MAIN, arguments: tuple[h.Value, ...] = (),
             result: h.Value = None, resource: h.Resource = _EXIT, roots: h.Roots = (),
             reads: tuple[h.Read, ...] = (), writes: tuple[h.Write, ...] = (),
             cause: str | None = None, callback: str | None = None, completion: str | None = None,
             ownership: tuple[h.Change, ...] = (), cleanup: tuple[h.Edge, ...] = (),
             error: h.Error | None = None) -> None:
        effects.append(_Effect(name, actor, positions[actor], graph(), arguments, result,
                               resource, roots, reads, writes, cause, callback, completion,
                               ownership, cleanup, error))
        positions[actor] += 1

    def join(leaving: str, parent: str) -> None:
        nonlocal worker, right, strong
        worker, strong = "clean", ()
        emit("cleanup", actor=_WORKER, cause=leaving, resource=_HANDLE, cleanup=(_STATE.edge,),
             ownership=(h.Change("reclaim", _STATE),))
        worker = "exited"
        emit("exit", actor=_WORKER, cause="cleanup", resource=_HANDLE, completion="actual")
        right = "joined"
        emit("join", callback=parent, cause="exit", completion="actual", resource=_HANDLE,
             ownership=(h.Change("join", _RIGHT),))

    def deny(path: str, index: int, site: str, kind: str, args: tuple[h.Value, ...],
             cause: str | None, parent: str | None, operands: tuple[h.Value, ...] = ()) -> None:
        exception = h.Owned(h.Edge(index), _MAIN)
        error = h.Error(exception, site, kind, args, None, (), False)
        emit(site, callback=parent, cause=cause, error=error, arguments=operands)
        emit("catch-" + path, callback="ordinary" if parent else None, cause=site, result=kind,
             ownership=(h.Change("drop", exception),))

    def handler() -> None:
        # A constructed Thread and a saved start method do not launch anything.
        obj = h.Root(8)
        emit("construct", callback="ordinary", result=obj)
        emit("save", callback="ordinary", arguments=(obj,), result=h.Root(10))
        emit("leaving", actor=_WORKER, resource=_HANDLE)
        join("leaving", "ordinary")
        paths: tuple[tuple[str, h.Value], ...] = (
            ("direct", obj), ("helper", obj), ("saved", h.Root(10)),
            ("alias", h.Root(9)), ("raw", "_thread.start_new_thread"),
        )
        for index, (path, target) in enumerate(paths, 10):
            evaluate, validate = "evaluate-" + path, "validate-" + path
            emit(evaluate, callback="ordinary", result=target)
            parent = "ordinary"
            if path == "helper":
                emit("helper", callback=parent, cause=evaluate)
                parent = "helper"
            emit(validate, callback=parent, cause=evaluate, arguments=(target,), result=True)
            deny(path, index, "start-" + path, "RuntimeError", _REFUSAL, validate, parent)
        deny("argument", 15, "evaluate-argument", "ValueError", ("argument",), None, "ordinary")
        emit("evaluate-invalid", callback="ordinary")
        deny("invalid", 16, "validate-invalid", "TypeError", ("first arg must be callable",),
             "evaluate-invalid", "ordinary", (None, ()))

    number = 0
    while True:
        number += 1
        lookup, body = f"lookup{number}", f"shutdown{number}"
        read = h.Read(binding.root, binding.key, binding.version, binding.source, binding.value, "visible")
        emit(lookup, arguments=(number,), roots=(binding.root,), reads=(read,), result=binding.value)
        label = body if az else ("first lookup" if binding.value == _WRAPPER else "second lookup")
        emit(body, cause=lookup, arguments=(binding.value, label), result=False)
        if row == "post-clear" and binding.value == _WRAPPER:
            before = binding.version
            binding = replace(binding, version=h.Version(1), source=h.Source(1), value=_REPLACEMENT)
            emit("replace", callback=body, roots=(_MODULE,), writes=(h.Write(before, binding, "store"),))
        if not main_done:
            while hooks:
                emit(hooks.pop(), callback=body, result=True)
            main_done = True
            emit("main-done", callback=body, completion="synthetic")
        elif az:
            gate = True
            emit("gate", callback=body, resource=_GATE, result=gate)

        # The gate has opened but the worker is still registered on this schedule.
        native = f"native{number}"
        pending = az and worker == "live"
        emit(native, arguments=(number,), callback=body, result=("worker",) if pending else ())
        if pending:
            emit("wait", actor=_WORKER, resource=_GATE, cause="gate", result=gate)
            callbacks.append("later")
            emit("register", actor=_WORKER, arguments=("later",), cause="wait", callback="entry")
            emit("released", actor=_WORKER, cause="register", result=False)
            join("released", native)

        snapshot = f"snapshot{number}"
        order = tuple(reversed(callbacks))
        emit(snapshot, arguments=(number,), result=order)
        for callback in order:
            if callback == "start":
                emit("start", callback=snapshot)
                worker = "live"
                strong = (h.Strong(_STATE, h.Root(6), h.Root(7)),)
                emit("launch", callback="start", arguments=(False,), resource=_HANDLE,
                     ownership=(h.Change("take", _STATE), h.Change("take", _RIGHT)))
                emit("entry", actor=_WORKER, cause="launch", resource=_HANDLE)
                emit("started", actor=_WORKER, cause="entry", resource=_HANDLE)
                emit("late", callback="start", cause="started", result=(False, not main_done))
            elif callback == "later":
                emit("later", callback=snapshot, cause="register", result=not az)
            else:
                emit(callback, callback=snapshot, result=True)
                if manual:
                    handler()
                if inside:
                    # Only a consistency check for the extension. Its outcome is unclassified.
                    callbacks.append("later")
                    emit("register-in-handler", arguments=("later",), cause=callback, callback=callback)

        # The snapshot is released. Detach first, then pay the sole edge in
        # the same transition. A destructor can populate the now-empty list.
        callbacks.clear()
        clear = f"clear{number}"
        if strong and strong[0].owned == _SOLE:
            # The clear event names this debit. Argument 2 is the list version.
            # The initial Strong fixes the edge, payer, list and target.
            strong = ()
            emit(clear, arguments=(number, 1), cause=snapshot, roots=(_LIST,), result=(),
                 ownership=(h.Change("remove", _SOLE), h.Change("pay", _SOLE)))
            emit("destructor", callback=clear, cause=clear, result=True)
            callbacks.append("later")
            emit("register", callback="destructor", cause="destructor", arguments=("later",))
        else:
            emit(clear, arguments=(number,), cause=snapshot, result=())
        if not callbacks and not (az and worker == "live"):
            break
    fenced = True
    emit("fence")
    if manual:
        deny("final", 17, "final-start", "PythonFinalizationError",
             ("can't create new thread at interpreter shutdown",), "fence", None)
    return fixture, tuple(effects)


def _equal(left: object, right: object) -> bool:
    """Exact typed equality. Only Value leaves can conflate a boolean and an integer."""
    if left is right:
        return True
    if type(left) is not type(right):
        return False
    if isinstance(left, tuple):
        items = cast(tuple[object, ...], right)
        if len(left) != len(items):
            return False
        for a, b in zip(left, items, strict=True):
            if not _equal(a, b):
                return False
        return True
    if isinstance(left, h._Record):
        for key in h._hints(type(left)):
            if not _equal(getattr(left, key), getattr(right, key)):
                return False
        return True
    return left == right


_STEP_FIELDS = ("event", "generation", "epoch", "start", "end", "phase", "resource", "wait",
                "reads", "writes", "error", "result", "arguments")


def _project(record: h._Record, depth: int, path: str = "", event: h.Event | None = None) -> h._Fields:
    """Expose already typed facts to the frozen shared checks, without a wire round trip."""
    if isinstance(record, (h.Step, h.Debit, h.GrantState, h.PendingStore, h.Obligation, h.Cut)):
        event = record.event
    out = h._Fields(type(record), path, event)
    # Project all Step fields needed by _boundary and _sources, including
    # every recursive Value. Other slots are at most four levels deep and
    # replay checks them directly. Check all paths near the depth bound.
    keys = (_STEP_FIELDS if isinstance(record, h.Step) and depth >= 4
            else tuple(h._hints(type(record))))
    for key in keys:
        value = getattr(record, key)
        if depth <= 0 or value and isinstance(value, (h._Record, tuple)):
            value = _fact(value, depth - 1, out.location(key), event)
        out.data[key] = value
    return out


def _fact(value: object, depth: int, path: str, event: h.Event | None) -> h._Fact:
    if depth < 0:
        raise h._Contradiction(f"invalid {path}", event)
    try:
        if isinstance(value, h._Record):
            return _project(value, depth, path, event)
        if isinstance(value, tuple):
            return tuple(_fact(v, depth - 1, f"{path}[{i}]", event) for i, v in enumerate(value))
        return cast(h._Fact, value)
    except RecursionError:
        raise h._Contradiction(f"invalid {path}", event) from None


def _missing_end(history: h.History, step: h.Step) -> h.Result:
    place = f"at G{h._number(step.generation.value)} po {h._number(step.po)}"
    return h.Result("HELD", f"missing {step.operation}.end {place}", step.event, history=history)


def _selection(step: h.Step, bindings: dict[h.Root, h.Binding]) -> None:
    """Compare the public selection with the submitted read and visible binding."""
    selected = step.result is not None or (step.end is not None and step.error is None)
    for read in step.reads:
        if read.key != "_shutdown":
            continue
        if selected and not _equal(step.result, read.value):
            raise h._Contradiction(f"stale {step.operation} selection", step.event)
        binding = bindings.get(read.root)
        if binding and read.kind == "visible" and read.source != binding.source:
            raise h._Contradiction(f"wrong {step.operation} reads", step.event)
    if not step.reads and selected and len(step.roots) == 1:
        binding = bindings.get(step.roots[0])
        if binding and not _equal(step.result, binding.value):
            raise h._Contradiction(f"stale {step.operation} selection", step.event)


def _completion(step: h.Step, cause: h.Step | None, seen: dict[h.Event, h.Step]) -> None:
    """An actual completion and its cleanup cannot come from a gate or synthetic signal."""
    cleanup = tuple(d.event for d in step.dependencies if d.kind == "cleanup")
    rights = tuple(c.owned for c in step.ownership if c.action == "join")
    actual = step.completion == "actual" or bool(cleanup or rights)
    if actual and step.end is not None and step.cause is None:
        raise h._Contradiction("wrong join cause", step.event)
    if cause and actual:
        if cause.resource != step.resource or cause.completion == "synthetic" or (
                cause.end is not None and cause.completion != "actual"):
            raise h._Contradiction("wrong join cause", step.event)
        if any(right.generation != cause.generation for right in rights):
            raise h._Contradiction("wrong join ownership", step.event)
    if step.completion == "synthetic" and (actual or cause and cause.completion == "actual"):
        raise h._Contradiction("wrong join completion", step.event)
    for event in cleanup:
        prior = seen.get(event)
        if prior and prior.resource != step.resource:
            raise h._Contradiction("wrong join dependencies", step.event)
        if prior and cause and prior.generation != cause.generation:
            raise h._Contradiction("wrong join dependencies", step.event)
        if cause and cause.operation == "exit" and cause.cause is not None and cause.cause != event:
            raise h._Contradiction("wrong join dependencies", step.event)


def _occupied(history: h.History) -> h.Step | None:
    """Check the occupied effect order without borrowing a closed program's slots."""
    events = {s.event for s in history.events}
    seen: dict[h.Event, h.Step] = {}
    previous: dict[h.Generation, h.Step] = {}
    bindings = {b.root: b for b in history.fixture.initial.bindings if b.key == "_shutdown"}
    pending = None
    point = 0
    for s in history.events:
        prior = previous.get(s.generation)
        if s.sequence < 0 or prior and s.sequence <= prior.sequence:
            raise h._Contradiction(f"wrong {s.operation} sequence", s.event)
        if s.po < 0 or prior and s.po <= prior.po:
            raise h._Contradiction(f"wrong {s.operation} po", s.event)
        if s.substep < 0 or prior and s.invocation == prior.invocation and s.substep < prior.substep:
            raise h._Contradiction(f"wrong {s.operation} substep", s.event)
        if prior and prior.invocation != s.invocation:
            if prior.end is None:
                raise h._Contradiction(f"unfinished {prior.operation}", prior.event)
            if prior.end > s.start:
                raise h._Contradiction(f"wrong {s.operation} interval", s.event)
        previous[s.generation] = s
        point = max(point, s.start)
        if s.end is not None and s.end < point:
            raise h._Contradiction(f"wrong {s.operation} interval", s.event)
        if (s.end is None and s.phase == "return") or (s.end is not None and s.phase == "pending"):
            raise h._Contradiction(f"wrong {s.operation} phase", s.event)
        if s.end is None and pending is None:
            pending = s
        for field, ref in (("cause", s.cause), ("callback", s.callback)):
            if ref and ref not in seen and (ref in events or history.complete):
                raise h._Contradiction(f"wrong {s.operation} {field}", s.event)
        for dep in s.dependencies:
            if dep.event not in seen and (dep.event in events or history.complete):
                raise h._Contradiction(f"wrong {s.operation} dependencies", s.event)
        cause = seen.get(s.cause) if s.cause else None
        if s.operation.startswith("lookup"):
            _selection(s, bindings)
        if s.operation.startswith("shutdown") and cause and cause.operation.startswith("lookup"):
            if s.arguments and cause.result is not None and not _equal(s.arguments[0], cause.result):
                raise h._Contradiction(f"wrong {s.operation} arguments", s.event)
        if s.operation == "join":
            _completion(s, cause, seen)
        for write in s.writes:
            if write.after.key == "_shutdown" and write.kind != "issue":
                bindings[write.after.root] = write.after
        seen[s.event] = s
    return pending


def _boundary(history: h.History, fixture: h.Fixture) -> h._Fields | h.Result:
    limit = h._depth_limit()
    facts = _project(history, limit)
    if not _equal(history.fixture, fixture):
        h._require(facts["fixture"], fixture, "fixture", None, "fixture mismatch")
    h._boundary(facts, fixture)
    h._sources(facts, fixture, False)
    if history.tick < 0:
        raise h._Contradiction("negative tick", None)
    spent: set[h.Owned] = set()
    paid: set[h.Owned] = set()
    calls: set[tuple[h.Generation, int, int]] = set()
    for path, graph in (("fixture.initial", fixture.initial), ("final", history.final)):
        debits: set[int] = set()
        for i, debit in enumerate(graph.debits):
            if debit.number in debits:
                raise h._Contradiction(f"duplicate debit at {path}.debits[{i}]", debit.event)
            debits.add(debit.number)
    for s in history.events:
        if s.start < 0 or (s.end if s.end is not None else s.start) > history.tick:
            raise h._Contradiction(f"wrong {s.operation} interval", s.event)
        call = s.generation, s.invocation, s.substep
        if call in calls:
            field = "substep" if s.substep else "invocation"
            raise h._Contradiction(f"duplicate {s.operation} {field}", s.event)
        calls.add(call)
        for change in s.ownership:
            if change.action in ("join", "detach"):
                if change.owned in spent:
                    raise h._Contradiction(f"second native consumption at {s.operation}", s.event)
                spent.add(change.owned)
            if change.action == "pay":
                if change.owned in paid:
                    raise h._Contradiction(f"duplicate payment at {s.operation}", s.event)
                paid.add(change.owned)
    # Closed replay makes the stronger, operation-specific checks below.
    # An unclassified authority still has to admit all its occupied facts.
    if fixture.name in _DIGESTS:
        expected, _ = _script(fixture.name)
        for key in h._hints(h.Fixture):
            if not _equal(getattr(fixture, key), getattr(expected, key)):
                break
        else:
            return facts
    else:
        key = "name"
    if pending := _occupied(history):
        return _missing_end(history, pending)
    return h.Result("HELD", f"unclassified fixture.{key}", history=history)


def _place(effect: _Effect) -> str:
    return f"at G{effect.actor.value} po {effect.po}"


def _check_step(step: h.Step, expected: _Effect, ids: dict[str, h.Event]) -> None:
    op = expected.name
    pending = step.end is None
    if op.startswith("lookup") and (not pending or step.result is not None):
        if step.result != expected.result:
            raise h._Contradiction(f"stale {op} selection", step.event)
    dependencies = (h.Dependency("cleanup", ids["cleanup"]),) if op == "join" else ()
    for key, wanted in (
        ("generation", expected.actor), ("sequence", expected.po), ("po", expected.po),
        ("phase", "pending" if pending else "return"), ("substep", 0),
        ("arguments", expected.arguments), ("roots", expected.roots),
        ("reads", expected.reads), ("writes", expected.writes),
        ("cause", ids[expected.cause] if expected.cause else None),
        ("callback", ids[expected.callback] if expected.callback else None),
        ("resource", expected.resource), ("grant", None), ("wait", None), ("outcome", None),
        ("dependencies", dependencies), ("result", expected.result), ("error", expected.error),
        ("ownership", expected.ownership), ("cleanup", expected.cleanup), ("completion", expected.completion),
    ):
        got = getattr(step, key)
        if pending and ((got is None and key in ("cause", "completion", "error", "result"))
                        or (got == () and key in ("reads", "writes", "dependencies", "ownership", "cleanup"))):
            continue
        if got is wanted:
            continue
        # Check Value payloads even when ordinary equality says 0 == False.
        if got != wanted or (key in ("arguments", "result", "reads", "writes", "error")
                             and not _equal(got, wanted)):
            if key == "error" and step.error is not None and expected.error is not None:
                for field in h._hints(h.Error):
                    if not _equal(getattr(step.error, field), getattr(expected.error, field)):
                        raise h._Contradiction(f"wrong {op} error.{field}", step.event)
            raise h._Contradiction(f"wrong {op} {key}", step.event)


def _before_fence(step: h.Step, fence: _Effect) -> bool:
    """An opaque entry at the cut makes no claim to have crossed the fence."""
    if (step.end is not None or step.generation != fence.actor or step.po != fence.po
            or step.sequence != fence.po or step.phase != "pending" or step.substep
            or step.ownership or step.writes or step.cleanup or step.completion):
        return False
    return step.operation != "register-in-handler" and all(
        step.operation != e.name for row in _DIGESTS for e in _script(row)[1])


def _check_cut(history: h.History, facts: h._Fields, graph: h.Graph, optional: tuple[_Effect, ...]) -> None:
    if _equal(history.final, graph):
        return
    if not optional:
        h._require(facts["final"], graph, "final", None, "wrong final graph")
        return
    # Prefer a fault shared by every feasible cut. Otherwise the submitted
    # combination is impossible and each candidate has its own mismatch.
    faults = list(h._differences(facts["final"], graph, "final", None))
    common = set(faults)
    for effect in optional:
        if _equal(history.final, effect.after):
            return
        common.intersection_update(h._differences(facts["final"], effect.after, "final", None))
    path, event = next((fault for fault in faults if fault in common), faults[0])
    raise h._Contradiction(f"wrong final graph at {path}", event)


def _replay(history: h.History, script: tuple[_Effect, ...], facts: h._Fields) -> h.Result:
    ids: dict[str, h.Event] = {}
    returned: dict[h.Generation, int] = {}
    point = 0
    # In effect order the graph at the cut must be one of the script's
    # prefix graphs. A response or an observed effect fixes a lower bound.
    required = 0
    n = len(history.events)
    pending: dict[h.Generation, h.Step] = {}
    held = None
    for i, step in enumerate(history.events):
        op = step.operation
        if pending and (prior := pending.get(step.generation)):
            raise h._Contradiction(f"unfinished {prior.operation}", prior.event)
        if op in ids:
            raise h._Contradiction(f"duplicate {op}", step.event)
        if i >= len(script):
            raise h._Contradiction(f"{op} beyond fence", step.event)
        effect = script[i]
        if op != effect.name:
            if effect.name == "fence" and i + 1 == n and _before_fence(step, effect):
                _occupied(history)
                pending[step.generation] = step
                n = i
                break
            raise h._Contradiction(f"expected {effect.name} before {op}", step.event)
        ids[op] = step.event
        point = max(point, step.start)
        if step.start < returned.get(step.generation, 0) or (step.end is not None and step.end < point):
            raise h._Contradiction(f"wrong {op} interval", step.event)
        _check_step(step, effect, ids)
        if op == "register-in-handler":
            held = h.Result("HELD", f"unclassified {op} {_place(effect)}", step.event, history=history)
        if step.end is None:
            for peer in pending.values():
                # Even an unanswered peer can witness the first call's effect.
                if (step.cause == peer.event or step.callback == peer.event
                        or any(d.event == peer.event for d in step.dependencies)
                        or op == "entry" and peer.operation == "launch"):
                    required = i
            pending[step.generation] = step
            if (step.ownership or step.writes or step.reads or step.cleanup or step.result is not None
                    or step.error is not None or step.completion is not None):
                required = i + 1
        else:
            returned[step.generation] = step.end
            required = i + 1

    if pending:
        held = _missing_end(history, next(iter(pending.values())))
    if n < len(script) and (history.complete or held is None):
        effect = script[n]
        reason = f"missing {effect.name} {_place(effect)}"
        if history.complete:
            raise h._Contradiction(reason, None)
        held = h.Result("HELD", reason, history=history)
    graph = script[required - 1].after if required else history.fixture.initial
    _check_cut(history, facts, graph, script[required:n])
    if held:
        return held
    for key in ("polls", "cuts"):
        if getattr(history, key):
            return h.Result("HELD", f"unclassified {key}", history=history)
    if not history.complete:
        return h.Result("HELD", "missing completion", history=history)
    return h.Result("VALID", "complete", history=history)


def check_shutdown(history: h.History, fixture: h.Fixture) -> h.Result:
    """Judge one frozen shutdown record against independent fixture authority."""
    if type(history) is not h.History or type(fixture) is not h.Fixture:
        return h.Result("HELD", "missing typed History or Fixture")
    try:
        facts = _boundary(history, fixture)
        if isinstance(facts, h.Result):
            return facts
        inside = fixture.name == "empty-tail" and any(
            s.operation == "register-in-handler" for s in history.events)
        _, script = _script(fixture.name, inside)
        return _replay(history, script, facts)
    except h._Contradiction as error:
        return error.result
