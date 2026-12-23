"""Definite assignment of fast locals. Run with pytest, or use
python -m pipeline.tests.test_bound --count for the static counts (no program is run).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from itertools import product
from pathlib import Path
from textwrap import indent

import pytest

from pipeline import build as B
from pipeline.l1.frontend import lower
from pipeline.l1.grammar import Unsupported
from pipeline.l2 import eval2, pretty, wf
from pipeline.l2 import grammar as G
from pipeline.l2.bound import bound
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import lists, views
from pipeline.tests.test_views import ROOT, _body, _codes, _function, _l2, _replace_code, _rewrite

CASES = ROOT / "conformance" / "cases"
CASE = CASES / "C-9-27_a_local_that_is_always_assigned.py"


def _loads(code: G.Code) -> Iterator[G.Load]:
    for block in lists(code.body):
        for s in block:
            if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load):
                yield s.op


def count() -> None:
    """Count L2 sites once per written occurrence, including both Let and Do, before typed lowering."""
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    for group, files in (("preludes", B._prelude_modules()), ("cases", sorted(CASES.glob("C-*.py")))):
        totals: Counter[str] = Counter()
        kinds: dict[str, Counter[str]] = {}
        for path in files:
            try:
                program = lower(path.read_text(encoding="utf-8"), path.name, frames=B.bootstrap_frames().get(path.name),
                                class_lines=B.bootstrap_class_lines().get(path.name))
                m = bound(views(lifetimes(to_l2(program))))
            except (Unsupported, SyntaxError) as exc:
                print(path.name, type(exc).__name__, exc)
                totals["skipped"] += 1
                continue
            wf.check(m)
            totals["files"] += 1
            for code in _codes(m.code):
                hidden = dict(code.meta).get("hidden", frozenset())
                for op in _loads(code):
                    if op.ref.kind == "local":
                        totals["marked" if op.bound else "tested"] += 1
                        if isinstance(hidden, frozenset) and op.ref.id in hidden:
                            totals["hidden"] += 1
                            kind = op.ref.id.rstrip("0123456789")
                            kinds.setdefault(kind, Counter())["marked" if op.bound else "tested"] += 1
                        if op.bound and op.view:
                            totals["marked views"] += 1
        print(group, dict(totals))
        print("hidden kind marked tested")
        for kind, counts in sorted(kinds.items()):
            print(kind, counts["marked"], counts["tested"])


def _plant(code: G.Code, target: G.Load) -> G.Code:
    def change(s: G.Stmt) -> G.Stmt:
        if isinstance(s, (G.Let, G.Do)) and s.op is target:
            return replace(s, op=replace(target, bound=True))
        return s
    return replace(code, body=_rewrite(code.body, change))


def _refused(code: G.Code) -> None:
    checker = wf._Checker(True)
    checker.bound(code)
    assert any("bound mark" in error for error in checker.errors), code.qualname


# Each body has one read of x. Test the negative rows again with a planted mark.
@pytest.mark.parametrize(("body", "safe"), [
    ("x = 0\nreturn x", True),
    ("x = 0\ndel x\nreturn x", False),
    ("x = 0\ndel x\nx = 1\nx", True),
    ("if a: x = 1\nreturn x", False),
    ("if a: x = 1\nelse: x = 2\nreturn x", True),
    ("if a: return\nelse: x = 2\nreturn x", True),
    ("if a: raise ValueError\nx = 1\nreturn x", True),
    ("x = 1\nif a: del x\nreturn x", False),
    ("x, *y = a\nreturn x", True),
    ("try: x, y = a\nexcept Exception: return x", False),
    ("try: y, x = a\nexcept Exception: x = 0\nreturn x", True),
    ("if (x := a): pass\nreturn x", True),
    ("if a and (x := a): pass\nreturn x", False),
    ("if a: x = 1\nx += 1", False),
    ("for x in a: pass\nreturn x", False),
    ("for x in a: print(x)", True),
    ("for y in a: x = 2\nreturn x", False),
    ("for y in a: x = 2\nelse: x = 3\nreturn x", True),
    ("for y in a: break\nelse: x = 3\nreturn x", False),
    ("for y in a:\n    x = 2\n    break\nelse: x = 3\nreturn x", True),
    ("for y in a:\n    x = 2\n    break\nelse: return\nreturn x", True),
    ("x = 2\nwhile a:\n    print(x)\n    del x", False),
    ("x = 2\nwhile a:\n    print(x)\n    del x\n    break", True),
    ("x = 2\nwhile a:\n    print(x)\n    del x\n    continue", False),
    ("x = 2\nwhile a:\n    del x\n    continue\nelse: print(x)", False),
    ("x = 2\nwhile a:\n    del x\n    break\nelse: print(x)", True),
    ("x = 2\nwhile a:\n    del x\n    break\nreturn x", False),
    ("x = 2\nwhile a:\n    for i in a: pass\n    else:\n        del x\n        break\nreturn x", False),
    ("x = 2\nwhile a:\n    print(x)\n    for i in a: pass\n    else:\n        del x\n        continue", False),
    ("try: x = a()\nexcept Exception: return x", False),
    ("try: x = a()\nexcept Exception: return\nelse: return x", True),
    ("x = 2\ntry: a()\nexcept Exception: return x", True),
    ("x = 2\ntry:\n    del x\n    x = a()\nexcept Exception: return x", False),
    ("try: x = a()\nfinally: print(x)", False),
    ("try: x = a()\nfinally: a()\nreturn x", True),
    ("try: a()\nfinally: x = 1\nreturn x", True),
    ("try: a()\nexcept (x := ValueError): pass\nexcept TypeError: print(x)", True),
    ("try: a()\nexcept (x := ValueError): pass\nprint(x)", False),
    ("try: a()\nexcept Exception: x = 2\nelse: x = 3\nfinally: a()\nreturn x", True),
    ("x = 1\ntry:\n    try: a()\n    except Exception as x: return\nfinally: print(x)", False),
    ("try: a()\nexcept Exception as x: return x", True),
    ("x = 1\ntry: a()\nexcept Exception as x: pass\nreturn x", False),
    ("x = 1\ntry: a()\nexcept Exception as x: pass\nfinally: print(x)", False),
    ("x = 1\nwhile a:\n    try: a()\n    except Exception as x: break\nreturn x", False),
    ("x = 1\nwhile a:\n    print(x)\n    try: a()\n    except Exception as x: continue", False),
    ("x = 1\nwhile a:\n    try: break\n    finally: del x\nreturn x", False),
    ("x = 1\nwhile a:\n    print(x)\n    try: continue\n    finally: del x", False),
    ("while a:\n    try: break\n    finally: x = 1\nelse: x = 2\nreturn x", True),
    ("x = 1\ntry:\n    try: a()\n    finally: del x\nexcept Exception: return x", False),
    ("x = 1\ntry:\n    try: a()\n    except Exception as x: a()\nexcept Exception: return x", False),
    ("try: a()\nexcept Exception: pass\nelse: x = 2\nfinally: print(x)", False),
    ("x = 1\ntry: a()\nexcept Exception: pass\nelse: del x\nfinally: print(x)", False),
    ("try:\n    with a as x: pass\nexcept Exception: pass\nreturn x", False),
    ("with a as x: print(x)", True),
    ("match a:\n    case [x]: pass\nreturn x", False),
    ("match a:\n    case [x]: print(x)", True),
    ("x = 1\nprint([x for x in a])\nreturn x", True),
    ("if a: x = 1\nprint([x for x in a])\nreturn x", False),
    ("x = 1\nyield a\nyield x", True),
    ("try:\n    yield a\n    x = 2\nexcept ValueError: pass\nyield x", False),
])
def test_one_read(body: str, safe: bool) -> None:
    m = bound(_l2("def f(a):\n" + indent(body, "    ") + "\n"))
    wf.check(m)
    code = _function(m, "f")
    (op,) = (op for op in _loads(code) if op.ref.id == "x")
    assert op.bound == safe
    if not safe:
        _refused(_plant(code, op))


def test_scopes_and_parameters() -> None:
    source = """
g = 4
print(g)
class C:
    x = 3
    y = x

def f(a, /, b, *args, c, **kw):
    return (a, b, args, c, kw, g)

def capture(x):
    def inner():
        return x
    return x, inner

def comp(a: list[int]) -> list[int]:
    return [x for x in a]

def gen(p):
    yield p
    del p
    yield p

lam = lambda n: n + 1
"""
    plain = _l2(source)
    m = bound(plain)
    wf.check(m)
    assert m != plain and bound(m) == m
    assert views(bound(_l2(source, marked=False))) == m
    assert "bound view local n" in pretty.module(m)
    assert [o.ref.id for o in _loads(_function(m, "f")) if o.bound] == ["a", "b", "args", "c", "kw"]
    assert [o.bound for o in _loads(_function(m, "gen"))] == [True, False]
    comp = _function(m, "comp.<locals>._comp*")
    assert [o.ref.id for o in _loads(comp) if o.bound and o.ref.id not in eval2._hidden(comp)] == ["x"]
    for code in _codes(m.code):
        for op in _loads(code):
            if op.ref.id in eval2._hidden(code):
                assert op.bound and op.ref.kind == "local"
            elif op.ref.kind != "local" or code.annotation or code.kind in ("module", "classbody"):
                assert not op.bound
                _refused(_plant(code, op))
    # A captured parameter remains in varnames. The tag alone cannot justify a mark.
    captured = _function(m, "capture")
    retagged = G.Load(G.NameRef("local", "x"), bound=True)
    _refused(replace(captured, body=(G.Do(retagged),)))


def test_wrong_mark_in_unreachable_loop_else() -> None:
    code = _function(_l2("def f(x): return x\n"), "f")
    load = G.Do(G.Load(G.NameRef("local", "x"), bound=True))
    _refused(replace(code, body=(G.Loop((G.Break(),), orelse=(load,)),)))


@pytest.mark.parametrize("expr", ["x", "return x", "return x + 1"])
def test_eval2_remembers_a_broken_mark_even_when_caught(expr: str) -> None:
    m = bound(_l2(f"def f(x):\n    del x\n    try: {expr}\n    except BaseException: pass\nf(1)\n"))
    wf.check(m)
    code = _function(m, "f")
    op = next(o for o in _loads(code) if o.ref.id == "x")
    planted = replace(m, code=_replace_code(m.code, code, _plant(code, op)))
    with pytest.raises(wf.WellFormednessError, match="bound mark"):
        wf.check(planted)
    with pytest.raises(eval2.BrokenBound, match="'x'"):
        eval2.Interpreter(audit=True).run_module(planted)


def test_emitter(monkeypatch: pytest.MonkeyPatch) -> None:
    source = """
def f(x): return x + 1
def g(x): return x
def gone(x):
    del x
    return x + 1
"""
    monkeypatch.delenv("BELLA_BOUND", raising=False)
    monkeypatch.setenv("BELLA_VIEWS", "on")
    default = B.to_cpp(source, "prog.py", "m_prog")
    assert "x.get()" in _body(default, "f") and "rt::bound(" not in _body(default, "f")
    assert "Ref::share(x.get())" in _body(default, "g")
    assert 'rt::bound(x, "x");' in _body(default, "gone")
    monkeypatch.setenv("BELLA_BOUND", "off")
    off = B.to_cpp(source, "prog.py", "m_prog")
    assert 'rt::bound(x, "x");' in _body(off, "f")
    assert 'rt::load_fast(x, "x")' in _body(off, "g")
    assert _body(default, "gone") == _body(off, "gone")
    monkeypatch.setenv("BELLA_BOUND", "on")
    assert B.to_cpp(source, "prog.py", "m_prog") == default
    monkeypatch.setenv("BELLA_VIEWS", "off")
    counted = B.to_cpp(source, "prog.py", "m_prog")
    assert "Ref::share(x.get())" in _body(counted, "f")
    assert 'rt::load_fast(x, "x")' in _body(counted, "gone")
    monkeypatch.setenv("BELLA_BOUND", "invalid")
    with pytest.raises(ValueError, match="BELLA_BOUND"):
        B._switches()


def _run(*command: str) -> tuple[bytes, bytes, int]:
    proc = subprocess.run(command, capture_output=True, env=dict(os.environ, PYTHONHASHSEED="0"))
    assert proc.returncode == 0, proc.stderr
    return proc.stdout, proc.stderr, proc.returncode


def test_a_mark_planted_on_each_remaining_load_of_the_case_is_refused() -> None:
    m = bound(_l2(CASE.read_text(encoding="utf-8")))
    wf.check(m)
    for code in _codes(m.code):
        for op in _loads(code):
            if not op.bound:
                _refused(_plant(code, op))


def _sweep(tmp_path: Path) -> Path:
    """A name cleared by an except-as, on each exit and through each kind of cleanup."""
    template = Path(__file__).with_name("bound_exits.txt").read_text(encoding="utf-8")
    bodies = ["# mypy: ignore-errors"]
    for i, (name, action, cleanup) in enumerate(product(
            ("x", "e"), ("pass", "continue", "break", "return"), ("pass", "x = 20", "del x", "print('finally', x)"))):
        bodies.append(template.replace("NUMBER", str(i)).replace("NAME", name).replace("ACTION", action).replace("CLEANUP", cleanup))
    path = tmp_path / "exits.py"
    path.write_text("\n".join(bodies), encoding="utf-8")
    return path


@pytest.mark.parametrize("sweep", [False, True])
def test_case_eval2(sweep: bool, tmp_path: Path) -> None:
    program = _sweep(tmp_path) if sweep else CASE
    want = _run(sys.executable, "-P", "-s", str(program))
    assert _run(sys.executable, str(ROOT / "pipeline/l2/run.py"), str(program)) == want


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")
def test_case_compiled(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for program in (CASE, _sweep(tmp_path)):
        want = _run(sys.executable, "-P", "-s", str(program))
        for setting in ("on", "off"):
            monkeypatch.setenv("BELLA_BOUND", setting)
            assert _run(str(B.build(program, program.name, notes=False))) == want


if __name__ == "__main__" and sys.argv[1:] == ["--count"]:
    count()
