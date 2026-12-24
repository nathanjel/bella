"""Run with python -m pytest tools/tests/test_bella_lint.py. No C++ build or program execution."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

from tools.bella_lint import lint
from tools.bella_lint.rules import REGISTER, ROOT, RULES

# Each snippet is a complete module. Check the actual site, including uses nested in a scope.
PAIRS = {
    "E-01": (2, "import sys\nsys._baserepl", "import sys\nsys.version"),
    "E-02": (2, "import sys as s\ns._getframe()", "import sys as s\ndef f(s): return s._getframe()"),
    "E-03": (1, "import pdb", "import threading\nthreading.settrace(None)"),
    "E-04": (2, "import importlib\nimportlib.reload(m)", "import importlib\nimportlib.import_module('sys')"),
    "E-05": (2, "import gc\ngc.get_objects()", "import gc\ngc.collect()"),
    "E-06": (2, "x = 0\ndel __builtins__", "def f():\n    __builtins__ = {}"),
    "E-07": (2, "from types import FunctionType as F\nF(c, {})", "from types import FunctionType as F\nisinstance(f, F)"),
    "E-08": (2, "import codeop\ncodeop.Compile()", "import codeop"),
    "D-01": (2, "x = 0\nprint(id(x))", "def f(id): return id(x)"),
    "D-02": (2, "class C: pass\nprint(repr(C()))", "class C:\n def __repr__(self): return 'c'\nprint(repr(C()))"),
    "D-03": (2, "x = f()\nprint(x is 0)", "x = f()\nprint(x is False)"),
    "D-04": (2, "import gc\nprint(gc.collect())", "import gc\ngc.collect()"),
    "D-05": (2, "s = {1, 2}\nprint(list(s))", "s = {1, 2}\nprint(sorted(s))"),
    "D-06": (2, "x = 0\nfrom traceback import print_exc", "from types import TracebackType"),
    "D-08": (3, "try: f()\nexcept ValueError as e:\n    print(str(e))", "try: f()\nexcept MyError as e:\n    print(str(e))"),
    "D-09": (2, "x = 1\nif __debug__: f()", "assert x"),
    "D-10": (3, "def f():\n    try: pass\n    finally: return", "def f():\n    try: return\n    finally: pass"),
    "D-11": (2, "x = 0\nbreakpoint()", "def f(breakpoint): breakpoint()"),
    "D-12": (2, "x = 0\nprint(__file__)", "def f(__file__): return __file__"),
    "D-15": (2, "x = 'a'\nopen(x, encoding='locale')", "open(x, encoding='utf8')"),
    "D-16": (2, "import sys\nsys.implementation.name", "import sys\nsys.implementation.version"),
    "D-17": (2, "try: f()\nexcept RecursionError: pass", "try: f()\nexcept RuntimeError: pass"),
    "D-18": (2, "import sys\nsys.path.append('pkg')", "import sys\nsys.path.index('pkg')"),
    "D-19": (2, "import weakref, math\nweakref.ref(math.sqrt)", "import weakref, os\nweakref.ref(os)"),
    "D-20": (2, "import codecs\ncodecs.lookup('shift_jis')", "import codecs\ncodecs.lookup('UTF-16-le')"),
    "D-21": (2, "import sys as s\nprint(s.executable)", "import sys as s\nprint(s.version_info)"),
    "D-24": (2, "import signal\nsignal.signal(2, handler)", "import signal\nsignal.signal(2, signal.SIG_IGN)"),
    "D-25": (3, "import signal\nsignal.signal(2, handler)\nany(i for i in xs)", "any(i for i in xs)"),
    "D-29": (2, "x = 1\nassert (x, 2)", "x = 1\nassert x, 2"),
    "D-30": (2, "import sys\n'os' in sys.modules", "import sys, os\n'os' in sys.modules"),
    "D-31": (2, "import marshal\nmarshal.dump(x, f, 3)", "import marshal\nmarshal.dump(x, f, 2)"),
    "D-33": (2, "import importlib._bootstrap as b\nb._ModuleLock", "import importlib._bootstrap as b\nb.ModuleSpec"),
    "D-34": (2, "from importlib.machinery import PathFinder\nPathFinder.find_spec('x')",
             "from importlib.machinery import PathFinder\nPathFinder.invalidate_caches()"),
    "D-35": (2, "import builtins\ndel builtins.__import__", "import builtins\nx = builtins.__import__"),
    "D-38": (2, "import sys\nvars(sys)['__class__'] = x", "import sys\nvars(sys)['name'] = x"),
    "D-39": (2, "x = 0\nf(**{1: x})", "f(**{'1': 0})"),
    "D-41": (2, "from string.templatelib import Template as T\nT(**{})", "from string.templatelib import Template as T\nT()"),
    "D-49": (2, "class Meta(type):\n    def mro(cls): pass", "class C:\n    def mro(self): pass"),
    "D-64": (2, "x = 0\nprint(list({16, 8, 0}))", "x = 0\nprint(sorted({16, 8, 0}))"),
}


def test_table() -> None:
    data = tomllib.loads((ROOT / "docs/deviations.toml").read_text())["deviations"]
    exclusions = set(re.findall(r"^\| (E-\d+) \|", (ROOT / "docs/dialect-spec.md").read_text(), re.M))
    assert set(RULES) == set(data) | exclusions
    assert {i for i, r in RULES.items() if r.message} == set(PAIRS)
    for i, rule in RULES.items():
        assert rule.lint == (data[i]["lint"] if i in data else "exclusion")
        if rule.lint == "no":
            assert not rule.message
        elif not rule.message:
            assert rule.verdict == "needs types" and "type" in rule.pattern


def sites(source: str, *, lean: bool = False, off: bool = False) -> list[tuple[str, int]]:
    return [(f.id, f.line) for f in lint(source, "prog.py", lean=lean, syntax_warnings_off=off)]


def test_pairs() -> None:
    for code, (line, yes, no) in PAIRS.items():
        lean, off = code == "D-24", code == "D-29"
        assert sites(yes, lean=lean, off=off) == [(code, line)], code
        assert sites(no, lean=lean, off=off) == [], code
        if lean or off:
            assert sites(yes) == []


def test_sweeps() -> None:
    for op in ("is", "is not"):
        for t in ("int", "float", "complex", "str", "bytes", "tuple[int]", "frozenset[int]"):
            assert sites(f"def f(x: {t}, y: object):\n    return y {op} x") == [("D-03", 2)]
        for t in ("object", "int | None", "bool", "T"):
            assert not sites(f"def f(x: {t}, y: object): return y {op} x")
        for value in ("0", "1j", "2.0", "''", "b''", "(1, (2,))"):
            assert sites(f"x {op} {value}") == [("D-03", 1)]
        for value in ("True", "False", "None", "..."):
            assert not sites(f"x {op} {value}")
    for jump in ("break", "continue", "return"):
        assert sites(f"def f():\n while True:\n  try: pass\n  finally: {jump}") == [("D-10", 4)]
    assert not sites("try: pass\nfinally:\n while True: break\n def g(): return")
    for func in ("all", "any", "tuple", "list", "set"):
        source = f"from signal import signal as s\ns(2, h)\n{func}(x for x in xs)"
        assert sites(source) == [("D-25", 3)]
        assert sites(source, lean=True) == [("D-24", 2)]
        assert not sites(source.replace("h)", "0)"))
    for name in ("dump", "dumps"):
        args = "x, f" if name == "dump" else "x"
        for version in ("", ", 2", ", 3", ", -1", ", n"):
            expected = [] if version in (", 2", ", -1") else [("D-31", 2)]
            assert sites(f"from marshal import {name} as save\nsave({args}{version})") == expected
    for target in ("b.__import__", "vars(b)['__import__']", "b.__dict__['__import__']"):
        for write in (f"{target} = f", f"del {target}"):
            assert sites(f"import builtins as b\n{write}") == [("D-35", 2)]
    for target in ("globals()", "vars(b)", "b.__dict__"):
        for name in ("__class__", "__dict__"):
            assert sites(f"import builtins as b\n{target}['{name}'] = x") == [("D-38", 2)]


def test_additional_shapes() -> None:
    for code, source in (
        ("E-01", "if __name__ == '__main__':\n eval('1')"),
        ("E-01", "def f():\n exec(input())"),
        ("E-02", "def f(): pass\nf.__code__.co_code"),
        ("E-04", "import sys\nsys.meta_path.clear()"),
        ("E-06", "x = 1\nint.f = x"),
        ("D-04", "import gc\nprint(gc.garbage)"),
        ("D-05", "for x in {1,2}:\n print(x)"),
        ("D-08", "try: f()\nexcept TypeError as e: print(e.args[0])"),
        ("D-16", "import platform\nplatform.python_implementation()"),
        ("D-17", "import sys\nsys.setrecursionlimit(100)"),
        ("D-18", "from sys import path as p\np[:] = []"),
        ("D-19", "import weakref\nweakref.ref(f.__code__)"),
        ("D-20", "import hashlib\nhashlib.scrypt"),
        ("D-20", "import shutil\nshutil.make_archive('b', 'xztar')"),
        ("D-30", "import sys\nsys.modules.get('site')"),
        ("D-30", "import sys\nsys.modules['os']"),
        ("D-34", "import importlib.util\nimportlib.util.find_spec.__code__"),
        ("D-35", "import builtins\nsetattr(builtins, '__import__', f)"),
    ):
        assert sites(source) == [(code, 2)], source
    for clean in ("eval('1')", "def f(): pass\nf.__code__.co_name", "def f(id): return [id(x) for x in xs]",
                  "def f(): return str(ValueError('mine'))", "import sys\nsys.modules['m'] = obj",
                  "import sys\n[s.executable for s in xs]", "class X: pass\nvars(X)['__class__'] = y"):
        assert sites(clean) == [], clean


def cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "tools.bella_lint", *args], text=True, capture_output=True, cwd=ROOT)


def test_cli(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    path.write_text('é = "# bella: allow D-01"; id(1)\nid(2)  # bella: allow D-01\npass  # bella: allow D-11\n')
    result = cli(str(path))
    assert result.returncode == 1 and not result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 2 and lines[0].startswith(f"{path}:1:28: D-01: ")
    assert lines[1].startswith(f"{path}:3:7: D-11: ") and "unused" in lines[1].lower()
    assert cli("--select", "D-01,D-03", "--ignore", "D-01", str(path)).returncode == 0
    assert cli("--select", "D-99", str(path)).returncode == 2
    result = cli("--explain", "D-17")
    assert result.returncode == 0
    for field in ("summary", "observable", "note"):
        assert REGISTER["D-17"][field] in result.stdout
    for bad in ("if : pass", "return 1"):
        path.write_text(bad)
        result = cli(str(path))
        assert result.returncode == 2 and f"{path}:1:" in result.stdout


def test_strict(tmp_path: Path) -> None:
    path = tmp_path / "contract.py"
    path.write_text("from typing import Any\ndef f(x): return x\ny: Any = 1\n")
    assert cli(str(path)).returncode == 0
    result = cli("--strict-types", str(path))
    assert result.returncode == 1
    assert re.search(r"contract.py:2:\d+: mypy\[no-untyped-def\]: ", result.stdout)
    assert re.search(r"contract.py:3:\d+: mypy\[explicit-any\]: ", result.stdout)
    path.write_text("def f(x: int) -> int: return x\n")
    assert cli("--strict-types", str(path)).returncode == 0


# These programs exercise a lint pattern without declaring its id. For example C-8-23
# explicitly tests sys.path writes but its spec line says only "section 8". Keep the
# discrepancies separate from declarations. Require the reviewed sites to be reported,
# and fail on any other site. No case names or exemptions go into the linter.
REVIEWED = {
    "D-01": "C-6-38:101 C-7-20:123,124",
    "D-03": ("C-3-92:57,58,62,63,64,65,66,67,68,69,70,71,73,80 C-6-24:119 C-8-15:24 "
             "C-8-19:34,36,40,51,57 C-8-31:147"),
    "D-04": "C-7-77:51 C-9-19:50",
    "D-05": ("C-3-100:94,122 C-3-37:70 C-3-45:176,184,186 C-6-10:81 C-6-12:25 "
             "C-6-13:30,32,34,41,45,52,61,63,70,75,79,82,86,90,92,95,97,99 C-6-17:266 C-6-26:48 "
             "C-7-96:28,30 C-7-97:43,45"),
    "D-64": "C-6-03:11 C-6-07:11",
    "D-06": ("C-3-50:8 C-3-75:12 C-3-81:10 C-7-02:11 C-7-107:15 C-7-108:14 C-7-82:12 C-7-85:25 "
             "C-7-88:13 C-8-13:14 C-9-11:14 C-9-22:12 importframes/show.py:2"),
    "D-08": ("C-3-47:62 C-3-49:22 C-3-52:80 C-6-19:18,25 C-7-36:17 C-7-37:22 C-7-38:21 C-7-39:24 "
             "C-7-40:20 C-7-41:19 C-7-42:20 C-7-43:18 C-7-44:22 C-7-45:18 C-7-46:18 C-7-47:19 "
             "C-7-48:23 C-7-49:22 C-7-50:24 C-7-51:22 C-7-52:29 C-7-54:20 C-7-57:57 C-7-58:27 "
             "C-7-59:22 C-7-60:25"),
    "D-09": "C-3-69:81",
    "D-11": "C-3-95:40",
    "D-12": ("C-3-75:138 C-6-23:141,159 C-7-101:118 C-7-50:17,103 C-7-51:15,79 C-7-52:55 C-7-75:85 "
             "C-7-83:13 C-7-84:16 C-7-86:30,31,32,91,94,96,101,106,107,110,111,114,120,124,131 "
             "C-7-87:20 C-7-91:36 C-8-15:46 C-8-19:65,83,84 C-8-23:14"),
    "D-15": "C-7-30:79",
    "D-17": "C-7-28:32 C-8-20:65 C-8-21:20,48,55,57 importframes/deep.py:7,12,14",
    "D-18": "C-8-23:23,24,25,26,27,28,36",
    "D-19": "C-9-10:88",
    "D-21": ("C-7-28:21 C-8-16:73 C-8-17:41 C-8-18:43 C-8-19:72 C-8-20:117 C-8-27:90 "
             "C-8-32:51 C-9-13:191"),
    "D-30": "C-7-86:136 C-7-94:27 C-8-19:18,61 C-8-23:16",
    "D-39": "C-3-25:118 C-3-45:210 C-6-15:118",
    "D-49": "C-3-103:19 C-3-105:259 C-3-106:320 C-3-99:76",
    "E-05": "C-7-77:62,63",
    "E-06": "C-3-37:176 C-3-55:220 C-6-11:93",
}


def sidecar_ids(directory: Path) -> dict[str, set[str]]:
    ids: dict[str, set[str]] = {}
    for path in directory.glob("*.D-*.json"):
        stem, code = path.stem.rsplit(".", 1)
        ids.setdefault(stem, set()).add(code)
    return ids


def test_sidecar_ids(tmp_path: Path) -> None:
    for suffix in ("", ".D-20", ".D-28"):
        (tmp_path / f"case{suffix}.json").touch()
    assert sidecar_ids(tmp_path) == {"case": {"D-20", "D-28"}}


def test_programs() -> None:
    drivers = list((ROOT / "targets/drivers").glob("*.py"))
    assert len(drivers) == 6
    for path in drivers:
        assert not lint(path.read_text(), str(path)), path
    cases = ROOT / "conformance/cases"
    sidecars = sidecar_ids(ROOT / "conformance/expected")
    extra: set[tuple[str, str, int]] = set()
    for path in sorted(cases.rglob("*.py")):
        source = path.read_text()
        header = "\n".join(line for line in source.split("\n")[:12]
                           if line.startswith(("# spec:", "# status:", "# expect:", "# deviation:")))
        declared = set(re.findall(r"[DE]-\d+", header))
        declared.update(sidecars.get(path.stem, set()))
        case = path.stem.partition("_")[0] if path.parent == cases else str(path.relative_to(cases))
        findings = lint(source, str(path))
        if case.startswith("X-"):
            assert {f.id for f in findings} == declared, case
        extra.update((case, f.id, f.line) for f in findings if f.id not in declared)
    reviewed: set[tuple[str, str, int]] = set()
    for code, rows in REVIEWED.items():
        for row in rows.split():
            case, numbers = row.split(":")
            reviewed.update((case, code, int(n)) for n in numbers.split(","))
    assert extra == reviewed, (sorted(extra - reviewed), sorted(reviewed - extra))


def test_staging_and_payloads() -> None:
    for source in (
        "def make(): exec('x=1')\nmake()",
        "try: raise ValueError('mine')\nexcept ValueError as e: print(e.args[0])",
        "try: f()\nexcept KeyError as e: print(e.args[0])",
        "def f(x: str): return x is not None",
        r"import codecs; codecs.lookup('\ud800')",
        "import weakref; weakref.ref(int)",
        "import sys; sys.modules['builtins']",
        "import os, sys; sys.modules['os.path']",
        "import sys; sys.modules['__main__']",
    ):
        assert not sites(source), source
    assert sites("import math, sys\ndel sys.modules['math']\nimport math") == [("E-04", 3)]
    assert sites("from dataclasses import dataclass\ndef f():\n @dataclass\n class X: pass") == [("E-01", 3)]
    assert sites("def f():\n eval('1')\nif __name__ == '__main__': f()") == [("E-01", 2)]


def test_import_machinery() -> None:
    from pipeline.tests.test_import_text import DIFFERS, PART, REFUSED

    for name, kind in DIFFERS.items():
        result = sites(f"import importlib\nimportlib.{name}()")
        if kind in (PART, REFUSED):
            assert result == [("D-34", 2)], name
        else:
            assert ("D-34", 2) not in result, name


def test_syntax_warning() -> None:
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert sites(r'f"\{x}"', off=True) == [("D-29", 1)]
    assert not caught


def test_shadowing(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    for module in ("pdb", "inspect", "traceback"):
        (tmp_path / f"{module}.py").touch()
    assert not lint("import pdb, inspect, traceback\ninspect.stack()", str(path))
    assert not sites("import sys\n[sys.executable for sys in xs]\ndef g(sys): return sys.executable")
    assert not sites("import sys\nsys = custom\nprint(sys.executable)")

def test_repr_and_output() -> None:
    for s in ("print(repr(object()))", "print(object.__repr__(1))", "x = object(); print(repr(x))"):
        assert sites(s) == [("D-02", 1)]
    assert not sites("repr(object())")
    assert not sites("def f(x: object): print(repr(x))")
    assert sites("import gc\nn = gc.collect()\nprint(n)") == [("D-04", 3)]
    assert sites("import gc\ngc.collect()") == []
    assert sites("class C:\n def __init__(self): self.link = self\n def __del__(self): pass") == [("D-04", 3)]
    assert sites("class C:\n def __init__(self): self.link = None\n def __del__(self): pass") == []
    assert sites("def f(s: set[int]): print(tuple(s))") == [("D-05", 1)]
    assert sites("import sys\nprint(sys.__spec__.cached)") == [("D-16", 2)]
    assert not sites("import sys\nprint(sys.version_info)")


def test_module_namespaces() -> None:
    for name in ("__class__", "__dict__"):
        for namespace in ("vars(m)", "m.__dict__"):
            source = f"from types import ModuleType\nm = ModuleType('m')\n{namespace}['{name}'] = 1"
            assert sites(source) == [("D-38", 3)]
            assert sites(source.replace("ModuleType('m')", "C()")) == []
    assert sites("from pkg import __file__ as filename") == [("D-12", 1)]
    assert sites("import sys\nfrom sys import executable\nprint(executable)") == [("D-21", 2)]


def test_exclusion_tables() -> None:
    from pipeline.exclusions import CALLS, MODULES, NAMES, NOT_INSTALLED

    for (module, attr), code in (NAMES | CALLS).items():
        assert sites(f"import {module} as m\nm.{attr}()") == [(code, 2)]
        assert not sites(f"import {module} as m\ndef f(m): return m.{attr}()")
    for module, code in (MODULES | NOT_INSTALLED).items():
        assert sites(f"import {module}") == [(code, 1)]


def test_selection_and_allow() -> None:
    assert sites("id(1); id(2)  # bella: allow D-01") == []
    assert sites("id(__file__)  # bella: allow D-01") == [("D-12", 1)]
    assert sites("import sys\nsys._getframe()  # bella: allow E-02") == []
    assert sites('s = """abc\n# bella: allow D-01\n"""') == []
    assert not lint("id(1)  # bella: allow D-11", "p.py", select={"D-12"})
