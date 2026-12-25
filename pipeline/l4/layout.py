"""L2 to L4, the locations a boxed body uses (Question 111, step 1).

Paths are field names and tuple indices from the code. Object identities are only an
index for the later planning passes, never an origin. Physical names are integers for tN, strings
for frame variables (before C++ escaping), None for the pending return. Lists of
declarations run bottom to top, lists of drops run first to last.
"""
from __future__ import annotations

import dataclasses
import os
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from itertools import product

from pipeline.l2 import grammar as G
from pipeline.l2 import wf as _wf2
from pipeline.l2.resolve import moved_on_use
from pipeline.l2.views import lists as _view_lists
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register

type Path = tuple[str | int, ...]
type Body = tuple[G.Stmt, ...]
type Drops = tuple[int | str, ...]


class Phase(Enum):
    BEFORE = "before effect"
    HANDOVER = "after handover"
    SUCCESS = "after success"
    UNWIND = "on unwinding"


@dataclass(frozen=True)
class Origin:
    path: Path
    phase: Phase
    operand: int | None                         # ordinal among the source operands, including constants
    exceptional: tuple[bool, ...]               # one per enclosing finally, outermost first


@dataclass(frozen=True)
class Step:
    """wf2's logical temporaries. At failure the destination is still empty. Unwind is in drop
    order, omitting views and bools. The enclosing scopes say how far the unwind goes."""
    before: frozenset[int]
    handed: frozenset[int]
    success: frozenset[int] | None             # no fallthrough at a jump
    unwind: tuple[int, ...]

    @property
    def handover(self) -> frozenset[int]:
        return self.before - self.handed


@dataclass(frozen=True)
class Scope:
    temps: frozenset[int]                     # logical definitions, including views and machine bools
    refs: tuple[int, ...]                      # physical, reversed on normal and exceptional scope exit
    bools: tuple[int, ...]
    hidden: tuple[str, ...]                    # on exception, after the Refs
    persistent: bool                           # in the generator rather than on the C++ stack
    clears: Drops                              # explicit generator row, including nested yielding blocks


@dataclass(frozen=True)
class Loop:
    holds: tuple[G.Temp, ...]                  # on break, exhaustion and return, never on continue
    unwind: Drops                              # explicit cleanup before rethrow, empty for ordinary RAII
    folded: bool                               # folded into a generator row


@dataclass(frozen=True)
class NativeTry:
    to_handlers: tuple[str, ...]              # the body alone, before the first match
    to_finally: tuple[str, ...]               # everything inside the outer catch
    before_delete: tuple[tuple[str, ...], ...]  # per handler, before clearing a user name


@dataclass(frozen=True)
class Layout:
    code_path: Path
    barriers: frozenset[int]                   # from typed selection, top-level statement indices
    slots: dict[int, int]
    views: dict[int, str]
    truths: frozenset[int]
    bound: frozenset[Path]
    moves: dict[Path, tuple[int, ...]]          # call operand positions, -1 for the callable
    frame: tuple[str, ...]
    stack: tuple[str, ...]                     # synthetic guard, newest first
    pending: bool
    generator: tuple[str | int | None, ...]    # physical indices, traversed backwards by clear_frame
    escape: tuple[int, ...]                    # uncaught generator error, before stack
    scopes: dict[Path, Scope]
    loops: dict[Path, Loop]
    native: dict[Path, NativeTry]
    finals: dict[Path, Drops]                  # generator exception leaving try for finally
    handlers: dict[Path, Drops]                # generator exception leaving handler chain
    steps: dict[Path, Step]
    index: dict[int, Path]

    @property
    def entry_only(self) -> bool:
        return self.barriers <= {0}

    def origins(self, path: Path, phase: Phase, operand: int | None = None) -> tuple[Origin, ...]:
        """Expand copies on demand. A child code object has its own body even when made in a finally."""
        return tuple(Origin(self.code_path + path, phase, operand, copies)
                     for copies in product((False, True), repeat=path.count("finalbody")))

    def occurrences(self, code: G.Code, phase: Phase) -> Iterator[tuple[Origin, G.Stmt | G.Atom]]:
        """Enumerate even the text wf2 never reaches (a loop else with no EndLoop).
        Operand ordinals follow L2 field order, including repeated uses of the same atom.
        A handler consumes its match result outside the statement that defines it.
        """
        for path, body, _ in blocks(code.body):
            for i, s in enumerate(body):
                here = (*path, i)
                for origin in self.origins(here, phase):
                    yield origin, s
                for j, a in enumerate(_inputs(s)):
                    for origin in self.origins(here, phase, j):
                        yield origin, a
                if isinstance(s, G.Try):
                    for j, h in enumerate(s.handlers):
                        if h.type is not None:
                            for origin in self.origins((*here, "handlers", j, "type"), phase, 0):
                                yield origin, h.type

    def scope(self, body: Body) -> Scope:
        return self.scopes[self.index[id(body)]] if body else Scope(frozenset(), (), (), (), False, ())


def _inputs(s: G.Stmt) -> tuple[G.Atom, ...]:
    match s:
        case G.Let(_, op) | G.Do(op):
            return tuple(_wf2._operands(op))
        case G.Store(_, a) | G.Unpack(_, a) | G.Return(a) | G.Release(a) | G.If(a) | G.IfEnd(a):
            return (a,)
        case G.Raise(exc, cause):
            return tuple(x for x in (exc, cause) if x is not None)
        case G.Loop(_, holds):
            return holds
    return ()


def blocks(body: Body, path: Path = ("body",), scoped: bool = True) -> Iterator[tuple[Path, Body, bool]]:
    yield path, body, scoped
    for i, s in enumerate(body):
        if isinstance(s, (G.If, G.IfEnd, G.Loop, G.Try)):
            yield from blocks(s.body, (*path, i, "body"), isinstance(s, G.Try))
            if isinstance(s, G.Try):
                for j, h in enumerate(s.handlers):
                    yield from blocks(h.match, (*path, i, "handlers", j, "match"))
                    yield from blocks(h.body, (*path, i, "handlers", j, "body"))
            yield from blocks(s.orelse, (*path, i, "orelse"), isinstance(s, G.Try))
            if isinstance(s, G.Try):
                yield from blocks(s.finalbody, (*path, i, "finalbody"))


@register(PassSpec(
    name="layout", source=Level.L2, target=Level.L4,
    requires=frozenset({Fact.NAMES_RESOLVED, Fact.ANF, Fact.LIFETIMES_EXPLICIT}),
    produces=frozenset({Fact.LAYOUT}),
    obligations=(
        Obligation("wf", "Every operand has its location in scope, with a unique slot for each live owner."),
        Obligation("semantics", "Preserve L2 transfers and drop order on success, unwinding, yield and await."),
        Obligation("fact_sound", "Use only wf2-checked marks and never borrow across a boxed resume."),
        Obligation("terminates", "Finite tree walks, decreasing sets of unplaced slots and candidate truths."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("validation/tests/test_async_passes.py", "validation/tests/test_layout_plan.py", "refmodel/tests/test_layout.py", "pipeline/tests/test_temp_slots.py",
              "pipeline/tests/test_generator_close_order.py", "pipeline/tests/test_loop_edge.py",
              "pipeline/tests/test_try_parts_hidden.py", "make slice"),
))
def layout_pass(code: G.Code) -> Layout:
    """The registry has no unit context or typed resumes."""
    return layout(code)


def layout(code: G.Code, barriers: frozenset[int] = frozenset(), *,
           code_path: Path = ()) -> Layout:
    walk = _LiveAtDefs(code)
    walk.code(code)
    gen = G.resumes(code.kind)
    slots = {} if gen or walk.errors else _temp_slots(code, walk.at.get(id(code), {}))
    reuse = bool(slots)
    views = _views(code, set(barriers))
    truths = _truths(code, set(barriers))
    omitted = views.keys() | truths
    hidden = _hidden(code)
    frame = tuple(_frame_locals(code))
    arguments = {p.name for p in code.params if not gen or moved_on_use(p.name, hidden)}
    stack = tuple(sorted((_synthetic_stored(code.body, hidden) | arguments) & hidden, key=_creation, reverse=True))
    pending = _returns_through_finally(code.body)
    scopes: dict[Path, Scope] = {}
    loops: dict[Path, Loop] = {}
    native: dict[Path, NativeTry] = {}
    finals: dict[Path, Drops] = {}
    handlers: dict[Path, Drops] = {}
    steps: dict[Path, Step] = {}
    index: dict[int, Path] = {}
    bound: set[Path] = set()
    moves: dict[Path, tuple[int, ...]] = {}
    persistent: set[int] = set()

    def synthetic(body: Body) -> tuple[str, ...]:
        return tuple(sorted(_synthetic_stored(body, hidden), key=_creation, reverse=True)) if hidden else ()

    def refs(body: Body) -> tuple[int, ...]:
        return tuple(sorted({slots[n] for n in _assigned(body) - omitted}))

    def clears(body: Body) -> Drops:
        temps = _all_assigned(body)
        persistent.update(temps)
        return (*sorted(temps, reverse=True), *synthetic(body))

    for path, body, scoped in blocks(code.body):
        if body:
            index[id(body)] = path
        if scoped:
            temps = frozenset(_assigned(body))
            if not reuse:
                slots.update((n, n) for n in temps)
            numbers = tuple(sorted({slots[n] for n in temps - omitted}))
            saved = gen and (_yields(body) or (path[-1] == "match" and path[:-3] in handlers))
            if saved:
                persistent.update(numbers)
            bools = tuple(sorted({slots[n] for n in temps & truths}))
            scopes[path] = Scope(temps, numbers, bools, synthetic(body), saved, clears(body) if gen else ())
        for i, s in enumerate(body):
            here = (*path, i)
            if isinstance(s, (G.Let, G.Do)):
                index[id(s.op)] = here
                if isinstance(s.op, (G.MakeFunction, G.CallInlined)):
                    index[id(s.op.code)] = here
                if isinstance(s.op, G.Load) and s.op.bound:
                    bound.add(here)
                if isinstance(s.op, (G.Call, G.CallEx)):
                    moves[here] = s.op.moved
            if (id(body), i) in walk.states:
                before, handed, success = walk.states[id(body), i]
                unwind = tuple(sorted(before - handed - omitted, key=slots.__getitem__, reverse=True))
                steps[here] = Step(before, handed, success, unwind)
            if isinstance(s, G.Loop):
                index[id(s)] = here
                names = synthetic(s.body) if s.holds else ()
                folded = bool(names) and gen and _yields(s.body)
                drops: Drops = ()
                if names:
                    drops = clears(s.body) if folded else (*reversed(refs(s.body)), *names)
                    drops += tuple(slots[h.n] for h in s.holds)
                loops[here] = Loop(s.holds, drops, folded)
            if isinstance(s, G.Try):
                index[id(s)] = here
                # The catch that runs finally encloses the handlers (their tests too) and else.
                # Do one newest-first walk over the union, excluding the finally itself.
                covered = s.body + tuple(st for h in s.handlers for st in (*h.match, *h.body)) + s.orelse if s.finalbody else ()
                if not (gen and _yields((s,))):
                    # A program can rebind an except-as name. The private name in the expansion
                    # of with still holds the handled exception, so deleting it cannot end a value.
                    cleanup = tuple(synthetic(h.body) if h.name and h.name.id not in hidden else () for h in s.handlers)
                    native[here] = NativeTry(synthetic(s.body) if s.handlers else (), synthetic(covered), cleanup)
                    continue
                if s.finalbody:
                    finals[here] = clears(covered)
                if s.handlers:
                    matching = {n for h in s.handlers for n in _assigned(h.match)}
                    handlers[here] = (*sorted(matching, reverse=True), *clears(tuple(st for h in s.handlers for st in h.body)))
    order = _generator(code, frame, pending, persistent, hidden) if gen else ()
    return Layout(code_path, barriers, slots, views, truths, frozenset(bound), moves, frame, stack, pending, order,
                  tuple(sorted(persistent, reverse=True)), scopes, loops, native, finals, handlers, steps, index)


def _generator(code: G.Code, frame: tuple[str, ...], pending: bool, persistent: set[int],
               hidden: frozenset[str]) -> tuple[str | int | None, ...]:
    """clear_frame walks backwards. A statement can suspend with the enclosing loops' holds and synthetic
    variables below its expression temporaries. Enter those holds in nesting order, each synthetic at its
    first store (later stores include its cleanup). Siblings never have live holds together. D-10 forbids a
    return inside a finally, so no loop in a finally can enclose a new pending return: all such blocks fit
    above the one ret slot. The two copies of a finally use the same slots."""
    stack: dict[str | int, bool] = {}

    def walk(body: tuple[G.Stmt, ...], final: bool) -> None:
        for s in body:
            if isinstance(s, G.Store) and s.ref.id in hidden:
                stack.setdefault(s.ref.id, final)
            elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
                if isinstance(s, G.Loop):
                    for h in s.holds:
                        if h.n in persistent:
                            stack[h.n] = final
                walk(s.body, final)
                walk(s.orelse, final)
            elif isinstance(s, G.Try):
                walk(s.body, final)
                for handler in s.handlers:
                    walk(handler.match, final)
                    walk(handler.body, final)
                walk(s.orelse, final)
                walk(s.finalbody, True)

    walk(code.body, False)
    order: list[str | int | None] = [n for n in frame if n not in stack]
    order.extend(name for name, final in stack.items() if not final)
    if pending:
        order.append(None)
    order.extend(name for name, final in stack.items() if final)
    order.extend(n for n in sorted(persistent) if n not in stack)
    return tuple(order)


def _yields(body: tuple[G.Stmt, ...]) -> bool:
    """These statements suspend the generator somewhere, a function they make being another's."""
    for s in body:
        match s:
            case G.Let(_, G.Yield() | G.YieldFrom() | G.Await()) | G.Do(G.Yield() | G.YieldFrom() | G.Await()):
                return True
            case G.If() | G.IfEnd() | G.Loop():
                if _yields(s.body) or _yields(s.orelse):
                    return True
            case G.Try():
                if _yields(s.body) or _yields(s.orelse) or _yields(s.finalbody):
                    return True
                if any(_yields(h.match) or _yields(h.body) for h in s.handlers):
                    return True
    return False


def _all_assigned(body: tuple[G.Stmt, ...]) -> set[int]:
    """The temporaries these statements assign that live in a generator's slots, a region that does not yield being its
    own (its temporaries are on the C++ stack, and unwinding drops them)."""
    if not _yields(body):
        return set()
    out = _assigned(body)
    for s in body:
        if isinstance(s, (G.If, G.IfEnd, G.Loop)):
            out |= _all_assigned(s.body) | _all_assigned(s.orelse)
        elif isinstance(s, G.Try):
            out |= _all_assigned(s.body) | _all_assigned(s.orelse) | _all_assigned(s.finalbody)
            for h in s.handlers:
                out |= _all_assigned(h.match) | _all_assigned(h.body)
    return out


def _assigned(body: tuple[G.Stmt, ...]) -> set[int]:
    """The temporaries a region assigns, nested regions excluded (a try body, a handler and a
    finally block own theirs); if-branches and loops belong to the region."""
    out: set[int] = set()
    for s in body:
        if isinstance(s, G.Let):
            out.add(s.t.n)
        elif isinstance(s, G.Unpack):
            out.update(t.n for t in s.targets)
        if isinstance(s, (G.If, G.IfEnd, G.Loop)):
            out |= _assigned(s.body) | _assigned(s.orelse)
    return out


def _views(code: G.Code, barriers: set[int]) -> dict[int, str]:
    """Each temporary the pass `views` marked (`Load.view`, pipeline/l2/views.py; wf2 checked), with its local: written as
    the local itself where it is used. A mark is a leave, not a duty, and two kinds are written as loads that count: one
    in a code that is no function's or lambda's (a generator's temporaries are the generator's slots; the pass marks none
    there), and one whose span a label of the boxed body stands in (`barriers`: the statements of the body a typed body
    resumes at, and where a loop region stands, resumes and ends), since a jump to that label has not passed the load's
    test."""
    if code.kind not in ("function", "lambda"):
        return {}
    found: dict[int, str] = {}
    for body in _view_lists(code.body):
        top = body is code.body
        for i, s in enumerate(body):
            if isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.view:
                end = next((j for j in range(i + 1, len(body)) if isinstance(r := body[j], G.Release) and r.t.n == s.t.n), len(body))
                if not (top and any(i < p <= end for p in barriers)):
                    found[s.t.n] = s.op.ref.id
    return found


def truths_on() -> bool:
    """Whether a build holds a truth that only decides branches in a machine bool (`_truths`). `BELLA_TRUTHS=off` writes
    every truth as the bool object, as before: a program built both ways prints the same. Internal, as BELLA_VIEWS is."""
    value = os.environ.get("BELLA_TRUTHS") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_TRUTHS is {value!r}: it is on or off")
    return value == "on"


def _truths(code: G.Code, barriers: set[int]) -> frozenset[int]:
    """The temporaries of `code` that are a truth and nothing else, each held in a machine bool: every assignment of one is
    a truth asked (`Truth`), a `not` (`Not`) or a copy of another such temporary (`Copy`: the operand that decided an `and`
    or `or` of a condition), and every use is an `If`'s test, a `Truth` or `Not` operand, such a copy's source, or its
    release. Such a temporary holds True or False and only branches read it: the bool object's truth is itself and runs
    nothing, and letting go of it lets go of nothing. None in a generator (its temporaries are the generator's slots), and
    none whose span a label of the boxed body stands in (`barriers`, as for `_views`): a jump to that label would not have
    passed its assignment."""
    if G.resumes(code.kind) or not truths_on():
        return frozenset()
    made: set[int] = set()
    spoiled: set[int] = set()                    # assigned or used as an object
    copies: list[tuple[int, int]] = []           # (the copy, its source)
    where: dict[int, list[int]] = {}             # the statements of the body, by index, in which each temporary stands

    def objects(x: object) -> None:
        if isinstance(x, G.Temp):
            spoiled.add(x.n)
        elif isinstance(x, tuple):
            for y in x:
                objects(y)
        elif dataclasses.is_dataclass(x) and not isinstance(x, (type, G.Code)):
            for f in dataclasses.fields(x):
                objects(getattr(x, f.name))

    def walk(body: tuple[G.Stmt, ...], top: int | None) -> None:
        for i, s in enumerate(body):
            at = i if top is None else top
            mentioned: list[int] = []
            match s:
                case G.Let(t, G.Truth(a)) | G.Let(t, G.Not(a)):
                    made.add(t.n)
                    mentioned = [t.n] + ([a.n] if isinstance(a, G.Temp) else [])
                case G.Let(t, G.Copy(a)) if isinstance(a, G.Temp):
                    made.add(t.n)
                    copies.append((t.n, a.n))
                    mentioned = [t.n, a.n]
                case G.Release(t, _):
                    mentioned = [t.n]
                case G.If(test, inner, orelse):
                    mentioned = [test.n]
                    walk(inner, at)
                    walk(orelse, at)
                case G.IfEnd(t, inner, orelse):
                    spoiled.add(t.n)
                    walk(inner, at)
                    walk(orelse, at)
                case G.Loop(inner, holds, orelse):
                    objects(holds)
                    walk(inner, at)
                    walk(orelse, at)
                case G.Try(inner, handlers, orelse, finalbody):
                    for part in (inner, orelse, finalbody):
                        walk(part, at)
                    for h in handlers:
                        walk(h.match, at)
                        walk(h.body, at)
                        objects(h.type)
                case _:                          # a Let of anything else and every other statement: objects
                    objects(s)
            for n in mentioned:
                where.setdefault(n, []).append(at)

    walk(code.body, None)
    found = {n for n in made - spoiled if not any(min(where[n]) < p <= max(where[n]) for p in barriers)}
    while True:                                  # a copy is a truth where its source is one, and a source copied into an
        gone = ({c for c, a in copies if c in found and a not in found}       # object's temporary is an object too
                | {a for c, a in copies if a in found and c not in found})
        if not gone:
            return frozenset(found)
        found -= gone


class _LiveAtDefs(_wf2._Checker):
    """wf2's walk with its lifetimes, keeping what is live where each temporary is assigned: per code object, the
    temporaries live just before the assignment (an operation's operands among them, which it releases after). A
    temporary may be assigned in more than one place (a conditional expression's value, in each branch): what is live at
    any of them."""

    def __init__(self, only: G.Code | None = None) -> None:
        self.only = only
        self.states: dict[tuple[int, int], tuple[frozenset[int], frozenset[int], frozenset[int] | None]] = {}
        self.position = (0, 0)
        super().__init__(lifetimes=True)
        self.at: dict[int, dict[int, frozenset[int]]] = {}

    def code(self, code: G.Code) -> None:
        if self.only is None or self.only is code:
            super().code(code)

    def block(self, code: G.Code, body: Body, live: set[int], loops: list[_wf2._Loop]) -> set[int] | None:
        outer = self.position
        self.position = id(body), 0
        result = super().block(code, body, live, loops)
        self.position = outer
        return result

    def stmt(self, code: G.Code, s: G.Stmt, live: set[int], loops: list[_wf2._Loop]) -> set[int] | None:
        if self.only is None:
            return super().stmt(code, s, live, loops)
        before = frozenset(live)
        after = super().stmt(code, s, live, loops)
        # A call may already have taken its operands when it raises. Unpack and raise
        # still have their operands at failure. The destination is never live there.
        handed = frozenset[int]()
        if isinstance(s, (G.Let, G.Do, G.Store, G.Return)):
            handed = before - live

        b, i = self.position
        self.states[b, i] = before, handed, None if after is None else frozenset(after)
        self.position = b, i + 1
        return after

    def define(self, code: G.Code, live: set[int], t: G.Temp) -> None:
        seen = self.at.setdefault(id(code), {})
        seen[t.n] = seen.get(t.n, frozenset()) | live
        super().define(code, live, t)


class _NoReuse(Exception):
    """The live sets do not order a region's temporaries (wf2 would have refused the code): each keeps a slot of its own."""


def _temp_slots(code: G.Code, live_at: dict[int, frozenset[int]]) -> dict[int, int]:
    """Each temporary's slot, the number its C++ variable is named by (Question 70's cost item: a frame the size of its deepest
    expression, not of its length). A region (`_assigned`: a function's body, a try body, a handler's match and body, an
    `else` block, a `finally` block) declares its slots at its start, so unwinding destroys the later declared first; a
    temporary takes the slot after the highest one live where it is assigned, so that the temporaries live together are
    declared in the order they were made, and unwinding still lets go of the newest first. A slot is taken again only
    once whatever had it was released or consumed, which empties its Ref. A region inside another numbers its slots after
    those of the regions around it, so no name is hidden; regions side by side share their numbers, as the C++ compiler
    shares their storage."""
    slots: dict[int, int] = {}
    method_pairs = _method_pairs(code.body)
    reserved = _reserved_temps(code.body)

    def region(body: tuple[G.Stmt, ...], base: int) -> int:
        own = _assigned(body)
        before: dict[int, frozenset[int]] = {}
        for t in own:
            seen = live_at.get(t)
            if seen is None:                     # not walked: no ordering known
                raise _NoReuse
            before[t] = seen & own
        # a method load's function before its object, which is made first: the object takes the slot above the function's,
        # so unwinding lets go of it first, as CPython's method form does (RL-1208). The function's slot is free when its
        # load fills it (above every other temporary live there), and whatever is made while the two are live goes above both
        for m, o in method_pairs.items():
            if m in before and o in before[m]:
                before[m] = before[m] - {o}
                before[o] = before[o] | {m}
        # a chain's middle operand below the left operand of its comparison, which is made first (to-anf numbers the middle
        # one's temporary before it: RL-1297), so unwinding lets go of the left one first, as CPython does of the value above
        # (SWAP 2, COPY 2). It takes its slot above the older temporaries live where it is assigned and below the newer ones:
        # the left operand, and the operands of the operation that makes it, which are let go of as it is assigned and
        # stand above the left one already
        # An augmented store reserves the same lower slot for the result of InPlace, below
        # the owner and key. Its slot stays empty if evaluating the right operand raises.
        for m in reserved:
            if m in before:
                newer = {p for p in before[m] if p > m}
                before[m] = before[m] - newer
                for p in newer:
                    before[p] = before[p] | {m}
        # each after every temporary live where it is assigned (the lowest number first among those ready); a temporary
        # assigned in two branches may come after one made later than its number says
        local: dict[int, int] = {}
        waiting = set(own)
        while waiting:
            ready = [t for t in waiting if before[t] <= local.keys()]
            if not ready:                        # a cycle: wf2 would have refused it
                raise _NoReuse
            t = min(ready)
            local[t] = 1 + max((local[p] for p in before[t]), default=0)
            waiting.discard(t)
        count = max(local.values(), default=0)
        slots.update((t, base + s) for t, s in local.items())
        for s in _tries(body):
            inner = base + count
            for part in (s.body, s.orelse, s.finalbody):
                region(part, inner)
            for h in s.handlers:                 # a handler's body, and the next handler, are inside its match's block
                inner += region(h.match, inner)
                region(h.body, inner)
        return count

    try:
        region(code.body, 0)
    except _NoReuse:
        return {}
    return slots


def _method_pairs(body: object) -> dict[int, int]:
    """Each method load's temporary and its object's (L2's GetAttr.method), in a body and the blocks inside it; code objects
    inside are not entered, their temporaries being their own."""
    out: dict[int, int] = {}
    if isinstance(body, G.Code):
        return out
    if isinstance(body, G.Let) and isinstance(body.op, G.GetAttr) and body.op.method and isinstance(body.op.obj, G.Temp):
        out[body.t.n] = body.op.obj.n
    if isinstance(body, tuple):
        for x in body:
            out.update(_method_pairs(x))
    elif dataclasses.is_dataclass(body) and not isinstance(body, type):
        for f in dataclasses.fields(body):
            out.update(_method_pairs(getattr(body, f.name)))
    return out


def _reserved_temps(body: object) -> set[int]:
    """Temporaries numbered before operands made earlier. A chain reserves its middle
    operand before the left one, and an augmented attribute or item store its result
    before loading the target. Nested code objects have their own numbering."""
    out: set[int] = set()
    if isinstance(body, G.Code):
        return out
    if isinstance(body, G.Let) and isinstance(body.op, G.Compare) and isinstance(body.op.a, G.Temp) \
            and isinstance(body.op.b, G.Temp) and body.op.b.n < body.op.a.n:
        out.add(body.op.b.n)
    if isinstance(body, G.Let) and isinstance(body.op, G.InPlace) and isinstance(body.op.a, G.Temp) and body.t.n < body.op.a.n:
        out.add(body.t.n)
    if isinstance(body, tuple):
        for x in body:
            out |= _reserved_temps(x)
    elif dataclasses.is_dataclass(body) and not isinstance(body, type):
        for f in dataclasses.fields(body):
            out |= _reserved_temps(getattr(body, f.name))
    return out


def _tries(body: tuple[G.Stmt, ...]) -> Iterator[G.Try]:
    """The try statements of a region, those in its ifs and loops included (`_assigned`'s walk)."""
    for s in body:
        if isinstance(s, G.Try):
            yield s
        elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
            yield from _tries(s.body)
            yield from _tries(s.orelse)


def _synthetic_stored(body: tuple[G.Stmt, ...], hidden: frozenset[str]) -> set[str]:
    out: set[str] = set()
    for s in body:
        if isinstance(s, G.Store) and s.ref.id in hidden:
            out.add(s.ref.id)
        for name in ("body", "orelse", "finalbody"):
            out |= _synthetic_stored(getattr(s, name, ()), hidden)
        if isinstance(s, G.Try):
            for h in s.handlers:
                out |= _synthetic_stored(h.match, hidden) | _synthetic_stored(h.body, hidden)
    return out


def _creation(name: str) -> int:
    digits = len(name) - len(name.rstrip("0123456789"))
    return int(name[-digits:]) if digits else -1


def _frame_locals(c: G.Code) -> list[str]:
    names = [*c.varnames, *(n for n in c.cellvars if n not in c.varnames), *c.freevars]
    if G.resumes(c.kind):
        # A suspended frame object takes the physical slots, a running one the guard's. Keep the same
        # prefix for the code record's local indices in both, including the generator expression's .0.
        stack = _hidden(c) - {p.name for p in c.params if p.public}
        names.sort(key=stack.__contains__)
    return names


def _hidden(code: G.Code) -> frozenset[str]:
    hidden = dict(code.meta).get("hidden", frozenset())
    return frozenset(n for n in hidden if isinstance(n, str)) if isinstance(hidden, frozenset) else frozenset()


def _returns_through_finally(body: tuple[G.Stmt, ...], in_finally: bool = False) -> bool:
    for s in body:
        if isinstance(s, G.Return) and in_finally:
            return True
        if isinstance(s, G.Try):
            inside = in_finally or bool(s.finalbody)
            if _returns_through_finally(s.body, inside) or _returns_through_finally(s.orelse, inside):
                return True
            if any(_returns_through_finally(h.body, inside) for h in s.handlers):
                return True
            if _returns_through_finally(s.finalbody, in_finally):
                return True
        elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
            if _returns_through_finally(s.body, in_finally) or _returns_through_finally(s.orelse, in_finally):
                return True
    return False
