"""Structured boxed control (Question 111, step 4).

An index in a block names a source occurrence, hence also the operations row
where there is one. An integer alone prints the original statement. Branch
children are the blocks at body/orelse under that same index. The protected
blocks, completion dispatch and generator switch still have external parents.
"""
from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass

from pipeline.l2 import grammar as G
from pipeline.l2.resolve import moved_on_use
from pipeline.l2.views import lists as _view_lists
from pipeline.l3.lower import SMALL_MAX, SMALL_MIN
from pipeline.l4 import operations as O
from pipeline.l4.joins import Fragment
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
class Region:
    """One nested straight stretch. Only the original arm exists."""
    at: int
    ordinary: tuple[int, ...]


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


@dataclass(frozen=True)
class Plan:
    path: Path
    blocks: dict[Path, Block]
    entry_look: bool
    splices: tuple[Splice, ...]            # in fragment order
    incoming: Incoming | None


@dataclass(frozen=True)
class Inputs:
    context: O.Context
    operations: O.Table
    fragments: tuple[Fragment, ...]
    looks: bool
    counted: bool
    incoming: Incoming | None               # supplied by the already checked parent
    eligible: bool                          # switch on and frame visible
    certificate: SequenceEnd | None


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


@register(PassSpec(
    name="control", source=Level.L2, target=Level.L4,
    requires=frozenset({Fact.LAYOUT, Fact.JOINS, Fact.OPERATIONS}), produces=frozenset({Fact.CONTROL}),
    obligations=(
        Obligation("wf", "One cover per arm, scoped tests and counters, compatible continuations."),
        Obligation("semantics", "Preserve tests, iterator steps, look edges, releases, loop exits and certified slot exits."),
        Obligation("fact_sound", "Require the actual joins, ordinary operation rows and guarded range producer."),
        Obligation("terminates", "Finite block walks with strictly advancing statement indices."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("validation/tests/test_control_plan.py", "refmodel/tests/test_control.py",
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
    loads = _range_loads(c) if inp.counted and not whole and c.kind in ("function", "lambda") else frozenset()
    counters: dict[Path, Words] = {}
    if inp.incoming:
        incoming = inp.incoming
        counters[_consumer(("body",), c.body, incoming.load + 2, incoming.iterator)] = incoming.words
    result: dict[Path, Block] = {}
    # A try part starts a fresh stack here. Edges reaching through it
    # still belong to the completion dispatcher. Its own inner loops don't.
    parents: dict[Path, tuple[Loop, ...]] = {}
    for path, body, scoped in blocks(c.body):
        top = path == ("body",)
        stack = parents.get(path, ())
        returns = c.kind != "generator" and (not layout.native or not any(path[:i] in layout.native for i in range(2, len(path))))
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
            if isinstance(s, G.Let) and isinstance(s.op, G.GetItem) and (early := inp.operations.rows[here].early):
                node = SlotExit(k, k + 1 + len(inp.operations.rows[here].releases), early)
            elif n and isinstance(s, G.Let) and isinstance(s.op, G.Compare):
                width = n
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
                node = Fusion(k, kind, op, modes, truth, hit, miss, branch,
                              not branch and all(t in layout.views for t in drops))
                if branch:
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
    return Plan(layout.code_path, result, inp.looks and not inp.context.inlined and c.kind != "generator",
                tuple(splices), inp.incoming)


def _test(s: G.Stmt, i: int, path: Path, layout: Layout) -> Test:
    assert isinstance(s, (G.If, G.IfEnd))
    n = s.t.n if isinstance(s, G.IfEnd) else s.test.n
    kind = "end" if isinstance(s, G.IfEnd) else "bool" if n in layout.truths else "boxed"
    step = layout.steps.get((*path, i))
    return Test(i, kind, n, tuple(sorted(step.success)) if step and step.success is not None else None)
