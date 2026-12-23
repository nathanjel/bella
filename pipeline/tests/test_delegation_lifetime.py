"""A110 findings 6 and 7. Compare delegate lifetimes under CPython, eval2 and compiled Bella."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from pipeline.build import build

HERE = Path(__file__).resolve().parent / "delegation_lifetime"
EVAL2 = HERE.parents[1] / "l2" / "run.py"
PROGRAMS = {"forward": 10, "final": 12, "edges": 13, "headers": 14, "sweep": 1086}
ACTIONS = ("next", "send", "throw", "close", "del", "exit")


def _headers() -> str:
    """The only suspension in final row 51 belongs to the enclosing function."""
    parts = [(HERE / "headers.txt").read_text(encoding="utf-8")]
    for kind, op in (("plain", "yield 0"), ("delegating", "yield from (0, Item())")):
        for i, header in enumerate((
            "def inner(x=VALUE): pass", "def inner(*, x=VALUE): pass",
            "async def inner(x=VALUE): pass", "inner = lambda x=VALUE: x",
            "inner = lambda *, x=VALUE: x", "class Inner(VALUE): pass",
            "class Inner(metaclass=VALUE): pass",
        )):
            name = f"header_{kind}_{i}"
            parts.append(f"def {name}():\n    {header.replace('VALUE', f'({op})')}\nrun({name})")
    return "\n".join(parts)


def _sweep() -> str:
    """Cross receiver and ownership with nesting and each way out, including every subset of optional methods."""
    parts = [(HERE / "sweep.txt").read_text(encoding="utf-8")]
    cases: list[tuple[str, str, str]] = []

    def add(name: str, expression: str, modes: dict[str, tuple[str, ...]]) -> None:
        parts.append(f"def make_{name}():\n    return {expression}")
        for action in ACTIONS:
            for mode in modes.get(action, ("answer",)):
                cases.append((name, action, mode))

    for name, expression in {
        "list": '[1, Token("item")]',
        "tuple": '(1, Token("item"))',
        "str": '"ab"',
        "bytes": 'b"ab"',
        "view": '{1: None, 2: Token("item")}.values()',
        "range": "range(2)",
        "set": '{Token("item")}',
    }.items():
        add(name, expression, {})
        add(f"iter_{name}", f"iter({expression})", {})
    add("genexpr", 'watch((x for x in [1, Token("item")]), "expr")', {})
    add("generator", 'watch(inner(), "inner")', {
        "next": ("answer", "fail"), "send": ("answer", "fail"), "throw": ("answer", "again", "fail", "stop"),
    })
    for mask in range(8):
        name = f"Cursor{mask}"
        parts.append(f"class {name}(Cursor):\n    pass")
        modes: dict[str, tuple[str, ...]] = {}
        for bit, method in enumerate(("send", "throw", "close")):
            if mask & (1 << bit):
                parts.append(f"    {method} = {method}")
                if method == "close":
                    for action in ("close", "del", "exit"):
                        modes[action] = ("answer", "fail")
                else:
                    modes[method] = ("answer", "fail", "stop") + (("again",) if method == "throw" else ())
        add(name, f'{name}("cursor")', modes)

    parts.append("cases = [")
    for name, action, mode in cases:
        parts.append(f'    ("{name}", make_{name}, "{action}", "{mode}"),')
    parts.append(''']
for name, make, action, mode in cases:
    for depth in (0, 1, 2):
        for held in (False, True):
            print("ROW", name, action, mode, depth, held)
            run(make, depth, held)
            refs.clear()
''')
    return "\n".join(parts)


def _run(command: list[str], folder: Path) -> str:
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONWARNINGS="ignore")
    result = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, (command, result.stderr[-1000:])
    return result.stdout


@pytest.mark.parametrize("name", PROGRAMS)
@pytest.mark.parametrize("compiled", [False, True], ids=["eval2", "compiled"])
def test_delegation(name: str, compiled: bool) -> None:
    if compiled and not shutil.which("g++"):
        return
    with TemporaryDirectory(prefix="bella-delegation-") as directory:
        folder = Path(directory)
        program = folder / "prog.py"
        generated = {"sweep": _sweep, "headers": _headers}
        source = generated[name]() if name in generated else (HERE / f"{name}.txt").read_text(encoding="utf-8")
        program.write_text(source, encoding="utf-8")
        want = _run([sys.executable, "-P", "-s", str(program)], folder)
        assert want.count("ROW ") == PROGRAMS[name]
        command = ([str(build(program, program.name, notes=False))] if compiled else
                   [sys.executable, str(EVAL2), str(program)])
        got = _run(command, folder)
        assert got == want, [(w, g) for w, g in zip(want.split("ROW "), got.split("ROW "), strict=False) if w != g][:3]


if __name__ == "__main__":
    for case in PROGRAMS:
        test_delegation(case, False)
        test_delegation(case, True)
