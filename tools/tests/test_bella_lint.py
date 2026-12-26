"""Run with python -m pytest tools/tests/test_bella_lint.py. No C++ build or program execution."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tools.bella_lint import lint
from tools.bella_lint.rules import REGISTER, ROOT, RULES, SIZE_RULE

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
    "D-05": (2, "s = {'a', 'b'}\nprint(list(s))", "s = {1, 2}\nprint(list(s))"),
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
    "D-47": (2, "class C: pass\nC.__abstractmethods__ = {'f'}", "C.__abstractmethods__ = frozenset()"),
    "D-49": (2, "class Meta(type):\n    def mro(cls): pass", "class C:\n    def mro(self): pass"),
    "D-57": (2, "import math\nmath.nan + -math.nan", "import math\nmath.nan + 1"),
    "D-59": (2, "def __index__(self):\n    C.__getitem__ = f", "def __index__(self): return self.__getitem__(1)"),
    "D-64": (2, "x = 0\nprint(list({16, 8, 0}))", "x = 0\nprint(sorted({16, 8, 0}))"),
    SIZE_RULE: (2, "import sys\nsys.getsizeof(x)", "def f(sys): return sys.getsizeof(x)"),
    "D-67": (2, "x = 0\ng = (lambda: (yield x))()", "def g():\n    yield (lambda: 0)"),
    "D-68": (4, "def outer():\n    i = 70\n    def inner():\n        return [lambda: i for i in range(3)], i\n    return inner",
             "def outer():\n    i = 70\n    def inner():\n        return [i for i in range(3)], i\n    return inner"),
}


def test_table() -> None:
    data = tomllib.loads((ROOT / "docs/deviations.toml").read_text())["deviations"]
    exclusions = set(re.findall(r"^\| (E-\d+) \|", (ROOT / "docs/dialect-spec.md").read_text(), re.M))
    assert set(RULES) == set(data) | exclusions
    assert SIZE_RULE in data
    assert {i for i, r in RULES.items() if r.message} == set(PAIRS)
    for i in set(data) | exclusions:
        rule = RULES[i]
        assert rule.lint == (data[i]["lint"] if i in data else "exclusion")
        if rule.lint == "no" and i not in {"D-47", "D-57", "D-59"}:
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
        lines = yes.splitlines()
        lines[line - 1] += f"  # bella: allow {code}"
        assert sites("\n".join(lines), lean=lean, off=off) == [], code
        unused = lint(f"pass  # bella: allow {code}", "p.py", lean=lean, syntax_warnings_off=off)
        assert len(unused) == 1 and unused[0].id == code and "Unused" in unused[0].message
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
        ("D-05", "for x in {a,b}:\n print(x)"),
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


def test_programs() -> None:
    from tools.bella_lint.gate import check_programs

    assert len(list((ROOT / "targets/drivers").glob("*.py"))) == 6
    assert check_programs(ROOT) == 0


def test_gate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from tools.bella_lint.gate import check_programs

    cases = tmp_path / "conformance/cases"
    expected = tmp_path / "conformance/expected"
    drivers = tmp_path / "targets/drivers"
    for folder in (cases, expected, drivers):
        folder.mkdir(parents=True)
    (drivers / "main.py").write_text("pass")
    case = cases / "C-1.py"
    case.write_text("# spec: section 2 (D-03)\nid(x)\n")
    assert check_programs(tmp_path) == 1
    out = capsys.readouterr().out
    assert "C-1.py:2:1: D-01:" in out and "D-03:" not in out
    case.write_text("# spec: section 2 (D-01 and D-02)\nid(x)\n")
    assert check_programs(tmp_path) == 0
    side = expected / "C-1.D-20.json"
    side.touch()
    assert check_programs(tmp_path) == 0
    case.write_text("# spec: section 2 (D-01)\nid(x)\nimport hashlib\nhashlib.scrypt\n")
    assert check_programs(tmp_path) == 0
    (expected / "C-1.D-99.json").touch()
    assert check_programs(tmp_path) == 1
    assert "D-99: Unknown" in capsys.readouterr().out
    (expected / "C-1.D-99.json").unlink()
    (drivers / "main.py").write_text("# spec: D-01\nid(x)")
    assert check_programs(tmp_path) == 1
    case.write_text("return 1")
    assert check_programs(tmp_path) == 2


def test_header_measured_by_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from tools.bella_lint.gate import EXTRA_DECLARATIONS, check_programs

    ((name, code, reason),) = EXTRA_DECLARATIONS
    assert name == "C-7-101_inspect_source.py" and code == "D-12"
    assert reason == "the case measures its own header"
    cases = tmp_path / "conformance/cases"
    drivers = tmp_path / "targets/drivers"
    cases.mkdir(parents=True)
    drivers.mkdir(parents=True)
    (drivers / "main.py").write_text("pass")
    (cases / name).write_text("print(__file__)\nid(x)\npass  # bella: allow D-12")
    (cases / "other.py").write_text("print(__file__)")
    assert check_programs(tmp_path) == 1
    out = capsys.readouterr().out
    assert f"{name}:1:" not in out and f"{name}:2:1: D-01:" in out
    assert f"{name}:3:7: D-12: Unused" in out and "other.py:1:7: D-12:" in out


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


def test_set_outputs() -> None:
    for display, code in (
        ("{x}", ""), ("{*xs}", "D-05"), ("{1, -2.0}", ""), ("{False, (None, (+2,))}", ""),
        ("{'a', 'b'}", "D-05"), ("{1, (b'a',)}", "D-05"), ("{0, a}", "D-05"),
        ("{1, 2, a}", "D-05"), ("{1, -2, (+3, None)}", "D-64"), ("{'a', 'b', 'c'}", "D-64"),
        ("set([x])", ""), ("frozenset()", ""), ("set('aa')", ""), ("set(xs)", "D-05"),
    ):
        for bind in ("", "s = ", "s: set = "):
            name = "s" if bind else display
            for use in (f"print(list({name}))", f"for item in {name}: print(item)"):
                source = (bind + display if bind else "") + "\n" + use
                assert sites(source) == ([(code, 2)] if code else []), source
                assert sites("def f():\n " + source.replace("\n", "\n ")) == ([(code, 3)] if code else []), source
            assert not sites(f"{bind}{display}\nprint(sorted({name}))")
    assert sites("s = {1,2,3}\ndef f(): print(s)") == [("D-64", 2)]
    assert not sites("s = {1,2,3}\ndef f(s): print(s)")
    assert sites("s = {1,2,3}\ns = {4,5,6}\nprint(s)") == [("D-05", 3)]
    assert sites("s = {1}\ns.add(x)\nprint(s)") == [("D-05", 3)]


def test_broad_handlers() -> None:
    for clause, value in ((" Exception as e", "e"), (" BaseException as e", "e"), ("", "sys.exception()"),
                          ("", "sys.exc_info()[1]"), ("", "e")):
        setup = " e = sys.exception()\n" if not clause and value == "e" else ""
        for use in (f"repr({value})", f"str({value})", f"{value}.args", f"{value}.args[0]"):
            s = f"import sys\ntry: f()\nexcept{clause}:\n{setup} print({use})"
            assert sites(s) == [("D-08", len(s.splitlines()))], s
            assert not sites(s + "  # bella: allow D-08")
    assert not sites("try: f()\nexcept Exception as e: print(type(e).__name__, len(e.args))")
    assert not sites("try: raise ValueError('mine')\nexcept Exception as e: print(repr(e), e.args)")
    assert not sites("import sys\nprint(repr(sys.exception()))")
    assert not sites("try: f()\nexcept Exception as e: pass\nprint(e.args)")


def test_size_and_explain() -> None:
    for call in ("object.__sizeof__(x)", "x.__sizeof__()", "from sys import getsizeof as size; size(x)"):
        assert sites(call) == [(SIZE_RULE, 1)]
    assert not sites("class C:\n def __sizeof__(self): return 1")
    text = cli("--explain", SIZE_RULE).stdout
    assert "compiled program's own" in text and "provisional" not in text.lower() and "C-3-94" in text   # the register's entry
    text = cli("--explain", "D-33").stdout
    assert "str subclass" in text and "typed" in text
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]["bella-lint"] == "tools.bella_lint.__main__:main"


def test_project_policy(tmp_path: Path) -> None:
    from pipeline.closed_world import program_includes, program_main_stack, program_policy

    policy = tmp_path / "bella.toml"
    nested = tmp_path / "pkg"
    nested.mkdir()
    path = nested / "example.py"
    path.write_text("id(x); print(__file__)\n")
    policy.write_text('[platform]\nmain_stack_mib = 8\n[closure]\ninclude = ["struct"]\n'
                      '[lint]\nselect = ["D-01", "D-12"]\nignore = ["D-12"]\nstrict_types = false\n')
    assert program_includes(nested) == ("struct",) and program_main_stack(nested) == 8 and program_policy(nested) == {}
    result = cli(str(path))
    assert result.returncode == 1 and "D-01:" in result.stdout and "D-12:" not in result.stdout
    assert cli("--ignore", "D-01", str(path)).stdout.count("D-12:") == 1
    assert cli("--select", "D-03", str(path)).returncode == 0
    assert "D-12:" in cli("--select", "D-12", str(path)).stdout
    other = tmp_path / "other.py"
    other.write_text(path.read_text())
    (nested / "bella.toml").write_text('[lint]\nselect = ["D-12"]\n')
    result = cli(str(path), str(other))
    assert result.returncode == 1
    assert [line.split(": ")[1] for line in result.stdout.splitlines()] == ["D-12", "D-01"]
    path.write_text("def f(x): return x\n")
    (nested / "bella.toml").write_text("[lint]\nstrict_types = true\n")
    assert cli(str(path)).returncode == 1
    assert cli("--no-strict-types", str(path)).returncode == 0
    for bad in ("select = 1", "ignore = [1]", 'select = ["D-99"]', "strict_types = 1", "select = ["):
        (nested / "bella.toml").write_text("[lint]\n" + bad)
        result = cli(str(path))
        assert result.returncode == 2 and "bella.toml" in result.stderr


def test_declarations(tmp_path: Path) -> None:
    from tools.bella_lint.gate import discrepancies, sidecar_ids

    for suffix in ("", ".D-20", ".D-28"):
        (tmp_path / f"case{suffix}.json").touch()
    assert sidecar_ids(tmp_path) == {"case": {"D-20", "D-28"}}
    for code in RULES:
        assert not discrepancies(f"# spec: {code}", [], set())
        if code.startswith("D-"):
            assert not discrepancies("", [], {code})
    for field in ("spec", "status", "expect", "deviation"):
        source = f"#{'x' * 12}\n" * 11 + f"# {field}: D-01, D-27, D-28\nid(a); id(b)"
        assert not discrepancies(source, lint(source, "p.py"), set())
        assert discrepancies("\n" + source, lint("\n" + source, "p.py"), set())
        problems = discrepancies(f"# {field}: D-99, E-99", [], set())
        assert [p.id for p in problems] == ["D-99", "E-99"]
        assert all("Unknown" in p.message for p in problems)
    source = "# spec: D-01\nid(a)\npass  # bella: allow D-01"
    problems = discrepancies(source, lint(source, "p.py"), set())
    assert len(problems) == 1 and "Unused" in problems[0].message
    source = "pass  # bella: allow D-99"
    problems = discrepancies(source, lint(source, "p.py"), set())
    assert len(problems) == 1 and "Unknown" in problems[0].message


def test_syntax_subsets() -> None:
    for op in ("+", "-", "*", "/", "//", "%", "**"):
        assert sites(f"from math import nan as n\n-n {op} float('NaN')") == [("D-57", 2)]
        assert not sites(f"def f(float): return float('nan') {op} float('nan')")
    for name in ("__getitem__", "__setitem__", "__delitem__"):
        for write in (f"del C.{name}", f"C.{name} = other", f"setattr(C, '{name}', other)"):
            assert sites(f"class K:\n def __index__(self): {write}") == [("D-59", 2)]
            assert not sites(f"class K:\n def other(self): {write}")
    assert sites("C.__abstractmethods__ = frozenset({'f'})") == [("D-47", 1)]
    assert not sites("C.__abstractmethods__ = frozenset([])")
    assert sites("try: f()\nexcept Exception as e: print('why ' + repr(e))") == [("D-08", 2)]
    assert sites("import sys\ntry: f()\nexcept:\n _, e, _ = sys.exc_info()\n print(e.args)") == [("D-08", 5)]


def test_d20_ssl() -> None:
    for module in ("ssl", "_ssl"):
        for source in (f"import {module}", f"from {module} import SSLContext"):
            for alias in ("", " as tls"):
                assert sites(source + alias) == [("D-20", 1)], source + alias
        assert sites(f"from .{module} import SSLContext") == []
        for call in (f'__import__("{module}")', f'import importlib\nimportlib.import_module("{module}")',
                     f'from importlib import import_module as im\nim("{module}")'):
            assert "D-20" in [code for code, _ in sites(call)], call
        assert sites(f'name = "{module}"\nprint(name)') == []
