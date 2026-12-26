"""Structured boxed control (Question 111, steps 4 to 6).

An index in a block names a source occurrence, hence also the operations row
where there is one. An integer alone retains the source occurrence. Branch
children are the blocks at body/orelse under that same index. Per-copy routes
cover native scopes and the generator's persistent exception stack.
"""
from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass

from pipeline.l2 import grammar as G
from pipeline.l2.resolve import moved_on_use
from pipeline.l2.views import lists as _view_lists
from pipeline.l3 import doubles as D
from pipeline.l3.lower import SMALL_MAX, SMALL_MIN
from pipeline.l4 import operations as O
from pipeline.l4.joins import Entry, Fragment
from pipeline.l4.layout import Body, Layout, Path, _hidden, blocks
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register
from validation.sequence_end import SequenceEnd


@dataclass(frozen=True)
class Test:
    at: int
    kind: str                              # boxed, bool or end
    value: int
    join: tuple[int, ...] | None           # live on fallthrough


@dataclass(frozen=True)
class Arm:
    cover: tuple[int, ...]                  # source operations accounted for
    run: tuple[int, ...]                    # ordinary rows still executed
    drops: tuple[int, ...]                  # logical Release sequence
    writes: int | None                      # truth number or 0 for the shared taken flag


@dataclass(frozen=True)
class Fusion:
    at: int
    kind: str                              # order, identity or membership
    op: str
    modes: tuple[str, ...]                  # operands of the comparison row
    truth: int                             # index of the truth hook on a miss
    hit: Arm
    miss: Arm                              # ordinary expansion, unreachable for identity
    branch: Test | None                    # None leaves the machine result in its slot
    inverted: bool                         # empty hit arm


@dataclass(frozen=True)
class Words:
    producer: Path                         # absolute call path, including across a helper ABI
    fields: tuple[str, ...]


@dataclass(frozen=True)
class Incoming:
    words: Words
    iterator: int                          # in the child
    load: int                              # first of the hidden load/delete pair


@dataclass(frozen=True)
class Count:
    at: int
    load: int                              # global range in this list
    hit: tuple[int, ...]                   # replaced by range_here
    miss: tuple[int, ...]                  # ordinary call, iteration and release
    drops: tuple[int, ...]                 # logical numbers on hit
    bounds: tuple[tuple[int, int], ...]    # first, exclusive stop and step on hit
    signs: tuple[int, ...]                 # guard excludes zero
    limit: int                             # maximum remaining count
    words: Words
    use: int                               # shared Loop or CallInlined after the arms
    child: Incoming | None                  # initialise unused words on miss if handed


@dataclass(frozen=True)
class Receive:
    at: int
    miss: tuple[int, ...]


@dataclass(frozen=True)
class Use:
    at: int
    iterator: int
    words: Words | None                    # ForNext or CallInlined


@dataclass(frozen=True)
class Loop:
    at: int
    holds: tuple[int, ...]
    turn: str                              # increment (outside body) or none
    looking_break: bool
    otherwise: bool                        # exhaustion flag and guarded else


@dataclass(frozen=True)
class Jump:
    at: int
    kind: str
    drops: tuple[int, ...]
    run_else: bool
    look: bool


@dataclass(frozen=True)
class SlotExit:
    """A populated output leaves here. Success falls through to the releases and Return."""
    at: int
    result: int                            # ordinary Return in this same list
    early: O.SlotExit                       # exceptional edge of the operation


@dataclass(frozen=True)
class DoubleArm:
    certificate: D.Certificate
    splice: Splice                         # labels local to this copy of the stretch
    tail: Fusion | None                    # ordinary comparison and machine truth on a miss


@dataclass(frozen=True)
class Region:
    """One nested straight stretch in the original loop."""
    at: int
    ordinary: tuple[int, ...]
    doubles: DoubleArm | None = None


type Node = int | Test | Fusion | Count | Receive | Use | Loop | Jump | SlotExit | Region


@dataclass(frozen=True)
class Block:
    owns: bool                             # owns the declarations at its layout path
    nodes: tuple[Node, ...]


@dataclass(frozen=True)
class Splice:
    at: int
    miss: tuple[tuple[int, str], ...]
    after: tuple[int, str] | None          # absent for a whole typed body


# A Site is a relative L2 path and the enclosing finally copies, outside in.
# A reason is the value of the native completion variable. Zero falls through.
Site = tuple[Path, tuple[bool, ...]]
RETURN, BREAK, CONTINUE, END, LOOK_BREAK = range(1, 6)


@dataclass(frozen=True)
class Event:
    kind: str
    path: Path = ()
    drops: tuple[int | str, ...] = ()
    reason: int = 0


type Route = tuple[Event, ...]


@dataclass(frozen=True)
class Target:
    store: O.Row
    delete: O.Row


@dataclass(frozen=True)
class Handler:
    path: Path
    match: Route                         # after evaluating the match block
    bind: Route
    normal: Route
    failure: Route                       # catch-all around the body


@dataclass(frozen=True)
class LocalEdge:
    at: int
    kind: str
    owners: tuple[int, ...]              # physical owners at failure, in unwind order


@dataclass(frozen=True)
class Protected:
    catch: Route                         # PyError, before matching
    handlers: tuple[Handler, ...]
    unmatched: Route
    otherwise: str                       # success or absent
    final: Route                         # PyError, before the exceptional copy
    exceptional: Site | None
    rethrow: Route
    normal: Site | None
    cancel: Route                        # catch-all around the normal copy
    dispatch: tuple[tuple[int, Route], ...]
    local: tuple[LocalEdge, ...] = ()


@dataclass(frozen=True)
class NativeLoop:
    looking: bool
    cleanup: tuple[int | str, ...]       # catch-all and rethrow iff nonempty


@dataclass(frozen=True)
class Native:
    marked: bool
    pending: bool
    fall: Route
    tries: dict[Site, Protected]
    loops: dict[Site, NativeLoop]
    jumps: dict[Site, Route]
    targets: dict[Path, Target]
    stars: dict[Site, Path]
    # Implicit C++ transfers. A destroy event names the lexical declaration
    # list. Exception routes stop at the next PyError catch or frame escape.
    destroy: dict[Path, tuple[int, ...]]
    unwind: dict[Site, Route]


@dataclass(frozen=True)
class Label:
    pc: int
    parents: tuple[int, ...]              # outermost first, cur1 is the last or zero
    handling: tuple[int, ...]             # errors saved across this case
    scopes: tuple[Path, ...]              # native declarations or catches crossed by the switch


@dataclass(frozen=True)
class Row:
    label: Label                          # after restoring the parent
    site: Site
    kind: str                             # escape, handlers, finally, named, pop
    finals: tuple[int | str, ...]
    flags: tuple[Site, ...]               # cancel ret if one of these flags says return
    loops: tuple[int | str, ...]
    clears: tuple[int | str, ...]
    transfer: Route
    live: tuple[int, ...]                  # temporaries retained at this catch


@dataclass(frozen=True)
class Delegate:
    install: Route                         # failure here still sees the operand
    repeat: Route                          # SEND yields, retaining the delegate
    end: Route                             # END_SEND, including CLEANUP_THROW
    failure: Route                         # unwind above the statement's temps
    forwarded: Route                       # throw returned a value without re-entering
    pending_stop: Route                    # StopIteration handed back through pending
    exit: Route                            # throw(GeneratorExit) closes the delegate first
    lookup_error: Route                    # looking for throw failed in the caller


@dataclass(frozen=True)
class EntryEdges:
    send: Route
    throw: Route
    close: Route


@dataclass(frozen=True)
class Point(EntryEdges):
    label: Label
    line: int                              # last frame write, inherited through a branch
    bindings: tuple[int, ...]              # frame locations, preserving even the unbound state
    flags: tuple[int, ...]                 # active completion and loop integer indices
    live: tuple[int, ...]                  # physical Ref indices for expression values and holds
    pending: tuple[Site, ...]              # ret live on the returning arm of these copies
    suspend: Route
    delegate: Delegate | None


@dataclass(frozen=True)
class Flat:
    begin: Route                           # enter final, then handlers, where present
    success: Route                         # leave the protected body for else
    handled: Route                         # matched clause fell through
    failed: Route                          # exception inside matching or handling
    normal: Route                          # join at the completion flag
    failed_final: Route                    # replacement exception in the cold copy


@dataclass(frozen=True)
class Machine:
    fields: tuple[str | int | None, ...]   # str local, int tN, None ret
    integers: tuple[tuple[str, Site], ...]
    factory: Route
    resume: Route
    start: EntryEdges
    finished: EntryEdges
    arrived: Route                         # before any clear or redispatch
    returned: Route                        # result of a normal resume
    close_result: Route
    release: tuple[int, ...]               # clear_frame, unless the frame takes ownership
    rows: tuple[Row, ...]                  # row zero escapes
    points: dict[Site, Point]
    flat: dict[Site, Flat]


@dataclass(frozen=True)
class Plan:
    path: Path
    blocks: dict[Path, Block]
    entry_look: bool
    splices: tuple[Splice, ...]            # in fragment order
    incoming: Incoming | None
    native: Native
    machine: Machine | None


@dataclass(frozen=True)
class Inputs:
    context: O.Context
    operations: O.Table
    fragments: tuple[Fragment, ...]
    looks: bool
    counted: bool
    entry: Entry | None
    shown: bool
    entries: bool
    incoming: Incoming | None               # supplied by the already checked parent
    eligible: bool                          # switch on and frame visible
    certificate: SequenceEnd | None
    doubles: bool = False
    local_raise: bool = False


_ORDERINGS = frozenset({"<", "<=", "==", "!=", ">", ">="})
_IDENTITY = frozenset({"is", "is-not"})            # IS_OP: the two words, and nothing asked of either object
_MEMBERSHIP = frozenset({"in", "not-in"})  # CONTAINS_OP: two exact strs first (rt::in_here), else the protocol


def _branch_on_order(body: Body, k: int, truths: frozenset[int] = frozenset(), identity: bool | None = None) -> int:
    """How many statements from `body[k]` are a comparison whose answer only decides a branch, 0 where they are not that: an
    ordering (or, with `is_in_on`, an identity or a membership test) made into a temporary, the releases of its operands, the temporary's truth, its release, and the `If` on that
    truth (what a condition's comparison lowers to: COMPARE_OP, TO_BOOL, POP_JUMP_IF). Where the truth is one of `truths`
    (a machine bool, `_truths`) the window ends with the release: what tests the bool comes after it, an `If` or the next
    operand of an `and` or `or`."""
    first = body[k]
    if identity is None:
        identity = is_in_on()
    if not (isinstance(first, G.Let) and isinstance(first.op, G.Compare)
            and (first.op.op in _ORDERINGS or (identity and (first.op.op in _IDENTITY or first.op.op in _MEMBERSHIP)))):
        return 0
    j = k + 1
    while j < len(body) and isinstance(r := body[j], G.Release) and r.t != first.t:
        j += 1
    if j + 1 >= len(body):
        return 0
    truth, release = body[j], body[j + 1]
    if not (isinstance(truth, G.Let) and truth.op == G.Truth(first.t) and release == G.Release(first.t)):
        return 0
    if truth.t.n in truths:
        return j + 2 - k
    if j + 2 < len(body) and isinstance(test := body[j + 2], G.If) and test.test == truth.t:
        return j + 3 - k
    return 0


def _mentions(x: object, n: int | str) -> int:
    """How often a temporary number or name `n` stands in `x`: a statement, an operation or a tuple of them (code objects are not entered:
    a temporary is its code's own)."""
    if isinstance(x, G.Temp):
        return int(x.n == n)
    if isinstance(x, G.NameRef):
        return int(x.id == n)
    if isinstance(x, tuple):
        return sum(_mentions(y, n) for y in x)
    if dataclasses.is_dataclass(x) and not isinstance(x, (type, G.Code)):
        return sum(_mentions(getattr(x, f.name), n) for f in dataclasses.fields(x))
    return 0


def _range_loads(code: G.Code) -> frozenset[int]:
    """The temporaries of `code` that hold what the global name `range` gave: assigned once in the code, by that load."""
    assigned: dict[int, int] = {}
    loads: set[int] = set()
    for body in _view_lists(code.body):
        for s in body:
            if isinstance(s, G.Let):
                assigned[s.t.n] = assigned.get(s.t.n, 0) + 1
                if isinstance(s.op, G.Load) and s.op.ref.kind == "global" and s.op.ref.id == "range":
                    loads.add(s.t.n)
            elif isinstance(s, G.Unpack):
                for target in s.targets:
                    assigned[target.n] = assigned.get(target.n, 0) + 1
    return frozenset(n for n in loads if assigned[n] == 1)


def _steps_once(loop: G.Loop, it: G.Temp) -> bool:
    """The loop holds the iterator, and only its one ForNext reads it."""
    steps = [s for s in loop.body if isinstance(s, G.Let) and s.op == G.ForNext(it)]
    return loop.holds == (it,) and len(steps) == 1 and _mentions(loop, it.n) == 2


def _first_iterator(code: G.Code) -> G.Temp | None:
    """An inlined comprehension's one hidden parameter, loaded and deleted to start its outer loop.
    Neither that name nor the temporary it gives may be observed in any other way."""
    if code.kind != "function" or not dict(code.meta).get("inlined") or len(code.params) != 1:
        return None
    name = code.params[0].name
    if not moved_on_use(name, _hidden(code)) or name in code.cellvars:
        return None
    for i, loop in enumerate(code.body):
        if isinstance(loop, G.Loop) and i >= 2:
            load, delete = code.body[i - 2:i]
            if (isinstance(load, G.Let) and isinstance(load.op, G.Load) and not load.op.view
                    and load.op.ref.kind == "local" and load.op.ref.id == name and delete == G.Delete(load.op.ref)
                    and _steps_once(loop, load.t) and _mentions(code.body, name) == 2 and _mentions(code.body, load.t.n) == 3):
                return load.t
            break
    return None


def _counted_range(body: tuple[G.Stmt, ...], k: int, loads: frozenset[int]) -> int:
    """Number of statements from `k` for a loop over range, or zero. The same guard for an ordinary loop and
    a comprehension: one global load earlier in this list, one to three positional arguments, the callable and
    all argument temporaries handed over, iteration of the result and its release. The iterator goes straight
    to the loop or through CallInlined, with only line changes and the closure's cells between."""
    if not loads or k + 3 >= len(body):
        return 0
    call, it, release, loop = body[k:k + 4]
    if not (isinstance(call, G.Let) and isinstance(call.op, G.Call) and isinstance(call.op.func, G.Temp)
            and call.op.func.n in loads and not call.op.kw and not call.op.method and 1 <= len(call.op.args) <= 3
            and -1 in call.op.moved and all(i in call.op.moved for i, x in enumerate(call.op.args) if isinstance(x, G.Temp))
            and isinstance(it, G.Let) and release == G.Release(call.t)):
        return 0
    func = call.op.func
    if not any(isinstance(s, G.Let) and s.t == func and isinstance(s.op, G.Load) for s in body[:k]):
        return 0
    if isinstance(loop, G.Loop):
        return 4 if it.op == G.Iter(call.t) and _steps_once(loop, it.t) else 0
    if it.op != G.Runtime("iter", (call.t,)):
        return 0
    cells: list[G.Temp] = []
    for j in range(k + 3, len(body)):
        s = body[j]
        if isinstance(s, G.Line):
            continue
        if isinstance(s, G.Let) and isinstance(s.op, G.CellOf):
            cells.append(s.t)
            continue
        if (isinstance(s, G.Let) and isinstance(s.op, G.CallInlined) and s.op.it == it.t
                and s.op.closure == tuple(cells) and _first_iterator(s.op.code) is not None):
            return j + 1 - k
        break
    return 0


def local_raise_on() -> bool:
    from pipeline.l4.joins import _switch
    return _switch("BELLA_LOCAL_RAISE", "on")


@register(PassSpec(
    name="local-raise", source=Level.L2, target=Level.L4,
    requires=frozenset({Fact.LAYOUT, Fact.OPERATIONS}),
    obligations=(
        Obligation("wf", "Select direct occurrences only, with the original lexical exception destination."),
        Obligation("fact_sound", "Check physical owners, helper and source path against layout and operations."),
        Obligation("semantics", "Keep dynamic matching and perform original destruction before arrival and handling."),
        Obligation("terminates", "One finite scan of the protected suite."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("pipeline/tests/test_local_raise.py", "validation/tests/test_control_plan.py", "conformance/cases/C-2-11"),
))
def local_edges(request: tuple[Inputs, G.Try, Path]) -> tuple[LocalEdge, ...]:
    inp, s, p = request
    code = inp.context.code
    if not inp.local_raise or code.kind != "function" or s.finalbody or not s.handlers:
        return ()
    hidden = _hidden(code)
    if any(h.type is None or (h.name and h.name.id in hidden) for h in s.handlers):
        return ()  # includes the generated handlers of except* and with
    layout = inp.context.layout
    edges = []
    for i, stmt in enumerate(s.body):
        path = (*p, "body", i)
        step = layout.steps.get(path)
        if step is None:
            continue
        if isinstance(stmt, G.Raise) and stmt.exc is not None:
            kind = "cause" if stmt.has_cause else "raise"
        elif isinstance(stmt, G.Let) and (row := inp.operations.rows.get(path)) and row.helper in (O.H.GETITEM, O.H.GETATTR):
            kind = row.helper.value.name
        else:
            continue
        edges.append(LocalEdge(i, kind, tuple(layout.slots[n] for n in step.unwind)))
    return tuple(edges)


def is_in_on() -> bool:
    """Whether a build answers `is` and `is not` where they stand (the two words compared, `rt::is_here`) and asks two
    exact strs' `in` and `not in` before the protocol (`rt::in_here`). `BELLA_IS_IN=off` writes `rt::compare` for all four,
    as before: a program built both ways prints the same, but where the call's look at the native stack raised
    RecursionError at an identity or at two strs' membership, which CPython's IS_OP and CONTAINS_OP do not (the depth a
    compiled program reaches is D-17's; review A84). Internal, as BELLA_VIEWS is."""
    value = os.environ.get("BELLA_IS_IN") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_IS_IN is {value!r}: it is on or off")
    return value == "on"


def _looking_break(stmts: tuple[G.Stmt, ...]) -> bool:
    """A break that looks (Break.looks) belongs to the loop these statements are the body of (as G.leaves_by)."""
    for s in stmts:
        if isinstance(s, G.Break) and s.looks:
            return True
        if isinstance(s, (G.If, G.IfEnd)) and (_looking_break(s.body) or _looking_break(s.orelse)):
            return True
        if isinstance(s, G.Loop) and _looking_break(s.orelse):
            return True
        if isinstance(s, G.Try) and any(_looking_break(b) for b in (s.body, s.orelse, s.finalbody, *(h.body for h in s.handlers))):
            return True
    return False


def _consumer(path: Path, body: Body, use: int, iterator: int) -> Path:
    """Bind the words to one occurrence. A logical number alone is local to a live range."""
    target = body[use]
    if isinstance(target, G.Loop):
        step = next(i for i, s in enumerate(target.body)
                    if isinstance(s, G.Let) and s.op == G.ForNext(G.Temp(iterator)))
        return (*path, use, "body", step)
    return (*path, use)


def _count(body: Body, path: Path, k: int, end: int, inp: Inputs) -> Count:
    call, last = body[k], body[end]
    assert isinstance(call, G.Let) and isinstance(call.op, G.Call) and isinstance(call.op.func, G.Temp)
    fn = call.op.func
    load = next(i for i, st in enumerate(body[:k]) if isinstance(st, G.Let) and st.t == fn)
    row = inp.operations.rows[(*path, k)]
    drops = tuple(a.n for i in row.cleanup if isinstance(a := fn if i == -1 else call.op.args[i], G.Temp))
    words = Words((*inp.context.layout.code_path, *path, k), ("on", "at", "step", "left"))
    child = None
    if isinstance(last, G.Let) and isinstance(last.op, G.CallInlined):
        c = last.op.code
        t = _first_iterator(c)
        assert t is not None
        child = Incoming(words, t.n, next(i for i, s in enumerate(c.body) if isinstance(s, G.Let) and s.t == t))
    args = call.op.args
    values = (G.Const(0), *args) if len(args) == 1 else args
    if len(values) < 3:
        values = (*values, G.Const(1))
    bounds = tuple((a.value, a.value) if isinstance(a, G.Const) and type(a.value) is int
                   else (SMALL_MIN, SMALL_MAX) if isinstance(a, G.Temp) else (1, 0) for a in values)
    possible = all(SMALL_MIN <= lo <= hi <= SMALL_MAX for lo, hi in bounds)
    signs = tuple(d for d in (-1, 1) if possible and (bounds[2][0] < 0 if d < 0 else bounds[2][1] > 0))
    span = (k, k + 1, k + 2)
    return Count(k, load, span, span, drops, bounds, signs, SMALL_MAX - SMALL_MIN, words, end, child)


def _fusion(inp: Inputs, path: Path, body: Body, k: int, n: int) -> Fusion:
    layout, here, s = inp.context.layout, (*path, k), body[k]
    assert isinstance(s, G.Let) and isinstance(s.op, G.Compare)
    op = s.op.op
    kind = "identity" if op in _IDENTITY else "membership" if op in _MEMBERSHIP else "order"
    end = k + n - 1
    branch = _test(body[end], end, path, layout) if isinstance(body[end], G.If) else None
    truth = end - 2 if branch else end - 1
    hook = body[truth]
    assert isinstance(hook, G.Let)
    writes = 0 if branch else hook.t.n
    cover = tuple(range(k, k + n))
    drops = tuple(r.t.n for r in body[k+1:truth] if isinstance(r, G.Release))
    hit = Arm(cover, tuple(range(k+1, truth)), drops, writes)
    miss = Arm(cover, tuple(range(k, truth+2)), (*drops, s.t.n), writes)
    modes = tuple(a.mode for a in inp.operations.rows[here].args if isinstance(a, O.Arg))
    return Fusion(k, kind, op, modes, truth, hit, miss, branch,
                  not branch and all(t in layout.views for t in drops))


def _double_region(inp: Inputs, path: Path, body: Body, k: int) -> Region | None:
    c, layout = inp.context.code, inp.context.layout
    cert = D.select(D.Stretch(c, body, k))
    if cert is None or any((*path, a.at) not in layout.steps for a in cert.actions):
        return None
    end = k + len(cert.actions)
    tail = None
    for action in cert.actions:
        if action.kind == "compare" and (n := _branch_on_order(body, action.at, layout.truths, inp.context.identity)):
            tail = _fusion(inp, path, body, action.at, n)
            if tail.branch or tail.truth != end:
                return None                # never swallow an actual branch
            end += 2
    resumes = tuple((a.at, f"slow{a.at}") for a in cert.actions if a.fit)
    arm = DoubleArm(cert, Splice(k, resumes, (end, "after")), tail)
    return Region(k, tuple(range(k, end)), arm)


@register(PassSpec(
    name="control", source=Level.L2, target=Level.L4,
    requires=frozenset({Fact.LAYOUT, Fact.JOINS, Fact.OPERATIONS}), produces=frozenset({Fact.CONTROL}),
    obligations=(
        Obligation("wf", "One cover per arm, scoped tests and counters, compatible continuations."),
        Obligation("semantics", "Preserve tests, iterator steps, look edges, release sequences, loop exits and certified slot exits."),
        Obligation("semantics", "Preserve native catch order, handler state, pending returns and all completion routes."),
        Obligation("wf", "Separate finally copies, balanced scopes, marked exits and ordered exceptional cleanup."),
        Obligation("wf", "Persistent generator and coroutine fields and legal switch entries with restored parent and handling stacks."),
        Obligation("semantics", "Preserve binding, suspension lines, resume, delegation, async yield wrapping, close and ordered redispatch."),
        Obligation("fact_sound", "Require the actual joins, ordinary operation rows and guarded range producer."),
        Obligation("terminates", "Finite block walks with strictly advancing statement indices."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("pipeline/tests/test_async_generator.py", "pipeline/tests/test_await_token.py", "validation/tests/test_async_passes.py",
              "pipeline/tests/test_suspension.py", "validation/tests/test_suspension.py",
              "pipeline/tests/test_generator_close_order.py", "validation/tests/test_completions.py", "pipeline/tests/test_completions.py",
              "pipeline/tests/test_try_parts_hidden.py", "conformance/cases/C-2-10",
              "validation/tests/test_control_plan.py", "refmodel/tests/test_control.py",
              "pipeline/tests/test_control_compiled.py", "pipeline/tests/test_counted_range.py", "make slice"),
))
def control(inp: Inputs) -> Plan:
    c, layout = inp.context.code, inp.context.layout
    splices = []
    for f in inp.fragments:
        start, *rest = f.boundaries
        exit_edge = rest.pop() if f.region else None
        splices.append(Splice(start.at, tuple((b.at, b.label) for b in rest), (exit_edge.at, exit_edge.label) if exit_edge else None))
    whole = bool(splices and splices[0].after is None)
    plain = not G.resumes(c.kind)
    loads = _range_loads(c) if plain and inp.counted and not whole and c.kind in ("function", "lambda") else frozenset()
    counters: dict[Path, Words] = {}
    if inp.incoming:
        incoming = inp.incoming
        counters[_consumer(("body",), c.body, incoming.load + 2, incoming.iterator)] = incoming.words
    result: dict[Path, Block] = {}
    # A try part starts a fresh stack here. Edges reaching through it
    # still belong to the completion dispatcher. Its own inner loops don't.
    parents: dict[Path, tuple[Loop, ...]] = {}
    doubles = plain and inp.doubles and c.kind == "function" and not dict(c.meta).get("inlined")
    for path, body, scoped in blocks(c.body):
        in_loop = doubles and any(path[j] == "body" and path[:j] in layout.loops for j in range(2, len(path)))
        top = path == ("body",)
        stack = parents.get(path, ())
        returns = not G.resumes(c.kind) and (not layout.native or not any(path[:i] in layout.native for i in range(2, len(path))))
        nodes: list[Node] = []
        k = 0
        while k < len(body):
            s = body[k]
            here = (*path, k)
            width = 1
            node: Node = k
            n = 0
            if not (top and whole):
                if isinstance(s, G.Let) and isinstance(s.op, G.Compare):
                    if not (top and splices and s.op.op in _ORDERINGS):
                        n = _branch_on_order(body, k, layout.truths, inp.context.identity)
                elif isinstance(s, G.Let) and isinstance(s.op, G.Call):
                    n = _counted_range(body, k, loads)
                if top and n and splices and (any(k < b < k + n for b in layout.barriers)
                                               or any(x.after and x.after[0] == k + n for x in splices)):
                    n = 0
            if in_loop and (region := _double_region(inp, path, body, k)):
                width = len(region.ordinary)
                node = region
            elif isinstance(s, G.Let) and isinstance(s.op, G.GetItem) and (early := inp.operations.rows[here].early):
                node = SlotExit(k, k + 1 + len(inp.operations.rows[here].releases), early)
            elif n and isinstance(s, G.Let) and isinstance(s.op, G.Compare):
                width = n
                node = _fusion(inp, path, body, k, n)
                if node.branch:
                    end = node.branch.at
                    parents[(*path, end, "body")] = parents[(*path, end, "orelse")] = stack
            elif n:
                width = 3
                node = _count(body, path, k, k+n-1, inp)
                it = body[k+1]
                assert isinstance(it, G.Let)
                counters[_consumer(path, body, node.use, it.t.n)] = node.words
            elif top and inp.incoming and k == inp.incoming.load:
                node = Receive(k, (k, k+1))
                width = 2
            elif isinstance(s, (G.If, G.IfEnd)):
                node = _test(s, k, path, layout)
                parents[(*here, "body")] = parents[(*here, "orelse")] = stack
            elif isinstance(s, G.Loop):
                turns = inp.looks and (G.falls_through(s.body) or G.leaves_by(s.body, G.Continue))
                node = Loop(k, tuple(t.n for t in s.holds), "increment" if turns else "none",
                            inp.looks and _looking_break(s.body), bool(s.orelse))
                parents[(*here, "body")] = (*stack, node)
                parents[(*here, "orelse")] = stack
            elif isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.ForNext, G.CallInlined)):
                it_arg = s.op.it
                if isinstance(it_arg, G.Temp):
                    node = Use(k, it_arg.n, counters.get(here))
            elif stack and (isinstance(s, (G.Break, G.Continue, G.EndLoop)) or (returns and isinstance(s, G.Return))):
                loop = stack[-1]
                if isinstance(s, G.Return):
                    node = Jump(k, "return", tuple(t for x in reversed(stack) for t in x.holds), False, False)
                elif isinstance(s, G.Continue):
                    node = Jump(k, "continue", (), False, False)
                else:
                    node = Jump(k, "end" if isinstance(s, G.EndLoop) else "break", loop.holds,
                                isinstance(s, G.EndLoop) and loop.otherwise, isinstance(s, G.Break) and s.looks and loop.looking_break)
            nodes.append(node)
            k += width
        result[path] = Block(scoped, tuple(nodes))
    routes = _Native(inp, result)
    return Plan(layout.code_path, result, inp.looks and not inp.context.inlined and not G.resumes(c.kind),
                tuple(splices), inp.incoming, routes.plan, routes.gen.build() if routes.gen else None)


def _test(s: G.Stmt, i: int, path: Path, layout: Layout) -> Test:
    assert isinstance(s, (G.If, G.IfEnd))
    n = s.t.n if isinstance(s, G.IfEnd) else s.test.n
    kind = "end" if isinstance(s, G.IfEnd) else "bool" if n in layout.truths else "boxed"
    step = layout.steps.get((*path, i))
    return Test(i, kind, n, tuple(sorted(step.success)) if step and step.success is not None else None)


def supported_constant(v: object) -> bool:
    if v is None or v is Ellipsis or type(v) in (bool, int, str, bytes, float, complex):
        return True
    return type(v) is tuple and all(supported_constant(x) for x in v)


@dataclass
class _Boundary:
    kind: str
    path: Path
    failure: Route = ()
    inline: Route = ()
    implicit: Route = ()
    reasons: set[int] = dataclasses.field(default_factory=set)
    looking: bool = False
    otherwise: bool = False


class _Native:
    """Shared completion walk, also for the native scopes in a generator.
    Collect jumps while descending. On ascent, continue just the reasons
    which reached this finally, now outside its protected scope."""
    def __init__(self, inp: Inputs, bodies: dict[Path, Block]) -> None:
        self.inp, self.blocks = inp, bodies
        self.layout = layout = inp.context.layout
        c = inp.context.code
        marked = inp.entry.marked if inp.entry else (inp.entries and inp.shown and c.kind in ("function", "lambda")
                                                     and not layout.stack and not layout.native)
        fall = ((Event("mark"),) if marked else ()) + (Event("none"), Event("destroy", ("body",)))
        if G.resumes(c.kind):
            fall = (Event("finish"), Event("none"))
        self.plan = Native(marked, layout.pending, fall if G.falls_through(c.body) else (), {}, {}, {}, {}, {},
                           {path: scope.refs[::-1] for path, scope in layout.scopes.items() if not scope.persistent}, {})
        self.stack: list[_Boundary] = []
        self.copies: tuple[bool, ...] = ()
        self.gen = _Generator(self) if G.resumes(c.kind) else None
        self.block(c.body, ("body",))

    def leave(self, reason: int, direct: G.Return | None = None) -> Route:
        events: list[Event] = []
        implicit: list[Event] = []
        for edge in reversed(self.stack):
            events.extend(edge.inline)
            implicit.extend(edge.implicit)
            if edge.kind == "finally":
                edge.reasons.add(reason)
                events.append(Event("goto", edge.path, reason=reason))
                break
            if edge.kind == "loop":
                loop = self.layout.loops[edge.path]
                if reason != CONTINUE and loop.holds:
                    events.append(Event("clear", edge.path, tuple(self.layout.slots[h.n] for h in loop.holds)))
                if reason == RETURN:
                    continue
                if reason == END and edge.otherwise:
                    events.append(Event("exhausted", edge.path))
                if reason == LOOK_BREAK:
                    events.append(Event("look", edge.path))
                events.append(Event("continue" if reason == CONTINUE else "break", edge.path))
                break
        else:
            assert reason == RETURN
            if self.gen:
                events.append(Event("finish"))
            if direct is not None:
                if self.plan.marked and (isinstance(direct.value, G.Temp) or supported_constant(direct.value.value)):
                    events.append(Event("mark"))
                events.append(Event("return"))
            else:
                events.append(Event("move-ret" if self.gen else "take"))
        return (*events, *implicit)

    def block(self, body: Body, path: Path) -> None:
        owns = path in self.plan.destroy
        if owns:
            destroy = (Event("destroy", path),)
            self.stack.append(_Boundary("scope", path, destroy, implicit=destroy))
        route: list[Event] = []
        for edge in reversed(self.stack):
            route.extend(edge.failure)
            if edge.kind in ("catch", "finally") or (edge.failure and edge.failure[0].kind == "row"):
                break
        else:
            route.append(Event("row") if self.gen else Event("escape", drops=self.layout.stack))
        self.plan.unwind[path, self.copies] = tuple(route)
        incoming = self.gen.line if self.gen else 0
        for i, s in enumerate(body):
            here = (*path, i)
            key = here, self.copies
            if self.gen and isinstance(s, G.Line):
                self.gen.line = s.n
            elif self.gen and isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.Yield, G.YieldFrom, G.Await)):
                self.gen.point(key, s, s.op, self.gen.line)
            elif isinstance(s, G.Try):
                if self.gen and here not in self.layout.native:
                    self.gen.protected(s, here)
                else:
                    self.protected(s, here)
            elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
                if isinstance(s, G.Loop):
                    node = next(x for x in self.blocks[path].nodes if isinstance(x, Loop) and x.at == i)
                    looking = node.looking_break and not any(self.copies)
                    storage = self.layout.loops[here]
                    drops = () if storage.folded else storage.unwind
                    if self.gen:
                        depth = len(self.gen.active)
                        if node.otherwise:
                            self.gen.active.append(len(self.gen.ints))
                            self.gen.ints.append(("ended", key))
                        if looking:
                            self.gen.active.append(len(self.gen.ints))
                            self.gen.ints.append(("broke", key))
                    self.plan.loops[key] = NativeLoop(looking, drops)
                    failure = (Event("loop", here, drops),) if drops else ()
                    self.stack.append(_Boundary("loop", here, failure, looking=looking, otherwise=node.otherwise))
                self.block(s.body, (*here, "body"))
                if isinstance(s, G.Loop):
                    self.stack.pop()
                    if self.gen:
                        del self.gen.active[depth:]
                    if self.gen and storage.folded:
                        self.gen.fold(storage.unwind)
                self.block(s.orelse, (*here, "orelse"))
            elif isinstance(s, G.Return):
                pending = any(edge.kind == "finally" for edge in self.stack)
                self.plan.jumps[key] = ((Event("save"), *self.leave(RETURN)) if pending else self.leave(RETURN, s))
            elif isinstance(s, (G.Break, G.Continue, G.EndLoop)):
                loop = next(edge for edge in reversed(self.stack) if edge.kind == "loop")
                reason = (CONTINUE if isinstance(s, G.Continue) else END if isinstance(s, G.EndLoop)
                          else LOOK_BREAK if s.looks and loop.looking else BREAK)
                self.plan.jumps[key] = self.leave(reason)
            elif isinstance(s, G.Raise):
                kind = "reraise" if s.exc is None else "cause" if s.has_cause else "raise"
                self.plan.jumps[key] = (Event(kind), *route)
            elif (row := self.inp.operations.rows.get(here)) and row.helper is O.H.STAR:
                self.plan.stars[key] = next(e.path for e in reversed(self.stack) if e.kind == "handling")
        if self.gen:
            self.gen.line = incoming
        if owns:
            self.stack.pop()

    def target(self, hp: Path, name: G.NameRef) -> None:
        store = O.Row(*O.binding(self.inp.context, name, "store", O.Arg("caught")))
        delete = O.Row(*O.binding(self.inp.context, name, "delete"))
        self.plan.targets[hp] = Target(store, delete)

    def protected(self, s: G.Try, p: Path) -> None:
        layout = self.layout.native[p]
        start = len(self.stack)
        catch: Route = ()
        unmatched: Route = ()
        final: Route = ()
        rethrow: Route = ()
        cancel: Route = ()
        normal = exceptional = None
        dispatch: list[tuple[int, Route]] = []
        handlers = []
        if s.finalbody:
            outer = _Boundary("finally", p, (Event("finally", p),))
            self.stack.append(outer)
        if s.handlers:
            self.stack.append(_Boundary("catch", p, (Event("handlers", p),)))
        self.block(s.body, (*p, "body"))
        if s.handlers:
            self.stack.pop()
            catch = (Event("arrive"), Event("clear", drops=layout.to_handlers),
                     *((Event("raised"),) if s.orelse else ()), Event("handling"))
            unmatched = (Event("rethrow"),)
            pop = (Event("pop", p),)
            self.stack.append(_Boundary("handling", p, pop, implicit=pop))
            for i, h in enumerate(s.handlers):
                hp = (*p, "handlers", i)
                mp = (*hp, "match")
                self.block(h.match, mp)
                # The next test is in the else arm, still inside this match's declarations.
                destroy = (Event("destroy", mp),)
                self.stack.append(_Boundary("match", mp, destroy, implicit=destroy))
                match: Route = (Event("bare"),)
                if h.type is not None:
                    slot = (self.layout.slots[h.type.n],)
                    match = (Event("matches", drops=slot), Event("clear", drops=slot))
                bind: Route = ()
                success: Route = ()
                failure: Route = ()
                if h.name:
                    self.target(hp, h.name)
                    bind = (Event("bind", hp),)
                    remove = (Event("unbind", hp), Event("delete", hp))
                    failure = (Event("clear", drops=layout.before_delete[i]), *remove, Event("throw"))
                    self.stack.append(_Boundary("target", hp, failure, remove))
                    if G.falls_through(h.body):
                        success = remove
                self.block(h.body, (*hp, "body"))
                if h.name:
                    self.stack.pop()
                handlers.append(Handler(hp, match, bind, success, failure))
            del self.stack[-len(handlers)-1:]
        self.block(s.orelse, (*p, "orelse"))
        if s.finalbody:
            edge = self.stack.pop()
            final = (Event("arrive"), Event("clear", drops=layout.to_finally), Event("handling"))
            rethrow = (Event("rethrow"),)
            fp = (*p, "finalbody")
            copies = self.copies
            exceptional = fp, (*copies, True)
            normal = fp, (*copies, False)
            self.copies = exceptional[1]
            pop = (Event("pop", fp),)
            self.stack.append(_Boundary("cold", fp, pop, implicit=pop))
            self.block(s.finalbody, fp)
            self.stack.pop()
            self.copies = normal[1]
            if RETURN in edge.reasons:
                cancel = (Event("clear", drops=self.layout.scopes[fp].hidden), Event("cancel", p, reason=RETURN), Event("throw"))
                self.stack.append(_Boundary("cancel", p, cancel))
            self.block(s.finalbody, fp)
            del self.stack[start:]
            self.copies = copies
            dispatch = [(k, self.leave(k)) for k in sorted(edge.reasons)]
        local = local_edges((self.inp, s, p))
        if local:
            unmatched = (Event("propagate", p),)
        self.plan.tries[p, self.copies] = Protected(catch, tuple(handlers), unmatched, "success" if s.orelse else "absent",
                                                   final, exceptional, rethrow, normal, cancel, tuple(dispatch), local)


class _Generator:
    """Assign the interleaved PC space in switch order. A handler row
    is numbered separately, and retains its parent even across a yield."""
    def __init__(self, owner: _Native) -> None:
        self.owner = owner
        self.stack = owner.stack
        self.layout = owner.layout
        self.pc = 0
        self.line = owner.inp.context.code.first_line
        self.active: list[int] = []
        self.rows = [Row(Label(-1, (), (), ()), ((), ()), "escape", (), (), (),
                         self.layout.escape, (Event("empty", drops=self.layout.stack), Event("finish"), Event("uncaught")), ())]
        self.points: dict[Site, Point] = {}
        self.flat: dict[Site, Flat] = {}
        self.ints: list[tuple[str, Site]] = []
        self.pending: list[Site] = []
        indices = {n: i for i, n in enumerate(self.layout.generator)}
        self.bindings = tuple(indices[n] for n in self.layout.frame)

    def build(self) -> Machine:
        c = self.owner.inp.context.code
        layout = self.layout
        kinds = ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
        params = tuple(p.name for p in sorted(c.params, key=lambda x: kinds.index(x.kind)))
        make = {"generator": "make", "coroutine": "make-coroutine", "async generator": "make-async-generator"}[c.kind]
        factory = (Event(make), Event("aliases", drops=layout.frame), Event("arguments", drops=params),
                   Event("frame" if c.kind == "generator" else "captured-frame"),
                   *(Event("closure", (name,), reason=i) for i, name in enumerate(c.freevars)),
                   *(Event("wrap" if n in params else "cell", (n,)) for n in c.cellvars), Event("made"))
        resume = (*((Event("segment"),) if self.owner.inp.shown else ()), Event("restore-handled"),
                  Event("line"), Event("resume"), Event("pending"), Event("switch"))
        start = EntryEdges((Event("reject-non-none"), Event("case"), *((Event("poll"),) if self.owner.inp.looks else ())),
                           (Event("pending"), Event("row")), (Event("clear-frame"),))
        finished = EntryEdges((Event("stop"),), (Event("propagate"),), (Event("none"),))
        if c.kind == "coroutine":
            finished = EntryEdges((Event("reuse-error"),), (Event("reuse-error"),), (Event("none"),))
        elif c.kind == "async generator":
            finished = EntryEdges((Event("stop-async"),), (Event("propagate"),), (Event("none"),))
        return Machine(layout.generator, tuple(self.ints), factory, resume, start, finished,
                       (Event("arrive-resume"),),
                       (Event("clear-frame"), Event("stop-async" if c.kind == "async generator" else "stop-value")),
                       (Event("swallow-exit"), Event("return-value"), Event("ignored-exit"), Event("propagate")),
                       tuple(reversed(range(len(layout.generator)))), tuple(self.rows), self.points, self.flat)

    def label(self) -> Label:
        self.pc += 1
        parents = tuple(e.failure[0].reason for e in self.stack if e.failure and e.failure[0].kind == "row")
        handling = tuple(ev.reason for edge in self.stack for ev in edge.inline if ev.kind == "pop-row")
        scopes = tuple(e.path for e in self.stack if e.kind in ("scope", "match", "cold", "cancel")
                       or e.kind == "loop" and e.failure or e.path in self.layout.native)
        return Label(self.pc, parents, handling, scopes)

    def current(self) -> int:
        return next((e.failure[0].reason for e in reversed(self.stack)
                     if e.failure and e.failure[0].kind == "row"), 0)

    def row(self, p: Path, kind: str, drops: tuple[int | str, ...], handling: int = 0) -> int:
        k = len(self.rows)
        label = self.label()
        if handling:
            label = dataclasses.replace(label, handling=(*label.handling, handling))
        transfer = (Event("caught", reason=k), Event("pc", reason=label.pc),
                    Event("restore", reason=self.current()), Event("again"))
        origin = p[:-2] if kind == "named" else p
        entry = self.layout.steps.get(origin)
        live = tuple(i for i, n in enumerate(self.layout.generator) if entry and n in entry.before)
        self.rows.append(Row(label, (p, self.owner.copies), kind, (), (), (), drops, transfer, live))
        return k

    def fold(self, drops: tuple[int | str, ...], site: Site | None = None, start: int = 0) -> None:
        k = self.current()
        r = self.rows[k]
        if site is None:
            self.rows[k] = dataclasses.replace(r, loops=(*r.loops, *drops))
        else:
            # Nested loops inside a returning finally are above ret.
            self.rows[k] = dataclasses.replace(r, finals=(*r.finals, *r.loops[start:], *drops),
                                               loops=r.loops[:start], flags=(*r.flags, site))

    def point(self, key: Site, stmt: G.Let | G.Do, op: G.Yield | G.YieldFrom | G.Await, line: int) -> None:
        label = self.label()
        p = key[0]
        step = self.layout.steps.get(p)
        live = set(step.handover) if step else set()
        save: Route = (Event("save-pc", reason=label.pc), Event("save-line", reason=line))
        sent = Event("sent", drops=(stmt.t.n,) if isinstance(stmt, G.Let) else ())
        failure: Route = (Event("pending"), Event("row", reason=self.current()))
        close: Route = (Event("exit"), *failure) if self.current() else (Event("clear-frame"),)
        delegate = None
        if isinstance(op, (G.YieldFrom, G.Await)):
            release: Route = ()
            if isinstance(op.it, G.Temp):
                live.discard(op.it.n)
                release = (Event("clear", drops=(op.it.n,)),)
            install = Event("install-" + op.mode if isinstance(op, G.Await) else "install")
            delegate = Delegate((install, *release), (Event("step"), Event("yield-step")),
                                (Event("pop-delegate"), sent), (Event("pop-delegate"), failure[-1]),
                                (Event("yield-forwarded"),),
                                (Event("pending"), Event("stop-value"), Event("pop-delegate"), Event("ended"), sent),
                                (Event("close-delegate"), Event("exit-or-error"), *failure),
                                (Event("stay-suspended"), Event("propagate")))
            send = (Event("step"), *delegate.end)
            close = delegate.exit
            failure = (Event("throw-delegate"), *failure)
        else:
            kind = "yield-async" if self.owner.inp.context.code.kind == "async generator" else "yield"
            save = (*save, Event(kind))
            send = (sent, *((Event("poll"),) if self.owner.inp.looks else ()))
        fields = tuple(i for i, n in enumerate(self.layout.generator) if n in live)
        self.points[key] = Point(send, failure, close, label, line, self.bindings, tuple(self.active), fields, tuple(self.pending),
                                 (*save, Event("save-handled")), delegate)

    def protected(self, s: G.Try, p: Path) -> None:
        o, layout = self.owner, self.layout
        copies = o.copies
        site = p, copies
        begin: Route = ()
        success: Route = ()
        catch: Route = ()
        handled: Route = ()
        failed: Route = ()
        unmatched: Route = ()
        final: Route = ()
        normal: Route = ()
        rethrow: Route = ()
        failed_final: Route = ()
        hot = cold = None
        dispatch: tuple[tuple[int, Route], ...] = ()
        handlers = []
        parent = self.current()
        if s.finalbody:
            self.active.append(len(self.ints))
            self.ints.append(("fin", site))
            f = self.row(p, "finally", layout.finals[p])
            begin = (Event("enter", reason=f),)
            self.stack.append(_Boundary("finally", p, (Event("row", p, reason=f),)))
        if s.handlers:
            outer = self.current()
            row = self.row(p, "handlers", layout.scope(s.body).clears)
            begin += (Event("enter", reason=row),)
            success = (Event("restore", reason=outer),)
            self.stack.append(_Boundary("catch", p, (Event("row", p, reason=row),), success))
        o.block(s.body, (*p, "body"))
        if s.handlers:
            self.stack.pop()
        o.block(s.orelse, (*p, "orelse"))
        if s.handlers:
            inner = self.row(p, "pop", layout.handlers[p], row)
            catch = (Event("case-row", reason=row), Event("push", reason=row), Event("enter", reason=inner))
            unmatched = (Event("original", reason=row),)
            handled = (Event("pop-row", reason=row), *success)
            failed = (Event("case-row", reason=inner), handled[0], Event("retry", reason=inner))
            self.stack.append(_Boundary("handling", p, (Event("row", p, reason=inner),), handled))
            for i, h in enumerate(s.handlers):
                hp = (*p, "handlers", i)
                o.block(h.match, (*hp, "match"))
                match = ((Event("matches", drops=(h.type.n,)), Event("clear", drops=(h.type.n,)))
                         if h.type else (Event("bare"),))
                bind: Route = ()
                remove: Route = ()
                failure: Route = ()
                if h.name:
                    o.target(hp, h.name)
                    named = self.row(hp, "named", layout.scope(h.body).clears)
                    bind = (Event("bind", hp, reason=row), Event("enter", reason=named))
                    remove = (Event("unbind", hp), Event("delete", hp))
                    restore = (Event("restore", reason=inner),)
                    failure = (Event("case-row", reason=named), *remove, Event("retry", reason=named))
                    self.stack.append(_Boundary("catch", p, (Event("row", p, reason=named),), (*remove, *restore)))
                    remove = (*restore, *remove, Event("skip-failure")) if G.falls_through(h.body) else restore
                before = self.line
                self.line = next((st.n for st in reversed(h.match) if isinstance(st, G.Line)), before)
                o.block(h.body, (*hp, "body"))
                self.line = before
                if h.name:
                    self.stack.pop()
                handlers.append(Handler(hp, match, bind, remove, failure))
            self.stack.pop()
        if s.finalbody:
            edge = self.stack.pop()
            fp = (*p, "finalbody")
            hot, cold = (fp, (*copies, False)), (fp, (*copies, True))
            normal = (Event("restore", reason=parent),)
            start = len(self.rows[parent].loops)
            if RETURN in edge.reasons:
                self.pending.append(site)
            o.copies = hot[1]
            o.block(s.finalbody, fp)
            if RETURN in edge.reasons:
                self.pending.pop()
                self.fold(layout.scopes[fp].clears, site, start)
            self.active.pop()
            dispatch = tuple((reason, o.leave(reason)) for reason in sorted(edge.reasons))
            o.copies = copies
            inner = self.row(p, "pop-final", layout.scopes[fp].clears, f)
            final = (Event("case-row", reason=f), Event("push", reason=f), Event("enter", reason=inner))
            rethrow = (*normal, Event("keep-pop-throw", reason=f))
            failed_final = (Event("case-row", reason=inner), Event("pop-row", reason=f), Event("retry", reason=inner))
            self.stack.append(_Boundary("cold-flat", p, (Event("row", p, reason=inner),),
                                        (Event("pop-row", reason=f), *normal)))
            o.copies = cold[1]
            o.block(s.finalbody, fp)
            o.copies = copies
            self.stack.pop()
        self.flat[site] = Flat(begin, success, handled, failed, normal, failed_final)
        o.plan.tries[site] = Protected(catch, tuple(handlers), unmatched, "success" if s.orelse else "absent",
                                       final, cold, rethrow, hot, (), dispatch)
