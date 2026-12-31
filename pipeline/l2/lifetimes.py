"""lifetimes: the `Release` statements of L2 (docs/l2.md section 5).

A backward liveness analysis over the structured tree places each release where CPython drops
the reference:

* after the statement that uses a temporary for the last time on its path, the temporaries that
  die there newest first (an operation drops its operands last-evaluated first: `a * b` drops
  `b`, then `a`; a call drops its arguments last to first, then the callable; measured on
  3.15.2);
* at the start of a branch that does not need a temporary the other branch needs (`a and b`
  drops `a` before evaluating `b`, CPython's POP_TOP);
* never for what a statement consumes (`Store`, `Return`, `Raise`, an `If` test, an `Unpack`
  source, a `Yield`'s value, which goes to the caller at the suspension) or what a `Loop` holds
  (the loop releases its iterator itself);
* a temporary nothing uses is released right after the statement that makes it.

The output satisfies wf2 with `lifetimes=True`.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from pipeline.host import __builtins__ as __builtins__, replace
from pipeline.l2 import grammar as G
from pipeline.l2.wf import _operands
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register


@dataclass
class _Ctx:
    holds: frozenset[int] = frozenset()
    break_live: frozenset[int] = frozenset()       # live after the innermost loop, holds included
    end_live: frozenset[int] = frozenset()         # live entering its orelse, holds included
    head_live: frozenset[int] = frozenset()        # live at the head of its body


def _temps(atoms: Iterable[G.Atom | None]) -> set[int]:
    return {a.n for a in atoms if isinstance(a, G.Temp)}


def _uses(s: G.Stmt) -> tuple[set[int], set[int], set[int]]:
    """(used, consumed, defined) temporaries of a simple statement."""
    match s:
        case G.Let(t, op):
            used = _temps(list(_operands(op)))
            return used, _consumed(op), {t.n}
        case G.Do(op):
            used = _temps(list(_operands(op)))
            return used, _consumed(op), set()
        case G.Unpack(targets, value, _):
            v = _temps([value])
            return v, v, {t.n for t in targets}
        case G.Store(_, v):
            used = _temps([v])
            return used, used, set()
        case G.Return(v):
            used = _temps([v])
            return used, used, set()
        case G.Raise(exc, cause, _):
            used = _temps([exc, cause])
            return used, used, set()
    return set(), set(), set()


def _consumed(op: G.Op) -> set[int]:
    """What an operation takes over: YIELD_VALUE's value, an inlined comprehension's iterator (its parameter)."""
    if isinstance(op, G.Yield):
        return _temps([op.value])
    if isinstance(op, G.CallInlined):
        return _temps([op.it])
    return set()


def _releases(temps: set[int]) -> list[G.Stmt]:
    return [G.Release(G.Temp(n)) for n in sorted(temps, reverse=True)]


def _push_order(s: G.Stmt) -> list[G.Atom]:
    """A statement's operands in the order CPython pushes them. It is the field order, except for
    the stores, whose value is pushed first: `o[k] = v` and `o[k] += v` both reach STORE_SUBSCR
    with (value, container, key) and drop key, container, value; STORE_ATTR drops owner, value
    (review 2026-11-02, G7 2.8 and 2.9); and a dict display, whose pairs are pushed key and value in turn."""
    match s:
        case G.Let(_, op) | G.Do(op):
            if isinstance(op, G.SetItem):
                return [op.value, op.obj, op.key]
            if isinstance(op, G.SetAttr):
                return [op.value, op.obj]
            if isinstance(op, G.BuildMap):           # BUILD_MAP's stack: each key, then its value (RL-1163)
                return [a for pair in zip(op.keys, op.values, strict=True) for a in pair]
            return list(_operands(op))
        case G.Unpack(_, value, _):
            return [value]
        case G.Store(_, v) | G.Return(v):
            return [v]
        case G.Raise(exc, cause, _):
            return [a for a in (exc, cause) if a is not None]
    return []


def _held(s: G.Stmt) -> set[int]:
    """The temporaries whose objects the operation put in a container that holds them now, nothing of the program's having run
    since: a list or tuple display's items, an append's value, the values of a dict display whose keys are distinct exact str
    constants. Not a set's, nor a dict's with other keys: an equal key keeps the new one out, and a replaced value's finaliser
    runs before the release. Not a list appended to itself through one temporary: that release is the container's own."""
    match s:
        case G.Let(_, G.BuildList(items) | G.BuildTuple(items)):
            return _temps(items)
        case G.Let(_, G.BuildMap(keys, values)):
            names = [k.value for k in keys if isinstance(k, G.Const) and type(k.value) is str]
            return _temps(values) if len(set(names)) == len(keys) else set()
        case G.Do(G.ListAppend(target, value)) if value != target:
            return _temps([value])
    return set()


def _ordered_releases(s: G.Stmt, dying: set[int]) -> list[G.Stmt]:
    """What dies at a statement: its operands, last pushed first (an instruction drops its inputs
    in that order), then what it made and nothing uses (released after the inputs, as POP_TOP
    drops a result the instruction pushed after dropping them)."""
    order: list[int] = []
    for a in reversed(_push_order(s)):
        if isinstance(a, G.Temp) and a.n in dying and a.n not in order:
            order.append(a.n)
    order += sorted(dying - set(order), reverse=True)
    held = _held(s)
    return [G.Release(G.Temp(n), n in held) for n in order]


def _moved(call: G.Call | G.CallEx, dying: set[int]) -> tuple[int, ...]:
    """The places of the arguments a call takes over: a temporary that dies at the call and is given once (CPython's CALL
    moves each stack entry into the callee's frame; a temporary given twice is two references there, and stays the
    caller's); of CALL_FUNCTION_EX, its tuple (0) and its dict (1). The callable is not among them."""
    given = [*call.args, *(v for _, v in call.kw)] if isinstance(call, G.Call) else [call.args, call.kwargs]
    numbers = [g.n if isinstance(g, G.Temp) else None for g in given]
    func = call.func.n if isinstance(call.func, G.Temp) else None
    places = tuple(i for i, n in enumerate(numbers)                  # a call's mask has 64 places (rt::Handed)
                   if i < 64 and n is not None and n in dying and numbers.count(n) == 1 and n != func)
    # the callable too, when it dies at a call that is not starred: a bound method may give its self to the frame (-1)
    if isinstance(call, G.Call) and func is not None and func in dying and func not in numbers:
        places = (-1, *places)
    return places


def _max_temp(body: tuple[G.Stmt, ...]) -> int:
    top = 0
    for st in body:
        if isinstance(st, G.Let):
            top = max(top, st.t.n)
        elif isinstance(st, G.Unpack):
            top = max([top, *(t.n for t in st.targets)])
        for name in ("body", "orelse", "finalbody"):
            top = max(top, _max_temp(getattr(st, name, ())))
        if isinstance(st, G.Try):
            for h in st.handlers:
                top = max(top, _max_temp(h.match), _max_temp(h.body))
    return top


class _Pass:
    def __init__(self, first_free: int = 1 << 30) -> None:
        self.holds_all: set[int] = set()
        self.next_temp = first_free

    def block(self, body: tuple[G.Stmt, ...], live_out: frozenset[int], ctx: _Ctx) -> tuple[tuple[G.Stmt, ...], frozenset[int]]:
        out: list[G.Stmt] = []
        live = live_out
        for s in reversed(body):
            new, live = self.stmt(s, live, ctx)
            out[:0] = new
        return tuple(out), live

    def branch(self, body: tuple[G.Stmt, ...], needed: frozenset[int], live_in: frozenset[int],
               skip: frozenset[int] = frozenset()) -> tuple[G.Stmt, ...]:
        """A branch begins by releasing what only the other path needs."""
        drop = set(needed - live_in - skip) - self.holds_all
        return (*_releases(drop), *body)

    def stmt(self, s: G.Stmt, live_after: frozenset[int], ctx: _Ctx) -> tuple[list[G.Stmt], frozenset[int]]:
        match s:
            case G.Line() | G.Delete():
                return [s], live_after
            case G.Release():
                return [], live_after             # the pass places every release itself
            case G.Break():
                return [s], ctx.break_live
            case G.EndLoop():
                return [s], ctx.end_live
            case G.Continue():
                return [s], ctx.head_live
            case G.Return() | G.Raise():
                used, _, _ = _uses(s)
                return [s], frozenset(used) | ctx.holds
            case G.If(t, body, orelse):
                b, in_b = self.block(body, live_after, ctx)
                o, in_o = self.block(orelse, live_after, ctx)
                needed = in_b | in_o
                new = G.If(t, self.branch(b, needed, in_b), self.branch(o, needed, in_o))
                return [new], needed | {t.n}
            case G.IfEnd(t, body, orelse):
                b, in_b = self.block(body, live_after, ctx)
                o, in_o = self.block(orelse, live_after, ctx)
                needed = in_b | in_o
                end = frozenset({t.n})
                # at the end marker the temporary holds nothing; on the other path it holds the
                # next value, released at once when nothing uses it
                stepped = G.IfEnd(t, self.branch(b, needed - end, in_b), self.branch(o, needed | end, in_o))
                return [stepped], needed | end
            case G.Loop(body, holds, orelse):
                hold = frozenset(h.n for h in holds)
                self.holds_all |= hold
                o, in_else = self.block(orelse, live_after, ctx)
                head = hold
                for _ in range(8):                       # to a fixpoint (two rounds suffice for structured code)
                    inner = _Ctx(ctx.holds | hold, live_after | hold, in_else | hold, head)
                    b, in_body = self.block(body, head, inner)
                    new_head = in_body | hold
                    if new_head == head:
                        break
                    head = new_head
                return [G.Loop(b, holds, o)], head
            case G.Try(body, handlers, orelse, finalbody):
                fin, in_fin = self.block(finalbody, live_after, ctx) if finalbody else ((), live_after)
                after = in_fin
                o, in_or = self.block(orelse, after, ctx)
                new_handlers = []
                exc_live: frozenset[int] = in_fin if finalbody else frozenset()
                for h in handlers:
                    hb, in_hb = self.block(h.body, after, ctx)
                    typed = in_hb | ({h.type.n} if h.type is not None else frozenset())
                    m, in_m = self.block(h.match, typed, ctx)
                    new_handlers.append(G.Handler(m, h.type, h.name, hb))
                    exc_live |= in_m
                b, in_body = self.block(body, in_or | exc_live, ctx)
                return [G.Try(b, tuple(new_handlers), o, fin)], in_body | exc_live
        if isinstance(s, G.Do) and not isinstance(s.op, G.OPS_WITHOUT_RESULT):
            # a result the program drops dies after the operation's inputs (POP_TOP comes after
            # the instruction dropped them): the result becomes a temporary released last
            s = G.Let(G.Temp(self.next_temp), s.op)
            self.next_temp += 1
        used, consumed, defined = _uses(s)
        live_before = (live_after - defined) | used
        dying = (used | defined) - live_after - consumed - self.holds_all
        if isinstance(s, G.Let) and isinstance(s.op, (G.Call, G.CallEx)):
            call: G.Call | G.CallEx = s.op
            moved = _moved(call, dying)
            if moved:                              # the call takes them over: no release after it
                s = replace(s, op=replace(call, moved=moved))
                given = [*call.args, *(v for _, v in call.kw)] if isinstance(call, G.Call) else [call.args, call.kwargs]
                dying -= {g.n for i, g in enumerate(given) if i in moved and isinstance(g, G.Temp)}
                if -1 in moved and isinstance(call.func, G.Temp):
                    dying.discard(call.func.n)
        if isinstance(s, G.Let) and isinstance(s.op, G.MakeFunction):
            s = replace(s, op=replace(s.op, code=lifetimes_code(s.op.code)))
        if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.CallInlined):
            s = replace(s, op=replace(s.op, code=lifetimes_code(s.op.code)))
        return [s, *_ordered_releases(s, dying)], frozenset(live_before)


def lifetimes_code(code: G.Code) -> G.Code:
    body, _ = _Pass(_max_temp(code.body) + 1).block(code.body, frozenset(), _Ctx())
    return replace(code, body=body)


@register(PassSpec(
    name="lifetimes", source=Level.L2, target=Level.L2,
    requires=frozenset({Fact.ANF}),
    produces=frozenset({Fact.LIFETIMES_EXPLICIT}),
    obligations=(
        Obligation("wf", "output satisfies wf2 with lifetimes=True"),
        Obligation("semantics", "eval2(lifetimes(m)) == CPython on the lifetime cases (C-9, C-3-01, C-3-12) and the "
                                "release-point probes of pipeline/tests/test_l2.py, and == eval2(m) elsewhere"),
        Obligation("terminates", "structural recursion; the loop fixpoint grows a finite set of temporaries"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l2.py", "pipeline/tests/test_temp_slots.py", "pipeline/tests/test_item_lifetime.py", "make eval2-corpus", "make compiled-corpus"),
))
def lifetimes(m: G.Module) -> G.Module:
    return replace(m, code=lifetimes_code(m.code))
