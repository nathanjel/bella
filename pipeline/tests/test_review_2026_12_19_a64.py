"""Reviews A64 (codex gpt-6.3-astra and agy gemini-4-neon, each an analysis of its own at `be4874f`) and the session's sweep before
them: where CPython 3.15.2 lets a value go at a point its compiler gives no line (D-54, the author's decision on Question 94;
RL-1236, RL-1237, RL-1238).

One program, each row a function whose values warn at their caller's line as they die. A compiled program's rows are CPython's, but
that a line -1 is a line of the function; which rows have one is written here, so that a move of the pin, or of the compiler, shows.

* RL-1236: the discarded result of an expression statement that joins branches (a conditional expression, `and`, `or`, a chained
  comparison, a guarded call of a generator expression), by what follows it; an exception let go of after such a statement;
* RL-1237: a failed comprehension's partial result;
* RL-1238: a loop's iterator on its way out through a `finally` that ends in a branch, inside a `with`."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX

HEAD = '''
import warnings
from collections.abc import Callable, Iterable, Iterator
from types import TracebackType


class Logged:
    def __init__(self, value: str) -> None:
        self.value = value

    def __lt__(self, other: Logged) -> Logged:
        return Logged(self.value + "<" + other.value)

    def __bool__(self) -> bool:
        return not self.value.startswith("no")

    def __del__(self) -> None:
        warnings.warn(self.value, stacklevel=2)


class Held:
    def __enter__(self) -> None:
        return None

    def __exit__(self, t: type[BaseException] | None, e: BaseException | None, tb: TracebackType | None) -> None:
        return None


class Counting:
    def __init__(self, name: str) -> None:
        self.name = name
        self.n = 0

    def __iter__(self) -> Iterator[int]:
        return self

    def __next__(self) -> int:
        self.n += 1
        return self.n

    def __del__(self) -> None:
        warnings.warn(self.name, stacklevel=2)


class Problem(Exception):
    def __del__(self) -> None:
        warnings.warn("problem", stacklevel=2)


A, B, C, N = Logged("A"), Logged("B"), Logged("C"), Logged("no")


def made(i: int) -> Logged:
    if i == 2:
        raise ValueError(i)
    return Logged("item" + str(i))


def wrapped(items: Iterable[Logged]) -> list[Logged]:
    return [*items]


def first_of(items: Iterable[Logged]) -> Logged:
    return [*items][0]


def through(x: int, list: Callable[[Iterable[Logged]], object], label: str) -> None:
    x or list(Logged(label) for i in range(1))
    return


def any_of(any: Callable[[Iterable[Logged]], object]) -> None:
    any(Logged("shadow") for i in range(1))
    print("next")


def run(name: str, f: Callable[[int], object], first: int) -> None:
    for flag in (1, 0):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            f(flag)
        print("row", name, flag, [(str(w.message), w.lineno - first if w.lineno > 0 else -1) for w in seen])


def filtered(f: Callable[[int], object]) -> None:
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("default")
        f(1)
        f(0)
    print("filtered", len(seen))
'''
IF = ['(Logged("a")', " if flag > 0 else", ' Logged("b"))']
AND, OR, CHAIN = ["flag == 1 and Logged('a')"], ["flag == 9 or Logged('a')"], ["A < B < C"]
NEXT = ["print('next')"]


def _in(head: str, body: list[str], after: tuple[str, ...] = ()) -> list[str]:
    return [head, *("    " + s for s in body), *after]


def _of(name: str) -> list[str]:
    return [f"{name}(Logged('g' + str(i)) for i in range(2))"]


def _raising(comprehension: str) -> list[str]:
    return ["try:", f"    x = {comprehension}", "    print(len(x))", "except ValueError:", "    print('raised')"]


# a row's body, and whether CPython 3.15.2 lets one of its values go at no line
ROWS: dict[str, tuple[list[str], bool]] = {
    "if_next": ([*IF, *NEXT], True), "if_last": (IF, False), "if_pass": ([*IF, "pass"], False), "if_return": ([*IF, "return flag"], False),
    "if_return_sum": ([*IF, "return flag + flag * 3 - 1"], True), "if_assign": ([*IF, "x = flag"], True),
    "if_one_line": (['Logged("a") if flag > 0 else Logged("b")', *NEXT], True),
    "if_for_last": (_in("for i in range(2):", IF), False), "if_break": (_in("for i in range(2):", [*IF, "break"]), True),
    "if_arm": (_in("if flag != 5:", IF), True), "if_arm_with_else": ([*_in("if flag != 5:", IF), "else:", "    print(5)", *NEXT], False),
    "if_try": ([*_in("try:", IF), "except ValueError:", "    pass"], False), "if_with": (_in("with Held():", IF), True),
    "and_next": ([*AND, *NEXT], True), "and_last": (AND, False), "or_next": ([*OR, *NEXT], True), "or_last": (OR, False),
    "or_return": ([*OR, "return flag"], True), "chain_next": ([*CHAIN, *NEXT], True), "chain_short": (["N < B < C", *NEXT], True),
    "chain_last": (CHAIN, False), "single_next": (["A < B", *NEXT], False),
    "list_next": ([*_of("list"), *NEXT], True), "list_last": (_of("list"), False), "tuple_next": ([*_of("tuple"), *NEXT], True),
    "set_next": (["set(Logged('g') for i in range(1))", *NEXT], True), "all_next": ([*_of("all"), *NEXT], False),
    "any_next": ([*_of("any"), *NEXT], False), "any_shadowed": (["any_of(first_of)"], True), "sorted_next": (["sorted(Logged('s') for i in range(1))", *NEXT], False),
    "call_next": (["Logged('call')", *NEXT], False), "walrus_next": (["(x := Logged('w') if flag else Logged('v'))", *NEXT], False),
    "by_builtin": (["through(0, list, 'builtin')"], False), "by_wrapper": (["through(0, wrapped, 'wrapper')"], True),
    "handler_last": ([*_in("try:", ["raise Problem()"]), "except Problem as e:", "    flag or flag", *NEXT], True),
    "handler_call": ([*_in("try:", ["raise Problem()"]), "except Problem as e:", "    print('handled')", *NEXT], False),
    "comp_list": (_raising("[made(i) for i in range(4)]"), True), "comp_dict": (_raising("{i: made(i) for i in range(1, 4)}"), True),
    "comp_shadowing": (["i = 9", *_raising("[made(i) for i in range(1, 4)]"), "print(i)"], True),
    "comp_iterator": (_raising("[made(i) for i in Counting('iterator')]"), True),
    "loop_return": (["for i in Counting('loop'):", "    return i", "return 0"], False),
    "loop_finally": (["for i in Counting('loop'):", "    try:", "        return i", "    finally:", "        if flag:", "            print(i)", "return 0"], False),
    "loop_finally_with": (["with Held():", "    for i in Counting('loop'):", "        try:", "            return i", "        finally:", "            if flag:",
                           "                print(i)", "return 0"], True),
}


def _program() -> str:
    out = HEAD.split("\n")
    calls = []
    for name, (body, _) in ROWS.items():
        returns = "int" if any(s.strip().startswith("return") for s in body) else "None"
        out += ["", f"def {name}(flag: int) -> {returns}:"]
        calls.append(f'run("{name}", {name}, {0 if name in ("any_shadowed", "by_builtin", "by_wrapper") else len(out)})')
        out += ["    " + s for s in body]
    same_text = ["", "def same_text(flag: int) -> None:", "    (Logged('same')", "     if flag > 0 else", "     Logged('same'))", *("    " + s for s in NEXT), ""]
    return "\n".join([*out, *same_text, *calls, "filtered(same_text)", ""])


def _rows(text: str) -> dict[tuple[str, str], list[tuple[str, int]]]:
    return {(w[1], w[2]): ast.literal_eval(w[3]) for w in (line.split(" ", 3) for line in text.splitlines() if line.startswith("row "))}


def test_d_54_where_cpython_lets_a_value_go_at_no_line() -> None:
    """Every death is at CPython's moment, and at CPython's line but where that is -1; the rows with a -1 are those of ROWS; and
    the default filter shows a warning of one text from a conditional's two arms once under CPython, at each arm's line compiled."""
    if not _HAVE_CXX:
        return
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(_program(), encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True, cwd=tmp, env=env)
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=True, cwd=tmp, env=env)
    theirs, ours = _rows(ref.stdout), _rows(got.stdout)
    assert theirs.keys() == ours.keys() == {(name, flag) for name in ROWS for flag in "10"}
    unlined = {name for (name, _), deaths in theirs.items() if any(line == -1 for _, line in deaths)}
    assert unlined == {name for name, (_, none) in ROWS.items() if none}
    for row, deaths in theirs.items():
        assert [what for what, _ in deaths] == [what for what, _ in ours[row]], row
        for (what, line), (_, shown) in zip(deaths, ours[row], strict=True):
            assert shown > 0 if line == -1 else shown == line, (row, what, line, shown)
    assert "filtered 1\n" in ref.stdout
    assert "filtered 2\n" in got.stdout
