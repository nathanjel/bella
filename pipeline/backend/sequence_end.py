"""Select the boxed entries that can report an old sequence's end to their caller (Question 106)."""
from __future__ import annotations

from collections.abc import Iterator

from pipeline.l2 import grammar as G
from pipeline.passes.spec import Fact, Level, Obligation, PassSpec, register
from validation.sequence_end import SequenceEnd, StatementPath, Tail, check_sequence_end


def _tails(body: tuple[G.Stmt, ...], parent: StatementPath = (), field: str = "body") -> Iterator[Tail]:
    # Work backwards from a return through its operand releases. The checker verifies the exact
    # definitions, parameter, release order, result and enclosing regions independently.
    for i, stmt in enumerate(body):
        if isinstance(stmt, G.If):
            path = (*parent, (field, i))
            yield from _tails(stmt.body, path, "body")
            yield from _tails(stmt.orelse, path, "orelse")
        if not isinstance(stmt, G.Return):
            continue
        span: list[tuple[int, G.Let]] = []
        for j in range(i - 1, -1, -1):
            s = body[j]
            if isinstance(s, G.Let):
                span.append((j, s))
                if len(span) == 3:
                    (index, item), (_, key), (_, data) = span
                    if isinstance(item.op, G.GetItem) and item.t == stmt.value:
                        yield Tail(item, data, key, stmt, (*parent, (field, index)))
                    break
            elif not isinstance(s, G.Release):
                break


@register(PassSpec(
    name="sequence-end", source=Level.L2, target=Level.L2,
    requires=frozenset({Fact.NAMES_RESOLVED, Fact.ANF, Fact.LIFETIMES_EXPLICIT}),
    obligations=(
        Obligation("wf", "read checked L2 without changing it or its lifetime and line facts"),
        Obligation("fact_sound", "validation.sequence_end checks the operand definitions and the unprotected return path"),
        Obligation("semantics", "only the exact list miss in a sequence step leaves exceptionally by output parameter"),
        Obligation("terminates", "structural descent through ordinary branches and bounded backwards scans"),
    ),
    status="tested", evidence=("pipeline/tests/test_getitem_iteration.py", "conformance/cases/C-6-46"),
))
def sequence_end(code: G.Code) -> SequenceEnd | None:
    if code.kind not in ("function", "lambda") or len(code.params) < 2:
        return None
    tails = tuple(t for t in _tails(code.body) if check_sequence_end(code, SequenceEnd(code.qualname, (t,))))
    return SequenceEnd(code.qualname, tails) if tails else None
