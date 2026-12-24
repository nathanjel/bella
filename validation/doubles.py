"""Refute a double arm by interpreting its source rows against checked L2 liveness.

No selection heuristic is a premise. Outside owners are invariant (except
the one native abs callable). Views already have their original backing
slots. Every other private owner must be reconstructed at an operation miss.
"""
from __future__ import annotations

import math

from pipeline.l2 import grammar as G
from pipeline.l3.doubles import Certificate
from pipeline.l4.layout import Body, Layout, Path


class InvalidDoubles(Exception):
    pass


def require(ok: bool, why: str) -> None:
    if not ok:
        raise InvalidDoubles(why)


def check(code: G.Code, layout: Layout, body: Body, path: Path, indices: tuple[int, ...], cert: Certificate) -> None:
    require(code.kind == "function" and not dict(code.meta).get("inlined"), "suspending or inlined frame")
    require(any(path[:len(p)+1] == (*p, "body") for p in layout.loops), "outside a loop")
    require(tuple(a.at for a in cert.actions) == indices and bool(indices), "action cover")
    hidden = dict(code.meta).get("hidden", frozenset())
    ordinary = set(code.varnames).intersection(layout.frame).difference(code.cellvars, code.freevars, layout.stack)
    if isinstance(hidden, frozenset):
        ordinary.difference_update(hidden)
    first = layout.steps.get((*path, indices[0]))
    if first is None:
        raise InvalidDoubles("unreachable entry")
    outside = set(first.before)
    live: set[int] = set()
    result: set[int] = set()
    reads: set[str] = set()
    killed: set[str] = set()
    absolute = None

    def operand(a: G.Atom) -> None:
        if isinstance(a, G.Temp):
            require(a.n in live, "operand outside the cache")
        else:
            x = a.value
            if type(x) is not float:
                raise InvalidDoubles("non-float literal")
            _, exponent = math.frexp(x)
            require((x == 0 and math.copysign(1, x) > 0) or
                    (math.isfinite(x) and -254 <= exponent <= 257 and x != 2.0**-255), "literal outside word")

    for action in cert.actions:
        i = action.at
        step = layout.steps.get((*path, i))
        if step is None:
            raise InvalidDoubles("unreachable row")
        require(step.before == outside | live | result, "live-in")
        s = body[i]
        fit = False
        restore: tuple[int, ...] = ()
        if isinstance(s, G.Release):
            require(not s.held and s.t.n in live, "release of an external owner")
            live.remove(s.t.n)
            kind = "drop"
        elif result:
            raise InvalidDoubles("crossed a terminal result")
        elif isinstance(s, G.Line):
            kind = "line"
        elif isinstance(s, G.Store):
            require(s.ref.kind == "local" and s.ref.id in ordinary, "nonlocal store")
            require(isinstance(s.value, G.Temp) and live == {s.value.n}, "outstanding value at store")
            live.clear()
            killed.add(s.ref.id)
            kind = "publish"
        elif isinstance(s, G.Let):
            n, op = s.t.n, s.op
            require(n not in step.before and n not in layout.truths, "not a fresh object")
            if isinstance(op, G.Load):
                name = op.ref.id
                require(op.ref.kind == "local" and name in ordinary, "nonlocal read")
                if name not in killed:
                    reads.add(name)
                require(layout.views.get(n, name) == name, "wrong backing slot")
                live.add(n)
                kind = "load"
            elif isinstance(op, G.Compare):
                require(op.op in {"<", "<=", ">", ">=", "==", "!="}, "comparison")
                operand(op.a)
                operand(op.b)
                result.add(n)
                kind = "compare"
            else:
                fit = True
                restore = tuple(sorted(t for t in step.before if t not in outside and t not in layout.views))
                if isinstance(op, (G.Binary, G.InPlace)):
                    operand(op.a)
                    operand(op.b)
                    kind = op.op.rstrip("=")
                    require(kind in {"+", "-", "*", "/"} or
                            (kind == "**" and isinstance(op.b, G.Const) and op.b.value == 0.5), "binary operator")
                    live.add(n)
                elif isinstance(op, G.Unary) and op.op == "-":
                    operand(op.a)
                    kind = "negate"
                    live.add(n)
                elif isinstance(op, G.Call) and isinstance(op.func, G.Temp):
                    absolute = op.func.n
                    require(i == indices[-1] and absolute in outside and absolute not in layout.views
                            and not op.method and not op.kw and op.moved == (-1, 0) and len(op.args) == 1, "abs handover")
                    arg = op.args[0]
                    require(isinstance(arg, G.Temp) and live == {arg.n} and arg.n not in layout.views, "abs argument")
                    outside.remove(absolute)
                    live.clear()
                    result.add(n)
                    kind = "abs"
                else:
                    raise InvalidDoubles("effect inside arithmetic")
        else:
            raise InvalidDoubles("nonarithmetic statement")
        require(action.kind == kind and action.fit is fit, "wrong operation, publication or result guard")
        require(action.restore == restore, "missing or extra miss owner")
        require(step.success == frozenset(outside | live | result), "live-out")
    require(not live and bool(reads), "unpublished exit or missing guard")
    require(cert.inputs == tuple(sorted(reads)) and cert.outputs == tuple(sorted(killed - reads)), "entry guards")
    require(cert.absolute == absolute, "callable identity")
