"""Hidden fast locals. Check both proofs, then execute bad marks with wf2 bypassed."""
from __future__ import annotations

import shutil
import sys
from dataclasses import replace
from pathlib import Path
from textwrap import indent

import pytest

from pipeline import build as B
from pipeline.l2 import eval2, wf
from pipeline.l2 import grammar as G
from pipeline.l2.bound import bound
from pipeline.tests.test_bound import _loads, _plant, _run
from pipeline.tests.test_views import ROOT, _codes, _function, _l2, _replace_code, _rewrite

# Exercise real definitions first. The with flag _exc is read in finally after
# a possible unwind. Use an ordinary binding for its positive control below.
EXAMPLES = {
    "mod": "from math import sin",
    "format ann unpacked": "def f(*xs: *tuple[int]) -> int: pass",
    "generic params lazy generic_base alias": "class C[T]: pass\ntype A[T] = list[T]\ndef f[T:int](): pass",
    "dec": "class A:\n    @d\n    def f(): pass",
    # a generator expression's function is no hidden local since RL-1433: it is made where the expression stands
    "loopit compit res": "it = (x for x in xs)\nlst = [x for x in xs]",
    "mgr enter exit val err": "with a as x: pass",
    "val": "a = b = c",
    "eg rest raised pair match res": "try: f()\nexcept* ValueError as e: pass",
    "subj done item items cls attrs keys values cap alt": """
match x:
    case [C(a), *_, 1 | 2]: pass
    case [b]: pass
    case {'c': c}: pass
""",
}
KINDS = sorted({"exc", *(k for keys in EXAMPLES for k in keys.split())})


@pytest.mark.parametrize(("keys", "source"), EXAMPLES.items())
def test_frontend_locals(keys: str, source: str) -> None:
    m = bound(_l2(source))
    wf.check(m)
    marked = {op.ref.id.rstrip("0123456789") for c in _codes(m.code) for op in _loads(c) if op.bound}
    assert {"_" + k for k in keys.split()} <= marked


def _check_bad_read(m: G.Module, name: str) -> None:
    m = bound(m)
    wf.check(m)
    code = _function(m, "f")
    last = next(o for o in _loads(code) if o.ref.id == name and not o.bound)
    planted = replace(m, code=_replace_code(m.code, code, _plant(code, last)))
    with pytest.raises(wf.WellFormednessError, match="bound mark"):
        wf.check(planted)
    with pytest.raises(eval2.BrokenBound, match=name):
        eval2.Interpreter(audit=True).run_module(planted)


def _hidden(body: str, name: str) -> G.Module:
    # Make the slot hidden after lowering so the source can deliberately read
    # a frontend name on a path that would never use it in a real program.
    m = _l2("def f(flag):\n" + indent(body.replace("slot", name), "    ") + "\nf(True)\n", marked=False)
    code = _function(m, "f")
    meta = dict(code.meta)
    meta["hidden"] = frozenset({name})
    return replace(m, code=_replace_code(m.code, code, replace(code, meta=tuple(meta.items()))))


@pytest.mark.parametrize("kind", KINDS)
def test_hidden_local(kind: str) -> None:
    name = f"_{kind}0"
    if kind in ("dec", "compit", "loopit"):
        body = "slot = 1\nif flag:\n    slot\n    del slot\nslot"
    else:
        body = "slot = 1\nslot\ntry:\n    slot = 2\n    raise ValueError\nexcept ValueError: pass\nslot"
    m = _hidden(body, name)
    reads = [o.bound for o in _loads(_function(bound(m), "f")) if o.ref.id == name]
    assert sorted(reads) == [False, True]
    _check_bad_read(m, name)


@pytest.mark.parametrize("kind", ["dec", "compit", "loopit"])
def test_read_between_move_and_delete(kind: str) -> None:
    # Even a read inserted between the two statements of a move has no certificate.
    name = f"_{kind}0"
    _check_bad_read(_hidden("slot = 1\nif flag: slot\nslot\ndel slot", name), name)


@pytest.mark.parametrize("body", [
    "if flag: slot = None\nslot",
    "try:\n    if flag: raise ValueError\n    slot = 2\nexcept ValueError: slot",
    "try:\n    slot = 2\n    raise ValueError\nfinally: slot",
    "try: pass\nexcept: pass\nelse:\n    slot = 2\n    raise ValueError\nfinally: slot",
    "try: raise ValueError\nexcept:\n    slot = 2\n    raise ValueError\nfinally: slot",
    "try:\n    try: pass\n    finally:\n        slot = 2\n        raise ValueError\nexcept: slot",
    "for i in range(2):\n    slot\n    try:\n        slot = 2\n        raise ValueError\n    except: continue",
    "try:\n    slot = 2\n    raise ValueError\nexcept: pass\nfinally: pass\nslot",
])
def test_unwind(body: str) -> None:
    _check_bad_read(_hidden("slot = 1\n" + body, "_val0"), "_val0")


def test_with_flag_after_reraise() -> None:
    m = _l2("""
class Manager:
    def __enter__(self): return self
    def __exit__(self, *exc): return False

def f():
    with Manager():
        raise ValueError
try: f()
except BaseException: pass
""")
    name = next(n for n in _function(m, "f").varnames if n.startswith("_exc"))
    _check_bad_read(m, name)


def test_failed_pattern() -> None:
    m = _l2("def f(x):\n    match x:\n        case [1, y]: pass\n        case _: marker\nf([0, 3])\n")
    code = _function(m, "f")
    items = next(n for n in code.varnames if n.startswith("_items"))

    def change(s: G.Stmt) -> G.Stmt:
        if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load) and s.op.ref.id == "marker":
            return replace(s, op=G.Load(G.NameRef("local", items)))
        return s

    changed = replace(code, body=_rewrite(code.body, change))
    _check_bad_read(replace(m, code=_replace_code(m.code, code, changed)), items)


def test_none_value_and_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    source = "def f(x):\n    a = b = x\n    return b\nf(None)\n"
    m = bound(_l2(source))
    wf.check(m)
    eval2.Interpreter(audit=True).run_module(m)
    monkeypatch.setenv("BELLA_BOUND", "off")
    off = B.to_cpp(source, "prog.py", "m_prog")
    monkeypatch.setenv("BELLA_BOUND", "on")
    on = B.to_cpp(source, "prog.py", "m_prog")
    assert off.count("rt::load_fast(") == on.count("rt::load_fast(") + 4


def _sweep(tmp_path: Path) -> Path:
    cases = {
        "with": (("manager", "enter", "store", "body", "exit"),
                 'with hit("manager", obj) as obj[0]:\n    print(hit("body", 1))'),
        "exceptional_exit": (("exit",), 'with obj:\n    if fault: raise KeyError\n    print("ok")'),
        "suspend": (("enter", "resume", "exit"), 'print(list(suspended(obj)))'),
        "pattern": (("subject", "field", "equal", "guard", "case"),
                    'match hit("subject", [obj, obj]):\n    case [Probe(x), 1 | 2] if hit("guard", x): print(hit("case", x))'),
        "mapping": (("mapping", "equal", "guard"),
                    'match hit("mapping", {"a": obj}):\n    case {"a": 1, **rest} if hit("guard", True): print(len(rest))'),
        "star": (("equal", "guard"), 'match [obj, 7]:\n    case [1, *_, x] if hit("guard", True): print(x)'),
        "decorate": (("dec1", "dec2", "apply2", "apply1"),
                     '@decorator("1")\n@decorator("2")\ndef f(): return 42\nprint(f())'),
        "annotation": (("arg", "result"), 'def annotated(x: hit("arg", int)) -> hit("result", str): pass\nprint(len(annotated.__annotations__))'),
        "generic": (("alias",), 'type Alias[T] = hit("alias", T)\nprint(Alias.__value__.__name__)'),
        "import": (("from",), 'from math import sin, cos\nprint(hit("from", sin(0) + cos(0)))'),
        "chain": (("rhs", "key", "store"), 'first = obj[hit("key", 0)] = hit("rhs", 2)\nprint(first)'),
        "aug": (("owner", "key", "get", "rhs", "store"), 'hit("owner", obj)[hit("key", 0)] += hit("rhs", 3)'),
        "except_star": (("clause",), 'try: raise KeyError\nexcept* KeyError: print(hit("clause", 1))'),
        "compare": (("left", "middle", "right"), 'print(hit("left", 0) < hit("middle", 1) < hit("right", 2))'),
    }
    for kind, expr in (("list", "[E]"), ("set", "len({E})"), ("dict", "len({x: E})"), ("gen", "list(E)")):
        comp = 'hit("element", x) for x in hit("iter", [1, 2]) if hit("condition", x)'
        cases[kind] = (("iter", "condition", "element"), "print(" + expr.replace("E", comp) + ")")
    template = Path(__file__).with_name("bound_hidden.txt").read_text(encoding="utf-8")
    rows = [(k, points) for k, (points, _) in cases.items()]
    body = "\n".join(f"if which == {k!r}:\n" + indent(src, "    ") for k, (_, src) in cases.items())
    path = tmp_path / "hidden.py"
    path.write_text(template.replace("                    BODY", indent(body, " " * 20)).replace("ROWS", repr(rows)), encoding="utf-8")
    return path


def test_sweep_eval2(tmp_path: Path) -> None:
    program = _sweep(tmp_path)
    want = _run(sys.executable, "-P", "-s", str(program))
    # Every fault must reach exactly one handler. A skipped probe cannot
    # silently pass just because both interpreters skipped it.
    lines = want[0].splitlines()
    runs = [line.split() for line in lines if line.startswith(b"run ")]
    caught = [line.split() for line in lines if line.startswith((b"inner ", b"outer ", b"caller "))]
    assert caught == [[(b"inner", b"outer", b"caller")[int(level)], point] for _, _, point, level in runs]
    assert _run(sys.executable, str(ROOT / "pipeline/l2/run.py"), str(program)) == want


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")
def test_sweep_compiled(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    program = _sweep(tmp_path)
    want = _run(sys.executable, "-P", "-s", str(program))
    for setting in ("on", "off"):
        monkeypatch.setenv("BELLA_BOUND", setting)
        assert _run(str(B.build(program, program.name, notes=False))) == want
