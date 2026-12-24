"""Straight arithmetic stretches in a loop's existing boxed body (Question 109).

A turn has no incoming cache. Even a continue, an observer or a different
binding on the backedge therefore needs no fixpoint. Each accepted prefix
ends with all its private temporaries dead or one ordinary result installed.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass

from pipeline.l2 import grammar as G
from pipeline.l2.views import fast_locals
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register


def double_locals_on() -> bool:
    value = os.environ.get("BELLA_DOUBLE_LOCALS", "on")
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_DOUBLE_LOCALS is {value!r}: it is on or off")
    return value == "on" and os.environ.get("BELLA_FLOAT_WORDS") != "off"


@dataclass(frozen=True)
class Action:
    at: int
    kind: str                          # load, line, drop, publish, compare, or arithmetic operator
    fit: bool = False
    restore: tuple[int, ...] = ()      # live counted temporaries before the ordinary operation


@dataclass(frozen=True)
class Certificate:
    inputs: tuple[str, ...]            # exact words, unpacked once
    outputs: tuple[str, ...]           # killed before read, old word or Unset
    absolute: int | None               # already loaded callable, consumed at the last operation
    actions: tuple[Action, ...]


def _fits(a: G.Atom, live: set[int]) -> bool:
    if isinstance(a, G.Temp):
        return a.n in live
    v = a.value
    if type(v) is not float:
        return False
    return (v == 0.0 and math.copysign(1, v) > 0) or (2.0**-255 <= abs(v) < 2.0**257 and v != 2.0**-255)


@dataclass(frozen=True)
class Stretch:
    code: G.Code
    body: tuple[G.Stmt, ...]
    start: int


@register(PassSpec(
    name="double-locals", source=Level.L2, target=Level.L3,
    requires=frozenset({Fact.NAMES_RESOLVED, Fact.ANF, Fact.LIFETIMES_EXPLICIT, Fact.VIEWS_MARKED}),
    produces=frozenset({Fact.DOUBLE_LOCALS}),
    obligations=(
        Obligation("wf", "One straight cover in a nonsuspending loop, no branch into a private temporary's lifetime."),
        Obligation("semantics", "Evaluate in source order, publish every store and preserve lines, operands and owners on every exit."),
        Obligation("fact_sound", "Guard exact float words, check each result and reconstruct the live slots on a miss."),
        Obligation("terminates", "A forward scan bounded by the containing statement list."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("conformance/cases/C-6-47", "validation/tests/test_control_plan.py", "refmodel/tests/test_control.py",
              "pipeline/tests/test_double_locals.py"),
))
def select(place: Stretch) -> Certificate | None:
    """Return a prefix starting at a local load. A type is a cost hint only.
    Reject a store with any other private value pending (including a walrus).
    A comparison returns the actual bool to the ordinary truth or store.
    """
    code, body, start = place.code, place.body, place.start
    if not isinstance(first := body[start], G.Let) or not isinstance(first.op, G.Load) or first.op.ref.kind != "local":
        return None
    local = fast_locals(code)
    views: set[int] = set()
    inputs: set[str] = set()
    outputs: set[str] = set()
    live: set[int] = set()
    actions: list[Action] = []
    end = 0
    hint = False
    profitable = False
    arithmetic = False
    absolute = None
    comparison = None
    # Bound speculative work even on an exceptionally long, unsuitable expression.
    for i in range(start, min(start + 128, len(body))):
        s = body[i]
        if isinstance(s, G.Release) and not s.held and s.t.n in live:
            live.remove(s.t.n)
            actions.append(Action(i, "drop"))
            if comparison is not None and not live:
                end = len(actions)
                profitable = hint
                break
        elif comparison is not None:
            break
        elif isinstance(s, G.Line):
            actions.append(Action(i, "line"))
        elif isinstance(s, G.Store):
            if (s.ref.kind != "local" or s.ref.id not in local or not isinstance(s.value, G.Temp)
                    or live != {s.value.n} or not arithmetic):
                break
            if s.ref.id not in inputs:
                outputs.add(s.ref.id)
            actions.append(Action(i, "publish"))
            live.clear()
            arithmetic = False
            end = len(actions)
            profitable = hint
        elif isinstance(s, G.Let):
            op = s.op
            hint |= s.t.type == "float"
            if isinstance(op, G.Load) and op.ref.kind == "local" and op.ref.id in local:
                if op.ref.id not in outputs:
                    inputs.add(op.ref.id)
                if op.view:
                    views.add(s.t.n)
                actions.append(Action(i, "load"))
            elif isinstance(op, (G.Binary, G.InPlace, G.Compare)) and _fits(op.a, live) and _fits(op.b, live):
                hint |= isinstance(op.a, G.Const) or isinstance(op.b, G.Const)
                if isinstance(op, G.Compare):
                    if op.op not in ("==", "!=", "<", ">", "<=", ">="):
                        break
                    actions.append(Action(i, "compare"))
                    comparison = i
                    continue
                token = op.op.removesuffix("=")
                if token not in ("+", "-", "*", "/") and not (
                        token == "**" and isinstance(op.b, G.Const) and op.b.value == 0.5):
                    break
                actions.append(Action(i, token, True, tuple(sorted(live - views))))
                arithmetic = True
            elif isinstance(op, G.Unary) and op.op == "-" and _fits(op.a, live):
                actions.append(Action(i, "negate", True, tuple(sorted(live - views))))
                arithmetic = True
            elif (isinstance(op, G.Call) and i == start + 1 and start and isinstance(prev := body[start-1], G.Let)
                  and isinstance(prev.op, G.Load) and prev.op.ref.kind == "global" and prev.op.ref.id == "abs"
                  and op == G.Call(prev.t, (first.t,), moved=(-1, 0))):
                hint = True
                absolute = prev.t.n
                actions.append(Action(i, "abs", True, (first.t.n,)))
                end = len(actions)
                profitable = hint
                break
            else:
                break
            live.add(s.t.n)
        else:
            break
    if not profitable:
        return None
    # A rejected suffix can have introduced further inputs. Only the
    # accepted prefix may ask about bindings at entry.
    guards = {s.op.ref.id for a in actions[:end] if isinstance(s := body[a.at], G.Let) and isinstance(s.op, G.Load)}
    return Certificate(tuple(sorted(inputs & guards)), tuple(sorted(outputs)), absolute, tuple(actions[:end]))
