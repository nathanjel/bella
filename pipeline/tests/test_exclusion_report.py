"""Question 79 (B, 2026-11-30; spec section 4, v0.72): a build that only builds says each use of an excluded construct it sees
in the program's text, with the exclusion's id at its file and line; the program builds, and stops with a message that names
the construct where it runs it (pipeline/exclusions.py).

Three things are held here. The build's tables are the runtime's: the names of sys and builtins it reports are those the
runtime refuses by an exclusion's id (`ABSENT_BY_ENTRY`, runtime/src/call.cpp), the modules those of `EXCLUDED_MODULES`
(runtime/src/imports.cpp) and of the manifest's [excluded]. What the build resolves, row by row, without a build. And a sweep
generated from the tables, built once: the build says every row at its line, and the program run at each row stops there,
naming the row's id; an import of a module not installed (tracemalloc, Question 80) raises ModuleNotFoundError there instead,
as the build says it does.

Run under pytest or directly: python3 -m pipeline.tests.test_exclusion_report
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.exclusions import CALLS, MODULES, NAMES, NOT_INSTALLED, TITLES, excluded_uses

ROOT = Path(__file__).resolve().parents[2]
# what the runtime has under the name, and refuses where it is called (its every call reaches a stop with the id)
CALLED = {("sys", "_getframe"), ("builtins", "__build_class__")}   # the runtime has the name, and its call stops (RL-1167)


def _constants(text: str) -> dict[str, str]:
    """A C++ file's string constants, each with its pieces joined."""
    return {name: "".join(re.findall(r'"([^"]*)"', pieces))
            for name, pieces in re.findall(r'constexpr std::string_view (\w+) =((?:\s*"[^"]*")+);', text)}


def _absent_by_entry() -> dict[tuple[str, str], str]:
    """call.cpp's ABSENT_BY_ENTRY, each row's id where its words end with one."""
    text = (ROOT / "runtime" / "src" / "call.cpp").read_text(encoding="utf-8")
    words = _constants(text)
    table = text[text.index("constexpr AbsentByEntry ABSENT_BY_ENTRY[] = {"):]
    table = table[:table.index("};")]
    out: dict[tuple[str, str], str] = {}
    for key, constant in re.findall(r'\{"([^"]+)", (\w+)\}', table):
        scope, name = key.split(":", 1)
        found = re.search(r"(E-\d\d)$", words[constant])
        if found:
            out[scope, name] = found.group(1)
    return out


def test_the_tables_are_the_runtimes() -> None:
    absent = _absent_by_entry()
    assert len(absent) > 30, len(absent)          # the table was read
    wrong: list[str] = []
    for (scope, name), id_ in sorted(absent.items()):
        if scope in ("sys", "builtins") and NAMES.get((scope, name)) != id_:
            wrong.append(f"{scope}.{name}: the runtime refuses it by {id_}, the build's table says {NAMES.get((scope, name))}")
    for (module, name), id_ in sorted(NAMES.items()):
        if module in ("sys", "builtins") and (module, name) not in CALLED and absent.get((module, name)) != id_:
            wrong.append(f"{module}.{name}: the build says {id_}, the runtime's table {absent.get((module, name))}")
    for (module, name), id_ in sorted(CALLS.items()):    # the type's construction (refuse_construction reads __new__'s row)
        kind = {"CodeType": "code", "FunctionType": "function"}[name]
        if absent.get((kind, "__new__")) != id_:
            wrong.append(f"{module}.{name}(...): the build says {id_}, the runtime's {kind}:__new__ {absent.get((kind, '__new__'))}")
    text = (ROOT / "runtime" / "src" / "imports.cpp").read_text(encoding="utf-8")
    words = _constants(text)
    table = text[text.index("constexpr ExcludedModule EXCLUDED_MODULES[] = {"):]
    runtime = {name: re.search(r"(E-\d\d)$", words[c]).group(1)    # type: ignore[union-attr]
               for name, c in re.findall(r'\{"([^"]+)", (\w+)\}', table[:table.index("};")])}
    if runtime != MODULES:
        wrong.append(f"the modules: the runtime's {sorted(runtime.items())}, the build's {sorted(MODULES.items())}")
    manifest = tomllib.loads((ROOT / "manifest.toml").read_text(encoding="utf-8"))["excluded"]["modules"]
    if set(manifest) != set(MODULES) | set(NOT_INSTALLED) | {"ctypes.pythonapi"}:
        wrong.append(f"manifest.toml's [excluded] {sorted(manifest)}, the build's {sorted(MODULES)} with {sorted(NOT_INSTALLED)} "
                     f"(D-20) and ctypes.pythonapi")
    omitted = tomllib.loads((ROOT / "manifest.toml").read_text(encoding="utf-8"))["omissions"]
    if not all(any(module in held for held in omitted.values()) for module in NOT_INSTALLED):
        wrong.append(f"{sorted(NOT_INSTALLED)}: not omitted for a library's import ([omissions]), so not 'not installed' (D-20)")
    assert set(TITLES) >= set(NAMES.values()) | set(CALLS.values()) | set(MODULES.values()) | set(NOT_INSTALLED.values())
    assert not wrong, "\n".join(wrong)


# (text, [(line, id, what)]): the program's own module `code` and `inspect` (absent: False; library: False) are the program's
OWN = {"code", "inspect"}
ROWS: list[tuple[str, list[tuple[int, str, str]]]] = [
    ("import sys\nsys._getframe(1)\n", [(2, "E-02", "sys._getframe")]),
    ("import sys as s\ns.settrace(None)\n", [(2, "E-03", "sys.settrace")]),
    ("def f():\n    import sys\n    return sys._getframe(2)\n", [(3, "E-02", "sys._getframe")]),
    ("import sys\ndef f(sys):\n    return sys._getframe(1)\n", []),                    # a parameter
    ("import sys\ndef f():\n    sys = None\n    return sys._getframe(1)\n", []),        # a local
    ("import sys\nclass C:\n    sys = 1\n    x = sys._getframe\n    def m(self):\n        return sys._getframe(0)\n",
     [(6, "E-02", "sys._getframe")]),                                                  # a class body's name, not seen by its methods
    ("import sys\n[sys.getrefcount(x) for x in ()]\nlambda sys: sys.getrefcount\n", [(2, "E-05", "sys.getrefcount")]),
    ("import sys\nif sys.flags.debug:\n    sys = None\nsys.settrace(None)\n", []),     # bound otherwise too
    ("import sys\ndef later():\n    global sys\n    sys = None\nsys.settrace(None)\n", []),
    ("from os import *\nimport sys\nsys.settrace(None)\n", []),                        # a star import may bind any name
    ("from sys import _getframe, settrace as st, path\n_getframe(1)\n", [(1, "E-02", "sys._getframe"), (1, "E-03", "sys.settrace")]),
    ("from types import FunctionType, CodeType\nisinstance(1, (FunctionType, CodeType))\nFunctionType(len.__code__, {})\n",
     [(3, "E-07", "a call of types.FunctionType")]),
    ("import types\ntypes.CodeType\ntypes.CodeType(*range(16))\n", [(3, "E-02", "a call of types.CodeType")]),
    ("import pdb\nimport profiling.sampling\nfrom bdb import Bdb\nimport code\nfrom . import timeit\n",
     [(1, "E-03", "import pdb"), (2, "E-03", "import profiling.sampling"), (3, "E-03", "from bdb import ...")]),
    ("def f():\n    import doctest as d\n    return d\n", [(2, "E-08", "import doctest")]),
    ("import inspect\ninspect.currentframe()\nimport threading\nthreading.settrace_all_threads(None)\nthreading.settrace(None)\n",
     [(4, "E-03", "threading.settrace_all_threads")]),                                # the program's own inspect; settrace runs
    ("import importlib.util\nimportlib.reload(importlib)\nimport gc\ngc.get_referrers(gc)\ngc.collect()\n",
     [(2, "E-04", "importlib.reload"), (4, "E-05", "gc.get_referrers")]),
    ("__build_class__(lambda: None, 'C')\nimport builtins\nbuiltins.__build_class__\n",
     [(1, "E-01", "builtins.__build_class__"), (3, "E-01", "builtins.__build_class__")]),
    ("__build_class__ = None\n__build_class__(1)\n", []),
    ("import sys\ndef f[T](x: T) -> T:\n    return sys._getframe(0)\nsys.settrace = None\n", [(3, "E-02", "sys._getframe")]),
    ("import sys\nsys.meta_path\nsys.path\nhasattr(sys, 'settrace')\n", []),
    # Question 80: dis where it reads bytecode, codeop's compiling functions, tracemalloc's import (not installed, D-20)
    ("import dis\ndis.dis(len)\ndis.opmap\nfrom dis import Bytecode, findlabels\n",
     [(2, "E-02", "dis.dis"), (4, "E-02", "dis.Bytecode")]),
    ("import codeop\ncodeop.PyCF_ONLY_AST\nc = codeop.CommandCompiler()\n", [(3, "E-08", "codeop.CommandCompiler")]),
    ("import tracemalloc\nfrom tracemalloc import is_tracing\nimport threading\nthreading.settrace(None)\n",
     [(1, "E-03", "import tracemalloc"), (2, "E-03", "from tracemalloc import ...")]),
]


def test_what_the_build_sees() -> None:
    wrong: list[str] = []
    for text, expected in ROWS:
        uses = excluded_uses(text, "prog.py", lambda m: m not in OWN, lambda m: m not in OWN)
        got = [(u.line, u.id, u.what) for u in uses]
        if got != expected:
            wrong.append(f"{text!r}: {got}, where {expected}")
        for u in uses:                           # what the report says follows: a stop by name, or the import's error
            missing = any(u.what in (f"import {m}", f"from {m} import ...") for m in NOT_INSTALLED)
            if u.message().endswith("raises ModuleNotFoundError here (D-20)") != missing:
                wrong.append(f"{text!r}: {u.message()!r}")
    assert not wrong, "\n".join(wrong)


# the arguments of a call the runtime makes before it stops (a name it has); the others stop when read
ARGS = {("sys", "_getframe"): "", ("inspect", "currentframe"): "", ("inspect", "stack"): "",
        ("threading", "settrace_all_threads"): "None", ("threading", "setprofile_all_threads"): "None",
        ("importlib", "reload"): "types", ("gc", "get_objects"): "", ("gc", "get_referrers"): "row",
        ("gc", "get_referents"): "row", ("types", "CodeType"): ", ".join(["0"] * 6) + ", b'', (), (), (), '', '', '', 0, b'', b''",
        ("types", "FunctionType"): "row.__code__, {}",
        **{("dis", name): "row" for name in ("Bytecode", "code_info", "dis", "get_instructions", "show_code")},
        ("dis", "disassemble"): "row.__code__", ("dis", "disco"): "row.__code__", ("dis", "distb"): "_traceback()",
        ("codeop", "compile_command"): "'x = 1'"}
# a row whose stop comes after the call (an iterator, an instance called): the expression printed
EXPRESSIONS = {("dis", "findlinestarts"): "list(dis.findlinestarts(row.__code__))",
               ("codeop", "Compile"): "codeop.Compile()('x = 1', '<input>', 'exec')",
               ("codeop", "CommandCompiler"): "codeop.CommandCompiler()('x = 1')"}


def _sweep() -> tuple[str, dict[str, tuple[int, str, str]]]:
    """A program with a function per row of the tables, the one argv names run; and each row's (line, id, what)."""
    lines = ["import builtins, codeop, dis, gc, importlib, inspect, sys, threading, types", "", "", "def row() -> None:", "    pass",
             "", "", "def _traceback() -> types.TracebackType | None:", "    try:", "        raise ValueError", "    except ValueError as e:",
             "        return e.__traceback__", ""]
    rows: dict[str, tuple[int, str, str]] = {}
    for (module, name), id_ in [*NAMES.items(), *CALLS.items()]:
        key = f"{module}.{name}"
        said = EXPRESSIONS.get((module, name), f"{module}.{name}({ARGS.get((module, name), '')})")
        lines += [f"def row_{len(rows)}() -> None:", f"    print({said})", ""]
        rows[key] = (len(lines) - 1, id_, key if (module, name) in NAMES else f"a call of {key}")
    for module, id_ in [*MODULES.items(), *NOT_INSTALLED.items()]:
        lines += [f"def row_{len(rows)}() -> None:", f"    import {module}", ""]
        rows[f"import {module}"] = (len(lines) - 1, id_, f"import {module}")
    lines += ["", "print('start')", "globals()['row_' + sys.argv[1]]()", "print('end')", ""]
    return "\n".join(lines), rows


def test_each_row_is_said_by_the_build_and_stops_where_it_runs() -> None:
    if shutil.which("g++") is None:
        return
    text, rows = _sweep()
    assert len(rows) == len(NAMES) + len(CALLS) + len(MODULES) + len(NOT_INSTALLED)
    folder = Path(tempfile.mkdtemp(prefix="bella-exclusion-report-"))
    try:
        program = folder / "prog.py"
        program.write_text(text, encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        built = subprocess.run([sys.executable, "-P", str(ROOT / "pipeline" / "build.py"), "prog.py"], capture_output=True, text=True,
                               cwd=folder, env=env, timeout=1800, stdin=subprocess.DEVNULL)
        assert built.returncode == 0, built.stderr[-3000:]
        said = [(Path(m.group(1)).name, int(m.group(2)), m.group(3), m.group(4))
                for m in re.finditer(r"^(\S+):(\d+): (E-\d\d): (.*?): .*$", built.stderr, re.M)]
        expected = sorted(("prog.py", line, id_, what) for line, id_, what in rows.values())
        assert sorted(said) == expected, (sorted(set(said) ^ set(expected)), built.stderr[-3000:])
        for module in NOT_INSTALLED:
            assert f"import {module}: {TITLES[NOT_INSTALLED[module]]}, which the dialect excludes (section 4); it is not installed, " \
                   "and the import raises ModuleNotFoundError here (D-20)" in built.stderr, built.stderr[-3000:]
        binary = built.stdout.strip().splitlines()[-1]

        def run(i: int) -> subprocess.CompletedProcess[str]:
            return subprocess.run([binary, str(i)], capture_output=True, text=True, env=env, cwd=folder, timeout=120,
                                  stdin=subprocess.DEVNULL)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(run, range(len(rows))))
        wrong: list[str] = []
        for (key, (_, id_, _)), done in zip(rows.items(), results, strict=True):
            last = done.stderr.strip().splitlines()[-1] if done.stderr.strip() else ""
            module = key.removeprefix("import ")
            if module in NOT_INSTALLED:
                if (done.returncode, done.stdout, last) != (1, "start\n", f"ModuleNotFoundError: No module named '{module}'"):
                    wrong.append(f"{key}: {done.returncode} {done.stdout!r} {last!r}, where the import is to find nothing (D-20)")
            elif (done.returncode, done.stdout) != (70, "start\n") or not last.startswith("bella: not implemented: ") \
                    or not last.endswith(f"{id_})"):
                wrong.append(f"{key}: {done.returncode} {done.stdout!r} {last!r}, where it is to stop naming {id_}")
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_the_tables_are_the_runtimes()
    test_what_the_build_sees()
    test_each_row_is_said_by_the_build_and_stops_where_it_runs()
    print("ok")
