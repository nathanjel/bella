"""Check an error-output entry against the actual statements of one lifetime-checked L2 function."""
from __future__ import annotations

from dataclasses import dataclass

from pipeline.l2 import grammar as G
from pipeline.l2.views import lists

type StatementPath = tuple[tuple[str, int], ...]    # from Code, then through ordinary If arms


@dataclass(frozen=True)
class Tail:
    item: G.Let
    receiver: G.Let
    parameter: G.Let
    result: G.Return
    path: StatementPath


@dataclass(frozen=True)
class SequenceEnd:
    function: str
    tails: tuple[Tail, ...]


def _temp(t: G.Atom) -> bool:
    return type(t) is G.Temp and type(t.n) is int and type(t.type) is str


def _load(op: G.Op) -> bool:
    return (type(op) is G.Load and type(op.view) is bool and type(op.bound) is bool
            and type(op.ref) is G.NameRef and all(type(x) is str for x in
                (op.ref.kind, op.ref.id, op.ref.then, op.ref.mapping, op.ref.type)))


def _shape(t: Tail) -> bool:
    """Check all record fields before using their equality (in particular True == 1)."""
    if not (type(t) is Tail and type(t.path) is tuple and t.path and
            all(type(step) is tuple and len(step) == 2 and type(step[0]) is str and type(step[1]) is int
                for step in t.path)):
        return False
    if not all(type(s) is G.Let and _temp(s.t) for s in (t.item, t.receiver, t.parameter)):
        return False
    item, data = t.item.op, t.receiver.op
    return (type(t.result) is G.Return and _temp(t.result.value)
            and type(item) is G.GetItem and _temp(item.obj) and _temp(item.key)
            and _load(t.parameter.op)
            and (_load(data) or (type(data) is G.GetAttr and type(data.name) is str
                                 and type(data.cache) is int and type(data.method) is bool
                                 and (_temp(data.obj) or type(data.obj) is G.Const))))


def _release(stmt: G.Stmt, t: G.Temp) -> bool:
    return type(stmt) is G.Release and stmt.held is False and _temp(stmt.t) and stmt.t == t


def _check(code: G.Code, tail: Tail, params: set[str]) -> bool:
    # Resolve the address in the tree, never in the emitter's folded windows or copies of a finally.
    body = code.body
    field, i = tail.path[0]
    if field != "body" or not 0 <= i < len(body):
        return False
    for field, index in tail.path[1:]:
        branch = body[i]
        if type(branch) is not G.If or field not in ("body", "orelse"):
            return False
        body = branch.body if field == "body" else branch.orelse
        i = index
        if not 0 <= i < len(body):
            return False
    if body[i] is not tail.item:
        return False
    op = tail.item.op
    if type(op) is not G.GetItem or op.obj != tail.receiver.t or op.key != tail.parameter.t:
        return False
    # The two definitions reach the subscript in the same straight-line span.
    if i < 2 or body[i - 1] is not tail.parameter:
        return False
    j = i - 2
    while j > 0 and type(body[j]) is G.Release:
        j -= 1
    if body[j] is not tail.receiver:
        return False
    data = tail.receiver.op
    key = tail.parameter.op
    if not ((type(data) is G.GetAttr and not data.method) or (type(data) is G.Load and data.ref.kind == "local")):
        return False
    if not (type(key) is G.Load and key.ref.kind == "local" and key.ref.id in params):
        return False
    return (i + 3 < len(body) and _release(body[i + 1], tail.parameter.t) and _release(body[i + 2], tail.receiver.t)
            and body[i + 3] is tail.result and tail.result.value == tail.item.t)


def check_sequence_end(code: G.Code, cert: SequenceEnd) -> bool:
    """The failed operation can leave directly. Its two live operands die by the ordinary region destructors;
    the frame leaves exceptionally. Exact list, immediate int and bounds are still checked dynamically."""
    if not (type(cert) is SequenceEnd and type(cert.function) is str and type(cert.tails) is tuple
            and cert.tails and all(_shape(t) for t in cert.tails)):
        return False
    params = {p.name for p in code.params if p.kind in ("positional-only", "positional-or-keyword")}
    if not (code.kind in ("function", "lambda") and not dict(code.meta).get("inlined") and len(params) >= 2
            and cert.function == code.qualname):
        return False
    # Even on input bypassing wf2, reject a second occurrence anywhere, including in protected code.
    counts = dict.fromkeys((id(t.item) for t in cert.tails), 0)
    for block in lists(code.body):
        for stmt in block:
            if id(stmt) in counts:
                counts[id(stmt)] += 1
    return (len(counts) == len(cert.tails) and all(n == 1 for n in counts.values())
            and all(_check(code, t, params) for t in cert.tails))
