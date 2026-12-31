"""Packet A steps 3a and 3b. Finite root projections and their causal constraints.

A root has one version chain, even if its accesses select different keys.
An unchanged binding retains its own source and the version that installed it.
There is no common order across roots here.
"""

from collections.abc import Collection, Mapping
from dataclasses import fields, replace
from functools import lru_cache
from hashlib import sha256
from itertools import pairwise, permutations, product
from types import MappingProxyType
from typing import Literal, NamedTuple

from refmodel import histories as h


def _number(value: int) -> str:
    """IDs have no digit limit. The host can limit decimal conversion."""
    try:
        return str(value)
    except ValueError:
        return hex(value)


@lru_cache(maxsize=256)
def _problem(verdict: Literal["HELD", "INVALID"], reason: str,
             event: h.Event | None = None) -> h.Result:
    """Repeated projections share immutable diagnostics, never the submitted history."""
    return h.Result(verdict, reason, event)


@lru_cache(maxsize=32)
def _backings(aliases: tuple[h.Alias, ...]) -> Mapping[h.Root, h.Root]:
    """Take the equivalence closure of the recorded names before grouping accesses."""
    names: dict[str, h.Root] = {}
    roots: dict[h.Root, h.Root] = {}
    for alias in aliases:
        roots.setdefault(alias.root, alias.root)
        for name in alias.names:
            other = names.setdefault(name, alias.root)
            a, b = roots[alias.root], roots[other]
            if a != b:
                canonical = min(a, b, key=lambda root: root.value)
                for root, backing in roots.items():
                    if backing in (a, b):
                        roots[root] = canonical
    return MappingProxyType(roots)


# Rows fix the operands at (generation, po), never the source of a load.
# None denotes a load.
type _Slot = tuple[int, int]
type _Script = Mapping[_Slot, tuple[str, int | None]]


@lru_cache(maxsize=64)
def _orders(slots: tuple[_Slot, ...]) -> tuple[tuple[int, ...], ...]:
    """PO extensions depend only on the occupied slots, never the observed values."""
    return tuple(order for order in permutations(range(len(slots)))
                 if all(slots[a][0] != slots[b][0] or slots[a][1] < slots[b][1]
                        for i, a in enumerate(order) for b in order[i + 1:]))


type _Images = dict[h.Version, dict[h.Value, h.Binding]]


def _final_binding(root: h.Root, actual: h.Binding, expected: h.Binding) -> h.Result | None:
    if actual == expected and type(actual.value) is int:
        return None
    changed = ", ".join(
        f"{actual.key!s}.{field}" for field in ("version", "source", "value")
        if getattr(actual, field) != getattr(expected, field)
        or type(getattr(actual, field)) is not type(getattr(expected, field)))
    return _problem("INVALID", f"wrong final bindings R{_number(root.value)} {changed}")


def _stale(step: h.Step, latest: h.Source) -> h.Result:
    source = step.reads[0].source
    return _problem("INVALID", f"stale source S{_number(source.value)}, "
                    f"latest S{_number(latest.value)}", step.event)


def _images(root: h.Root, initial: list[h.Binding], steps: list[h.Step],
            final: list[h.Binding]) -> _Images | h.Result:
    """Fixed advancing versions determine the write chain before placing reads."""
    head = initial[0].version
    states = {head: {binding.key: binding for binding in initial}}
    stores = ((w, s.event) for s in steps for w in s.writes)
    for write, event in sorted(stores, key=lambda pair: pair[0].after.version.value):
        if write.before != head:
            return _problem("INVALID", "wrong preimage", event)
        after = write.after
        states[after.version] = states[head] | {after.key: after}
        head = after.version
    for binding in final:
        if failure := _final_binding(root, binding, states[head][binding.key]):
            return failure
    return states


def _replay(states: _Images, version: h.Version, steps: list[h.Step],
            order: tuple[int, ...]) -> tuple[h.Step, h.Source | None] | None:
    """Return the failing step and, for a stale read, the actual latest source."""
    for i in order:
        step = steps[i]
        for read in step.reads:
            latest = states[version][read.key]
            # Each source was already checked against its full declaration.
            if read.source != latest.source:
                return step, latest.source
        for write in step.writes:
            if write.before != version:
                return step, None
            version = write.after.version
    return None


class _Projection(NamedTuple):
    initial: list[h.Binding]
    final: list[h.Binding]
    steps: list[h.Step]


def _partial(root: h.Root, group: _Projection, script: _Script) -> h.Result | None:
    """Each key in these scripts has one writing actor. Its last store, if
    supplied, fixes the final binding and every later local read of that key.
    No missing writer's postimage is assumed.
    """
    last: dict[str, _Slot] = {}
    for slot, (key, value) in script.items():
        if value is not None and (key not in last or slot[1] > last[key][1]):
            last[key] = slot
    for step in group.steps:
        if not step.writes:
            continue
        slot = (step.generation.value, step.po)
        key, _ = script[slot]
        if last[key] != slot:
            continue
        after = step.writes[0].after
        for binding in group.final:
            if binding.key == after.key:
                if failure := _final_binding(root, binding, after):
                    return failure
        for later in group.steps:
            if (later.generation == step.generation and later.po > step.po and later.reads
                    and later.reads[0].key == after.key and later.reads[0].source != after.source):
                return _stale(later, after.source)
    return None


# Root vertices stand for initial images. In these unsplit rows the
# logical store, its PO endpoint and the source of a visible read coincide.
type _Vertex = h.Root | h.Event
type _Order = tuple[h.Root, tuple[h.Event, ...]]


class _Edge(NamedTuple):
    kind: str
    source: _Vertex
    target: h.Event


class _Candidate(NamedTuple):
    roots: tuple[_Order, ...]
    edges: tuple[_Edge, ...]
    stores: tuple[h.Event, ...]


def _closure(edges: list[_Edge]) -> dict[_Vertex, set[h.Event]]:
    successors: dict[_Vertex, set[h.Event]] = {}
    for _, source, target in edges:
        successors.setdefault(source, set()).add(target)
    # Close on all vertices, including the intervening resource transitions.
    for via, after in successors.items():
        for reachable in successors.values():
            if via in reachable:
                reachable.update(after)
    return successors


def _edges(steps: tuple[h.Step, ...], aliases: tuple[h.Alias, ...],
           handoffs: tuple[_Edge, ...] = (),
           installs: tuple[h.Step, ...] = (), *, classified_dependencies: bool = True) -> list[_Edge]:
    """Endpoints have been checked against the selected script. Only the
    declared initialization prefix of a published object travels with it.
    A later write is a source for its own readers, never an initializer.
    """
    backings = _backings(aliases)
    writers = {w.after.source: s.event for s in steps for w in s.writes}
    initial = {w.after.root: (s.event, w.after.value) for s in installs for w in s.writes}
    edges = list(handoffs)
    last: dict[h.Generation, h.Event] = {}
    for step in sorted(steps, key=lambda s: (s.generation.value, s.po, s.substep)):
        event = step.event
        if step.generation in last:
            edges.append(_Edge("po", last[step.generation], event))
        last[step.generation] = event
        if classified_dependencies:
            for dep in step.dependencies:
                kind = "external" if dep.kind == "external" else f"dependency:{dep.kind}"
                edges.append(_Edge(kind, dep.event, event))
        for read in step.reads:
            origin = writers.get(read.source, backings.get(read.root, read.root))
            edges.append(_Edge("reads-from", origin, event))
        # References survive copies inside tuple payloads. Follow the
        # installed values of referenced objects, including shared tails.
        work: list[h.Value] = list(step.roots)
        work.extend(step.arguments)
        work.append(step.result)
        work.extend(r.value for r in step.reads)
        work.extend(w.after.value for w in step.writes)
        seen: set[h.Root] = set()
        while work:
            item = work.pop()
            if isinstance(item, tuple):
                work.extend(item)
            elif isinstance(item, h.Root) and item not in seen:
                seen.add(item)
                initializer: _Vertex = backings.get(item, item)
                if item in initial:
                    initializer, contents = initial[item]
                    work.append(contents)
                if initializer != event:
                    edges.append(_Edge("initialization", initializer, event))
    return edges


def _wait_intervals(steps: tuple[h.Step, ...], edges: list[_Edge],
                    hb: dict[_Vertex, set[h.Event]]) -> h.Result | None:
    """The earliest effect point is the maximum start among HB
    predecessors and the step itself. Prefer a direct violation over
    one propagated to a later wait. Tied points are feasible.
    """
    waits = [e for e in edges if e.kind in ("handoff", "external")]
    if not waits:
        return None
    by_event = {s.event: s for s in steps}
    for direct in (True, False):
        for edge in waits:
            target = by_event[edge.target]
            if target.end is None:
                continue
            for source in steps:
                if source.start <= target.end:
                    continue
                precedes = source.event == edge.source if direct else edge.target in hb.get(source.event, ())
                if precedes:
                    kind = "acquire" if edge.kind == "handoff" else "external"
                    return _problem("INVALID", f"wrong {kind} interval", edge.target)
    return None


def _check_causality(steps: tuple[h.Step, ...], edges: list[_Edge],
                     choices: list[list[_Order]]) -> tuple[_Candidate, ...] | h.Result:
    """Contract §1.5. Root order does not itself justify any read."""
    hb = _closure([e for e in edges if e.kind in ("po", "initialization", "handoff", "external")])
    for edge in reversed(edges):
        if edge.kind in ("external", "handoff", "initialization") and edge.source in hb.get(edge.target, ()):
            return _problem("INVALID", f"HB cycle at {edge.kind}", edge.target)

    if failure := _wait_intervals(steps, edges, hb):
        return failure

    # A missing writer can prevent full replay, but cannot undo the
    # publication of a newer, occupied version of this very binding.
    projected = {event for orders in choices for event in orders[0][1]}
    for reader in steps:
        if reader.event in projected:
            continue
        for read in reader.reads:
            for writer in steps:
                for write in writer.writes:
                    after = write.after
                    if (reader.event in hb.get(writer.event, ()) and after.root == read.root
                            and after.key == read.key and after.version.value > read.version.value):
                        return _problem("INVALID", f"HB reversal R{_number(read.root.value)}", reader.event)

    compatible = []
    for orders in choices:
        valid = []
        for root, events in orders:
            for i, event in enumerate(events):
                earlier = next((e for e in events[:i] if e in hb.get(event, ())), None)
                if earlier is not None:
                    reversal = _problem("INVALID", f"HB reversal R{_number(root.value)}", earlier)
                    break
            else:
                valid.append((root, events))
        if not valid:
            return reversal
        compatible.append(valid)

    # Locate a cycle already present without reads at its dependency.
    # Otherwise point to the last participating read in actor/PO order
    # (Bx for conditional), independently of event IDs or logging.
    dependencies = [e for e in edges if e.kind.startswith("dependency:")]
    if dependencies:
        causes = _closure([e for e in edges if e.kind != "reads-from"])
        for edge in dependencies:
            if edge.source in causes.get(edge.target, ()):
                return _problem("INVALID", f"justification cycle at {edge.kind}", edge.target)
    justification = _closure(edges)
    for edge in reversed(edges):
        if edge.kind == "reads-from" and edge.source in justification.get(edge.target, ()):
            reader = next(s for s in steps if s.event == edge.target)
            label = "Bx" if reader.generation.value == 2 and reader.reads[0].key == "x" else "read"
            return _problem("INVALID", f"justification cycle at {label} source", edge.target)

    stores = tuple(s.event for s in steps if s.writes)
    return tuple(_Candidate(roots, tuple(edges) + tuple(
        _Edge("root", a, b) for _, events in roots for a, b in pairwise(events)), stores)
        for roots in product(*compatible))


def _project(history: h.History, accesses: list[h.Step], missing_stores: set[h.Root],
             hold: h.Result | None, transitions: tuple[h.Step, ...] = (),
             handoffs: tuple[_Edge, ...] = ()) -> tuple[_Candidate, ...] | h.Result:
    graph = history.fixture.initial
    backings = _backings(graph.aliases)
    groups: dict[h.Root, _Projection] = {}
    for before, after in zip(graph.bindings, history.final.bindings, strict=True):
        root = backings.get(before.root, before.root)
        if root not in groups:
            groups[root] = _Projection([], [], [])
        groups[root].initial.append(before)
        groups[root].final.append(after)
    for step in accesses:
        root = step.roots[0]
        groups[backings.get(root, root)].steps.append(step)
    # A missing writer can bridge a gap. Check only the known effects there.
    for root in missing_stores:
        backing = backings.get(root, root)
        group = groups.pop(backing, None)
        if group and (problem := _partial(backing, group, _ROWS[history.fixture.name].script)):
            return problem
    projections: list[list[_Order]] = []
    for root, (initial, final, steps) in groups.items():
        states = _images(root, initial, steps, final)
        if isinstance(states, h.Result):
            return states
        orders = _orders(tuple((s.generation.value, s.po) for s in steps))
        choices: list[_Order] = []
        for order in orders:
            failure = _replay(states, initial[0].version, steps, order)
            if failure is None:
                choices.append((root, tuple(steps[i].event for i in order)))
                continue
            # A single actor fixes the entire order. With multiple actors,
            # a failed candidate says nothing about the next permutation.
            if len(orders) == 1:
                step, latest = failure
                if latest is None:
                    return _problem("INVALID", "wrong preimage", step.event)
                return _stale(step, latest)
        if not choices:
            return _problem("INVALID", f"root-order cycle R{_number(root.value)}")
        projections.append(choices)
    occupied = tuple(accesses) + transitions
    edges = _edges(occupied, graph.aliases, handoffs,
                   classified_dependencies=history.fixture.name in _FIXED)
    candidates = _check_causality(occupied, edges, projections)
    return candidates if isinstance(candidates, h.Result) else hold or candidates


class _Row(NamedTuple):
    digest: str
    allowed: tuple[int, ...]
    script: _Script
    actors: tuple[h.Generation, ...]
    keys: tuple[str, ...]


def _row(program: bytes, allowed: tuple[int, ...], script: dict[_Slot, tuple[str, int | None]]) -> _Row:
    actors = tuple(dict.fromkeys(h.Generation(i) for i, _ in script))
    keys = tuple(dict.fromkeys(key for key, _ in script.values()))
    return _Row(sha256(program).hexdigest(), allowed, MappingProxyType(script), actors, keys)


_ROWS = MappingProxyType({
    "C3": _row(b"A: x=1; r=y / B: y=1; s=x", (8, 73, 74, 75),
               {(1, 0): ("x", 1), (1, 1): ("y", None),
                (2, 0): ("y", 1), (2, 1): ("x", None)}),
    "conditional": _row(b"A: if right.y: left.x=1 / B: if left.x: right.y=1", (73,),
                        {(1, 1): ("x", 1), (1, 0): ("y", None),
                         (2, 0): ("x", None), (2, 1): ("y", 1)}),
    "relay": _row(b"A: x=7; release L; x=9 / B: acquire L; release M / C: acquire M; read x",
                  (12,), {(1, 0): ("x", 7), (1, 2): ("x", 9), (3, 1): ("x", None)}),
    "rendezvous": _row(b"A: wait B1; read x twice / B: read x; wait C0 or A1; read x / C: read x",
                       (73,), {(1, 0): ("x", None), (1, 1): ("x", None), (2, 0): ("x", None),
                               (2, 1): ("x", None), (3, 0): ("x", None)}),
    "twice": _row(b"A: x=7; x=7; r=x", (),
                  {(1, 0): ("x", 7), (1, 1): ("x", 7), (1, 2): ("x", None)}),
    "reread": _row(b"A: x=7 / B: r=x; s=x", (),
                   {(1, 0): ("x", 7), (2, 0): ("x", None), (2, 1): ("x", None)}),
})


class _Lock(NamedTuple):
    resource: h.Resource
    grant: h.Grant | None = None
    release: _Slot | None = None


class _Fixed(NamedTuple):
    fixture: h.Fixture
    final: h.Graph
    stores: Mapping[_Slot, h.Write]
    dependencies: Mapping[_Slot, tuple[str, tuple[_Slot, ...]]]
    locks: Mapping[_Slot, _Lock] = MappingProxyType({})


def _fixed_rows() -> dict[str, _Fixed]:
    """The new rows bind even the initial source names and external inputs."""
    a, b = h.Generation(1), h.Generation(2)
    x, y = h.Root(1), h.Root(2)
    zero, one = h.Version(0), h.Version(1)
    left = h.Binding(x, "x", zero, h.Source(0), 1)
    right = h.Binding(y, "y", zero, h.Source(1), 0)
    ax = h.Binding(x, "x", one, h.Source(2), 1)
    by = h.Binding(y, "y", one, h.Source(3), 1)
    modules = h.Graph((a, b), (left, right), (h.Alias(x, ("left",)), h.Alias(y, ("right",))),
                      (), (), (), (), (), (), ())

    def fixture(name: str, initial: h.Graph, branches: tuple[str, ...] = (),
                inputs: tuple[h.Input, ...] = ()) -> h.Fixture:
        row = _ROWS[name]
        return h.Fixture(name, "compiled", row.digest, row.allowed, branches,
                         "x86-64", "model", h.Epoch(1), initial, inputs)

    c = h.Generation(3)
    base = h.Graph((a, b, c), (replace(left, value=0),), (), (), (), (), (), (), (), ())
    first, second = h.Resource(1), h.Resource(2)
    held = replace(base, resources=(h.ResourceState(first, "lock", "held", b),
                                    h.ResourceState(second, "lock", "held", c)))
    seven = h.Binding(x, "x", one, h.Source(1), 7)
    nine = h.Binding(x, "x", h.Version(2), h.Source(2), 9)
    return {
        "conditional": _Fixed(
            fixture("conditional", modules, ("Ay true", "Bx true")),
            replace(modules, bindings=(ax, by)),
            MappingProxyType({(1, 1): h.Write(zero, ax, "store"), (2, 1): h.Write(zero, by, "store")}),
            MappingProxyType({(1, 1): ("control", ((1, 0),)), (2, 1): ("control", ((2, 0),))})),
        "relay": _Fixed(
            fixture("relay", held), replace(held, bindings=(nine,)),
            MappingProxyType({(1, 0): h.Write(zero, seven, "store"), (1, 2): h.Write(one, nine, "store")}),
            MappingProxyType({(3, 1): ("control", ((3, 0),))}),
            MappingProxyType({(1, 1): _Lock(first), (2, 0): _Lock(first, h.Grant(1), (1, 1)),
                              (2, 1): _Lock(second), (3, 0): _Lock(second, h.Grant(2), (2, 1))})),
        "rendezvous": _Fixed(
            fixture("rendezvous", base, inputs=(
                h.Input("A0 after", "B1"), h.Input("B1 after", ("C0", "A1")))),
            base, MappingProxyType({}),
            MappingProxyType({(1, 0): ("external", ((2, 1),)),
                              (2, 1): ("external", ((3, 0), (1, 1)))})),
    }


_FIXED = MappingProxyType(_fixed_rows())


def _depth(history: h.History) -> h.Result | None:
    """Only Value is recursive in this schema. Walk it without using the
    Python stack. A shared tuple reached at greater depth must be rechecked.
    """
    work: list[tuple[h.Value, str, h.Event | None, int]] = []
    for path, graph, depth in (("fixture.initial", history.fixture.initial, 2),
                               ("final", history.final, 1)):
        for i, binding in enumerate(graph.bindings):
            if type(binding.key) is tuple or type(binding.value) is tuple:
                for key in ("key", "value"):
                    work.append((getattr(binding, key), f"{path}.bindings[{i}].{key}", None, depth + 3))
        for i, store in enumerate(graph.pending):
            for key in ("key", "value"):
                work.append((getattr(store.binding, key), f"{path}.pending[{i}].binding.{key}",
                             store.event, depth + 4))
        for i, resource in enumerate(graph.resources):
            work.append((resource.state, f"{path}.resources[{i}].state", None, depth + 3))
    for i, item in enumerate(history.fixture.inputs):
        work.append((item.value, f"fixture.inputs[{i}].value", None, 4))
    for i, step in enumerate(history.events):
        if type(step.result) is tuple:
            work.append((step.result, f"events[{i}].result", step.event, 3))
        for j, arg in enumerate(step.arguments):
            if type(arg) is tuple:
                work.append((arg, f"events[{i}].arguments[{j}]", step.event, 4))
        if step.error:
            work.append((step.error.arguments, f"events[{i}].error.arguments", step.event, 4))
        for j, read in enumerate(step.reads):
            if type(read.key) is tuple or type(read.value) is tuple:
                for key in ("key", "value"):
                    work.append((getattr(read, key), f"events[{i}].reads[{j}].{key}", step.event, 5))
        for j, write in enumerate(step.writes):
            if type(write.after.key) is tuple or type(write.after.value) is tuple:
                for key in ("key", "value"):
                    work.append((getattr(write.after, key), f"events[{i}].writes[{j}].after.{key}", step.event, 6))
    if not work:
        return None
    limit = h._depth_limit()
    depths: dict[int, int] = {}
    work.reverse()
    while work:
        value, path, event, depth = work.pop()
        if depth > limit:
            return _problem("INVALID", f"invalid {path}", event)
        if isinstance(value, tuple) and depths.get(id(value), -1) < depth:
            depths[id(value)] = depth
            for index in reversed(range(len(value))):
                work.append((value[index], f"{path}[{index}]", event, depth + 1))
    return None


def _boundary(history: h.History) -> h.Result | None:
    """The typed counterpart of histories._boundary for nonlocal rows."""
    live: set[h.Obligation] = set()
    for i, step in enumerate(history.events):
        if step.wait:
            if step.wait.generation != step.generation:
                return _problem("INVALID", "wrong wait generation", step.event)
            if step.wait.resource != step.resource:
                return _problem("INVALID", "wrong wait resource", step.event)
        if step.error and step.result is not None:
            return _problem("INVALID", "both result and error", step.event)
        if step.end is None:
            if history.complete:
                return _problem("INVALID", f"unfinished {step.operation} at events[{i}].end", step.event)
            live.add(h.Obligation(step.phase, step.generation, step.event))
    final = history.final
    for debit in final.debits:
        live.add(h.Obligation("debit", debit.payer, debit.event))
    for i, pending in enumerate(final.pending):
        if history.complete:
            return _problem("INVALID", f"unfinished publication at final.pending[{i}]", pending.event)
        live.add(h.Obligation("publication", pending.owner, pending.event))
    for i, grant in enumerate(final.grants):
        if grant.phase == "committed":
            if history.complete:
                return _problem("INVALID", f"unfinished grant at final.grants[{i}].phase", grant.event)
            live.add(h.Obligation("grant", grant.owner, grant.event))
    for i, debt in enumerate(final.obligations):
        if history.complete:
            return _problem("INVALID", f"unfinished {debt.phase} at final.obligations[{i}]", debt.event)
        if debt in live:
            return _problem("INVALID", f"duplicate obligation at final.obligations[{i}]", debt.event)
        live.add(debt)
    return None


def _sources(history: h.History) -> h.Result | None:
    """Check constructors as well as decoded inputs. Declarations need no wire order."""
    sources: dict[int, h.Binding] = {}
    graph = history.fixture.initial
    declarations: list[tuple[h.Binding, h.Event | None]] = [(b, None) for b in graph.bindings]
    for pending in graph.pending:
        declarations.append((pending.binding, pending.event))
    for step in history.events:
        for write in step.writes:
            if write.kind != "publish":
                declarations.append((write.after, step.event))
            if write.kind == "store" and write.after.version.value <= write.before.value:
                return _problem("INVALID", "version did not advance", step.event)
    for binding, event in declarations:
        if binding.source.value in sources:
            return _problem("INVALID", f"duplicate source S{_number(binding.source.value)}", event)
        sources[binding.source.value] = binding
    for step in history.events:
        for read in step.reads:
            source = sources.get(read.source.value)
            if source is None:
                return _problem("INVALID", f"fabricated source S{_number(read.source.value)}", step.event)
            if read.root.value != source.root.value:
                field = "root"
            elif not h._same(read.key, source.key):
                field = "key"
            elif read.version.value != source.version.value:
                field = "version"
            elif not h._same(read.value, source.value):
                field = "value"
            else:
                continue
            return _problem("INVALID", f"source S{_number(read.source.value)} disagrees with {field}",
                            step.event)
    return None


def _response(step: h.Step) -> h.Result:
    return _problem("HELD", f"missing end for {step.operation} "
                    f"G{_number(step.generation.value)} po {_number(step.po)}", step.event)


def _unclassified(step: h.Step) -> h.Result:
    if step.end is None:
        return _response(step)
    return _problem("HELD", f"unclassified operation {step.operation} at "
                    f"G{_number(step.generation.value)} po {_number(step.po)}", step.event)


def _plain(step: h.Step, root: h.Root, key: str, value: int | None) -> h.Result | None:
    if step.operation != ("read" if value is None else "store"):
        return _unclassified(step)
    if step.roots != (root,):
        return _problem("INVALID", "wrong roots", step.event)
    pending = step.end is None and step.phase == "pending"
    if value is None and step.arguments != (key,):
        return _problem("INVALID", "wrong read arguments", step.event)
    if pending and value is None and not step.reads and not step.writes and step.result is None:
        # The call was entered but the read has not sampled a binding yet.
        return None
    if pending and value is not None and not step.reads and not step.writes:
        if step.arguments != (key, value) or type(step.arguments[1]) is not int:
            return _problem("INVALID", "wrong store arguments", step.event)
        if step.result is not None:
            return _problem("INVALID", "wrong store result", step.event)
        return None
    if len(step.reads) != (1 if value is None else 0):
        return _problem("HELD", "unclassified reads count", step.event)
    if len(step.writes) != (0 if value is None else 1):
        return _problem("HELD", "unclassified writes count", step.event)
    if value is None:
        read, = step.reads
        if read.kind != "visible":
            return _problem("HELD", "unclassified read kind", step.event)
        if (read.root, read.key) != (root, key):
            return _problem("INVALID", "wrong read binding", step.event)
        if not (pending and step.result is None):
            if type(step.result) is not int or step.result != read.value:
                return _problem("INVALID", "wrong read result", step.event)
    else:
        write, = step.writes
        if write.kind != "store":
            return _problem("HELD", "unclassified write kind", step.event)
        after = write.after
        if (after.root, after.key) != (root, key):
            return _problem("INVALID", "wrong store binding", step.event)
        if type(after.value) is not int or after.value != value:
            return _problem("INVALID", "wrong store value", step.event)
        if step.arguments != (key, value) or type(step.arguments[1]) is not int:
            return _problem("INVALID", "wrong store arguments", step.event)
        if step.result is not None:
            return _problem("INVALID", "wrong store result", step.event)
    return None


def _scope(history: h.History, row: _Row) -> h.Result | None:
    """Keep unknown evidence out of VALID while still testing for contradictions."""
    fixture = history.fixture
    graph = fixture.initial
    for field, expected in (("mode", "compiled"), ("digest", row.digest),
                            ("allowed", row.allowed), ("target", "x86-64"), ("variant", "model"),
                            ("branches", ()), ("inputs", ())):
        if getattr(fixture, field) != expected:
            return _problem("HELD", f"unclassified fixture.{field}")
    if not history.complete:
        return _problem("HELD", "missing complete execution")
    for field in ("polls", "cuts"):
        if getattr(history, field):
            return _problem("HELD", f"unclassified {field}")
    for field in ("resources", "strong", "weak", "debits", "grants", "pending", "obligations"):
        if getattr(graph, field) or getattr(history.final, field):
            return _problem("HELD", f"unclassified graph.{field}")
    for step in history.events:
        if step.phase != "return":
            return _problem("HELD", "unclassified phase", step.event)
        if not (step.dependencies or step.cause or step.callback or step.resource or step.grant
                or step.wait or step.outcome or step.error or step.ownership or step.cleanup
                or step.completion is not None):
            continue
        for field in ("dependencies", "cause", "callback", "resource", "grant", "wait",
                      "outcome", "error", "ownership", "cleanup", "completion"):
            if getattr(step, field) not in (None, ()):
                return _problem("HELD", f"unclassified {field}", step.event)
    return None


type _Steps = dict[_Slot, h.Step]


def _self_reference(step: h.Step) -> h.Result | None:
    if step.cause == step.event:
        return _problem("INVALID", "self cause", step.event)
    for i, dependency in enumerate(step.dependencies):
        if dependency.event == step.event:
            return _problem("INVALID", f"self dependencies[{i}].event", step.event)
    return None


def _consumption(step: h.Step, rights: set[h.Edge], paid: set[tuple[int, h.Edge]]) -> h.Result | None:
    """Join and detach consume the same native right. Across calls,
    payments identify a debit by number and edge. Within one step
    repeating a payment needs no argument interpretation.
    """
    payments: set[h.Edge] = set()
    for i, change in enumerate(step.ownership):
        edge = change.owned.edge
        if change.action in ("join", "detach"):
            repeated = edge in rights
            rights.add(edge)
        elif change.action == "pay":
            repeated = edge in payments
            payments.add(edge)
            if step.arguments and type(number := step.arguments[0]) is int:
                repeated |= (number, edge) in paid
                paid.add((number, edge))
        else:
            continue
        if repeated:
            return _problem("INVALID", f"duplicate {change.action} at ownership[{i}]", step.event)
    return None


def _occupied(history: h.History, script: Collection[_Slot] | None) -> _Steps | h.Result:
    """Check supplied facts independently of row coverage and log order."""
    if history.tick < 0:
        return _problem("INVALID", "negative tick")
    # A debit may survive from one graph to the next. Only the final
    # graph establishes which debits are still unpaid at the cut.
    for path, graph in (("final", history.final), ("fixture.initial", history.fixture.initial)):
        debts: set[int] = set()
        for i, debit in enumerate(graph.debits):
            if debit.number in debts:
                return _problem("INVALID", f"duplicate debit at {path}.debits[{i}]", debit.event)
            debts.add(debit.number)
            if path == "final" and (history.tick > debit.due or history.complete):
                status = "overdue" if history.tick > debit.due else "unpaid"
                return _problem("INVALID", f"{status} debit {_number(debit.number)}", debit.event)

    steps: _Steps = {}
    seen: set[int] = set()
    calls: set[tuple[int, int]] = set()
    plain = script is not None or all(step.operation in ("read", "store") and step.substep == 0
                                      for step in history.events)
    for step in history.events:
        if step.event.value in seen:
            return _problem("INVALID", "duplicate event", step.event)
        seen.add(step.event.value)
    rights: set[h.Edge] = set()
    paid: set[tuple[int, h.Edge]] = set()
    for step in history.events:
        if step.epoch.value != history.fixture.epoch.value:
            return _problem("INVALID", "wrong epoch", step.event)
        if (not 0 <= step.start <= history.tick
                or step.end is not None and not step.start <= step.end <= history.tick):
            return _problem("INVALID", "wrong interval", step.event)
        actor = step.generation.value
        call = (actor, step.invocation)
        slot = (actor, step.po)
        if not history.complete and step.end is None:
            known = script is not None and slot in script and step.operation in (
                "read", "store", "acquire", "release")
            if step.phase == "return" or known and step.phase != "pending":
                return _problem("INVALID", f"wrong {step.operation} phase", step.event)
        # Fixed steps have more specific cause and dependency diagnostics.
        if history.fixture.name not in _FIXED or script is None or slot not in script:
            if failure := _self_reference(step):
                return failure
        if step.ownership and (failure := _consumption(step, rights, paid)):
            return failure
        # Other scripts may launch actors and keep the same invocation
        # over several substeps. Two entries still cannot share it.
        if not plain and step.substep != 0:
            continue
        if plain and step.generation not in history.fixture.initial.live:
            return _problem("INVALID", f"non-live actor G{_number(actor)}", step.event)
        if plain or step.callback is None:
            if slot in steps:
                return _problem("INVALID", "duplicate program order", step.event)
            steps[slot] = step
        if call in calls:
            return _problem("INVALID", "wrong invocation", step.event)
        calls.add(call)
        if script is not None:
            if step.po < 0 or slot not in script and step.sequence != step.po:
                return _problem("INVALID", "wrong program order", step.event)
            if step.sequence != step.po:
                return _problem("INVALID", "wrong sequence", step.event)
            if step.substep != 0:
                return _problem("INVALID", "wrong substep", step.event)

    # A missing slot does not erase the order of its occupied neighbours.
    previous: dict[int, int] = {}
    opened: dict[int, str] = {}
    for actor, po in sorted(steps):
        step = steps[actor, po]
        if actor in opened:
            return _problem("INVALID", f"successor of open {opened[actor]}", step.event)
        if not history.complete and step.end is None:
            opened[actor] = step.operation
        if not plain:
            continue
        lower = previous.get(actor, 0)
        if script is not None and (actor, po) not in script:
            # A prescribed access at another actor's position cannot
            # replace an absent role, even with a fresh invocation.
            if step.operation in ("read", "store", "acquire", "release"):
                if any(p == po and (a, p) not in steps for a, p in script):
                    return _problem("INVALID", f"wrong {step.operation} generation", step.event)
                if any(a == actor and (a, p) not in steps for a, p in script):
                    return _problem("INVALID", "wrong program order", step.event)
            # An extension supplies bounds but no classified issue point.
            if step.end is not None and lower > step.end:
                return _problem("INVALID", "interval violates program order", step.event)
            previous[actor] = max(lower, step.start)
            continue
        if lower > step.start:
            return _problem("INVALID", "interval violates program order", step.event)
        previous[actor] = step.start if step.end is None else step.end
    return steps


def _preimages(history: h.History, script: Collection[_Slot] = ()) -> h.Result | None:
    """Check even unclassified or partial chains for incompatible occupied writes."""
    graph = history.fixture.initial
    backings = _backings(graph.aliases)
    heads: dict[h.Root, h.Version] = {}
    for binding in graph.bindings:
        root = backings.get(binding.root, binding.root)
        heads[root] = binding.version
    # For equal versions locate a competing extension independently of
    # where it appeared in the log.
    stores = ((w, s) for s in history.events for w in s.writes if w.kind == "store")
    for write, step in sorted(stores, key=lambda pair: (
            pair[0].after.version.value, (pair[1].generation.value, pair[1].po) not in script)):
        root = backings.get(write.after.root, write.after.root)
        head = heads.get(root)
        # A gap may have a missing writer. Overlapping advances never can.
        if head is not None and write.before.value < head.value:
            return _problem("INVALID", "wrong preimage", step.event)
        heads[root] = write.after.version
    return None


class _References:
    """Even a missing slot must admit one name distinct from all others."""

    def __init__(self, steps: _Steps) -> None:
        self.names = {slot: s.event for slot, s in steps.items()}
        self.owners = {s.event: slot for slot, s in steps.items()}

    def agrees(self, target: _Slot, event: h.Event | None) -> bool:
        if event is None or self.names.get(target, event) != event or self.owners.get(event, target) != target:
            return False
        self.names[target] = event
        self.owners[event] = target
        return True


def _fixed_final(history: h.History, plan: _Fixed, steps: _Steps,
                 refs: _References) -> h.Result | None:
    final = history.final
    grants = [(slot, lock) for slot, lock in plan.locks.items() if lock.grant]
    if len(final.grants) > len(grants) or history.complete and len(final.grants) != len(grants):
        return _problem("INVALID", "wrong final.grants")
    for i, grant in enumerate(final.grants):
        slot, lock = grants[i]
        if not refs.agrees(slot, grant.event):
            return _problem("INVALID", f"wrong final.grants[{i}].event", grant.event)
        if slot in steps and steps[slot].grant is None:
            return _problem("INVALID", f"wrong final.grants[{i}].event", grant.event)
        for name, expected in (("resource", lock.resource), ("grant", lock.grant),
                               ("owner", h.Generation(slot[0]))):
            if getattr(grant, name) != expected:
                return _problem("INVALID", f"wrong final.grants[{i}].{name}", grant.event)
        if grant.phase != "delivered" and not (
            grant.phase == "committed" and (slot not in steps or steps[slot].end is None)
            and not any(a == slot[0] and p > slot[1] for a, p in steps)
        ):
            return _problem("INVALID", f"wrong final.grants[{i}].phase", grant.event)

    # A partial cut need not have reached the terminal images.
    if len(final.bindings) != len(plan.final.bindings):
        return _problem("INVALID", "wrong final binding locations")
    for actual, binding in zip(final.bindings, plan.final.bindings, strict=True):
        if (actual.root, actual.key) != (binding.root, binding.key):
            return _problem("INVALID", "wrong final binding locations")
        if history.complete:
            if failure := _final_binding(binding.root, actual, binding):
                return failure
    for field in fields(h.Graph):
        if field.name in ("grants", "bindings"):
            continue
        if not history.complete and field.name in ("resources", "obligations", "pending", "debits"):
            continue
        if not h._same(getattr(final, field.name), getattr(plan.final, field.name)):
            return _problem("INVALID", f"wrong final {field.name}")
    return None if history.complete else _fixed_cut(final, plan, steps, grants)


def _fixed_cut(final: h.Graph, plan: _Fixed, steps: _Steps,
               grants: list[tuple[_Slot, _Lock]]) -> h.Result | None:
    """Constrain which effects have happened by the recording boundary.
    The fixed images and grants distinguish every store and lock prefix.
    Missing calls remain gaps, even if a later effect proves they returned.
    """
    initial = plan.fixture.initial
    effects: set[_Slot] = set()
    for i, binding in enumerate(final.bindings):
        chain = [(slot, w.after) for slot, w in plan.stores.items() if w.after.root == binding.root]
        if not h._same(binding, initial.bindings[i]) and not any(h._same(binding, b) for _, b in chain):
            return _problem("INVALID", f"wrong final.bindings[{i}]")
        for slot, after in chain:
            if binding.version.value >= after.version.value:
                effects.add(slot)
            if slot in steps and bool(steps[slot].writes) != (slot in effects):
                expected = after if steps[slot].writes else initial.bindings[i]
                return _final_binding(binding.root, binding, expected)

    # Release leaves a free lock until the grant commits. The initial
    # owner and grantee coincide in both rows of the relay lock table.
    for i, (slot, lock) in enumerate(grants):
        assert lock.release is not None
        released = steps.get(lock.release)
        acquired = steps.get(slot)
        grant = final.grants[i] if i < len(final.grants) else None
        if grant is None:
            if acquired and acquired.grant:
                return _problem("INVALID", f"wrong final.grants[{i}]", acquired.event)
            event = released.event if released else None
        else:
            event = grant.event
            effects.add(slot)
        if i >= len(final.resources):
            return _problem("INVALID", f"wrong final.resources[{i}]", event)
        actual = final.resources[i]
        resource = initial.resources[i]
        if grant:
            effects.add(lock.release)
        elif actual.state == "free" or released and released.end is not None:
            resource = replace(resource, state="free", owner=None)
            effects.add(lock.release)
        for field in fields(h.ResourceState):
            if not h._same(getattr(actual, field.name), getattr(resource, field.name)):
                return _problem("INVALID", f"wrong final.resources[{i}].{field.name}", event)
    if len(final.resources) > len(grants):
        return _problem("INVALID", f"wrong final.resources[{len(grants)}]")

    # A later call also requires the predecessor's response. Check this
    # even when the later call itself is known only from the graph.
    slots = _ROWS[plan.fixture.name].script.keys() | plan.locks.keys()
    entered = effects | (steps.keys() & slots)
    for slot in (*plan.stores, *plan.locks):
        if not any(a == slot[0] and p > slot[1] for a, p in entered):
            continue
        step = steps.get(slot)
        if step and step.end is None:
            return _problem("INVALID", f"successor of open {step.operation}", step.event)
        if slot in plan.stores:
            if slot not in effects:
                after = plan.stores[slot].after
                i = next(i for i, b in enumerate(final.bindings) if b.root == after.root)
                return _problem("INVALID", f"wrong final.bindings[{i}].version")
            continue
        lock = plan.locks[slot]
        i = next(i for i, r in enumerate(initial.resources) if r.resource == lock.resource)
        if slot not in effects:
            field_name = f"grants[{i}]" if lock.grant else f"resources[{i}].state"
            return _problem("INVALID", f"wrong final.{field_name}", step.event if step else None)
        if lock.grant and final.grants[i].phase != "delivered":
            return _problem("INVALID", f"wrong final.grants[{i}].phase", final.grants[i].event)
    return None


def _fixed_links(plan: _Fixed, steps: _Steps, refs: _References,
                 grants: tuple[h.GrantState, ...]) -> tuple[_Edge, ...] | h.Result:
    """Keep the causal constraints between occupied endpoints across a
    gap. Only the graph's grants and the script's external waits can
    bridge actors. No absent step receives a read source or a candidate.
    """
    committed = {g.grant for g in grants}
    links = [(lock.release, slot) for slot, lock in plan.locks.items()
             if lock.release is not None and lock.grant in committed]
    slots = _ROWS[plan.fixture.name].script.keys() | plan.locks.keys()
    absent = slots - steps.keys()
    if not absent:
        # _edges emits the direct external and PO edges itself.
        return tuple(_Edge("handoff", steps[a].event, steps[b].event) for a, b in links)

    for slot, (kind, targets) in plan.dependencies.items():
        if kind != "external":
            continue
        if slot in steps:
            source = refs.owners[steps[slot].dependencies[0].event]
        else:
            # A0 requires B1. For a missing B1 the C0 alternative is
            # forced: A1 would close B1 -> A0 -> A1 -> B1.
            source = targets[0]
        links.append((source, slot))
    # Close on script positions first, before dropping missing endpoints.
    before = {slot: set[_Slot]() for slot in slots}
    for actor, po in slots:
        if po:
            before[actor, po].add((actor, po - 1))
    for a, b in links:
        before[b].add(a)
    for via in slots:
        for ancestors in before.values():
            if via in ancestors:
                ancestors.update(before[via])
    label = "handoff" if plan.locks else "external"
    bridges = []
    for dest in sorted(slots - absent):
        target = steps[dest]
        gaps = before[dest] & absent
        for gap in gaps:
            if gap in plan.stores:
                after = plan.stores[gap].after
                for read in target.reads:
                    if (read.root == after.root and read.key == after.key
                            and read.version.value < after.version.value):
                        return _problem("INVALID", f"HB reversal R{_number(read.root.value)}", target.event)
        for origin in before[dest] - absent:
            source_step = steps[origin]
            between = {g for g in gaps if origin in before[g]}
            if between:
                # Across PO the preceding call must have returned by
                # the next invocation. Across actors effects may tie.
                lower = source_step.start
                if any(g[0] == origin[0] for g in between):
                    if source_step.end is None:
                        return _problem("INVALID", f"successor of open {source_step.operation}", target.event)
                    lower = source_step.end
                upper = target.start if any(g[0] == dest[0] for g in between) else target.end
                if upper is not None and lower > upper:
                    kind = "acquire" if plan.locks else "external"
                    return _problem("INVALID", f"wrong {kind} interval", target.event)
            if origin[0] != dest[0] or origin[1] >= dest[1]:
                bridges.append(_Edge(label, source_step.event, target.event))
    return tuple(bridges)


def _fixed_orders(history: h.History, steps: _Steps, plan: _Fixed,
                  script: _Script) -> tuple[_Candidate, ...] | h.Result:
    hold = None
    for field in fields(h.Fixture):
        if not h._same(getattr(history.fixture, field.name), getattr(plan.fixture, field.name)):
            hold = _problem("HELD", f"unclassified fixture.{field.name}")
            break
    refs = _References(steps)
    response = None
    transitions = []
    for slot in (*script, *plan.locks):
        lock = plan.locks.get(slot)
        if lock:
            operation = "acquire" if lock.grant else "release"
        else:
            operation = "read" if script[slot][1] is None else "store"
        if slot not in steps:
            hold = _problem("HELD", f"missing events for {operation} G{slot[0]} po {slot[1]}")
            continue
        step = steps[slot]
        event = step.event
        if step.operation != operation:
            return _problem("INVALID", f"wrong {operation} operation", event)
        if step.end is None:
            response = _response(step)
        dep = plan.dependencies.get(slot)
        if dep is not None:
            kind, targets = dep
            if len(step.dependencies) != 1 or step.dependencies[0].kind != kind:
                return _problem("INVALID", f"wrong {operation} dependencies", event)
            if not any(refs.agrees(target, step.dependencies[0].event) for target in targets):
                return _problem("INVALID", f"wrong {operation} dependencies[0].event", event)
        elif step.dependencies:
            return _problem("INVALID", f"unexpected {operation} dependencies", event)
        for name in ("callback", "wait", "outcome", "error", "ownership", "cleanup", "completion"):
            if getattr(step, name) not in (None, ()):
                return _problem("INVALID", f"wrong {operation} {name}", event)
        if step.end is not None and step.phase != "return":
            return _problem("INVALID", f"wrong {operation} phase", event)
        if step.resource != (lock.resource if lock else None):
            return _problem("INVALID", f"wrong {operation} resource", event)
        waiting = (lock and lock.grant and step.end is None and step.grant is None
                   and step.cause is None and step.result is None)
        if not waiting and step.grant != (lock.grant if lock else None):
            return _problem("INVALID", f"wrong {operation} grant", event)
        if lock and lock.release and not waiting:
            if not refs.agrees(lock.release, step.cause):
                return _problem("INVALID", "wrong acquire cause", event)
            if lock.release in steps:
                release = steps[lock.release]
                if step.end is not None and release.start > step.end:
                    return _problem("INVALID", "wrong acquire interval", event)
        elif step.cause is not None:
            return _problem("INVALID", f"wrong {operation} cause", event)
        if lock:
            for name in ("roots", "arguments", "reads", "writes"):
                if getattr(step, name):
                    return _problem("INVALID", f"wrong {operation} {name}", event)
            unanswered = step.end is None and step.phase == "pending" and step.result is None
            if not unanswered and step.result is not (True if lock.grant else None):
                return _problem("INVALID", f"wrong {operation} result", event)
            transitions.append(step)
            continue
        key, value = script[slot]
        root = next(b.root for b in plan.fixture.initial.bindings if b.key == key)
        if problem := _plain(step, root, key, value):
            return problem if problem.verdict == "INVALID" else _problem(
                "INVALID", f"wrong {operation} {problem.reason.removeprefix('unclassified ')}", event)
        if slot in plan.stores and step.writes and step.writes != (plan.stores[slot],):
            return _problem("INVALID", "wrong store writes", event)
        if history.fixture.name == "conditional" and step.reads and step.reads[0].value != 1:
            return _problem("INVALID", "wrong conditional branch", event)

    if failure := _fixed_final(history, plan, steps, refs):
        return failure
    extra_writes = False
    for slot, step in steps.items():
        if slot not in script and slot not in plan.locks:
            extra_writes |= bool(step.writes)
            hold = _unclassified(step)
    if extra_writes and (failure := _preimages(history, script)):
        return failure
    if not history.complete:
        hold = hold or _problem("HELD", "missing complete execution")
    for name in ("polls", "cuts"):
        if getattr(history, name):
            hold = hold or _problem("HELD", f"unclassified {name}")
    accesses = [steps[k] for k in script if k in steps]
    handoffs = _fixed_links(plan, steps, refs, history.final.grants)
    if isinstance(handoffs, h.Result):
        return handoffs
    if not h._same(history.fixture.initial, plan.fixture.initial):
        if failure := _preimages(history, script):
            return failure
        # An unknown starting image precludes full root replay. The
        # occupied steps can still exhibit a cycle or reverse a handoff.
        occupied = tuple(accesses + transitions)
        edges = _edges(occupied, history.fixture.initial.aliases, handoffs)
        causal = _check_causality(occupied, edges, [])
        if isinstance(causal, h.Result):
            return causal
        return response or _problem("HELD", "unclassified fixture.initial")
    missing = {w.after.root for slot, w in plan.stores.items() if slot not in steps}
    return _project(history, accesses, missing, response or hold, tuple(transitions), handoffs)


def _causal_orders(history: h.History) -> tuple[_Candidate, ...] | h.Result:
    failure = _depth(history) or _sources(history)
    if failure:
        return failure
    fixture = history.fixture
    row = _ROWS.get(fixture.name)
    plan = _FIXED.get(fixture.name)
    slots: Collection[_Slot] | None = row.script if row else None
    if row and plan:
        slots = row.script.keys() | plan.locks.keys()
    steps = _occupied(history, slots)
    if isinstance(steps, h.Result):
        return steps
    if failure := _boundary(history):
        return failure
    if row is None:
        pending = next((_response(s) for s in history.events if s.end is None), None)
        return _preimages(history) or pending or _problem("HELD", "unclassified fixture.name")
    script = row.script
    if plan:
        return _fixed_orders(history, steps, plan, script)
    graph = fixture.initial
    hold = None
    if graph.live != row.actors:
        hold = _problem("HELD", "unclassified fixture.initial.live")
    roots: dict[str, h.Root] = {}
    for key, binding in zip(row.keys, graph.bindings, strict=False):
        if (binding.key != key or type(binding.value) is not int or binding.value != 0
                or binding.version.value != 0):
            break
        roots[key] = binding.root
    if len(roots) != len(row.keys) or len(roots) != len(graph.bindings):
        return _preimages(history) or _problem("HELD", "unclassified fixture.initial.bindings")
    if fixture.name == "C3":
        paths = {(a.root, name) for a in graph.aliases for name in a.names}
        if (roots["x"], "left") not in paths or (roots["y"], "right") not in paths:
            hold = _problem("HELD", "unclassified fixture.initial.aliases")
    elif graph.aliases:
        hold = _problem("HELD", "unclassified fixture.initial.aliases")
    for field in ("aliases", "live"):
        if getattr(history.final, field) != getattr(graph, field):
            return _problem("INVALID", f"changed final {field}")
    if len(history.final.bindings) != len(roots):
        return _problem("INVALID", "wrong final binding locations")
    for key, binding in zip(row.keys, history.final.bindings, strict=True):
        if binding.key != key or binding.root != roots[key]:
            return _problem("INVALID", "wrong final binding locations")

    accesses = []
    missing_stores: set[h.Root] = set()
    extra_writes = False
    for slot, (key, value) in script.items():
        if slot not in steps:
            operation = "read" if value is None else "store"
            hold = _problem("HELD", f"missing events for {operation} G{slot[0]} po {slot[1]}")
            if value is not None:
                missing_stores.add(roots[key])
    for slot, step in steps.items():
        if slot not in script:
            hold = _unclassified(step)
            extra_writes |= bool(step.writes)
            continue
        if step.end is None:
            hold = _response(step)
        key, value = script[slot]
        problem = _plain(step, roots[key], key, value)
        if problem is None:
            accesses.append(step)
        elif problem.verdict == "INVALID":
            return problem
        else:
            hold = problem
            extra_writes |= bool(step.writes)
            if value is not None:
                missing_stores.add(roots[key])
    if (missing_stores or extra_writes) and (failure := _preimages(history, script)):
        return failure
    return _project(history, accesses, missing_stores, hold or _scope(history, row))


def _check(history: h.History) -> h.Result:
    candidates = _causal_orders(history)
    if isinstance(candidates, h.Result):
        return candidates
    projections = []
    for root, order in candidates[0].roots:
        events = " < ".join(f"E{_number(event.value)}" for event in order)
        projections.append(f"R{_number(root.value)} (init < {events})")
    return h.Result("VALID", "root projections " + ", ".join(projections), history=history)


def accepts_order(record: h.History | h.Result) -> h.Result:
    """Check root projections and causality, with no global visibility or admission verdict.

    Takes frozen typed records from constructors or the decoder, never raw
    mappings. A missing source has no typed Read, so preserve the decoder's
    Result in that case. Only the closed model scripts above can discharge
    its unclassified-fixture hold.
    """
    if isinstance(record, h.Result):
        if record.verdict == "INVALID":
            return record
        if record.history is None:
            return record if record.verdict == "HELD" else _problem("HELD", "missing history")
        if (record.verdict == "HELD"
                and record.reason != f"unclassified fixture {record.history.fixture.name}"):
            checked = _check(record.history)
            return checked if checked.verdict == "INVALID" else record
        record = record.history
    return _check(record)
