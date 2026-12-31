"""Closed AZ 1 handle histories. A done signal need not end a worker's lifetime.

Resource 1 stays bound to its generation even after the native right (edge 2)
is spent. The worker retains its own state (edge 1) until cleanup. The symbolic
ident is an observation only. The optional second handle is a live observer.
"""

from collections.abc import Iterator
from dataclasses import dataclass, fields, replace
from functools import cache
from itertools import chain

from refmodel import histories as h

_MAIN, _WORKER, _NEW = h.Generation(1), h.Generation(2), h.Generation(3)
_HANDLE, _FRESH = h.Resource(1), h.Resource(2)
_STATE = h.Owned(h.Edge(1), _WORKER)
_RIGHT = h.Owned(h.Edge(2), _WORKER)
_RECLAIM = h.Change("reclaim", _STATE)
_DETACH = h.Change("detach", _RIGHT)
_JOIN = h.Change("join", _RIGHT)
_MAP = ("sys._current_exceptions",)
# SHA-256 of AZ results.jsonl record 1 without the line terminator.
_DIGEST = "854c51188e3d457452bae4840516cc91b2cafd983d3b84d23c5b0a7d26d2a8a0"
_INITIAL = h.Graph((_MAIN, _WORKER), (), (), (
    h.ResourceState(_HANDLE, "thread", ("live", "joinable", "ident-A"), _WORKER),
), (h.Strong(_STATE, h.Root(1), h.Root(2)),), (), (), (), (), ())


@dataclass(frozen=True)
class _Effect:
    name: str
    actor: h.Generation
    cause: str | None
    result: h.Value
    fields: tuple[str, ...] = ()
    arguments: tuple[str, ...] = ()
    completion: str | None = None
    native: h.Change | None = None
    resource: h.Resource = _HANDLE


def _script(synthetic: bool, procfs: bool, reuse: bool) -> Iterator[_Effect]:
    """The ten AZ observations plus explicit termination, or a real join alone."""
    task = True if procfs else None
    yield _Effect("ready", _WORKER, None, True)
    yield _Effect("live", _MAIN, "ready", (True, task, False),
                  ("in_exceptions", "task_present", "done"), _MAP)
    if synthetic:
        # CPython's set_done and join_thread share the once flag. Detaching
        # consumes the native right without any Clean evidence.
        yield _Effect("set_done", _MAIN, "live", None, completion="synthetic", native=_DETACH)
        yield _Effect("join", _MAIN, "set_done", None, completion="synthetic")
        yield _Effect("before_go", _MAIN, "join", (True, True, False, False, task),
                      ("done", "in_exceptions", "left", "go", "task_present"), _MAP)
    yield _Effect("go", _MAIN, "before_go" if synthetic else "live", True)
    yield _Effect("leaving", _WORKER, "go", True)
    yield _Effect("cleanup", _WORKER, "leaving", (True, True), ("left", "on_worker"))
    yield _Effect("exit", _WORKER, "cleanup", None, completion="actual")
    yield _Effect("exited", _MAIN, "exit", (True, task), ("removed", "task_gone"), _MAP)
    yield _Effect("rejoin" if synthetic else "join", _MAIN, "exit", (None, True),
                  ("return", "done"), completion="actual", native=None if synthetic else _JOIN)
    if reuse:
        yield _Effect("reuse", _NEW, "exit", True, arguments=("ident-A",), resource=_FRESH)
        yield _Effect("join_old", _NEW, "exit", (None, True, True),
                      ("return", "old_done", "new_alive"), completion="actual")


@cache
def _row(synthetic: bool, procfs: bool, reuse: bool) -> tuple[tuple[_Effect, int], ...]:
    """The eight fixed scripts and their actor-local positions."""
    script = tuple(_script(synthetic, procfs, reuse))
    return tuple((effect, sum(e.actor == effect.actor for e in script[:i]))
                 for i, effect in enumerate(script))


def _observations(step: h.Step, expected: _Effect) -> Iterator[h.Result]:
    """All leaves in the observed results are booleans or None. Keep 1 distinct from True."""
    name, event = step.operation, step.event
    if not expected.fields:
        if step.result is not expected.result:
            if step.result is None:
                yield h.Result("HELD", f"missing {name}.result", event)
            else:
                yield h.Result("INVALID", f"wrong {name} result", event)
        return
    if step.result is None:
        yield h.Result("HELD", f"missing {name}.result", event)
        return
    if not isinstance(step.result, tuple) or len(step.result) > len(expected.fields):
        yield h.Result("INVALID", f"wrong {name} result shape", event)
        return
    assert isinstance(expected.result, tuple)
    for i, field in enumerate(expected.fields):
        if i >= len(step.result) or (step.result[i] is None and expected.result[i] is not None):
            yield h.Result("HELD", f"missing {name}.{field}", event)
        elif step.result[i] is not expected.result[i]:
            yield h.Result("INVALID", f"wrong {name}.{field}", event)


def _matches(ids: dict[str, h.Event], name: str, event: h.Event) -> bool:
    """Constrain repeated references even when their target event is missing."""
    if name in ids:
        return ids[name] == event
    if event in ids.values():
        return False
    ids[name] = event  # Does not fill the missing step in the script.
    return True


def _effects(step: h.Step, expected: _Effect, ids: dict[str, h.Event]) -> Iterator[h.Result]:
    name, event = step.operation, step.event
    pending = step.end is None
    joining = name in ("join", "rejoin", "join_old")
    if joining and ((step.generation == _WORKER and expected.cause == "set_done")
                    or (step.generation == _NEW and step.resource == _FRESH)):
        yield h.Result("INVALID", f"live self-join at {name}", event)
    if step.generation != expected.actor:
        yield h.Result("INVALID", f"wrong {name} generation", event)
    for key, actual, wanted in (("resource", step.resource, expected.resource),
                                ("completion", step.completion, expected.completion)):
        if actual != wanted and not (pending and key == "completion" and actual is None):
            if actual is None:
                yield h.Result("HELD", f"missing {name}.{key}", event)
            else:
                yield h.Result("INVALID", f"wrong {name} {key}", event)
    if not pending and expected.cause is not None and step.cause is None:
        yield h.Result("HELD", f"missing {name}.cause", event)
    elif step.cause is not None and (expected.cause is None or not _matches(ids, expected.cause, step.cause)):
        yield h.Result("INVALID", f"wrong {name} cause", event)

    if step.arguments != expected.arguments:
        label = "exception map" if expected.arguments == _MAP else "arguments"
        yield h.Result("INVALID", f"wrong {name} {label}", event)
    if not pending or step.result is not None:
        yield from _observations(step, expected)

    if expected.completion == "synthetic" and (
        step.cleanup or any(d.kind == "cleanup" or d.event == ids.get("cleanup") for d in step.dependencies)
    ):
        yield h.Result("INVALID", f"future cleanup at {name}", event)
    if (not pending or step.cleanup) and step.cleanup != ((_STATE.edge,) if name == "cleanup" else ()):
        yield h.Result("INVALID", f"wrong {name} edges", event)
    if joining and expected.completion == "actual" and (not pending or step.dependencies):
        if (len(step.dependencies) != 1 or step.dependencies[0].kind != "cleanup"
                or not _matches(ids, "cleanup", step.dependencies[0].event)):
            yield h.Result("INVALID", f"wrong {name} cleanup publication", event)
    elif step.dependencies:
        yield h.Result("INVALID", f"wrong {name} dependencies", event)
    if pending and not step.ownership:
        return
    if expected.native:
        if not step.ownership:
            yield h.Result("INVALID", f"missing native consumption at {name}", event)
        elif step.ownership != (expected.native,):
            yield h.Result("INVALID", f"wrong native action at {name}", event)
    elif name == "cleanup":
        if step.ownership != (_RECLAIM,):
            yield h.Result("INVALID", "wrong cleanup ownership", event)
    elif step.ownership:
        yield h.Result("INVALID", f"wrong {name} ownership", event)


def _graph_issues(phase: str, graph: h.Graph, expected: h.Graph,
                  pending: h.Event | None = None) -> Iterator[h.Result]:
    if graph == expected:
        return
    for field in fields(h.Graph):
        # A pending observation or join only fixes the generations, worker state and handles.
        if pending is not None and field.name not in ("live", "strong", "resources"):
            continue
        if getattr(graph, field.name) == getattr(expected, field.name):
            continue
        if field.name != "resources" or len(graph.resources) != len(expected.resources):
            yield h.Result("INVALID", f"wrong {phase} {field.name}", pending)
            continue
        for i, state in enumerate(expected.resources):
            role = "handle" if i == 0 else "observer"
            for key in fields(h.ResourceState):
                if getattr(graph.resources[i], key.name) != getattr(state, key.name):
                    yield h.Result("INVALID", f"wrong {phase} {role} {key.name}", pending)


def _boundary_error(history: h.History) -> h.Result | None:
    """These contradictions need no knowledge of the fixture or its branches."""
    if history.tick < 0:
        return h.Result("INVALID", "negative tick")
    for debit in history.final.debits:
        if history.tick > debit.due:
            try:
                number = str(debit.number)
            except ValueError:
                number = hex(debit.number)
            return h.Result("INVALID", f"overdue debit {number}", debit.event)
    if history.complete and history.final.debits:
        return h.Result("INVALID", "wrong final debits", history.final.debits[0].event)
    seen: set[h.Event] = set()
    spent: set[h.Owned] = set()
    for step in history.events:
        if step.event in seen:
            return h.Result("INVALID", "duplicate event", step.event)
        seen.add(step.event)
        for change in step.ownership:
            if change.action in ("join", "detach"):
                if change.owned in spent:
                    return h.Result("INVALID", f"second native consumption at {step.operation}", step.event)
                spent.add(change.owned)
        if history.complete and step.end is None:
            return h.Result("INVALID", f"unfinished {step.operation}", step.event)
    return None


@cache
def _after_exit(status: str, reuse: bool) -> h.Graph:
    old = h.ResourceState(_HANDLE, "thread", ("exited", status, "ident-A"), _WORKER)
    fresh = h.ResourceState(_FRESH, "thread", ("live", "joinable", "ident-A"), _NEW)
    return replace(_INITIAL, live=(_MAIN, _NEW) if reuse else (_MAIN,), strong=(),
                   resources=(old, fresh) if reuse else (old,))


def _open_call(step: h.Step, final: h.Graph, effect: _Effect, synthetic: bool) -> Iterator[h.Result]:
    """Check outstanding entry facts without presuming the call has returned."""
    name, event = step.operation, step.event
    # The open step already supplies the pending obligation.
    for obligation in final.obligations:
        for key, wanted in (("owner", effect.actor), ("event", event), ("phase", "pending")):
            if getattr(obligation, key) != wanted:
                yield h.Result("INVALID", f"wrong {name} obligation {key}", event)
                break
        else:
            yield h.Result("INVALID", "duplicate obligation", event)
    if effect.actor not in final.live:
        yield h.Result("INVALID", "wrong final live", event)

    # Neither observing the worker nor entering a join can reclaim its state.
    # A real join may still owe the native action at this boundary.
    expected = None
    if name == "live":
        expected = _INITIAL
    elif name == "join" and synthetic:
        detached = replace(_INITIAL.resources[0], state=("live", "detached", "ident-A"))
        expected = replace(_INITIAL, resources=(detached,))
    elif name == "join":
        expected = _after_exit("joined" if step.ownership else "joinable", False)
    elif name in ("rejoin", "join_old"):
        status = "detached" if synthetic else "joined"
        expected = _after_exit(status, name == "join_old")
    if expected is not None:
        yield from _graph_issues("final", final, expected, pending=event)
    yield h.Result("HELD", f"missing {name}.end", event)


def _issues(history: h.History, synthetic: bool, procfs: bool, reuse: bool) -> Iterator[h.Result]:
    script = _row(synthetic, procfs, reuse)
    order = {e.name: i for i, (e, _) in enumerate(script)}
    slots: dict[str, h.Step] = {}
    invoked: set[tuple[h.Generation, int]] = set()
    returned: dict[h.Generation, int] = {}
    point, position = 0, -1
    yield from _graph_issues("initial", history.fixture.initial, _INITIAL)
    for step in history.events:
        name, event = step.operation, step.event
        for change in step.ownership:
            if change.owned.edge == _RIGHT.edge and change.owned.generation != _WORKER:
                yield h.Result("INVALID", f"stolen native right at {name}", event)
            if change.action in ("join", "detach"):
                if change.owned.edge != _RIGHT.edge:
                    yield h.Result("INVALID", f"wrong native edge at {name}", event)
            elif change.action == "reclaim" and name != "cleanup" and "cleanup" not in slots:
                yield h.Result("INVALID", f"premature reclaim at {name}", event)
        if name not in order:
            yield h.Result("HELD", f"unclassified operation {name}", event)
            continue
        if name in slots:
            yield h.Result("INVALID", f"duplicate {name}", event)
        if order[name] < position:
            yield h.Result("INVALID", f"wrong {name} order", event)
        position = order[name]
        slots[name] = step
        call = (step.generation, step.invocation)
        if call in invoked:
            yield h.Result("INVALID", f"duplicate {name} invocation", event)
        invoked.add(call)
        # Fit the serialized effects into the recorded intervals, preserving
        # response-before-invocation within each actor.
        point = max(point, step.start)
        bound = history.tick if step.end is None else step.end
        if step.end is None and step is not history.events[-1]:
            yield h.Result("INVALID", f"unfinished {name}", event)
        elif step.start < returned.get(step.generation, 0) or not point <= bound <= history.tick:
            yield h.Result("INVALID", f"wrong {name} interval", event)
        elif step.end is not None:
            returned[step.generation] = step.end

    ids = {s.operation: s.event for s in history.events}
    for effect, po in script:
        name = effect.name
        if name not in slots:
            yield h.Result("HELD", f"missing {name} event")
            continue
        step = slots[name]
        effects = _effects(step, effect, ids)
        if step.end is None:
            for issue in chain(effects, _open_call(step, history.final, effect, synthetic)):
                if issue.verdict == "HELD":
                    issue = replace(issue, reason=f"{issue.reason} at G{effect.actor.value} po {po}")
                yield issue
        else:
            yield from effects
        for key, wanted in (
            ("epoch", history.fixture.epoch), ("sequence", po), ("po", po),
            ("phase", "pending" if step.end is None else "return"),
            ("substep", 0), ("roots", ()), ("reads", ()),
            ("writes", ()), ("callback", None), ("grant", None), ("wait", None),
            ("outcome", None), ("error", None),
        ):
            if getattr(step, key) != wanted:
                yield h.Result("INVALID", f"wrong {name} {key}", step.event)

    if history.complete or (len(slots) == len(script) and history.events[-1].end is not None):
        final = _after_exit("detached" if synthetic else "joined", reuse)
        yield from _graph_issues("final", history.final, final)
    if history.polls:
        yield h.Result("HELD", "unclassified polls")
    if history.cuts:
        yield h.Result("HELD", "unclassified cuts")
    if not history.complete:
        yield h.Result("HELD", "missing completion")


def check_handle(history: h.History) -> h.Result:
    """Check a typed frozen History from the decoder or constructors, never a raw mapping.

    Only completed AZ 1 scripts are classified. Branches select synthetic or
    actual completion, procfs or portable observations, and optional reuse.
    The fixed fixture binds roles and handles independently of the submitted
    steps. A known contradiction takes precedence over missing evidence.
    """
    if type(history) is not h.History:
        return h.Result("HELD", "unclassified history schema")
    error = _boundary_error(history)
    if error is not None:
        return error
    fixture = history.fixture
    for key, wanted in (("name", "AZ-1"), ("mode", "pin"), ("digest", _DIGEST),
                        ("allowed", ()), ("target", "x86-64"), ("variant", "cpython-3.15.2"),
                        ("epoch", h.Epoch(1)), ("inputs", ())):
        if getattr(fixture, key) != wanted:
            return h.Result("HELD", f"unclassified fixture.{key}", history=history)
    branches = fixture.branches
    if (len(branches) < 2 or branches[0] not in ("synthetic", "actual")
            or branches[1] not in ("procfs", "portable") or branches[2:] not in ((), ("reuse",))):
        return h.Result("HELD", "unclassified fixture.branches", history=history)
    held = None
    for issue in _issues(history, branches[0] == "synthetic", branches[1] == "procfs", len(branches) == 3):
        if issue.verdict == "INVALID":
            return issue
        if held is None:
            held = issue
    if held is not None:
        return replace(held, history=history)
    return h.Result("VALID", "complete", history=history)
