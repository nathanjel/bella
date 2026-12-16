"""Review A62 (codex gpt-6.3-astra, high effort: the validation of the `methods` plan of 2026-12-16 at `117ca58`): the finding
of the code as it stands, fixed.

* RL-1235 (older, `9b31b27`, the integer-loop slice's views): a typed body reads a frame local's exact int as a view (an `Obj`
  the local's own reference keeps); a store to the local before the view's last use (`x + (x := 7)`) let go of a big int the
  view still named, and `+` read freed memory. L3 now gives such a load a count of its own, and wf4 refuses a view read after
  what it views was assigned, moved or let go of, on every path."""
from __future__ import annotations

import pytest

from pipeline.l4 import grammar as C
from pipeline.l4.wf import WellFormednessError, check
from pipeline.tests.test_loop_regions import same_regions
from pipeline.tests.test_typed_slice import _HAVE_CXX


def test_rl_1235_a_local_stored_while_a_view_of_it_is_pending() -> None:
    """A big int that only the parameter holds (the call hands the argument over), stored over by a walrus before `+` or `-` reads
    the view of it: in the right operand itself, past a third operand, in an arm of a conditional, and a range loop whose body
    rebinds its bound's local (an immediate's: nothing to free, the row holds the loop's reading of it). CPython loads each
    with LOAD_FAST (owned)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        def walrus(x: int) -> int:
            for i in range(1):
                return x + (x := 7)
            return 0


        def past(x: int, y: int) -> int:
            for i in range(1):
                return x + ((y - 1) + (x := 7)) + x
            return 0


        def arm(x: int, k: int) -> int:
            for i in range(1):
                return x - (((x := 5) if k > 1 else 6) + 1) + x
            return 0


        def bound(n: int) -> int:
            total = 0
            for i in range(n):
                n = n + i
                total = total + n
            return total + n


        for k in range(4):
            print(walrus((1 << 100) + k), past((1 << (100 + k)) + 3, 1 << 200), arm((1 << 90) + k, k), bound(5 + k))
    ''', {}, typed=frozenset({"walrus", "past", "arm", "bound"}))


def _wf(body: list[C.CStmt]) -> None:
    check(tuple(body), {"x", "c", "y"}, {"boxed_1"})


VIEW = C.CDecl("Obj", "v", C.CMethod(C.CName("x"), "get"), const=True)
READ_V = C.CExprStmt(C.CCall("rt::add_fast", (C.CName("v"), C.CCall("Obj::small", (C.CInt(1),)))))
GIVE_X = C.CAssign("x", C.CCall("rt::None", ()))


def _loop(*body: C.CStmt) -> C.CFor:
    return C.CFor(C.CDecl("std::int64_t", "k", C.CInt(0)), (C.CStep("k", 1),), tuple(body))


@pytest.mark.parametrize("label, body", [
    ("assigned, then read", [VIEW, GIVE_X, READ_V]),
    ("moved, then read", [VIEW, C.CExprStmt(C.CCall("std::move", (C.CName("x"),))), READ_V]),
    ("released, then read", [VIEW, C.CExprStmt(C.CMethod(C.CName("x"), "release")), READ_V]),
    ("reset, then read", [VIEW, C.CExprStmt(C.CMethod(C.CName("x"), "reset")), READ_V]),
    ("let go of, then read", [VIEW, C.CRelease("x"), READ_V]),
    ("assigned in an if's arm, read after the if", [VIEW, C.CIf(C.CName("c"), (GIVE_X,), ()), READ_V]),
    ("assigned at a turn's end, read at the next turn", [VIEW, _loop(C.CIf(C.CName("c"), (C.CBreak(),), ()), READ_V, GIVE_X)]),
    ("assigned in a loop, read after it", [VIEW, _loop(GIVE_X, C.CBreak()), READ_V]),
])
def test_rl_1235_wf4_refuses_a_view_read_after_its_value_goes(label: str, body: list[C.CStmt]) -> None:
    with pytest.raises(WellFormednessError, match="v is read after x, whose value it views, was assigned or let go of"):
        _wf(body)


@pytest.mark.parametrize("label, body", [
    ("read, then assigned", [VIEW, READ_V, GIVE_X]),
    ("an arm that assigns leaves by goto", [VIEW, C.CIf(C.CName("c"), (GIVE_X, C.CGoto("boxed_1")), ()), READ_V]),
    ("a view made at each turn after the assignment", [_loop(C.CIf(C.CName("c"), (C.CBreak(),), ()), GIVE_X, VIEW, READ_V)]),
    ("a view of another name", [VIEW, C.CAssign("y", C.CCall("rt::None", ())), READ_V]),
])
def test_rl_1235_wf4_accepts_a_view_read_while_its_value_is_held(label: str, body: list[C.CStmt]) -> None:
    _wf(body)
