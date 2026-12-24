"""RL-1370. Which object a display makes at GET_ITER or CONTAINS_OP, and how long it lives."""
from __future__ import annotations

import ast
import dis
import os
import shutil
import subprocess
import sys
import textwrap
from collections.abc import Iterator
from itertools import permutations
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.l1.frontend import fold_constants

HERE = Path(__file__).with_name("display_rewrites")


def _displays() -> list[str]:
    result = ["[]"]
    for left, right in ("[]", "{}"):
        for items in ("1", "a", "1, 2", "1, a", "1, 9, 17, 25", "0, 8, 16, 24, 32", "-1, 2 ** 3", "*(1, 2), a", "1, 2, 3, *(4,)",
                      *(", ".join([first] + [str(i) for i in range(1, n)]) for first in ("0", "a") for n in (30, 31))):
            result.append(left + items + right)
    return result


def _pairs() -> list[tuple[str, str]]:
    triples = [tuple(map(str, t)) for t in permutations(range(0, 40, 8), 3)]
    result = [(", ".join(t), ", ".join(reversed(t))) for t in triples]
    for n in (30, 31, 40):
        seq = [str(256 * i) for i in range(n)]
        result.append((", ".join(seq), ", ".join(reversed(seq))))
    return result + [
        ("True, 1, 9, 17", "17, 9, True"),
        ("17, 9, 1, True", "1, 9, 17"),
        ("0j, False, 8, 16", "16, 8, 0j"),
        ("False, 0j, 8, 16", "16, 8, False"),
        ("0.0, 8, 16", "16, 8, -0.0"),
        ("0.0, -0.0, 8, 16", "16, 8, 0.0"),
        ("-0.0, 8, 16", "16, 8, -0.0"),
        ("None, 48, 56", "56, 48, None"),
        ("..., 7, 15", "15, 7, ..."),
        ("1 << 70, 576, 584", "584, 576, 1 << 70"),
        ("(0, 1), (1, 2), (3, 4)", "(3, 4), (1, 2), (0, 1)"),
        ("2, 10, 18, *()", "18, 10, 2, *(26,)"),
        ("3, 11, 19", "19, 11, 3, *()"),
        ("6, 14, 22", "*(22,), 14, 6"),
        ("7, 15, 23", "23, *(), 15, 7"),
    ]


def _mutable(scope: str) -> str:
    # Each scope in a separate compilation. Force collisions and ask the reference
    # which display wins, including when a nested body compiles before the outer one.
    pairs = _pairs()

    def displays(side: int) -> str:
        return ",\n".join("{" + pair[side] + "}" for pair in pairs)

    left, right = displays(0), displays(1)
    body = f"left = [\n{left}]\nright = [\n{right}]"
    match scope:
        case "module":
            return body + "\nshow(left, right)"
        case "class":
            return "class C:\n" + textwrap.indent(body, "    ") + "\nshow(C.left, C.right)"
        case "function":
            return "def f():\n" + textwrap.indent(body, "    ") + "\n    show(left, right)\nf()"
        case "siblings":
            return f"def f(): return [{left}]\ndef g(): return [{right}]\nshow(f(), g())"
        case "nested":
            return f"def f():\n    a = [{left}]\n    def g(): return [{right}]\n    show(a, g())\nf()"
        case "lambda":
            return f"show((lambda: [{left}])(), (lambda: [{right}])())"
        case "comprehension":
            return f"show([[{left}] for _ in (1,)][0], [[{right}] for _ in (1,)][0])"
    raise AssertionError(scope)


def _program(name: str) -> str:
    if name.startswith("mutable-"):
        return (HERE / "mutable.txt").read_text() + "\n" + _mutable(name.split("-")[1]) + "\n"
    lines = [(HERE / f"{name}.txt").read_text()]
    if name == "delegation":
        for i, expr in enumerate([*_displays(), "[__debug__, not __debug__]",
                                   "[1 if __debug__ else a]", "[1 if True else 2, 8, 16]", "[__debug__ or a]",
                                   "[1 and 2, __debug__]", "[f'literal', 8, 16]", "[(1, __debug__), -1, 1 + 2]",
                                   "{*(1,), 2, 3}", "{0, 8, 16}", "{16, 8, 0}", "[1, 2] if a else [3]", "(stored := [1, 2])"]):
            lines.append(f"def delegate{i}():\n    yield from {expr}\ncheck({i}, delegate{i})")
    elif name == "contexts":
        for i, expr in enumerate(_displays()):
            lines.append(f"""print({i})
for x in {expr}:
    print(x)
print([x for x in {expr}], list(x for x in {expr}))
print([x for _ in (1,) for x in {expr}], list(x for _ in (1,) for x in {expr}))
print(1 in {expr}, 2 not in {expr}, 0 < 1 in {expr}, 1 in {expr} in Container())
try:
    print(unhashable() in {expr}, unhashable() not in {expr})
except TypeError:
    print("TypeError")
""")
    else:
        # codegen_comprehension_generator assigns a single inner item straight to the target.
        # A setter which keeps no reference distinguishes this from the lifetime of an iterator.
        for i, display in enumerate(('[Item("a")]', '(Item("a"),)', '[*(Item("a"),)]', '{Item("a")}')):
            for j, expression in enumerate(("[see() @]", "{see() @}", "{see(): 1 @}", "list(see() @)")):
                for k, prefix in enumerate(("", "for y in (1,) ")):
                    clause = prefix + "for sink.x in " + display
                    lines.append(f'run("setter{i}_{j}_{k}", lambda: {expression.replace("@", clause)})')
        for i, expr in enumerate(('[Item("a"), Item("b")]', '[Item("a"), *(Item("b"),)]',
                                  '{Item("a"), Item("b")}', '[Item("a"), Item("b"),' + '0,' * 29 + ']')):
            for j, body in enumerate(('events.append("body")', 'break')):
                lines.append(f"""def loop{i}_{j}():
    for x in {expr}:
        {body}
    else:
        events.append("else")
    events.append("after")
run("loop{i}_{j}", loop{i}_{j})""")
            for j, action in enumerate(("1 in @", "1 not in @", "[0 for x in @]", "[0 for y in (1,) for x in @]",
                                        "list(0 for x in @)", "list(0 for y in (1,) for x in @)")):
                stmt = textwrap.indent(action.replace("@", expr), "    ")
                lines.append(f"""def use{i}_{j}():
{stmt}
    events.append("after")
run("use{i}_{j}", use{i}_{j})""")
            lines.append(f"""def gen{i}():
    yield from {expr}
def close{i}():
    g = gen{i}()
    next(g)
    events.append(type(g.gi_yieldfrom).__name__)
    g.close()
    events.append("closed")
run("close{i}", close{i})""")
    return "\n\n".join(lines) + "\n"


@pytest.mark.parametrize("name", ["delegation", "contexts", "lifetime", *(
    "mutable-" + scope for scope in ("module", "function", "siblings", "class", "nested", "lambda", "comprehension")
)])
@pytest.mark.parametrize("runner", ["l1", "l2", "compiled"])
def test_displays(tmp_path: Path, name: str, runner: str) -> None:
    program = tmp_path / "prog.py"
    program.write_text(_program(name))

    def run(*cmd: str) -> bytes:
        result = subprocess.run(cmd, cwd=tmp_path, env=dict(os.environ, PYTHONHASHSEED="0", PYTHONWARNINGS="ignore"),
                                capture_output=True, timeout=600)
        assert result.returncode == 0, result.stderr[-1000:]
        return result.stdout

    want = run(sys.executable, "-P", "-s", str(program))
    if runner == "compiled":
        if not shutil.which("g++"):
            pytest.skip("needs g++")
        got = run(str(build(program, program.name, notes=False)))
    else:
        got = run(sys.executable, str(HERE.parents[1] / runner / "run.py"), str(program))
    assert got == want, [(w, g) for w, g in zip(want.splitlines(), got.splitlines(), strict=False) if w != g][:5]


# Each expression kind which can occupy an item position. FormattedValue,
# Interpolation and Slice only occur inside the corresponding outer expression.
_ITEMS = (
    "1 or 2", "__debug__ and 1", "(x := 1)", "1 + 2", "1 + a", "1 / 0", "2 ** 10000",
    "-1", "not True", "not __debug__", "-a", "(lambda: 1)", "1 if __debug__ else 2",
    "1 if True else 2", "1 if a else 1", "{}", "{1}", "[x for x in a]", "{x for x in a}",
    "{x: x for x in a}", "(x for x in a)", "await a", "(yield 1)", "(yield from a)",
    "1 == 1", "f()", 'f"literal"', 'f""', 'f"{1}"', 't"literal"', 't"{1}"', "1", "a.b",
    "(1, 2)[0]", "(1, 2)[:1]", "a[1]", "*(1,)", "__debug__", "a", "[1]", "(1, 2)",
    "(1, __debug__)", "(1 if __debug__ else 2,)", "(a,)", "(*(),)",
)


def _forms() -> Iterator[tuple[str, str, str, str]]:
    for item in _ITEMS:
        prefix = "async " if item.startswith("await") else ""
        for left, right in ("[]", "{}"):
            display = f"{left}{item}, 8, 16{right}"
            for use in ("for x in @: pass", "yield from @", "return 0 in @"):
                if prefix and use.startswith("yield"):
                    continue
                yield item, left + right, use, prefix + "def test(a):\n    " + use.replace("@", display)


def _folds(source: str, kind: str) -> bool:
    code = compile(source, "<display>", "exec").co_consts[0]
    tp = tuple if kind == "[]" else frozenset
    return any(i.opname == "LOAD_CONST" and isinstance(i.argval, tp) and 8 in i.argval and 16 in i.argval
               for i in dis.get_instructions(code))


def test_display_expression_kinds() -> None:
    seen: set[type[ast.AST]] = set()
    for item, kind, use, source in _forms():
        tree = ast.parse(source)
        stmt = tree.body[0]
        assert isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
        seen.update(type(n) for n in ast.walk(stmt))
        fold_constants(tree)
        body = stmt.body[0]
        if isinstance(body, ast.For):
            operand = body.iter
        elif isinstance(body, ast.Expr) and isinstance(body.value, ast.YieldFrom):
            operand = body.value.value
        else:
            assert isinstance(body, ast.Return) and isinstance(body.value, ast.Compare)
            operand = body.value.comparators[-1]
        folded = isinstance(operand, ast.Constant) or hasattr(operand, "bella_frozen_items")
        assert folded == _folds(source, kind), (item, kind, use)
        if not folded and kind == "[]" and not item.startswith("*"):
            assert isinstance(operand, ast.Tuple)
    assert not set(ast.expr.__subclasses__()) - seen
