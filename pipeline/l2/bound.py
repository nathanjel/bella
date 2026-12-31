"""Definite assignment of fast locals, after lifetimes (docs/l2.md section 5).

An edge carries the names bound on every path to it. Absence of an edge means no path, distinct from
an edge with no names. A moving load consumes its binding even before the following Delete.
A named handler ends with an implicit Store and Delete. Unpack fills temporaries, followed by separate Stores. A comprehension has
its own code. A generator keeps its slots across a yield, which like any statement can raise.

A handler can see the state at any point in the protected body, including before its first statement.
Keep incoming bindings never deleted there, excluding hidden slots the region unwinds.
The same rule gives the state for all copies of a finally together. Where it falls through, retain each exit's own unaffected bindings as well.
"""
from __future__ import annotations

from dataclasses import dataclass

from pipeline.host import __builtins__ as __builtins__, replace
from pipeline.l2 import grammar as G
from pipeline.l2.resolve import moved_on_use
from pipeline.l2.views import lists
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register

type Names = frozenset[str]
type Body = tuple[G.Stmt, ...]
# None for fallthrough, otherwise the transfer to the innermost loop. A return or raise has no
# continuation of its own here. The conservative entry to a finally already includes those paths.
type Edges = dict[type[G.Stmt] | None, Names]


def _join(edges: Edges, other: Edges) -> None:
    for dest, names in other.items():
        edges[dest] = edges.get(dest, names) & names


@dataclass(frozen=True)
class _Slots:
    fast: Names
    hidden: Names


def _losses(body: Body, hidden: Names) -> set[str]:
    """What can disappear on any path, including an exception leaving this region.
    Even a Store past the raising statement puts its slot on the unwind list."""
    gone: set[str] = set()
    for block in lists(body):
        for s in block:
            if isinstance(s, G.Delete) and s.ref.kind == "local":
                gone.add(s.ref.id)
            elif isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load) and moved_on_use(s.op.ref.id, hidden):
                gone.add(s.op.ref.id)
            elif isinstance(s, G.Store) and s.ref.id in hidden:
                gone.add(s.ref.id)
            elif isinstance(s, G.Try):
                gone.update(h.name.id for h in s.handlers if h.name and h.name.kind == "local")
    return gone


def _try(s: G.Try, entry: Names, slots: _Slots) -> tuple[G.Try, Edges]:
    body, paths = _block(s.body, entry, slots)
    otherwise, normal = _block(s.orelse, paths.pop(None, None), slots)
    _join(paths, normal)
    handlers = []
    unmatched: Names | None = entry - _losses(s.body, slots.hidden)
    for h in s.handlers:
        test, tested = _block(h.match, unmatched, slots)
        unmatched = tested.pop(None, None)
        _join(paths, tested)
        # A failed match continues after the evaluation of the type, before the name is bound.
        name = {h.name.id} if h.name and h.name.kind == "local" else set()
        handled, exits = _block(h.body, None if unmatched is None else unmatched | name, slots)
        _join(paths, {dest: names - name for dest, names in exits.items()})
        handlers.append(replace(h, match=test, body=handled))

    final = s.finalbody
    if final:
        before = entry - _losses((replace(s, finalbody=()),), slots.hidden)
        final, exits = _block(final, before, slots)
        after = exits.pop(None, None)
        if after is not None:
            gone = _losses(s.finalbody, slots.hidden)
            _join(exits, {dest: (names - gone) | after for dest, names in paths.items()})
        paths = exits
    return replace(s, body=body, orelse=otherwise, handlers=tuple(handlers), finalbody=final), paths


def _loop(s: G.Loop, entry: Names, slots: _Slots) -> tuple[G.Loop, Edges]:
    head = entry
    while True:
        body, turns = _block(s.body, head, slots)
        again = head & turns.get(None, head) & turns.get(G.Continue, head)
        if again == head:
            break
        head = again                         # discard all marks made with the stronger assumption
    otherwise, paths = _block(s.orelse, turns.get(G.EndLoop), slots)
    if G.Break in turns:
        _join(paths, {None: turns[G.Break]})
    return replace(s, body=body, orelse=otherwise), paths


def _block(body: Body, entry: Names | None, slots: _Slots) -> tuple[Body, Edges]:
    if entry is None:
        return body, {}
    out = list(body)
    paths: Edges = {None: entry}
    for i, s in enumerate(body):
        if None not in paths:
            break
        here = paths[None]
        match s:
            case G.Let(_, G.Load(r) as op) | G.Do(G.Load(r) as op):
                if r.kind == "local" and r.id in slots.fast and r.id in here:
                    out[i] = replace(s, op=replace(op, bound=True))
                    if moved_on_use(r.id, slots.hidden):
                        paths[None] = here - {r.id}
            case G.Let(_, (G.MakeFunction() | G.CallInlined()) as nested) | G.Do((G.MakeFunction() | G.CallInlined()) as nested):
                out[i] = replace(s, op=replace(nested, code=bound_code(nested.code)))
            case G.Store(r, G.Const(None)) if r.kind == "local" and r.id in slots.hidden:
                # The frontend pops stack values this way. A literal None from the
                # program itself can look identical, so leave those reads checked too.
                paths[None] = here - {r.id}
            case G.Store(r) if r.kind == "local":
                paths[None] = here | {r.id}
            case G.Delete(r) if r.kind == "local":
                paths[None] = here - {r.id}
            case G.If() | G.IfEnd():
                yes, left = _block(s.body, here, slots)
                no, right = _block(s.orelse, here, slots)
                out[i] = replace(s, body=yes, orelse=no)
                del paths[None]
                _join(paths, left)
                _join(paths, right)
            case G.Loop() | G.Try():
                out[i], exits = _loop(s, here, slots) if isinstance(s, G.Loop) else _try(s, here, slots)
                del paths[None]
                _join(paths, exits)
            case G.Break() | G.Continue() | G.EndLoop():
                del paths[None]
                _join(paths, {type(s): here})
            case G.Return() | G.Raise():
                del paths[None]
    return tuple(out), paths


def bound_code(code: G.Code) -> G.Code:
    names = dict(code.meta).get("hidden")
    hidden = names if isinstance(names, frozenset) else frozenset()
    fast = frozenset(code.varnames).difference(code.cellvars, code.freevars)
    if code.kind in ("module", "classbody"):
        fast &= hidden
    elif G.resumes(code.kind) and code.kind != "generator":
        fast = frozenset()
    slots = _Slots(fast, hidden)
    body, _ = _block(code.body, frozenset(p.name for p in code.params), slots)
    return replace(code, body=body)


@register(PassSpec(
    name="bound", source=Level.L2, target=Level.L2,
    requires=frozenset({Fact.NAMES_RESOLVED, Fact.ANF, Fact.LIFETIMES_EXPLICIT}),
    produces=frozenset({Fact.BOUND_MARKED}),
    obligations=(
        Obligation("wf", "wf2 independently follows marked reads back to their definitions on every path"),
        Obligation("fact_sound", "each Load.bound reads an assigned fast local, checked dynamically by eval2"),
        Obligation("semantics", "compiled programs with BELLA_BOUND on and off agree with CPython including unbound reads"),
        Obligation("terminates", "structural recursion with loop heads strictly losing names on each revisit"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_bound.py", "pipeline/tests/test_bound_hidden.py", "conformance/cases/C-9-27"),
))
def bound(m: G.Module) -> G.Module:
    return replace(m, code=bound_code(m.code))
