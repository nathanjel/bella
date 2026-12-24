"""RL-1433. Exercise each placement zero, one and several times, including skipped arms."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.l2 import grammar as G
from pipeline.l4.layout import blocks
from pipeline.tests.test_compiled import same
from pipeline.tests.test_l2 import l2

ROWS = (
    "G", "print('arg', consume(G))", "if consume(G): print('if')",
    "if flag: pass\nelif consume(G): print('elif')",
    "print(consume(G) and flag, flag and consume(G))",
    "print(consume(G) or flag, flag or consume(G))",
    "print(consume(G) if flag else consume(G))", "print(flag if consume(G) else 0)",
    "print([consume(G) for j in range(n) if flag])",
    "print([j for j in range(n) if consume(G)])",
    "print([j for j in range(n) for v in G])", "print([j for j in G])",
    "print(list(consume(G) for j in range(n)))",
    "fn = lambda: G\nconsume(fn())", "fn = lambda v=G: v\nconsume(fn())",
    "def f(v=G): return v\nconsume(f())",
    "@decorate(G)\ndef f(): return 42\nprint(f())",
    "class C:\n    value = consume(G)\nprint(C.value)",
    "class D(object if consume(G) else int): pass",
    "match consume(G):\n    case 1: print('subject')",
    "match flag:\n    case True if consume(G): print('guard')",
    "assert consume(G)", "try: assert flag, consume(G)\nexcept AssertionError: print('message')",
    "print(f'{turn} {consume(G)}')",
    "with Context(), (Context() if consume(G) else None): print('body')",
    "for v in G: print('for', v)",
    "box[consume(G)] = 5\nbox[consume(G)] += 1\nprint(box[1])\ndel box[consume(G)]",
    "def annotated(v: consume(G)): pass\nprint(annotated.__annotations__['v'])",
    "class A:\n    value: consume(G)\nprint(A.__annotations__['value'])",
    "local: G",
    "print(list((seen := v) for v in G), seen)",
    "_gen1 = 7\nprint(_gen1, consume(G), _gen1)",
    "try:\n    if flag: raise ValueError\nexcept (ValueError if consume(G) else TypeError): print('caught')",
)


def program() -> str:
    template = Path(__file__).with_name("genexpr_helper.txt").read_text(encoding="utf-8")
    rows = "\n".join(f"print('row', {i})\n{row}" for i, row in enumerate(ROWS))
    return template.replace("        # positions", indent(rows.replace("G", "(x + captured for x in Source())"), "        "))


def test_helper_is_the_call_operand() -> None:
    """Even a skipped arm or repeated test must make its own function, without a slot."""
    def check(code: G.Code) -> int:
        hidden = dict(code.meta)["hidden"]
        assert isinstance(hidden, frozenset)
        assert not any(name.startswith("_gen") for name in hidden)
        count = 0
        for _, body, _ in blocks(code.body):
            helpers = set()
            for stmt in body:
                if not isinstance(stmt, (G.Let, G.Do)):
                    continue
                op = stmt.op
                if isinstance(op, (G.MakeFunction, G.CallInlined)):
                    count += check(op.code)
                    if op.code.name == "<genexpr>":
                        assert isinstance(stmt, G.Let)
                        helpers.add(stmt.t)
                elif isinstance(op, G.Runtime) and op.name == "genexpr":
                    assert isinstance(op.args[0], G.Temp) and op.args[0] in helpers
                    helpers.remove(op.args[0])
                    count += 1
            assert not helpers
        return count

    assert check(l2(program()).code) >= len(ROWS)


@pytest.mark.parametrize("level", [1, 2])
def test_positions(level: int, tmp_path: Path) -> None:
    path = tmp_path / "prog.py"
    path.write_text(program(), encoding="utf-8")
    runner = Path(__file__).resolve().parents[1] / f"l{level}" / "run.py"

    def run(*args: str) -> str:
        result = subprocess.run([sys.executable, *args, str(path)], cwd=tmp_path, env=dict(os.environ, PYTHONHASHSEED="0"),
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        return result.stdout

    assert run("-P", "-s") == run(str(runner))


def test_compiled_positions() -> None:
    if shutil.which("g++"):
        same(program(), "0")
