"""Packet A, AZ 1. A private handle can report done before its worker leaves."""

from collections import Counter
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from functools import cache
from itertools import combinations, product

from refmodel import histories as h
from refmodel.thread_handle import check_handle

MAIN, WORKER, NEW = h.Generation(1), h.Generation(2), h.Generation(3)
HANDLE = h.Resource(1)
STATE = h.Owned(h.Edge(1), WORKER)
RIGHT = h.Owned(h.Edge(2), WORKER)
MAP = ("sys._current_exceptions",)


def _handle(*, synthetic: bool = True, procfs: bool = True, reuse: bool = False) -> h.History:
    """Transcribe results.jsonl record 1 by default. Begin with the raw worker running."""
    initial = h.Graph((MAIN, WORKER), (), (), (
        h.ResourceState(HANDLE, "thread", ("live", "joinable", "ident-A"), WORKER),
    ), (h.Strong(STATE, h.Root(1), h.Root(2)),), (), (), (), (), ())
    branches = ("synthetic" if synthetic else "actual", "procfs" if procfs else "portable")
    fixture = h.Fixture("AZ-1", "pin",
                        "854c51188e3d457452bae4840516cc91b2cafd983d3b84d23c5b0a7d26d2a8a0",
                        (), (*branches, "reuse") if reuse else branches, "x86-64", "cpython-3.15.2",
                        h.Epoch(1), initial, ())
    events: list[h.Step] = []

    def step(actor: h.Generation, op: str, cause: h.Event | None, result: h.Value,
             *, resource: h.Resource = HANDLE, arguments: tuple[h.Value, ...] = (),
             completion: str | None = None,
             ownership: tuple[h.Change, ...] = (), cleanup: tuple[h.Edge, ...] = (),
             dependencies: tuple[h.Dependency, ...] = ()) -> h.Event:
        i = len(events)
        po = sum(s.generation == actor for s in events)
        event = h.Event(i + 1)
        events.append(h.Step(event, actor, fixture.epoch, po, po, i + 1, i, i + 1, "return",
                             0, op, arguments, (), (), (), dependencies, cause, None, resource,
                             None, None, None, result, None, ownership, cleanup, completion))
        return event

    task = True if procfs else None
    ready = step(WORKER, "ready", None, True)
    before = step(MAIN, "live", ready, (True, task, False), arguments=MAP)
    if synthetic:
        signal = step(MAIN, "set_done", before, None, completion="synthetic",
                      ownership=(h.Change("detach", RIGHT),))
        joined = step(MAIN, "join", signal, None, completion="synthetic")
        before = step(MAIN, "before_go", joined, (True, True, False, False, task), arguments=MAP)
    go = step(MAIN, "go", before, True)
    left = step(WORKER, "leaving", go, True)
    clean = step(WORKER, "cleanup", left, (True, True), cleanup=(STATE.edge,),
                 ownership=(h.Change("reclaim", STATE),))
    exit_event = step(WORKER, "exit", clean, None, completion="actual")
    step(MAIN, "exited", exit_event, (True, task), arguments=MAP)
    step(MAIN, "rejoin" if synthetic else "join", exit_event, (None, True), completion="actual",
         ownership=() if synthetic else (h.Change("join", RIGHT),),
         dependencies=(h.Dependency("cleanup", clean),))
    status = "detached" if synthetic else "joined"
    old = h.ResourceState(HANDLE, "thread", ("exited", status, "ident-A"), WORKER)
    final = replace(initial, live=(MAIN,), strong=(), resources=(old,))
    if reuse:
        # Simulate the handoff.out relation. No numeric ident, no scheduler dependency.
        fresh = h.ResourceState(h.Resource(2), "thread", ("live", "joinable", "ident-A"), NEW)
        step(NEW, "reuse", exit_event, True, resource=fresh.resource, arguments=("ident-A",))
        step(NEW, "join_old", exit_event, (None, True, True), completion="actual",
             dependencies=(h.Dependency("cleanup", clean),))
        final = replace(final, live=(MAIN, NEW), resources=(old, fresh))
    return h.History(fixture, tuple(events), final, (), (), True, len(events))


def test_synthetic_is_live() -> None:
    history = _handle()
    assert check_handle(history).verdict == "VALID"
    join = history.events[3]
    premature = replace(join, ownership=(h.Change("reclaim", STATE),))
    bad = replace(history, events=(*history.events[:3], premature, *history.events[4:]))
    result = check_handle(bad)
    assert result.verdict == "INVALID"
    assert (result.reason, result.event) == ("premature reclaim at join", join.event)


def _change(history: h.History, step: h.Step) -> h.History:
    return replace(history, events=tuple(step if s.event == step.event else s for s in history.events))


def _reject(history: h.History, step: h.Step, reason: str) -> None:
    result = check_handle(_change(history, step))
    assert (result.verdict, result.event, result.reason) == ("INVALID", step.event, reason)


def test_closed_modes_round_trip() -> None:
    for synthetic, procfs, reuse in product((False, True), repeat=3):
        history = _handle(synthetic=synthetic, procfs=procfs, reuse=reuse)
        decoded = h.decode_history(h.encode_history(history), history.fixture)
        assert decoded.verdict == "HELD" and decoded.history == history
        result = check_handle(decoded.history)
        assert (result.verdict, result.reason, result.history) == ("VALID", "complete", history)


def test_publication_requires_exit() -> None:
    history = _handle()
    _, _, signal, join, _, _, _, clean, exited, _, again = history.events
    _reject(history, replace(join, dependencies=again.dependencies), "future cleanup at join")
    _reject(history, replace(join, dependencies=(h.Dependency("unrelated", signal.event),)),
            "wrong join dependencies")
    _reject(history, replace(join, cleanup=(STATE.edge,)), "future cleanup at join")
    _reject(history, replace(join, cause=exited.event), "wrong join cause")
    _reject(history, replace(join, completion="actual"), "wrong join completion")
    _reject(history, replace(again, cause=signal.event), "wrong rejoin cause")
    _reject(history, replace(again, dependencies=()), "wrong rejoin cleanup publication")
    _reject(history, replace(clean, generation=MAIN), "wrong cleanup generation")
    _reject(history, replace(clean, cleanup=()), "wrong cleanup edges")
    _reject(history, replace(exited, completion="synthetic"), "wrong exit completion")
    _reject(history, replace(join, generation=WORKER), "live self-join at join")
    _reject(history, replace(join, resource=h.Resource(2)), "wrong join resource")


def test_native_right_and_reuse() -> None:
    for synthetic in (False, True):
        history = _handle(synthetic=synthetic, reuse=True)
        consume = next(s for s in history.events if s.ownership and s.ownership[0].owned == RIGHT)
        reused, join_old = history.events[-2:]
        _reject(history, replace(consume, ownership=()), f"missing native consumption at {consume.operation}")
        for action in ("join", "detach"):
            extra = (h.Change(action, RIGHT),)
            _reject(history, replace(join_old, ownership=extra), "second native consumption at join_old")
            _reject(history, replace(consume, ownership=consume.ownership + extra),
                    f"second native consumption at {consume.operation}")
        stolen = h.Change(consume.ownership[0].action, replace(RIGHT, generation=NEW))
        _reject(history, replace(consume, ownership=(stolen,)), f"stolen native right at {consume.operation}")
        _reject(history, replace(join_old, ownership=(h.Change("take", stolen.owned),)),
                "stolen native right at join_old")
        _reject(history, replace(reused, generation=WORKER), "wrong reuse generation")
        _reject(history, replace(reused, arguments=("ident-B",)), "wrong reuse arguments")
        _reject(history, replace(join_old, resource=reused.resource), "live self-join at join_old")
        _reject(history, replace(join_old, generation=WORKER), "wrong join_old generation")
        old, fresh = history.final.resources
        final = replace(history.final, resources=(replace(old, owner=NEW), fresh))
        result = check_handle(replace(history, final=final))
        assert (result.verdict, result.reason) == ("INVALID", "wrong final handle owner")
        assert check_handle(replace(history, final=replace(history.final, live=(MAIN,)))).verdict == "INVALID"


def test_observations_and_map() -> None:
    history = _handle(reuse=True)
    for step in history.events:
        if step.arguments == MAP:
            _reject(history, replace(step, arguments=("threading._active",)),
                    f"wrong {step.operation} exception map")
        if isinstance(step.result, tuple):
            for i, value in enumerate(step.result):
                # Include integers that compare equal to the expected booleans.
                for wrong in (not value, int(bool(value))):
                    obs = (*step.result[:i], wrong, *step.result[i + 1:])
                    result = check_handle(_change(history, replace(step, result=obs)))
                    assert (result.verdict, result.event) == ("INVALID", step.event)
    before = history.events[4]
    no_task = replace(before, result=(True, True, False, False, None))
    result = check_handle(_change(history, no_task))
    assert (result.verdict, result.reason) == ("HELD", "missing before_go.task_present")


def test_evidence_and_contradictions() -> None:
    history = _handle(reuse=True)
    for step in history.events:
        if step.cause is not None:
            missing = _change(history, replace(step, cause=None))
            result = check_handle(missing)
            assert (result.verdict, result.reason, result.event) == (
                "HELD", f"missing {step.operation}.cause", step.event)
            for other in history.events:
                if other.event != step.cause:
                    _reject(history, replace(step, cause=other.event), f"wrong {step.operation} cause")
        without = replace(history, events=tuple(s for s in history.events if s != step))
        held = check_handle(without)
        assert (held.verdict, held.reason) == ("HELD", f"missing {step.operation} event")
    join = history.events[3]
    incomplete = _change(history, replace(join, cause=None))
    _reject(incomplete, replace(history.events[7], generation=NEW), "wrong cleanup generation")
    fixture = replace(history.fixture, digest="unbound")
    held = check_handle(replace(history, fixture=fixture))
    assert (held.verdict, held.reason) == ("HELD", "unclassified fixture.digest")
    held = check_handle(replace(history, complete=False))
    assert (held.verdict, held.reason) == ("HELD", "missing completion")


def _renamed(history: h.History) -> h.History:
    def renamed(event: h.Event) -> h.Event:
        return h.Event(100 - event.value)

    steps = tuple(replace(s, event=renamed(s.event), cause=renamed(s.cause) if s.cause else None,
                          dependencies=tuple(replace(d, event=renamed(d.event)) for d in s.dependencies))
                  for s in history.events)
    return replace(history, events=steps)


def test_references_survive_renaming_and_missing_events() -> None:
    history = _renamed(_handle(reuse=True))
    steps = history.events
    assert check_handle(history).verdict == "VALID"
    # Missing cleanup leaves three references: exit.cause and both observing
    # joins. They still have to agree, and cannot name an occupied event.
    missing = replace(history, events=steps[:7] + steps[8:])
    join_old = steps[-1]
    for event in (steps[2].event, h.Event(400)):
        wrong = replace(join_old, dependencies=(h.Dependency("cleanup", event),))
        _reject(missing, wrong, "wrong join_old cleanup publication")
    _reject(missing, replace(steps[8], cause=steps[2].event), "wrong exit cause")


def test_order_and_closed_fields() -> None:
    history = _handle(reuse=True)
    steps = history.events
    # The parent's ready observation may span the worker's signal.
    assert check_handle(_change(history, replace(steps[1], start=0))).verdict == "VALID"
    for i in range(len(steps) - 1):
        inverted = (*steps[:i], steps[i + 1], steps[i], *steps[i + 2:])
        bad = replace(history, events=inverted)
        assert check_handle(bad).verdict == "INVALID"
    early_reuse = (*steps[:5], steps[-2], *steps[5:-2], steps[-1])
    assert check_handle(replace(history, events=early_reuse)).verdict == "INVALID"
    join = steps[3]
    _reject(history, replace(join, end=history.tick + 1), "wrong join interval")
    _reject(history, replace(join, start=1), "wrong join interval")
    _reject(history, replace(join, invocation=steps[2].invocation), "duplicate join invocation")
    _reject(history, replace(join, po=999), "wrong join po")
    _reject(history, replace(join, callback=steps[1].event), "wrong join callback")
    for step in (steps[2], steps[3], steps[8], steps[10], steps[-1]):
        result = check_handle(_change(history, replace(step, completion=None)))
        assert (result.verdict, result.reason) == ("HELD", f"missing {step.operation}.completion")
    # There is no closed prefix row for the still-live worker.
    live = replace(history.fixture.initial.resources[0], state=("live", "detached", "ident-A"))
    partial = replace(history, events=steps[:5], complete=False,
                      final=replace(history.fixture.initial, resources=(live,)))
    assert check_handle(partial).verdict == "HELD"


def test_final_resources() -> None:
    history = _handle(reuse=True)
    old, fresh = history.final.resources
    for resource, reason in (
        (replace(old, state=("exited", "joined", "ident-A")), "wrong final handle state"),
        (replace(old, owner=NEW), "wrong final handle owner"),
        (replace(old, resource=fresh.resource), "wrong final handle resource"),
    ):
        final = replace(history.final, resources=(resource, fresh))
        result = check_handle(replace(history, final=final))
        assert (result.verdict, result.reason) == ("INVALID", reason)
    final = replace(history.final, resources=(old, replace(fresh, owner=WORKER)))
    assert check_handle(replace(history, final=final)).reason == "wrong final observer owner"
    final = replace(history.final, strong=history.fixture.initial.strong)
    assert check_handle(replace(history, final=final)).reason == "wrong final strong"


def test_closed_fixture() -> None:
    history = _handle()
    fixture = history.fixture
    for changed, field in (
        (replace(fixture, name="other"), "name"),
        (replace(fixture, mode="compiled"), "mode"),
        (replace(fixture, allowed=(74,)), "allowed"),
        (replace(fixture, branches=("synthetic",)), "branches"),
        (replace(fixture, branches=(*fixture.branches, "extra")), "branches"),
        (replace(fixture, target="other"), "target"),
        (replace(fixture, variant="other"), "variant"),
        (replace(fixture, epoch=h.Epoch(2)), "epoch"),
        (replace(fixture, inputs=(h.Input("extra", None),)), "inputs"),
    ):
        held = check_handle(replace(history, fixture=changed))
        assert (held.verdict, held.reason) == ("HELD", f"unclassified fixture.{field}")
    wrong = replace(fixture.initial.resources[0], owner=NEW)
    rebound = replace(fixture, initial=replace(fixture.initial, resources=(wrong,)))
    result = check_handle(replace(history, fixture=rebound))
    assert (result.verdict, result.reason) == ("INVALID", "wrong initial handle owner")


def _before_go() -> h.History:
    history = _handle()
    initial = history.fixture.initial
    detached = replace(initial.resources[0], state=("live", "detached", "ident-A"))
    return replace(history, events=history.events[:5], tick=5, complete=False,
                   final=replace(initial, resources=(detached,)))


def _open(history: h.History, index: int, graph: h.Graph) -> h.History:
    call = replace(history.events[index], phase="pending", end=None, result=None,
                   cause=None, completion=None, ownership=(), dependencies=())
    return replace(history, events=(*history.events[:index], call), tick=call.start,
                   complete=False, final=graph)


def _check_open(history: h.History) -> None:
    step = history.events[-1]
    name = step.operation
    location = f"at G{step.generation.value} po {step.po}"
    assert history.final.obligations == ()
    obligation = h.Obligation(step.phase, step.generation, step.event)
    decoded = h.decode_history(h.encode_history(history), history.fixture)
    result = check_handle(history)
    assert decoded.verdict == result.verdict == "HELD"
    assert decoded.obligations == (obligation,)
    assert decoded.history == result.history == history
    assert (result.reason, result.event) == (f"missing {name}.end {location}", step.event)

    for copies in (1, 2):
        final = replace(history.final, obligations=(obligation,) * copies)
        duplicate = replace(history, final=final)
        decoded = h.decode_history(h.encode_history(duplicate), history.fixture)
        result = check_handle(duplicate)
        assert decoded.verdict == result.verdict == "INVALID"
        assert decoded.event == result.event == step.event
        assert result.reason == "duplicate obligation"

    _reject(replace(history, complete=True), step, f"unfinished {name}")
    no_resource = check_handle(_change(history, replace(step, resource=None)))
    assert (no_resource.verdict, no_resource.reason, no_resource.event) == (
        "HELD", f"missing {name}.resource {location}", step.event)
    _reject(history, replace(step, epoch=h.Epoch(2)), f"wrong {name} epoch")
    _reject(history, replace(step, resource=h.Resource(41)), f"wrong {name} resource")
    _reject(history, replace(step, po=99), f"wrong {name} po")
    _reject(history, replace(step, sequence=99), f"wrong {name} sequence")
    _reject(history, replace(step, substep=1), f"wrong {name} substep")
    _reject(history, replace(step, phase="return"), f"wrong {name} phase")
    _reject(history, replace(step, cause=step.event), f"wrong {name} cause")
    _reject(history, replace(step, start=history.tick + 1), f"wrong {name} interval")
    _reject(history, replace(step, start=-1), f"wrong {name} interval")
    other = MAIN if step.generation == NEW else NEW
    _reject(history, replace(step, generation=other), f"wrong {name} generation")

    for changed, key in ((replace(obligation, owner=WORKER), "owner"),
                         (replace(obligation, event=history.events[0].event), "event"),
                         (replace(obligation, phase="cleanup"), "phase")):
        final = replace(history.final, obligations=(changed,))
        _reject(replace(history, final=final), step, f"wrong {name} obligation {key}")


def test_open_synthetic_join() -> None:
    cut = _before_go()
    history = _open(cut, 3, cut.final)
    _check_open(history)
    step = history.events[-1]
    _reject(history, replace(step, generation=WORKER), "live self-join at join")
    _reject(history, replace(step, invocation=history.events[2].invocation), "duplicate join invocation")
    _reject(history, replace(step, po=0), "wrong join po")
    _reject(history, replace(step, start=2), "wrong join interval")
    _reject(history, replace(step, completion="actual"), "wrong join completion")
    _reject(history, replace(step, cleanup=(STATE.edge,)), "future cleanup at join")
    _reject(history, replace(step, ownership=(h.Change("reclaim", STATE),)), "premature reclaim at join")
    for final, reason in (
        (replace(history.final, live=(MAIN,)), "wrong final live"),
        (replace(history.final, strong=()), "wrong final strong"),
        (replace(history.final, resources=history.fixture.initial.resources), "wrong final handle state"),
    ):
        _reject(replace(history, final=final), step, reason)


def test_open_live_observation() -> None:
    base = _handle()
    history = _open(base, 1, base.fixture.initial)
    _check_open(history)
    # The review's observation already has a ready cause at entry.
    step = replace(history.events[-1], cause=base.events[0].event)
    _check_open(_change(history, step))
    _reject(history, replace(step, arguments=("threading._active",)), "wrong live exception map")
    _reject(history, replace(step, result=(False, True, False)), "wrong live.in_exceptions")


def test_open_last_join_after_exit() -> None:
    for base in _positives():
        final = base.final
        if base.events[-1].operation == "join":
            handle = replace(final.resources[0], state=("exited", "joinable", "ident-A"))
            final = replace(final, resources=(handle,))
        history = _open(base, len(base.events) - 1, final)
        _check_open(history)
        step = history.events[-1]
        wrong = replace(step, dependencies=(h.Dependency("cleanup", step.event),))
        _reject(history, wrong, f"wrong {step.operation} cleanup publication")


_DEBIT = h.Debit(17, h.Edge(1), h.Root(1), h.Version(1), h.Root(2), WORKER, h.Event(4), 0)


def _with_debit(history: h.History, debit: h.Debit) -> h.History:
    return replace(history, final=replace(history.final, debits=(debit,)))


def test_partial_debit() -> None:
    cut = _before_go()
    for base in (cut, _open(cut, 3, cut.final), replace(cut, events=cut.events[:1])):
        assert check_handle(base).verdict == "HELD"
        assert check_handle(_with_debit(base, replace(_DEBIT, due=base.tick))).verdict == "HELD"
        assert check_handle(_with_debit(base, _DEBIT)) == h.Result(
            "INVALID", "overdue debit 17", _DEBIT.event)
    assert check_handle(cut).reason == "missing go event"
    huge = replace(_DEBIT, number=10**5000)
    assert check_handle(_with_debit(cut, huge)) == h.Result(
        "INVALID", f"overdue debit {hex(huge.number)}", huge.event)


def _authority_pair() -> Iterator[h.History]:
    base = _handle()
    unbound = replace(base, fixture=replace(base.fixture, digest=""))
    assert check_handle(unbound) == h.Result("HELD", "unclassified fixture.digest", history=unbound)
    assert check_handle(base).verdict == "VALID"
    yield unbound
    yield base


def test_digest_and_duplicate_event() -> None:
    for history in _authority_pair():
        first = history.events[0]
        duplicate = replace(history, events=(*history.events, first))
        assert check_handle(duplicate) == h.Result("INVALID", "duplicate event", first.event)


def test_digest_and_native_consumption() -> None:
    for history in _authority_pair():
        signal, join = history.events[2:4]
        _reject(history, replace(signal, ownership=signal.ownership * 2),
                "second native consumption at set_done")
        _reject(history, replace(join, ownership=(h.Change("join", RIGHT),)),
                "second native consumption at join")


def test_digest_and_debit() -> None:
    for history in _authority_pair():
        debit = replace(_DEBIT, event=history.events[0].event)
        assert check_handle(_with_debit(history, debit)) == h.Result(
            "INVALID", "overdue debit 17", debit.event)
        assert check_handle(_with_debit(history, replace(debit, due=history.tick))).verdict == "INVALID"


def _positives() -> Iterator[h.History]:
    for synthetic, procfs, reuse in product((False, True), repeat=3):
        yield _handle(synthetic=synthetic, procfs=procfs, reuse=reuse)
    history = _handle(reuse=True)
    yield _renamed(history)
    yield _change(history, replace(history.events[1], start=0))


# Representatives for empty or optional fields in the closed Handle histories.
_WAIT = h.Wait(MAIN, HANDLE, 0, None)
_OPTIONAL: dict[str, object] = {
    "cause": h.Event(111), "callback": h.Event(111), "resource": h.Resource(2),
    "grant": h.Grant(1), "wait": _WAIT, "outcome": h.Outcome(_WAIT, h.Event(111), "timeout", None),
    "completion": "actual", "result": False,
    "error": h.Error(STATE, "site", "Exception", (), None, (), False),
}
_X, _Y = h.Root(1), h.Root(2)
_EXTRA: dict[str, object] = {
    "roots": _X, "aliases": h.Alias(_X, ("stray",)),
    "strong": h.Strong(h.Owned(h.Edge(1), MAIN), _X, _Y),
    "resources": h.ResourceState(h.Resource(2), "lock", "free", None),
    "weak": h.Weak(h.Edge(17), _Y, "live", MAIN), "debits": _DEBIT,
    "grants": h.GrantState(h.Grant(1), HANDLE, MAIN, h.Event(1), "committed"),
    "obligations": h.Obligation("cleanup", WORKER, h.Event(1)),
    "pending": h.PendingStore(h.Event(1), MAIN, h.Binding(_X, "x", h.Version(1), h.Source(10), 1)),
    "polls": h.Poll(MAIN, "loop", "step", 1, 32, (), (), ()),
    "cuts": h.Cut(h.Event(1), (MAIN,), (), (), (), (), ()),
    "inputs": h.Input("x", 1), "branches": "extra", "allowed": 10, "arguments": 9,
    "cleanup": h.Edge(11), "ownership": h.Change("reclaim", STATE),
    "dependencies": h.Dependency("cleanup", h.Event(1)),
    "reads": h.Read(_X, "x", h.Version(0), h.Source(0), 0, "visible"),
    "writes": h.Write(h.Version(0), h.Binding(_X, "x", h.Version(1), h.Source(111), 1), "store"),
}


@cache
def _step_edits(step: h.Step) -> tuple[tuple[str, object], ...]:
    # Branches share frozen steps. Reuse their typed substitutions, never the verdicts.
    return tuple(_edits(step))


def _edits(value: object, key: str = "", path: str = "") -> Iterator[tuple[str, object]]:
    """Rebuild each single edit through the typed constructors, including nested fields."""
    if isinstance(value, (h.Event, h.Root, h.Resource, h.Generation, h.Edge, h.Epoch)):
        for number in (1, 2, 3, 111):
            if number != value.value:
                yield path, type(value)(number)
        if isinstance(value, (h.Event, h.Root)):
            yield path, type(value)(10**5000)
        if key in _OPTIONAL or key == "owner":
            yield path, None
    elif is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            name = field.name
            for location, edit in _edits(getattr(value, name), name, f"{path}.{name}"):
                try:
                    changed = replace(value, **{name: edit})
                except TypeError:
                    # The frozen schema ruled out this substitution (e.g. True for a tick).
                    continue
                yield location, changed
    elif isinstance(value, tuple):
        if key in _EXTRA:
            yield path + "+extra", (*value, _EXTRA[key])
        if key == "events":
            unknown = replace(value[-1], generation=MAIN, event=h.Event(111), operation="unknown",
                              sequence=99, po=99, invocation=211, cause=None, dependencies=(),
                              cleanup=(), ownership=(), resource=None, completion=None,
                              arguments=(), result=None, start=0, end=0, reads=(), writes=(), roots=())
            for i in range(len(value) + 1):
                yield f"{path}+unknown@{i}", (*value[:i], unknown, *value[i:])
        for i, j in combinations(range(len(value)), 2):
            if value[i] != value[j]:
                items = list(value)
                items[i], items[j] = items[j], items[i]
                yield f"{path}~{i},{j}", tuple(items)
        for i, item in enumerate(value):
            slot = f"{path}.{i}"
            yield slot + "-drop", value[:i] + value[i + 1:]
            yield slot + "+copy", (*value[:i], item, *value[i:])
            if key == "events":
                repeat = replace(item, event=h.Event(111))
                yield slot + "+repeat", (*value[:i + 1], repeat, *value[i + 1:])
            edits = _step_edits(item) if key == "events" else _edits(item, key)
            for location, edit in edits:
                yield slot + location, (*value[:i], edit, *value[i + 1:])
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


def _check_survivor(base: h.History, changed: h.History, path: str) -> str:
    """Only unused names and feasible recording intervals may change independently."""
    if path == ".tick":
        key = "tick"
    else:
        assert path.startswith(".events."), path
        _, _, index, key = path.split(".")
        if key == "invocation":
            assert len({(s.generation, s.invocation) for s in changed.events}) == len(base.events)
            return key
        if key == "event":
            old = base.events[int(index)].event
            assert len({s.event for s in changed.events}) == len(base.events)
            for step in base.events:
                assert old not in (step.cause, step.callback)
                assert all(d.event != old for d in step.dependencies)
            return key
        assert key in ("start", "end"), path
    for i, step in enumerate(changed.events):
        assert step.end is not None and 0 <= step.start <= step.end <= changed.tick
        for prior in changed.events[:i]:
            assert prior.start <= step.end
            if prior.generation == step.generation:
                assert prior.end is not None and prior.end <= step.start
    return key


def test_single_edits() -> None:
    survivors: Counter[str] = Counter()
    edits = 0
    for base in _positives():
        assert check_handle(base) == h.Result("VALID", "complete", history=base)
        for path, changed in _edits(base):
            assert isinstance(changed, h.History)
            result = check_handle(changed)
            assert result.verdict in ("VALID", "HELD", "INVALID") and result.reason, path
            if path.endswith(".end"):
                step = changed.events[int(path.split(".")[2])]
                if step.end is None:
                    assert result == h.Result("INVALID", f"unfinished {step.operation}", step.event)
            if result.verdict == "VALID":
                survivors[_check_survivor(base, changed, path)] += 1
            edits += 1
    _step_edits.cache_clear()
    assert edits == 10_463
    assert survivors == {"invocation": 376, "event": 76, "start": 125, "end": 47, "tick": 20}


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print("ok", _name)
