"""Run with python -m pytest tools/tests/test_bella_lint.py. The scope sweep runs on the host CPython."""

import ast
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from textwrap import indent

import pytest

from tools.bella_lint import lint
from tools.bella_lint.rules import REGISTER, ROOT, RULES, SIZE_RULE
from tools.tests.comprehension_scopes import (
    ClassRead, NestedCase, annotation_cases, cases, class_reader_cases, class_write_cases, enclosing_parameter_cases,
    nested_cases, nested_program, type_parameter_cases, use_cases,
)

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
    # the comprehension itself is D-68's, allowed on its first line; the early read stands on the second
    "D-71": (5, "def outer():\n    y = 37\n    def work():\n        return [(lambda: y)() for x in [1]  # bella: allow D-68\n"
                "                if type(y) for y in [7]], y\n    return work",
             "def outer():\n    y = 37\n    def work():\n        return [y for x in [1]\n"
             "                if type(y) for y in [7]], y\n    return work"),
    "D-78": (1, "class Manager:\n    __enter__ = Lookup()\n    def __exit__(self, *exc): pass",
             "class Manager:\n    def __enter__(self): pass\n    def __exit__(self, *exc): pass"),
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


def test_manager_lookups() -> None:
    """Observe lookup separately from invocation. Only the latter runs the ordinary methods."""
    preamble = """
import functools
log = []
class Descriptor:
    def __init__(self, func):
        self.func = func
    def __get__(self, obj, owner):
        log.append(self.func.__name__)
        return self.func
def descriptor(func):
    return Descriptor(func)
"""
    programs = [preamble]
    expected = []
    for prefix in ("", "a"):
        enter, leave = f"__{prefix}enter__", f"__{prefix}exit__"
        asynchronous = "async " if prefix else ""
        for kind in ("plain", "staticmethod", "classmethod", "property", "functools.cached_property",
                     "descriptor", "call", "name", "annotation"):
            definitions = {}
            for name in (enter, leave):
                rows: list[str] = []
                method = f"{asynchronous}def {name}(*args): log.append('call {name}')"
                if kind in {"property", "functools.cached_property"}:
                    rows.extend((f"@{kind}", f"def {name}(self):",
                                 f"    log.append('{name}')", f"    {asynchronous}def bound(*args): log.append('call {name}')",
                                 "    return bound"))
                elif kind in {"call", "name", "annotation"}:
                    rows.append(method)
                    if kind == "name":
                        rows.extend((f"value = Descriptor({name})", f"{name} = value"))
                    else:
                        annotation = ": object" if kind == "annotation" else ""
                        rows.append(f"{name}{annotation} = Descriptor({name})")
                else:
                    if kind != "plain":
                        rows.append(f"@{kind}")
                    rows.append(method)
                definitions[name] = "\n    ".join(rows)
            descriptor = kind not in {"plain", "staticmethod", "classmethod"}
            for names in ((enter, leave), (enter,), (leave,)):
                source = "class Manager:\n    " + "\n    ".join(definitions[n] for n in names) + "\n"
                missing = len(names) == 1
                assert sites(source) == ([("D-78", 1)] if descriptor or missing else []), source
                programs.append(source + f"""
{asynchronous}def visit():
    try:
        {asynchronous}with Manager():
            log.append("body")
    except TypeError:
        log.append("TypeError")
""")
                programs.append("try: visit().send(None)\nexcept StopIteration: pass\n" if prefix else "visit()\n")
                programs.append("print(*log)\nlog.clear()\n")
                if missing:
                    # Missing exit prevents even the enter lookup. Missing
                    # enter leaves the trace of exit's descriptor alone.
                    expected.append((f"{leave} " if descriptor and leave in names else "") + "TypeError")
                else:
                    expected.append((f"{leave} {enter} " if descriptor else "") + f"call {enter} body call {leave}")
    result = subprocess.run([sys.executable, "-P", "-s", "-"], text=True, capture_output=True, check=True,
                            env={**os.environ, "PYTHONHASHSEED": "0"}, input="".join(programs))
    assert result.stdout.splitlines() == expected


def test_manager_pairs() -> None:
    for enter, leave in (("__enter__", "__exit__"), ("__aenter__", "__aexit__")):
        for one, other in ((enter, leave), (leave, enter)):
            first = f"    def {one}(self): pass\n"
            second = f"    def {other}(self): pass\n"
            base = "class Base(object):\n" + first
            assert sites(base) == [("D-78", 1)]
            assert sites(base + "class Mid(Base): pass\nclass C(Mid):\n" + second) == [("D-78", 1)]
            assert sites(base + "class C(Base):\n" + first) == [("D-78", 1), ("D-78", 3)]
            assert not sites("class Base: pass\nclass C(Base, Imported):\n" + first)
            assert not sites("class Base(Imported): pass\nclass C(Base):\n" + first)
            assert sites("class C(Imported):\n" + first + f"    {other} = value") == [("D-78", 1)]
            assert sites("class C:\n" + first + f"    {other}: object") == [("D-78", 1)]
            assert not sites("class C:\n" + first + second + f"    def f(self): {one} = value")
            assert not sites("class C:\n" + first + f"    {other} = lambda *a: None")
            assert not sites("class C:\n" + first + f"    {other} = staticmethod(f)")
            assert sites("class C:\n" + first + f"    if flag:\n        {other} = value") == [("D-78", 1)]
    assert not sites("class C: pass\nC.__enter__ = Lookup()")
    assert not sites("class C:\n    global __enter__\n    __enter__ = value")
    assert sites("class C:\n    from other import value as __enter__") == [("D-78", 1)]
    assert not sites("class Base: pass\ndef f(Base):\n    class C(Base):\n        def __enter__(self): pass")
    assert sites("def f():\n    class Base: pass\n    class C(Base):\n        def __enter__(self): pass") == [("D-78", 3)]
    assert not sites("class C:\n    import builtins as b\n    @b.classmethod\n    def __enter__(cls): pass\n"
                     "    @b.staticmethod\n    def __exit__(*exc): pass")
    assert not sites("class C:\n    __exit__: object")
    assert sites("def f():\n    class C:\n        __exit__ = __enter__ = descriptor") == [("D-78", 2)]
    for wrapper in ("classmethod", "staticmethod"):
        head = "class C:\n    def __exit__(self, *args): pass\n"
        assert not sites(head + f"    @{wrapper}\n    @descriptor\n    def __enter__(self): pass")
        assert sites(head + f"    @descriptor\n    @{wrapper}\n    def __enter__(self): pass") == [("D-78", 1)]
        assert sites(f"{wrapper} = descriptor\n" + head + f"    @{wrapper}\n    def __enter__(self): pass") == [("D-78", 2)]
    text = cli("--explain", "D-78").stdout
    for part in ("metaclass", "imported", "after the class"):
        assert part in text


def test_early_reads() -> None:
    """D-71: a target of D-68 read inside the comprehension before its clause has bound it. Each shape is one CPython
    hands a cell object and a compiled program refuses (measured on 3.15.2, 2026-12-29); D-68 flags the comprehension
    beside it, since what the function reads from the name afterwards is D-68's."""
    def program(body: str, *, declared: bool = False, before: str = "") -> str:
        return ("def outer():\n    y = 37\n    def work():\n" + ("        nonlocal y\n" if declared else "") + before
                + f"        return {body}, y\n    return work")

    read = "seen.append(type(y))"
    capture = "(lambda: y)()"
    early = (
        f"[{capture} for x in [1] if {read} for y in [7]]",                          # an earlier clause's condition
        f"{{{capture} for x in [1] if {read} for y in [7]}}",
        f"{{x: {capture} for x in [1] if {read} for y in [7]}}",
        f"[{capture} for x in [1] for z in [{read}] for y in [7]]",                  # a later clause's iterable
        f"{{{capture}: 0 for x in [1] for z in [{read}] for y in [7]}}",
        f"{{**{{0: {capture}}} for x in [1] if {read} for y in [7]}}",               # one that unpacks (PEP 798; the pipeline refuses it)
        f"[{capture} for x in [1] for y in [{read}]]",                               # the binding clause's own iterable
        f"[{capture} for x in [1] for d[{read}], y in [(1, 7)]]",                    # its target, before the name
        f"[{capture} for x in [1] for d[{read}] in [1] for y in [7]]",               # an earlier clause's target
        f"[{capture} for x in [1] if (lambda: {read})() for y in [7]]",              # made there: a function,
        f"[{capture} for x in [1] if list({read} for _ in [0]) for y in [7]]",       # a generator expression,
        f"[{capture} for x in [1] if [{read} for _ in [0]] for y in [7]]",           # a comprehension
        f"[{capture} for x in [1] if (lambda t={read}: t)() for y in [7]]",          # a default, evaluated outside
        f"[{capture} for x in [1] if list(t for t in [{read}]) for y in [7]]",       # a first iterable, the same
        f"[{capture} for x in [1] if [0 for y in [{read}]] for y in [7]]",
    )
    for body in early:
        for declared in (False, True):
            line = 5 if declared else 4
            assert sites(program(body, declared=declared)) == [("D-68", line), ("D-71", line)], body
    # two levels down, and the read alone allowed
    deep = ("def outer():\n    y = 37\n    def middle():\n        def work():\n"
            f"            return [{capture} for x in [1] if {read} for y in [7]], y\n        return work\n    return middle")
    assert sites(deep) == [("D-68", 5), ("D-71", 5)]
    assert sites(deep.replace(", y\n", ", y  # bella: allow D-71\n")) == [("D-68", 5)]
    # D-68 alone: the read is the function's, comes after the binding, or is of another variable of the name
    late = (
        f"[{capture} for y in [{read}]]",                                            # the first iterable is the function's
        f"[{capture} for x in [1] for y in [7] if {read}]",
        f"[{capture} for x in [1] for y, d[{read}] in [(7, 1)]]",                    # the target, after the name
        f"[{capture} for x in [1] if [{read} for y in [5]] for y in [7]]",           # a nested comprehension's own target
        f"[{capture} for x in [1] if (lambda y: {read})(0) for y in [7]]",           # a lambda's parameter
        f"[{capture} for x in [1] for y in [7]]",
    )
    for body in late:
        assert sites(program(body)) == [("D-68", 4)], body
    # neither: nothing captures the target, a generator expression, the name is the function's own or a global, the
    # function does not read the enclosing function's variable, a function of the module
    assert sites(program(f"[y for x in [1] if {read} for y in [7]]")) == []
    assert sites(program(f"list({capture} for x in [1] if {read} for y in [7])")) == []
    assert sites(program(f"[{capture} for x in [1] if {read} for y in [7]]", before="        y = 5\n")) == []
    assert sites(program(f"[{capture} for x in [1] if {read} for y in [7]]", before="        global y\n")) == []
    assert sites(program(f"[{capture} for x in [1] if {read} for y in [7]]").replace("]], y\n", "]]\n")) == []
    assert sites(f"y = 37\ndef work():\n    return [{capture} for x in [1] if {read} for y in [7]], y") == []


def test_comprehension_scopes() -> None:
    programs = list(cases())
    assert len(programs) >= 200
    result = subprocess.run([sys.executable, "-P", "-s", "-"], text=True, capture_output=True, check=True,
                            input="".join(case.source for case in programs))
    for case, row in zip(programs, result.stdout.splitlines(), strict=True):
        name, types, after, outer, error = ast.literal_eval(row)
        assert name == case.name and outer == 37, row
        assert error in ("", "UnboundLocalError", "NameError"), row
        found = lint(case.source, "scopes.py", select={"D-68", "D-71"})
        assert [(f.id, f.line, f.col) for f in found] == case.sites(types, after), (row, case.source)


NESTED_MESSAGE = ("A function nested beside this comprehension reads the name from an enclosing function: "
                  "CPython raises NameError at that read; a compiled program reads the enclosing function's variable.")


OTHER_MESSAGE = ("Another use of this name in the function (a comprehension, a generator expression or a nested "
                 "function's assignment) is, under CPython, a use of the function's own variable: a read can raise "
                 "UnboundLocalError or NameError and a nonlocal assignment does not reach the enclosing function's "
                 "variable; a compiled program reads and writes the enclosing function's variable.")


def observations[T: NestedCase](programs: Sequence[T]) -> Iterator[tuple[T, list[int | str | None], list[int], str, int | str | None]]:
    result = subprocess.run([sys.executable, "-P", "-s", "-"], text=True, capture_output=True, check=True,
                            env={**os.environ, "PYTHONHASHSEED": "0"}, input="".join(c.source for c in programs))
    for case, row in zip(programs, result.stdout.splitlines(), strict=True):
        label, seen, direct, error, outer = ast.literal_eval(row)
        assert label == case.name and error in ("", "NameError", "UnboundLocalError"), row
        yield case, seen, direct, error, outer


def check_target(case: NestedCase, message: str) -> None:
    found = lint(case.source, "scopes.py", select={"D-68", "D-71"})
    target = case.target if isinstance(case, ClassRead) else "y"
    expected = [("D-68", *case.position(), target, message)] if message else []
    assert [(f.id, f.line, f.col, f.target, f.message) for f in found] == expected, (case.name, case.source)


def test_nested_readers() -> None:
    programs = list(nested_cases())
    assert len(programs) >= 648
    for case, seen, direct, error, outer in observations(programs):
        message = ""
        if error:
            assert error == "NameError" and not seen and outer == 37, case.name
            message = OTHER_MESSAGE if case.use in {"generator", "update"} else NESTED_MESSAGE
        elif case.use == "store":
            assert seen == [None] and outer in {37, 81}, case.name
            if outer == 37:
                message = OTHER_MESSAGE
        elif direct == [7]:
            message = RULES["D-68"].message
        check_target(case, message)


def test_other_uses() -> None:
    programs = list(use_cases())
    assert len(programs) == 1944
    # Isolate the independent L1 global lookup difference with a control
    # that does not even have the binding comprehension.
    controls = [replace(c, source=c.source.replace(c.comp, "pass")) for c in programs if c.global_l1()]
    assert len(controls) == 120
    baseline = {c.name: (c.name, *row) for c, *row in observations(controls)}
    # Compare the opposite order live. A sibling comprehension that runs first
    # can succeed. Its twin that runs last must actually fail for a warning.
    differences = set()
    for case, seen, direct, error, outer in observations(programs):
        if recorded := case.global_l1():
            row = (case.name, seen, direct, error, outer)
            assert row == baseline[case.name] == (case.name, [53], [], "", 37)
            assert row != recorded
        elif error:
            assert not seen and outer == 37, case.name
            assert error == ("UnboundLocalError" if case.use in {"list", "set", "dict"} else "NameError")
            differences.add(case.name)
        elif direct == [7] or seen == [7]:
            differences.add(case.name)
        elif case.use in {"store", "readback", "update", "delete"} and case.owner not in {"assign", "param"}:
            assert seen == ([81] if case.use == "readback" else [None]), case.name
            changed = {"store": 81, "readback": 81, "update": 38, "delete": "UnboundLocalError"}
            assert outer in (37, changed[case.use]), case.name
            if outer == 37:
                differences.add(case.name)
    for case in programs:
        message = ""
        if case.last() in differences or case.name in differences:
            if case.capture and case.owner != "plain":
                message = RULES["D-68"].message
            else:
                message = NESTED_MESSAGE if case.use == "def" else OTHER_MESSAGE
        check_target(case, message)


CLASS_ANNOTATION = ("In later annotation scopes of this class CPython looks for this name in the class and module. "
                    "A compiled program reads the enclosing function's variable.")


def test_class_annotation_scopes() -> None:
    programs = list(annotation_cases())
    assert len(programs) == 428
    controls = [replace(c, source=c.source.replace(c.comp, "None")) for c in programs]
    for row, control in zip(observations(programs), observations(controls), strict=True):
        case, seen, _, error, outer = row
        assert case.name == control[0].name and not error and not control[3]
        differs = seen != control[1]
        if differs:
            assert outer == 37 and (seen, control[1]) in (([53], [37]), ([5337], [3737])), case.name
        check_target(case, CLASS_ANNOTATION if differs else "")


CLASS_READER = ("CPython reads an initially empty class cell here. A read before a write raises NameError. "
                "A compiled program reads the enclosing binding.")
CLASS_WRITE = ("CPython redirects this nonlocal assignment to an initially empty class cell. "
               "A compiled program writes to the enclosing variable.")
TYPE_PARAMETER = ("After the class comprehension both programs look in the class namespace first. "
                  "If the name is absent there, CPython searches the module and then builtins (raising NameError "
                  "if neither defines it), while a compiled program reads the type parameter.")


@pytest.mark.parametrize(("generate", "message", "count"), [
    (class_reader_cases, CLASS_READER, 5255),
    (type_parameter_cases, TYPE_PARAMETER, 883),
    (class_write_cases, CLASS_WRITE, 400),
])
def test_class_reads(generate: Callable[[], Iterator[ClassRead]], message: str, count: int) -> None:
    programs = list(generate())
    assert len(programs) == count
    controls = [replace(c, source=c.source.replace(c.comp, "None")) for c in programs]
    for row, control in zip(observations(programs), observations(controls), strict=True):
        case, seen, _, error, outer = row
        assert case.name == control[0].name
        differs = row[1:] != control[1:]
        expected = message
        if differs and message == CLASS_WRITE:
            assert outer != control[4] and not control[3], case.name
            if error:  # the augmented assignment reads before writing
                assert error == "NameError" and not seen, case.name
                expected = CLASS_READER
            else:
                assert seen == control[1], case.name
        elif differs:
            assert not control[3] and control[1] in ([37], [None]), case.name
            assert error == "NameError" or message == TYPE_PARAMETER, case.name
        check_target(case, expected if differs else "")


def test_enclosing_parameter_reads() -> None:
    programs = list(enclosing_parameter_cases())
    assert len(programs) == 242
    controls = [replace(c, source=c.source.replace(c.comp, "None")) for c in programs]
    for row, control in zip(observations(programs), observations(controls), strict=True):
        case, seen, _, error, _ = row
        assert control[0].name == case.name and control[1] == [None] and not control[3], case.name
        if error:
            assert error == "NameError" and not seen, case.name
            message = TYPE_PARAMETER if case.name == "missing_field" else CLASS_READER
        elif seen != control[1]:
            assert seen == (["builtin"] if case.name == "builtin_field" else [53]), case.name
            message = TYPE_PARAMETER
        else:
            message = ""
        check_target(case, message)


def test_stacked_class_annotations() -> None:
    for outer in (False, True):
        for inner in (False, True):
            source = f"""y = 53
def stacked(y=37):
    class C:
        {"[lambda: y for y in ()]" if outer else "None"}
        class K:
            {"[y for y in ()]" if inner else "None"}
            a: y
            type A = y
    for read in (lambda: C.K.__annotations__["a"], lambda: C.K.A.__value__):
        try: print(read())
        except NameError: print("NameError")
stacked()
"""
            result = subprocess.run([sys.executable, "-P", "-s", "-"], text=True, capture_output=True,
                                    check=True, input=source)
            assert result.stdout.splitlines() == ["53" if inner else "NameError" if outer else "37"] * 2
            expected = []
            if inner:
                expected = [(6, 13, "y", CLASS_ANNOTATION)]
            elif outer:
                expected = [(7, 16, "y", CLASS_READER), (8, 22, "y", CLASS_READER)]
            assert [(f.line, f.col, f.target, f.message) for f in lint(source, "p.py", select={"D-68"})] == expected


def test_class_namespace_before_parameter_fallback() -> None:
    for target in (False, True):
        for write in (False, True):
            source = f"""class Dynamic:
    {"[missing for missing in ()]" if target else "None"}
    type A[missing] = missing
{"Dynamic.missing = 81" if write else "pass"}
try:
    v = Dynamic.A.__value__
    print("parameter" if v is Dynamic.A.__type_params__[0] else v)
except NameError: print("NameError")
"""
            result = subprocess.run([sys.executable, "-P", "-s", "-"], text=True, capture_output=True,
                                    check=True, input=source)
            assert result.stdout.strip() == ("81" if write else "NameError" if target else "parameter")
            expected = [(3, 23, "missing", TYPE_PARAMETER)] if target else []
            assert [(f.line, f.col, f.target, f.message) for f in lint(source, "p.py", select={"D-68"})] == expected


def _class_output(source: str) -> list[str]:
    result = subprocess.run([sys.executable, "-P", "-s", "-"], text=True, capture_output=True,
                            env={**os.environ, "PYTHONHASHSEED": "0"}, check=True, input=source)
    return result.stdout.splitlines()


@pytest.mark.parametrize("name", ["__module__", "__qualname__", "__doc__"])
@pytest.mark.parametrize("capture", [False, True])
@pytest.mark.parametrize("use", ["field", "alias", "fallback"])
def test_implicit_class_bindings(name: str, capture: bool, use: str) -> None:
    fallback = use == "fallback"
    cls, doc = ("Store", "goods") if fallback else ("Box", "shop")
    statement, read = {
        "field": ("cost: ", 'Box.__annotations__["cost"]'),
        "alias": ("type Receipt = ", "Box.Receipt.__value__"),
        "fallback": ("type Ticket = ", "Store.Ticket.__value__"),
    }[use]
    head = "" if fallback else f"{name} = 83\n"
    for has_doc in (True, False):
        source = f"""{head}class {cls}[{name}]:
    {repr(doc) if has_doc else "pass"}
    [{"lambda: " if capture else ""}{name}+1 for {name} in (7,9)]
    {statement}{name}
print({name!r} in {cls}.__dict__)
try:
    v = {read}
    print("P" if v is {cls}.__type_params__[0] else v)
except NameError: print("NameError")
"""
        value = {"__module__": "__main__", "__qualname__": "NameError" if fallback else "83",
                 "__doc__": doc if has_doc and not capture else "None"}[name]
        assert _class_output(source) == [str(name != "__qualname__"), value]
        expected = []
        if name == "__doc__" and capture and has_doc:
            expected = [("D-68", 4 if fallback else 5, 5 + len(statement), name, TYPE_PARAMETER)]
        found = lint(source, "p.py", select={"D-68"})
        assert [(f.id, f.line, f.col, f.target, f.message) for f in found] == expected, source


def test_class_read_sites() -> None:
    head = "def outer(y, z):\n    class C:\n        "
    line = "[(lambda: (y, z))() for y, z in ()]\n        "
    body = "def f(): return y, z, y"
    found = lint(head + line + body, "p.py")
    assert [(f.line, f.col, f.target, f.message) for f in found] == [
        (4, 25, "y", CLASS_READER), (4, 28, "z", CLASS_READER), (4, 31, "y", CLASS_READER)]
    assert not sites(head + line + body + "  # bella: allow D-68")
    before = head + body + "\n        " + line
    assert [(f.line, f.col, f.target, f.message) for f in lint(before, "p.py")] == [
        (3, 25, "y", CLASS_READER), (3, 28, "z", CLASS_READER), (3, 31, "y", CLASS_READER)]
    assert not sites(head + body + "  # bella: allow D-68\n        " + line)
    alias = "type A[y, z] = (y, z, y)"
    found = lint(head + line + alias, "p.py")
    assert [(f.line, f.col, f.target, f.message) for f in found] == [
        (4, 25, "y", TYPE_PARAMETER), (4, 28, "z", TYPE_PARAMETER), (4, 31, "y", TYPE_PARAMETER)]
    assert not sites(head + line + alias + "  # bella: allow D-68")
    inner = "class K[y, z, V: y, W = z](list[y]): pass"
    assert [(f.line, f.col, f.target, f.message) for f in lint(head + line + inner, "p.py")] == [
        (4, 9 + inner.rindex("y,"), "y", TYPE_PARAMETER), (4, 9 + inner.index("z]"), "z", TYPE_PARAMETER)]
    assert not sites(head + line + inner + "  # bella: allow D-68")
    assert not sites("class C:\n    [y for y in ()]\n    def f[y](self, a=y): pass")
    head = ("from __future__ import annotations\ndef outer(y, _C__x):\n    class C:\n"
            "        [(lambda: (y, __x))() for y, __x in [(1, 2)]]\n        ")
    assert not sites(head + "def f[y](a: y): pass")
    assert sites(head + "type A[y] = y") == [("D-68", 5)]
    assert [f.target for f in lint(head + "def h(): return __x", "p.py")] == ["_C__x"]
    body = "def g(): return (lambda y: y)(1), (lambda: y)()"
    assert [(f.col, f.target) for f in lint(head + body, "p.py")] == [(9 + body.rindex("y"), "y")]


def test_class_write_sites() -> None:
    head = ("def outer(y):\n    class C:\n        [lambda: y for y in ()]\n"
            "        def write():\n            nonlocal y\n")
    body = "            y = 99\n            return int(y)\n        def read(): return y"
    # The setter reads back its own store. A sibling may run in either order.
    assert [(f.line, f.col, f.message) for f in lint(head + body, "p.py")] == [
        (6, 13, CLASS_WRITE), (8, 28, CLASS_READER)]
    body = "            if flag: y = 99\n            return y"
    assert [(f.line, f.message) for f in lint(head + body, "p.py")] == [(6, CLASS_WRITE), (7, CLASS_READER)]
    body = "            y += 1\n            return y"
    assert [(f.line, f.col, f.message) for f in lint(head + body, "p.py")] == [(6, 13, CLASS_READER)]
    # A conditional expression or a loop may skip the assignment. A
    # lambda body or generator result can run after some other write.
    for expr in ("flag and (y := 99)", "(y := 99) if flag else 0", "for y in xs: pass",
                 "y = 99\n            change()"):
        body = f"            {expr}\n            return y"
        assert [f.message for f in lint(head + body, "p.py")] == [CLASS_WRITE, CLASS_READER]
    for expr in ("lambda: y", "(y for i in [1])"):
        body = f"            y = 99\n            return {expr}"
        assert [f.message for f in lint(head + body, "p.py")] == [CLASS_WRITE, CLASS_READER]
    assert not sites(head + "            y = 99  # bella: allow D-68\n            return y")


@pytest.mark.parametrize("body", [
    "(coin := 62)\n[touch() for i in (0,)]\nreturn coin",
    "for coin in (62,):\n    {i: touch() for i in (0,)}\n    return coin",
    "if (coin := 62):\n    {touch() for i in (0,)}\n    return coin",
    "while (coin := 62):\n    [i for i in (0,) if touch()]\n    return coin",
    "coin = 62\n[touch() for i in (0,)]\nreturn (lambda val=coin: val)()",
    "coin = 62\n[touch() for i in (0,)]\nreturn next(j for j in (coin,))",
    "return ((coin := 62), [touch() for i in (0,)], coin)[2]",
    "if (coin := 62) and gate: return coin",
    "if (coin := 62) == gate: return coin",
    "for coin, dst[0] in [(62,0)]: return coin",
    "coin = 62\n[i for i in (0,) for j in (touch(),)]\nreturn coin",
    "coin = 62\n[i for i in (0,) for j in gate]\nreturn coin",
    "coin = 62\n{touch(): i for i in (0,)}\nreturn coin",
    "coin = 62\n[i for i in (0,) if gate]\nreturn coin",
    "coin = 62\nreturn coin if gate else 0",
    "coin = 62\nreturn gate and coin",
    "coin = 62\nreturn (gate == 0 < (echo := coin), echo)[1]",
    "coin, dst[0] = (62,0)\nreturn coin",
    "for coin, (other,) in [(62,gate)]: return coin",
    "for coin, dst.value in [(62,0)]: return coin",
])
def test_class_readback_effects(body: str) -> None:
    trigger = "lambda: coin+1 for coin in (7,9)"
    for captured in (True, False):
        head = f"""def trial(coin=24):
    def touch():
        nonlocal coin
        print(coin)
        coin = 91
        return True
    class Gate:
        def __bool__(self): return touch()
        def __eq__(self, value): return touch()
        def __setitem__(self, index, value): touch()
        def __setattr__(self, name, value): touch()
        def __iter__(self): yield touch()
    gate = dst = Gate()
    class Box:
        {f"[{trigger}]" if captured else f"({trigger})"}
        def edit():
            nonlocal coin
"""
        method = indent(body, " " * 12)
        source = head + method + "\n    print(Box.edit())\ntrial()\n"
        assert _class_output(source) == (["24", "62"] if captured else ["62", "91"])
        store, read = [(line, match.start() + 1) for line, text in enumerate(method.splitlines(), head.count("\n") + 1)
                       for match in re.finditer(r"\bcoin\b", text)]
        expected = [("D-68", *store, "coin", CLASS_WRITE), ("D-68", *read, "coin", CLASS_READER)] if captured else []
        found = lint(source, "p.py", select={"D-68"})
        assert [(f.id, f.line, f.col, f.target, f.message) for f in found] == expected, source


def test_class_readback_without_callback() -> None:
    for expr in ("(touch() for i in (0,))", "(i for i in (0,) if touch())",
                 "(i for i in (0,) for j in (touch(),))", "[lambda: touch() for i in (0,)]",
                 "return coin if 1 and True else 0", "return coin if not False else 0",
                 "return coin if touch is not None else 0"):
        source = f"""def trial(coin=24):
    def touch():
        nonlocal coin
        coin = 91
    class Box:
        [lambda: coin for coin in (7,9)]
        def edit():
            nonlocal coin
            coin = 62
            {expr}
            return coin
    print(Box.edit(), coin)
trial()
"""
        assert _class_output(source) == ["62 24"]
        found = lint(source, "p.py", select={"D-68"})
        assert [(f.line, f.col, f.target, f.message) for f in found] == [(9, 13, "coin", CLASS_WRITE)]


def test_class_annotation_sites() -> None:
    head = "def outer(y, z, _C__x):\n    class C:\n        "
    line = "[y for y in ()]; type A = y; [y for y in ()]"
    assert [(f.id, f.col, f.target) for f in lint(head + line, "p.py")] == [("D-68", 9, "y")]
    assert not sites(head + line + "  # bella: allow D-68")
    line = "[(y, z) for y, z in ()]; a: (y, z)"
    assert [(f.id, f.target) for f in lint(head + line, "p.py")] == [("D-68", "y"), ("D-68", "z")]
    assert [f.target for f in lint(head + "[__x for __x in ()]; a: __x", "p.py")] == ["_C__x"]
    assert not sites("from __future__ import annotations\n" + head + "[y for y in ()]; a: y")
    # A later alias is now covered by the type parameter clause, at the read.
    line = "[y for y in ()]; type A[y] = y"
    assert [(f.col, f.message) for f in lint(head + line, "p.py")] == [(9 + line.rindex("y"), TYPE_PARAMETER)]
    field = "class C[y]:\n    [y for y in ()]\n    a: y"
    assert [(f.id, f.line, f.col, f.target, f.message) for f in lint(field, "p.py")] == [
        ("D-68", 3, 8, "y", TYPE_PARAMETER)]


def test_other_use_sites() -> None:
    head = "def outer(y, z):\n    def work():\n"
    # A preceding comprehension can keep y free. The capture still exposes
    # a cell to the early read, even without any direct read in work.
    line = "        return [y for i in [1]], [(lambda: y)() for i in [1] if type(y) for y in [7]]"
    assert sites(head + line) == [("D-68", 3), ("D-71", 3)]
    line = "        return [lambda: (y, z) for y, z in [(7, 8)]], y, z"
    assert [(f.id, f.col, f.target) for f in lint(head + line, "p.py")] == [
        ("D-68", 16, "y"), ("D-68", 16, "z")]
    # Same target used by several readers or stores gets one finding.
    code = ("        def child():\n            nonlocal y\n            y = 81\n            return y\n"
            "        return [y for y in [7]], [y for i in [2]], child()")
    assert [(f.line, f.target, f.message) for f in lint(head + code, "p.py")] == [(7, "y", OTHER_MESSAGE)]
    # Uses in a first iterable and a default are work's own. Reads inside
    # nested comprehensions binding y are local to the relevant comprehension.
    for expr in ("[i for i in [y]]", "list(i for i in [y])", "(lambda a=y: a)()",
                 "[[y for i in [1]] for y in [8]]", "[lambda: y for y in [8]]"):
        assert not lint(head + f"        return [y for y in [7]], {expr}", "p.py"), expr
    for expr in ('f"{[y for y in [7]]}"', 't"{[y for y in [7]]}"',
                 "[*[y] for y in [7]]", "{*[y] for y in [7]}", "{**{0:y} for y in [7]}"):
        assert sites(head + f"        return {expr}, [y for i in [2]]") == [("D-68", 3)], expr


def test_nested_reader_sites() -> None:
    for capture in (False, True):
        # The rule flags the shape even when the child is never called.
        case = nested_program("list", capture, call="never")
        found = lint(case.source, "p.py")
        assert [(f.id, f.line, f.col, f.message) for f in found] == [("D-68", *case.position(), NESTED_MESSAGE)]
        assert not lint(case.source.replace(case.comp, case.comp + "  # bella: allow D-68"), "p.py")

    head = "def outer(y, z):\n    def work():\n"
    line = "        return [y for y, z in [(7, 8)] for y in [1]], [z for z in [2]]"
    source = head + "        def child(): return y, z\n        other = lambda: y\n" + line
    assert [(f.id, f.line, f.col, f.target) for f in lint(source, "p.py")] == [
        ("D-68", 5, 16, "y"), ("D-68", 5, 16, "z"), ("D-68", 5, line.index("[z") + 1, "z")
    ]
    # The generator itself can own both the comprehension and the reader.
    line = "        return next(([y for y in [7]], (lambda: y)()) for j in [1])"
    assert [(f.id, f.col) for f in lint(head + line, "p.py")] == [("D-68", line.index("[y") + 1)]
    assert not lint(head + line.replace("for j", "for y"), "p.py")
    # A lambda inside a different comprehension capturing its own target is not a sibling reader.
    assert not lint(head + "        return [y for y in [7]], [lambda: y for y in [8]]", "p.py")
    # The same holds through a child declaring nonlocal. Only its own comprehension is D-68.
    code = ("        def child():\n            nonlocal y\n            return [lambda: y for y in [8]]\n"
            "        return [y for y in [7]], child()")
    assert sites(head + code) == [("D-68", 5)]


def test_same_line_scopes() -> None:
    # Each pair has identical table names and lines. Only one body captures y.
    head = "def outer():\n    y = 37\n    def work():\n"
    for a, b in (("(lambda y: y)(0)", "(lambda: y)()"),
                 ("next(y for y in [0])", "next(y for j in [0])")):
        for first, second in ((a, b), (b, a)):
            line = f"        return [{first} for y in [1]], [{second} for y in [2]], y"
            expected = line.index(f"[{b}") + 1
            assert [(f.id, f.line, f.col) for f in lint(head + line, "p.py")] == [("D-68", 4, expected)]
    # Only the last two reads can see a cell. The first lambda binds its own y.
    line = "        return [y for i in [1] if ((lambda: ((y := 1), y))(), (lambda: y)(), y) for y in [7]], y"
    assert [(f.id, f.col) for f in lint(head + line, "p.py")] == [
        ("D-68", line.index("[y") + 1), ("D-71", line.index("y)()") + 1), ("D-71", line.index("y) for") + 1)
    ]


def test_private_target() -> None:
    # Private names, a would-be marker and a non-ASCII prefix on the diagnostic line.
    line = '            return "ł", [(lambda: __y)() for i in [1] if type(__y) for __y in [7]], __y'
    source = ("class C:\n    def outer():\n        __y = 37\n        def work():\n"
              "            _bella_scope_0 = 0\n" + line)
    assert [(f.id, f.col) for f in lint(source, "p.py")] == [
        ("D-68", line.index("[(") + 1), ("D-71", line.index("__y) for __y") + 1)
    ]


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

    assert len(list((ROOT / "targets/drivers").glob("*.py"))) == 8   # the six of phase 0 and the async gate's two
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

    assert sites("import sys\nsys.getrefcount(None)") == [("E-05", 2)]
    assert sites("import sys\nsys.setswitchinterval(0.01)") == [("E-05", 2)]
    assert not sites("import sys\nsys.getswitchinterval()")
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
