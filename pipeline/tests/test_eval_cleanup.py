"""Eval2's generated handlers and the class builder, reviews A117 and A119. `names`: a handler's name is cleared after
the handler's exception is popped, in line where no Return, Break or Continue can leave the handler, so that six nested
handlers stay within the twenty blocks the host allows (RL-1429)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from itertools import permutations
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.tests.test_compiled import same

HERE = Path(__file__).with_name("eval_cleanup")


def _classes() -> str:
    out = ""
    for star in (False, True):
        for mapping in (False, True):
            for keys in permutations(("metaclass", "a", "b")):
                bases = 'Operand("x"), Operand("y")'
                if star:
                    bases = f"*({bases})"
                args = [f"Operand('{k if k != 'metaclass' else 'meta'}')" for k in keys]
                kw = ", ".join(f"{k!r}: {v}" if mapping else f"{k}={v}" for k, v in zip(keys, args, strict=True))
                if mapping:
                    kw = "**{" + kw + "}"
                out += f"""
for fail in ("outer", "inner", "x", "y", "meta", "a", "b", "resolve", "prepare", "body",
             "call-meta", "call-inner", "call-outer", "ok"):
    print(fail)
    try:
        @Operand("outer")
        @Operand("inner")
        class C({bases}, {kw}):
            body()
    except ValueError:
        print("caught")
    print("done")
"""
    return out


def _state() -> str:
    out = ""
    rows = ["probe()", "for x in (0, Watch()): raise ValueError", "with Watch(): raise ValueError",
            "try: raise ValueError\nexcept (Watch(), 1/0)[1]: pass", "[1/0 for x in (Watch(),)]",
            "try: pass\nexcept: pass\nelse: (Watch(), 1/0)", "try: raise KeyError\nfinally: (Watch(), 1/0)",
            "try: (Watch(), 1/0)\nexcept: (Watch(), 1/0)", "try: return Watch()\nfinally: raise ValueError"]
    rows += ["try: raise ValueError\nexcept (Watch(), 1): pass",
             "try: raise ValueError\nexcept (ValueError, KeyError): (Watch(), 1/0)",
             "try: raise ValueError\nfinally: (Watch(), 1/0)",
             "for x in (0, Watch()):\n    with Watch(): (Watch(), 1/0)"]
    for end in ("pass", "raise KeyError", "return", "break", "continue", "del e"):
        rows.append(f"for i in (0, Watch()):\n    try: raise ValueError\n    except ValueError as e:\n        e = Watch()\n        {end}")
    for exc in ("ValueError()", "ExceptionGroup('eg', [KeyError(), ValueError()])"):
        for match in ("ValueError", "TypeError", "Exception"):
            for action in ("pass", "raise", "raise RuntimeError"):
                rows.append(f"try: raise {exc}\nexcept* {match} as e: {action}")
    for i, body in enumerate(rows):
        out += f"""
def f():
    local = Watch()
{indent(body, "    ")}

def run():
    print({i})
    try: f()
    except BaseException: print('caught')
    print("done")

for suppress in (True, False):
    run()
    try: raise OSError
    except OSError: run()
"""
    return out


def _program(name: str) -> str:
    source = (HERE / f"{name}.txt").read_text()
    if name == "classes":
        source += _classes()
    if name == "state":
        source += _state()
    return "# mypy: ignore-errors\n" + source


@pytest.mark.parametrize("name", ["basic", "depth", "failure", "classes", "state", "names", "unstarted"])
def test_eval2(name: str, tmp_path: Path) -> None:
    program = tmp_path / "prog.py"
    program.write_text(_program(name))
    run = HERE.parents[1] / "l2" / "run.py"
    env = dict(os.environ, PYTHONHASHSEED="0")
    want, got = (subprocess.run([sys.executable, *args, str(program)], cwd=tmp_path, env=env,
                                capture_output=True, timeout=600)
                 for args in (["-P", "-s"], [str(run)]))
    assert want.returncode == 0 and not want.stderr
    if name == "depth":
        assert got.returncode == 70
        assert got.stderr == b"bella-eval2: unsupported: eval2 generated text is too deeply nested\n"
    else:
        assert got.returncode == 0 and not got.stderr, got.stderr
    assert got.stdout == want.stdout


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs the C++ compiler")
def test_compiled() -> None:
    same(_program("basic") + "\n" + _program("depth"), hashseed="0")
