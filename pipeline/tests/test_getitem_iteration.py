"""Question 106. Every producer, consumer and end in sweep.txt, plus special method dispatch and re-entry."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.backend.sequence_end import sequence_end
from pipeline.build import build, to_cpp
from pipeline.l2 import grammar as G
from pipeline.l2 import wf
from pipeline.tests.test_views import _function, _l2
from validation.sequence_end import check_sequence_end

HERE = Path(__file__).with_name("getitem_iteration")
RUN = HERE.parents[1] / "l2" / "run.py"
TAIL = "return self.data[i]"
SHAPES = {
    "Attribute": TAIL,
    "LocalData": "x = self.data\nreturn x[i]",
    "SliceArm": "if isinstance(i, slice):\n    return list(self.data[i])\n" + TAIL,
    "Branch": "if i >= 0:\n    return self.data[i]\nreturn None",
    "Finaliser": "keep = Local()\n" + TAIL,
    "AfterTry": "try:\n    pass\nfinally:\n    events.append('left')\n" + TAIL,
    "Protected": "try:\n    return self.data[i]\nfinally:\n    events.append('finally')",
    "Catch": "try:\n    return self.data[i]\nexcept IndexError:\n    events.append('caught')\n    raise",
    "Handler": "try:\n    raise ValueError\nexcept ValueError:\n    return self.data[i]",
    "Context": "with Scope():\n    return self.data[i]",
    "Loop": "while True:\n    return self.data[i]",
    "IndexHook": "return self.data[Hook(i)]",
    "OtherKey": "j = i\nreturn self.data[j]",
    "Call": "return identity(self.data)[i]",
    "After": "x = self.data[i]\nevents.append('after')\nreturn x",
}
QUALIFY = {"Attribute", "LocalData", "SliceArm", "Branch", "Finaliser", "AfterTry"}


# The finalisers see the iterator at the end of a step. Fields kept until deallocation
# report "no iterator" when the last reference is removed. Ranges own only integers.
ENDS = {
    "sequence": ("object", "iter(Seq())"),
    "reverse": ("object", "reversed(Seq())"),
    "callable": ("object", "iter(Token('function'), Token('sentinel'))"),
    "enumerate": ("object", "enumerate(Inner())"),
    "filter": ("object", "filter(Token('predicate'), Inner())"),
    "map": ("object", "map(Token('function'), Inner())"),
    "zip": ("object", "zip(Inner())"),
    "map_strict": ("object", "map(Token('function'), iter([Token('item')]), Inner(), strict=True)"),
    "zip_strict": ("object", "zip(iter([Token('item')]), Inner(), strict=True)"),
    "list": ("list", "iter(Source([Token('item')]))"),
    "list_reverse": ("list", "reversed(Source([Token('item')]))"),
    "tuple": ("tuple", "iter(Source([Token('item')]))"),
    "set": ("set", "iter(Source([1]))"),
    "str": ("str", "iter(Source('a'))"),
    "unicode": ("str", "iter(Source('π'))"),
    "bytes": ("bytes", "iter(Source(b'a'))"),
    "bytearray": ("bytearray", "iter(Source(b'a'))"),
    "range": ("object", "iter(range(2))"),
    "long_range": ("object", "iter(range(2**70, 2**70 + 2))"),
    **{f"dict_{func}_{view}": ("dict", f"{func}(Source({{1: Token('value')}}).{view}())")
       for func in ("iter", "reversed") for view in ("keys", "values", "items")},
}
STATES = {
    "sequence": "iter(Sheet())", "convert": "iter(Convert())", "reverse": "reversed(Sheet())",
    "list": "iter([1, 2])", "list_reverse": "reversed([1, 2])", "tuple": "iter((1, 2))",
    "range": "iter(range(4))", "long_range": "iter(range(2**70, 2**70 + 4))",
    "str": "iter('ab')", "unicode": "iter('ππ')", "bytes": "iter(b'ab')", "bytearray": "iter(bytearray(b'ab'))",
    "deque": "iter(deque([1, 2]))", "reverse_deque": "reversed(deque([1, 2]))",
    "enumerate": "enumerate([1, 2])", "map": "map(int, [1, 2])", "zip": "zip([1, 2])",
    "filter": "filter(None, [1, 2])", "repeat": "repeat(1, 2)", "set": "iter({Hook(), Hook()})",
    **{f"dict_{func}_{view}": f"{func}(Table({{Hook(): 1, Hook(): 2}}).{view}())"
       for func in ("iter", "reversed") for view in ("keys", "values", "items")},
}


def _program(name: str) -> str:
    if name in ENDS:
        base, make = ENDS[name]
        modes = ("index", "stop", "slot") if name in ("sequence", "reverse") else ("stop", "equal") if name == "callable" else ("end",)
        template = (HERE / "ends.txt").read_text(encoding="utf-8")
        return template.replace("BASE", base).replace("MAKE", make).replace("MODES", repr(modes))
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    if name == "state":
        return source.replace("    # factories", "\n".join(f"    ({name!r}, lambda: {make})," for name, make in STATES.items()))
    if name != "sweep":
        return source
    definitions = ["def identity(x):\n    return x"]
    for cls, body in SHAPES.items():
        definitions.append(f"class {cls}(Base):\n    def __getitem__(self, i):\n        self.before(i)\n{indent(body, '        ')}")
    definitions.append(f"producers = [{', '.join(SHAPES)}]")
    return source.replace("# producers", "\n\n".join(definitions))


def test_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    source = _program("sweep") + "\nclass Suspended:\n    def __getitem__(self, i):\n        yield i\n        return self.data[i]\n"
    for switch in ("on", "off"):
        monkeypatch.setenv("BELLA_SEQ_END", switch)
        cpp = to_cpp(source, "prog.py", "test")
        for cls in [*SHAPES, "Suspended"]:
            record, = (s for s in cpp.splitlines() if s.startswith("static const rt::Code ") and f'"{cls}.__getitem__"' in s)
            assert ("f_seq_end_" in record) == (switch == "on" and cls in QUALIFY), record
        assert cpp.count("rt::list_end(") == (len(QUALIFY) if switch == "on" else 0)


def test_certificate() -> None:
    program = _l2("def f(self, i):\n    return self.data[i]\n")
    wf.check(program, lifetimes=True)
    code = _function(program, "f")
    cert = sequence_end(code)
    assert cert is not None and check_sequence_end(code, cert)
    tail, = cert.tails
    assert not check_sequence_end(code, replace(cert, function="other"))
    assert not check_sequence_end(code, replace(cert, tails=(replace(tail, parameter=tail.receiver),)))
    assert not check_sequence_end(replace(code, kind="generator"), cert)
    assert not check_sequence_end(replace(code, params=code.params[:1]), cert)
    # Same statements, now protected, or with another operation before the return.
    assert not check_sequence_end(replace(code, body=(G.Try(code.body, (), (), (G.Line(3),)),)), cert)
    assert not check_sequence_end(replace(code, body=(*code.body[:-1], G.Line(3), tail.result)), cert)
    assert not check_sequence_end(replace(code, body=(*code.body[:-3], *reversed(code.body[-3:-1]), tail.result)), cert)


def _run(*cmd: str) -> tuple[bytes, bytes]:
    done = subprocess.run(cmd, capture_output=True, timeout=300, env={**os.environ, "PYTHONHASHSEED": "0"})
    assert done.returncode == 0, (cmd, done.stderr[-1000:])
    return done.stdout, done.stderr


@pytest.mark.parametrize("name", ["sweep", "dispatch", "short", "end", "change", "hints", "more", "alias", "state", "partial", *ENDS])
@pytest.mark.parametrize("way", ["eval2", "on", "off"])
def test_program(name: str, way: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "prog.py"
    program.write_text(_program(name), encoding="utf-8")
    want = _run(sys.executable, "-P", "-s", str(program))
    if name == "sweep":
        assert len(want[0].splitlines()) == len(SHAPES) * 11 * 9
    if way == "eval2":
        got = _run(sys.executable, str(RUN), str(program))
    elif shutil.which("g++"):
        monkeypatch.setenv("BELLA_SEQ_END", way)
        got = _run(str(build(program, "prog.py", notes=False)))
    else:
        pytest.skip("needs g++")
    assert got == want
