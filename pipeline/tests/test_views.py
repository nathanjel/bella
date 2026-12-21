"""The loads that take no reference (the pass `views`, pipeline/l2/views.py; phase 2.5; review A76 of its plan).

A load of a fast local whose value is read by an operation and let go of while the local still holds it is marked
(`Load.view`), and the emitter reads the local in its place: CPython's LOAD_FAST_BORROW. A wrong mark is a use of an object
that may be gone, so the mark has three keepers, each held here:

* the pass marks what the four rules allow, shown on functions of each kind;
* wf2 derives the rules by itself and refuses a mark that breaks one: a mark of each wrong kind is planted and refused, and
  on the cases of C-9-20 to C-9-26 the pass and the checker agree load by load (every mark of the pass is accepted, and a
  mark planted on any other load is refused);
* eval2 holds each use of a view to the object its load saw (`BrokenView`): a planted mark wf2 would refuse, run.

And the emitter: a view is written as its local with the bound test where the load stood, `BELLA_VIEWS=off` writes every
load counted, and a program built both ways prints what CPython prints.

Run under pytest or directly: python3 -m pipeline.tests.test_views
"""
from __future__ import annotations

import dataclasses
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

from pipeline.l1.frontend import lower
from pipeline.l2 import eval2 as E2
from pipeline.l2 import grammar as G
from pipeline.l2 import wf
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import lists, views

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None

SAMPLE = '''
from collections.abc import Iterator


def plain(a: int, b: int) -> int:
    return a + b


def stored(a: int) -> int:
    b = a
    return b


def called(a: int) -> int:
    return abs(a)


def receiver(a: str) -> str:
    return a.upper()


def attribute(a: complex) -> float:
    return a.real


def walrus(x: int, y: int) -> int:
    return x + (x := y)


def branch(a: int, b: int, flag: bool) -> int:
    return a + (b if flag else 1)


def item(a: list[int], i: int, v: int) -> None:
    a[i] = v


def captured(a: int) -> int:
    def inner() -> int:
        return a
    return a + inner()


def generator(a: int, b: int) -> Iterator[int]:
    yield a + b


def comprehension(a: int, xs: list[int]) -> list[int]:
    return [a + x for x in xs]


def display(a: int, b: int) -> list[int]:
    return [a, b]


def truth(a: int, b: int) -> bool:
    return not a and a < b


g = 1


def glob(a: int) -> int:
    return a + g


def twice(a: int) -> int:
    return a * a + a


def deleted(a: int) -> int:
    del a
    return a + 1


def looped(xs: list[int]) -> int:
    total = 0
    for v in xs:
        total += v
    return total


lam = lambda p, q: p - q  # noqa: E731
print(plain(1, 2), walrus(3, 4), twice(5), lam(9, 2), truth(0, 1), comprehension(1, [1, 2]), list(generator(1, 2)))
'''

# the views of each function of SAMPLE, in the order of their loads
MARKED = {
    "plain": ["a", "b"],                     # both operands of a Binary
    "stored": [],                            # a store takes the reference over
    "called": [],                            # a call's argument is handed over (C-9-15)
    "receiver": [],                          # a method load keeps its object for the call
    "attribute": ["a"],                      # a plain attribute read
    "walrus": [],                            # x is stored between its read and its use; y is stored
    "branch": ["flag"],                      # a's span holds the `if`; b's temporary is the arms' and outlives its list
    "item": ["v", "a", "i"],                 # a SetItem reads all three
    "captured": [],                          # a is in a cell
    "captured.<locals>.inner": [],
    "generator": [],                         # a generator's temporaries are the generator's
    "comprehension": [],                     # xs is iterated
    "display": [],                           # a display keeps what it is given
    "truth": ["a", "a", "b"],
    "glob": ["a"],                           # and never the global
    "twice": ["a", "a", "a"],
    "deleted": ["a"],                        # the bound test stays with the load
    "looped": ["total", "v"],                # the loop's two; xs is iterated, and the last total is returned
    "<lambda>": ["p", "q"],
}


def _l2(source: str, marked: bool = True) -> G.Module:
    m: G.Module = lifetimes(to_l2(lower(source, "prog.py")))
    if marked:
        m = views(m)
    return m


def _codes(code: G.Code) -> Iterator[G.Code]:
    yield code
    for body in lists(code.body):
        for s in body:
            if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.MakeFunction, G.CallInlined)):
                yield from _codes(s.op.code)


def _loads(code: G.Code) -> list[G.Let]:
    return [s for body in lists(code.body) for s in body if isinstance(s, G.Let) and isinstance(s.op, G.Load)]


def _rewrite(body: tuple[G.Stmt, ...], change: Callable[[G.Stmt], G.Stmt]) -> tuple[G.Stmt, ...]:
    """`body` with `change` applied to each statement of this code object (the code objects inside are not entered)."""
    out: list[G.Stmt] = []
    for s in body:
        match s:
            case G.If() | G.IfEnd() | G.Loop():
                s = dataclasses.replace(s, body=_rewrite(s.body, change), orelse=_rewrite(s.orelse, change))
            case G.Try():
                s = dataclasses.replace(
                    s, body=_rewrite(s.body, change), orelse=_rewrite(s.orelse, change), finalbody=_rewrite(s.finalbody, change),
                    handlers=tuple(dataclasses.replace(h, match=_rewrite(h.match, change), body=_rewrite(h.body, change))
                                   for h in s.handlers))
        out.append(change(s))
    return tuple(out)


def _planted(code: G.Code, target: G.Let, **ref: str) -> G.Code:
    """`code` with the load `target` marked a view (and its reference changed by `ref`)."""
    def change(s: G.Stmt) -> G.Stmt:
        if s is target:
            assert isinstance(target.op, G.Load)
            return dataclasses.replace(target, op=G.Load(dataclasses.replace(target.op.ref, **ref), True))
        return s
    return dataclasses.replace(code, body=_rewrite(code.body, change))


def _refusals(code: G.Code) -> list[str]:
    checker = wf._Checker(True)
    checker.views(code)
    return checker.errors


def _function(m: G.Module, qualname: str) -> G.Code:
    found = [c for c in _codes(m.code) if c.qualname == qualname or (qualname.endswith("*") and c.qualname.startswith(qualname[:-1]))]
    assert len(found) == 1, (qualname, [c.qualname for c in _codes(m.code)])
    return found[0]


def _load_of(code: G.Code, name: str, nth: int = 0) -> G.Let:
    return [s for s in _loads(code) if isinstance(s.op, G.Load) and s.op.ref.id == name][nth]


# ---- the pass ----------------------------------------------------------------------------------

def test_the_pass_marks_what_the_rules_allow() -> None:
    m = _l2(SAMPLE)
    wf.check(m, lifetimes=True)
    seen: dict[str, list[str]] = {}
    for code in _codes(m.code):
        marked = [s.op.ref.id for s in _loads(code) if isinstance(s.op, G.Load) and s.op.view]
        if code.qualname.endswith(".__annotate__") or code.qualname == "<module>":
            assert marked == [], code.qualname           # the frontend's own names, and a module's
        elif "._comp" in code.qualname:
            assert marked == ["x"], code.qualname        # a comprehension's variable is a fast local (PEP 709); `a` is free
        else:
            seen[code.qualname] = marked
    assert seen == MARKED


def test_the_pass_changes_nothing_but_the_marks() -> None:
    def unmarked(body: tuple[G.Stmt, ...]) -> tuple[G.Stmt, ...]:
        def change(s: G.Stmt) -> G.Stmt:
            match s:
                case G.Let(_, G.Load() as op) if op.view:
                    return dataclasses.replace(s, op=dataclasses.replace(op, view=False))
                case G.Let(_, G.MakeFunction() as op):
                    return dataclasses.replace(s, op=dataclasses.replace(op, code=strip(op.code)))
                case G.Let(_, G.CallInlined() as op) | G.Do(G.CallInlined() as op):
                    return dataclasses.replace(s, op=dataclasses.replace(op, code=strip(op.code)))
            return s
        return _rewrite(body, change)

    def strip(code: G.Code) -> G.Code:
        return dataclasses.replace(code, body=unmarked(code.body))

    plain = _l2(SAMPLE, marked=False)
    marked = views(plain)
    assert marked != plain and dataclasses.replace(marked, code=strip(marked.code)) == plain
    assert views(marked) == marked                        # and marking twice is marking once


def test_a_view_is_printed_as_one() -> None:
    from pipeline.l2 import pretty
    text = pretty.module(_l2("def f(a: int, b: int) -> int:\n    return a + b\n"))
    assert text.count("= view local a") == 1 and text.count("= view local b") == 1
    assert "view" not in pretty.module(_l2("def f(a: int) -> int:\n    return abs(a)\n"))


# ---- wf2 refuses a wrong mark ------------------------------------------------------------------------

def test_a_planted_mark_of_each_wrong_kind_is_refused() -> None:
    m = _l2(SAMPLE)
    rows: list[tuple[str, str, int, str]] = [
        ("stored", "a", 0, "its span holds a Store"),
        ("called", "a", 0, "used by Call in a place that may keep or take it"),
        ("receiver", "a", 0, "used by GetAttr in a place that may keep or take it"),
        ("walrus", "x", 0, "its span holds a Store"),
        ("walrus", "y", 0, "its span holds a Store"),
        ("branch", "a", 0, "its span holds a If"),
        ("branch", "b", 0, "the temporary is assigned 2 times"),
        ("branch", "b", 0, "no release in the statement list of its load"),
        ("captured", "a", 0, "not a fast local (a cell reference"),
        ("captured.<locals>.inner", "a", 0, "not a fast local (a free reference"),
        ("generator", "a", 0, "no view in the code of a generator"),
        ("comprehension", "xs", 0, "its span holds a Runtime"),
        ("looped", "xs", 0, "used by Iter in a place that may keep or take it"),
        ("looped", "total", 0, "its span holds a Return"),      # the body's list is walked first: the last statement's load
        ("comprehension.<locals>._comp*", "a", 0, "not a fast local (a free reference"),
        ("display", "a", 0, "used by BuildList in a place that may keep or take it"),
        ("glob", "g", 0, "not a fast local (a global reference"),
        ("<module>", "", 0, "no view in the code of a module"),
        ("plain.__annotate__", "", 0, "one of the frontend's own names"),
    ]
    for qualname, name, nth, why in rows:
        code = _function(m, qualname)
        target = _load_of(code, name, nth) if name else next(s for s in _loads(code) if isinstance(s.op, G.Load) and s.op.ref.kind == "local")
        assert isinstance(target.op, G.Load) and not target.op.view, (qualname, name)
        errors = _refusals(_planted(code, target))
        assert any(why in e for e in errors), (qualname, name, why, errors)
        # and the whole check refuses the module that holds it
        whole = dataclasses.replace(m, code=_replace_code(m.code, code, _planted(code, target)))
        try:
            wf.check(whole, lifetimes=True)
        except wf.WellFormednessError as exc:
            assert why in str(exc), (qualname, name, why)
        else:
            raise AssertionError(f"wf2 took a view of {name!r} in {qualname}")


UNREACHED = '''
def skipped(x: int) -> int:
    while x:
        break
    else:
        print(x)
    return x + 1
'''


def test_a_views_temporary_stands_nowhere_but_in_its_span() -> None:
    """Review A77: the release discipline walks paths, so a use or a second release of a view's temporary in a loop's `else`
    that no path reaches (the loop's one EndLoop taken out) passed it, and the view check read no further than the span.
    It counts the temporary's places as they are written."""
    m = _l2(UNREACHED)
    code = _function(m, "skipped")
    loop = next(s for s in code.body if isinstance(s, G.Loop))
    branch = loop.body[-1]
    assert isinstance(branch, G.If) and branch.orelse == (G.EndLoop(),)
    endless = dataclasses.replace(loop, body=(*loop.body[:-1], dataclasses.replace(branch, orelse=())))
    load = next(s for s in code.body if isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.view)
    for extra in (G.Do(G.Truth(load.t)), G.Release(load.t)):
        for shape in (loop, endless):
            altered = dataclasses.replace(shape, orelse=(*loop.orelse, extra))
            changed = dataclasses.replace(code, body=tuple(altered if s is loop else s for s in code.body))
            errors = _refusals(changed)
            assert any("also stands outside the span of its load (1 places)" in e for e in errors), (type(extra).__name__, errors)
            try:
                wf.check(dataclasses.replace(m, code=_replace_code(m.code, code, changed)), lifetimes=True)
            except wf.WellFormednessError as exc:
                assert "also stands outside the span of its load" in str(exc)
            else:
                raise AssertionError(f"wf2 took a {type(extra).__name__} of a view's temporary outside its span")
    assert _refusals(code) == []


def _replace_code(outer: G.Code, old: G.Code, new: G.Code) -> G.Code:
    if outer is old:
        return new

    def change(s: G.Stmt) -> G.Stmt:
        match s:
            case G.Let(_, G.MakeFunction() as op):
                return dataclasses.replace(s, op=dataclasses.replace(op, code=_replace_code(op.code, old, new)))
            case G.Let(_, G.CallInlined() as op) | G.Do(G.CallInlined() as op):
                return dataclasses.replace(s, op=dataclasses.replace(op, code=_replace_code(op.code, old, new)))
        return s
    return dataclasses.replace(outer, body=_rewrite(outer.body, change))


def test_a_captured_parameter_is_no_fast_local_whatever_its_reference_says() -> None:
    """A captured parameter is in `varnames` and in `cellvars`: its value is in the cell. A load that called it a local
    would pass a test of the reference's kind; the rule goes by the slot tables."""
    code = _function(_l2(SAMPLE), "captured")
    assert "a" in code.varnames and "a" in code.cellvars
    errors = _refusals(_planted(code, _load_of(code, "a"), kind="local"))
    assert any("not a fast local (a local reference; in varnames True, cellvars True" in e for e in errors), errors


def test_a_held_release_and_a_load_without_a_temporary_are_refused() -> None:
    code = _function(_l2(SAMPLE), "plain")
    load = _load_of(code, "a")
    assert isinstance(load.op, G.Load) and load.op.view

    def held(s: G.Stmt) -> G.Stmt:
        return dataclasses.replace(s, held=True) if isinstance(s, G.Release) and s.t.n == load.t.n else s
    errors = _refusals(dataclasses.replace(code, body=_rewrite(code.body, held)))
    assert any("its release says a container holds it" in e for e in errors), errors

    def bare(s: G.Stmt) -> G.Stmt:
        return G.Do(load.op) if s is load else s
    errors = _refusals(dataclasses.replace(code, body=_rewrite(code.body, bare)))
    assert any("a load with no temporary is no view" in e for e in errors), errors


def test_the_pass_and_the_checker_agree_load_by_load() -> None:
    """On the cases written for the pass (the programs of review A76): wf2 takes every mark the pass makes, and refuses a
    mark on every load the pass left. The two are written apart (the pass as a search, the checker as a test of a given
    mark), so one's mistake is the other's finding."""
    cases = sorted((ROOT / "conformance" / "cases").glob("C-9-2[0-6]_*.py"))
    assert len(cases) == 7, cases
    marks = others = 0
    for case in cases:
        m = _l2(case.read_text(encoding="utf-8"))
        wf.check(m, lifetimes=True)
        for code in _codes(m.code):
            assert _refusals(code) == [], (case.name, code.qualname)
            for load in _loads(code):
                assert isinstance(load.op, G.Load)
                if load.op.view:
                    marks += 1
                else:
                    others += 1
                    assert _refusals(_planted(code, load)), (case.name, code.qualname, load.op.ref.id, load.t.n)
    assert marks >= 150 and others >= 300, (marks, others)


# ---- eval2 holds a view to its object --------------------------------------------------------------

BROKEN = '''
def walrus(x: list[int], y: list[int]) -> list[int]:
    return x + (x := y)


print(walrus([1], [2]))
'''


def test_eval2_stops_at_a_view_whose_local_was_given_another_object() -> None:
    """The mark wf2 refuses (a store between the load and its use), run: the evaluator's test at the use finds that the
    local no longer holds what the load saw. With the pass's own marks the program runs."""
    import contextlib
    import io
    good = _l2(BROKEN)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        E2.Interpreter().run_module(good)
    assert out.getvalue() == "[1, 2]\n"
    code = _function(good, "walrus")
    planted = dataclasses.replace(good, code=_replace_code(good.code, code, _planted(code, _load_of(code, "x"))))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            E2.Interpreter().run_module(planted)
    except E2.BrokenView as exc:
        assert "'x'" in str(exc)
    else:
        raise AssertionError("eval2 ran a view of a local that was stored before its use")
    assert not issubclass(E2.BrokenView, Exception)       # no handler of the program's for Exception takes it


SWALLOWED = '''
def walrus(x: list[int], y: list[int]) -> list[int]:
    return x + (x := y)


def bare() -> str:
    try:
        walrus([1], [2])
    except:  # noqa: E722
        return "taken by a bare handler"
    return "ran"


def base() -> str:
    try:
        walrus([1], [2])
    except BaseException:
        return "taken as a BaseException"
    return "ran"


class Quiet:
    def __enter__(self) -> None:
        pass

    def __exit__(self, *exc: object) -> bool:
        return True


def manager() -> str:
    with Quiet():
        walrus([1], [2])
        return "ran"
    return "taken by a manager"


print(WHICH())
'''


def test_no_handler_of_the_program_hides_a_broken_view() -> None:
    """A bare handler, one for BaseException and a context manager that takes every exception each take the evaluator's
    as any other, and the program goes on: the module's run still ends with it (review A77). With the pass's own marks
    each program runs and prints that nothing was raised."""
    import contextlib
    import io
    for which in ("bare", "base", "manager"):
        good = _l2(SWALLOWED.replace("WHICH", which))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            E2.Interpreter().run_module(good)
        assert out.getvalue() == "ran\n", (which, out.getvalue())
        code = _function(good, "walrus")
        planted = dataclasses.replace(good, code=_replace_code(good.code, code, _planted(code, _load_of(code, "x"))))
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                E2.Interpreter().run_module(planted)
        except E2.BrokenView as exc:
            assert "'x'" in str(exc) and out.getvalue().startswith("taken"), (which, out.getvalue())
        else:
            raise AssertionError(f"{which}: the program hid a broken view from the run")


# ---- the emitter -----------------------------------------------------------------------------------

EMITTED = '''
def add(a: int, b: int) -> int:
    return a + b


def gone(a: int) -> int:
    del a
    return a + 1


def handed(a: int) -> int:
    return abs(a)
'''


def _cpp(source: str, switch: str) -> str:
    from pipeline.build import to_cpp
    saved = os.environ.get("BELLA_VIEWS")
    try:
        os.environ["BELLA_VIEWS"] = switch
        return to_cpp(source, "prog.py", "m_prog")
    finally:
        if saved is None:
            os.environ.pop("BELLA_VIEWS", None)
        else:
            os.environ["BELLA_VIEWS"] = saved


def _body(text: str, name: str) -> str:
    """The emitted function `name`, up to the next one."""
    start = text.index(f"// function {name}  (")
    end = text.find("\n// function ", start + 1)
    return text[start:end if end > 0 else len(text)]


def test_a_view_is_written_as_its_local() -> None:
    on, off = _cpp(EMITTED, "on"), _cpp(EMITTED, "off")
    assert "rt::bound(" not in off
    add = _body(on, "add")
    assert add.count('rt::bound(a, "a");') == 1 and add.count('rt::bound(b, "b");') == 1
    assert "rt::load_fast(" not in add and "a.get()" in add and "b.get()" in add
    assert _body(off, "add").count("rt::load_fast(") == 2
    assert _body(on, "gone").count('rt::bound(a, "a");') == 1          # the test stays where the load stood
    handed = _body(on, "handed")
    assert "rt::bound(" not in handed and handed == _body(off, "handed")   # an argument is handed over, as before


def test_the_switch_is_on_or_off() -> None:
    from pipeline.backend import cpp
    for value, expected in (("on", True), ("off", False), ("", True)):
        saved = os.environ.get("BELLA_VIEWS")
        try:
            os.environ["BELLA_VIEWS"] = value
            assert cpp.views_on() is expected
        finally:
            if saved is None:
                os.environ.pop("BELLA_VIEWS", None)
            else:
                os.environ["BELLA_VIEWS"] = saved
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print(1)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                              check=False, env=dict(os.environ, BELLA_VIEWS="maybe"))
    assert done.returncode == 2 and "BELLA_VIEWS is 'maybe': it is on or off" in done.stderr


RUN = '''
class Logged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __add__(self, other: object) -> "Logged":
        print("add", self.label)
        return self

    def __del__(self) -> None:
        print("end", self.label)


def operands() -> None:
    x = Logged("left")
    y = Logged("right")
    print((x + y).label)
    print((x + (x := y)).label)
    del x
    try:
        print((x + y).label)  # noqa: F821
    except UnboundLocalError:
        print("unbound")


def loops() -> int:
    total = 0
    for i in range(3000):
        total += i % 7
    return total


operands()
print(loops())
'''


def test_a_program_built_with_views_and_without_prints_the_same() -> None:
    if not _HAVE_CXX:
        return
    import pipeline.build as B
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(RUN, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True).stdout
        saved = os.environ.get("BELLA_VIEWS")
        try:
            os.environ["BELLA_VIEWS"] = "on"
            with_views = B.build(prog, "prog.py", keep=Path(tmp, "views.cpp"))
            os.environ["BELLA_VIEWS"] = "off"
            counted = B.build(prog, "prog.py", keep=Path(tmp, "counted.cpp"))
        finally:
            if saved is None:
                os.environ.pop("BELLA_VIEWS", None)
            else:
                os.environ["BELLA_VIEWS"] = saved
        assert "rt::bound(" in Path(tmp, "views.cpp").read_text(encoding="utf-8")
        assert "rt::bound(" not in Path(tmp, "counted.cpp").read_text(encoding="utf-8")
        assert with_views != counted and with_views.exists() and counted.exists()
        for exe in (with_views, counted):
            assert subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout == ref


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
