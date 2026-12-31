"""views: the loads of a fast local that take no reference (docs/l2.md section 5; CPython's LOAD_FAST_BORROW).

After `lifetimes` an operand that is no constant is a temporary, let go of by a `Release` where CPython drops the reference
or handed on by the statement that takes it (a store, a return, a call). Where the operand is a fast local's value, read
and let go of while the local goes on holding it, the reference taken and given back changes nothing a program is
promised: the object has the local's reference throughout (an exact count read meanwhile is one lower, E-05, and the
moment of a collection moves, D-04). This pass marks such a load (`Load.view`), and an emitter may then read the local
where the temporary is used, with no count either way; a mark is a leave, not a duty (the C++ emitter counts a marked
load whose span holds a label of the boxed body, docs/emitter.md section 2).

A `Let(t, Load(ref))` is marked when all four hold (review A76 of the plan found no program that tells such a load from a
counted one, and corrected what the plan said of its checks):

1. **A fast local.** `ref` is of kind `local`, its name is in the code's `varnames` and in neither `cellvars` nor
   `freevars`, it is not one of the frontend's own names (the code's `hidden`, which stand for CPython's stack), and the
   code is a function's or a lambda's: never a module's or a class body's, and not a generator's, whose temporaries live
   in the generator (left counted in this step).
2. **One statement list of plain statements.** The `Let`, every use of `t` and its one `Release` (not a held one) stand in
   the same statement list, and every statement between them is a `Let`, a `Do`, a `Release` or a `Line`. None of those is
   an inlined comprehension, an intrinsic by name, `Locals`, or a suspension. So no `Store` or `Delete` stands in the span
   (a walrus inside an operand is a `Store` statement of its own: `x + (x := 7)` stays counted, RL-1235), and no branch,
   loop, `try`, `return` or `raise`.
3. **Plain operand places.** Each use of `t` in the span is an operand the operation reads and takes nothing from: those
   of `Binary`, `InPlace`, `Unary`, `Not`, `Truth`, `Compare`, `Copy`, the item and attribute operations, and `GetAttr` that
   is no method load. Never a call's callable or argument (a call takes a reference over, C-9-15, however CPython's own
   LOAD_FAST_BORROW reads there), a method load's object, an iteration, a display, `MakeFunction`.
4. **One assignment.** `t` is assigned nowhere else in the code.

What can rebind a fast local while such a span runs is only the function's own `Store` and `Delete`: a callee reaches it
through a cell (rule 1), `locals()` and `exec` work on a snapshot (PEP 667), and frame objects are not a program's to
write (E-02). The test for an unbound local stays where the load stood.
"""
from __future__ import annotations

from pipeline.host import __builtins__ as __builtins__, replace
from pipeline.l2 import grammar as G
from pipeline.l2.wf import _operands
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register

# the operations whose every operand is read and nothing taken from; GetAttr is one where it is no method load
PLAIN = (G.Binary, G.InPlace, G.Unary, G.Not, G.Truth, G.Compare, G.Copy, G.GetItem, G.SetItem, G.DelItem, G.SetAttr, G.DelAttr)
# the operations no span holds: they run code against this frame's names by another way than a call
SPAN_ENDS = (G.CallInlined, G.Runtime, G.Locals, G.Yield, G.YieldFrom, G.Await)
KINDS = ("function", "lambda")


def fast_locals(code: G.Code) -> frozenset[str]:
    """The names whose loads may be views: the code's fast locals that are the program's own."""
    if G.resumes(code.kind) or code.kind not in KINDS:
        return frozenset()
    hidden = dict(code.meta).get("hidden", frozenset())
    own = frozenset(n for n in hidden if isinstance(n, str)) if isinstance(hidden, frozenset) else frozenset()
    return frozenset(code.varnames) - frozenset(code.cellvars) - frozenset(code.freevars) - own


def reads_plainly(op: G.Op, n: int) -> bool:
    """Whether every place `op` has temporary `n` is one it reads and takes nothing from (true of an operation without it)."""
    if isinstance(op, PLAIN) or (isinstance(op, G.GetAttr) and not op.method):
        return True
    return not any(isinstance(a, G.Temp) and a.n == n for a in _operands(op))


def lists(body: tuple[G.Stmt, ...]) -> list[tuple[G.Stmt, ...]]:
    """`body` and every statement list inside it, each as it is written (a `try`'s body and its `else` are two); the code
    objects inside are not entered."""
    out = [body]
    for s in body:
        if isinstance(s, (G.If, G.IfEnd, G.Loop)):
            out += lists(s.body) + lists(s.orelse)
        elif isinstance(s, G.Try):
            out += lists(s.body)
            for h in s.handlers:
                out += lists(h.match) + lists(h.body)
            out += lists(s.orelse) + lists(s.finalbody)
    return out


def _span_end(body: tuple[G.Stmt, ...], i: int, n: int) -> int:
    """The place in `body` of the `Release` that ends the span of the temporary `n` loaded at `body[i]`, or -1 where the
    load is no view (rules 2 and 3)."""
    for j in range(i + 1, len(body)):
        s = body[j]
        if isinstance(s, G.Release):
            if s.t.n == n:
                return -1 if s.held else j
        elif isinstance(s, (G.Let, G.Do)):
            if isinstance(s.op, SPAN_ENDS) or not reads_plainly(s.op, n):
                return -1
        elif not isinstance(s, G.Line):
            return -1
    return -1


def marks(code: G.Code) -> frozenset[int]:
    """The temporaries of `code` whose loads are views."""
    fast = fast_locals(code)
    if not fast:
        return frozenset()
    assigned: dict[int, int] = {}
    found: set[int] = set()
    for body in lists(code.body):
        for i, s in enumerate(body):
            if isinstance(s, G.Let):
                assigned[s.t.n] = assigned.get(s.t.n, 0) + 1
                if isinstance(s.op, G.Load) and s.op.ref.kind == "local" and s.op.ref.id in fast and _span_end(body, i, s.t.n) >= 0:
                    found.add(s.t.n)
            elif isinstance(s, G.Unpack):
                for target in s.targets:
                    assigned[target.n] = assigned.get(target.n, 0) + 1
    return frozenset(n for n in found if assigned[n] == 1)


def _marked(body: tuple[G.Stmt, ...], views: frozenset[int]) -> tuple[G.Stmt, ...]:
    out: list[G.Stmt] = []
    for s in body:
        match s:
            case G.Let(t, G.Load() as op) if t.n in views:
                s = replace(s, op=replace(op, view=True))
            case G.Let(_, G.MakeFunction() as op):
                s = replace(s, op=replace(op, code=views_code(op.code)))
            case G.Let(_, G.CallInlined() as op) | G.Do(G.CallInlined() as op):
                s = replace(s, op=replace(op, code=views_code(op.code)))
            case G.If() | G.IfEnd() | G.Loop():
                s = replace(s, body=_marked(s.body, views), orelse=_marked(s.orelse, views))
            case G.Try():
                s = replace(s, body=_marked(s.body, views), orelse=_marked(s.orelse, views), finalbody=_marked(s.finalbody, views),
                            handlers=tuple(replace(h, match=_marked(h.match, views), body=_marked(h.body, views)) for h in s.handlers))
        out.append(s)
    return tuple(out)


def views_code(code: G.Code) -> G.Code:
    return replace(code, body=_marked(code.body, marks(code)))


@register(PassSpec(
    name="views", source=Level.L2, target=Level.L2,
    requires=frozenset({Fact.ANF, Fact.LIFETIMES_EXPLICIT}),
    produces=frozenset({Fact.VIEWS_MARKED}),
    obligations=(
        Obligation("wf", "output satisfies wf2 with lifetimes=True, which derives each mark's four rules itself and refuses "
                         "one that breaks any (a planted mark of each kind is refused: pipeline/tests/test_views.py)"),
        Obligation("semantics", "a program compiled with the marks prints what it prints compiled without them (BELLA_VIEWS=off) "
                                "and what CPython prints; eval2 holds each use of a view to the object its load saw"),
        Obligation("terminates", "one walk of each statement list, and of the statements after each load up to its release"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_views.py", "conformance/cases/C-9-20", "conformance/cases/C-9-21", "conformance/cases/C-9-22",
              "conformance/cases/C-9-23", "conformance/cases/C-9-24", "conformance/cases/C-9-25", "conformance/cases/C-9-26",
              "make eval2-corpus", "make compiled-corpus"),
))
def views(m: G.Module) -> G.Module:
    return replace(m, code=views_code(m.code))
