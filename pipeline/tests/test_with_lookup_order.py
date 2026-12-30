"""Language Reference, compound_stmts.rst, The with statement and The async with statement.

One program on all four legs. Each pair holds CPython 3.15.2 first and the manual second.
A minus sign marks the finalizer of a manager, a bound callable or the enter result.
"""
from itertools import product
from pathlib import Path

import pytest

from pipeline.tests.test_async_define import PY, legs, run

HERE = Path(__file__).parent
# CPython 3.15.2 first, Language Reference second. "instance" and "missing"
# have identical effects, since the special lookup only sees the class.
MISSING = "-manager TypeError"
MISSING_ENTER = "get-exit -manager -exit TypeError"
MISSING_EXIT = "get-enter -manager -enter TypeError"
ENTER_RAISES = "get-enter -manager LookupError"
EXIT_RAISES = "get-exit -manager OSError"
ENTER_RETAINS = "get-enter LookupError -manager"
EXIT_RETAINS = "get-exit OSError -manager"
FAILURES = {
    ("class", "missing"): (MISSING, MISSING_EXIT),
    ("class", "raises"): (EXIT_RAISES, "get-enter get-exit -manager -enter OSError"),
    ("class", "retains"): (EXIT_RETAINS, "get-enter get-exit -enter OSError -manager"),
    ("missing", "class"): (MISSING_ENTER, MISSING),
    ("missing", "missing"): (MISSING, MISSING),
    ("missing", "raises"): (EXIT_RAISES, MISSING),
    ("missing", "retains"): (EXIT_RETAINS, MISSING),
    ("raises", "class"): ("get-exit get-enter -manager -exit LookupError", ENTER_RAISES),
    ("raises", "missing"): (MISSING, ENTER_RAISES),
    ("raises", "raises"): (EXIT_RAISES, ENTER_RAISES),
    ("raises", "retains"): (EXIT_RETAINS, ENTER_RAISES),
    ("retains", "class"): ("get-exit get-enter -exit LookupError -manager", ENTER_RETAINS),
    ("retains", "missing"): (MISSING, ENTER_RETAINS),
    ("retains", "raises"): (EXIT_RAISES, ENTER_RETAINS),
    ("retains", "retains"): (EXIT_RETAINS, ENTER_RETAINS),
}
GET = ("get-exit get-enter", "get-enter get-exit")
TWO = ("make1 get-exit1 get-enter1 -manager1 enter1 -enter1",
       "make1 get-enter1 get-exit1 -manager1 enter1 -enter1")
TAIL = {
    "one": "-enter -value body exit NoneType -exit",
    "as": "-enter bound body exit NoneType -exit after -value",
    "bad-target": "-enter -value exit TypeError -exit TypeError",
    "error": "-enter -value body exit KeyError -exit KeyError",
    "suppress": "-enter -value body exit KeyError -exit",
    "call-fails": "-exit ValueError -enter",
    "gen": "-enter -value pause body exit NoneType -exit",
}


def expected(side: int, *, eval1: bool = False) -> list[str]:
    out = ["plain 7"]
    places = ("class", "instance", "missing", "raises", "retains")
    for statement in ("sync", "async"):
        for enter, leave in product(places, repeat=2):
            if enter == leave == "class":
                events = f"{GET[side]} -manager enter {TAIL['one']}"
            else:
                events = FAILURES[enter.replace("instance", "missing"), leave.replace("instance", "missing")][side]
            out.append(f"{statement} one {enter} {leave} make {events} end")
        for mode in ("as", "two", "parens", "nested", "bad-target", "error", "suppress", "call-fails", "gen"):
            if mode in ("two", "parens", "nested"):
                a = TWO[side]
                b = a.replace("1", "2")
                end = "body exit2 NoneType -exit2 exit1 NoneType -exit1"
                if mode == "parens":
                    events = f"{a} {b} bound12 {end} -value2 -value1"
                else:
                    events = f"{a} -value1 {b} -value2 {end}"
            else:
                tail = TAIL[mode]
                # Pre-existing in eval1 only. A failed tuple item store holds the value through the handler.
                if mode == "bad-target" and eval1:
                    tail = "-enter exit TypeError -exit TypeError -value"
                events = f"make {GET[side]} -manager enter {tail}"
            out.append(f"{statement} {mode} class class {events} end")
    return out


# The original async statement sweeps. Keep the same rows, including the module-level
# synchronous statement and the descriptor that keeps its manager in a traceback.
PLACES = ("class", "instance", "missing")
LOOKUPS = list(product(PLACES, PLACES, ("", "__aenter__", "__aexit__")))
HANDLES = list(product((False, True), (False, True), ("missing", "instance", "raises", "retains")))


def lookup_lines(side: int) -> list[str]:
    enter = "lookup __aenter__ True"
    leave = "lookup __aexit__ True"
    called = ["call __aenter__ 0", "bound 1", "call __aexit__ 3", "StopIteration"]
    both = {
        "": ([leave, enter, *called], [enter, leave, *called]),
        "__aenter__": ([leave, enter, "OSError"], [enter, "OSError"]),
        "__aexit__": ([leave, "OSError"], [enter, leave, "OSError"]),
    }
    out = []
    for a, b, fail in LOOKUPS:
        out.append(f"{a} {b} {fail or 'ok'}")
        if a == b == "class":
            out.extend(both[fail][side])
        elif a == "class" and side == 1:
            out.extend([enter, "OSError" if fail == "__aenter__" else "TypeError"])
        elif b == "class" and side == 0:
            out.extend([leave, "OSError" if fail == "__aexit__" else "TypeError"])
        else:
            out.append("TypeError")
    return out


def handle_lines(side: int) -> list[str]:
    out = []
    for asynchronous, enter, mode in HANDLES:
        names = ("__aexit__", "__aenter__") if asynchronous else ("__exit__", "__enter__")
        failing, other = names[enter], names[not enter]
        out.append(f"row {failing} {mode}")
        first = [] if mode in ("instance", "missing") else [f"get {failing}"]
        second = [f"get {other}", *first]
        error = "LookupError" if first else "TypeError"
        if mode == "retains":
            first.extend([error, "manager"])
            second.extend([f"drop {other}", error, "manager"])
        else:
            first.extend(["manager", error])
            second.extend(["manager", f"drop {other}", error])
        out.extend(first if enter == side else second)
        out.append("end")
    return out


def program() -> str:
    statements = HERE / "async_statements"
    paths = [HERE / "with_lookup_order.txt", statements / "lookup.txt", statements / "handles.txt"]
    return "\n".join(path.read_text() for path in paths)


def output(side: int, *, eval1: bool = False) -> tuple[int, str, str]:
    lines = expected(side, eval1=eval1) + lookup_lines(side) + handle_lines(side)
    return 0, "\n".join(lines) + "\n", ""


def test_with_lookup_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    source = tmp_path / "prog.py"
    source.write_text(program())
    assert run([*PY, str(source)]) == output(0)
    first, second, compiled = legs(source)
    assert run(first) == output(1, eval1=True)
    assert run(second) == output(1)
    assert run(compiled) == output(1)
