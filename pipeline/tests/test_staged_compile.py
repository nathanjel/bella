"""A staged compile() compiled, against CPython (docs/staging.md section 4; C-8-11 is the case): the code object it
returns, run by eval and exec in the namespaces given (which the dialect keeps from a program's own source, and a library
may do), its names and counts, ==, the comparison and hash slots, the closure check, and compile()'s own checks of its
arguments with their messages. What it cannot give stops by name."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build
from pipeline.tests.test_review_2026_11_03 import same

PROBE = r"""
from typing import TypeVar
T = TypeVar("T", bound="Item")
c = T.__bound__.__forward_code__
print(c.co_name, c.co_filename, c.co_firstlineno, c.co_varnames, c.co_flags)
try:
    eval(c, {})
except NameError as e:
    print("NameError", e.name)
class Item:
    pass
print(eval(c))
print(eval(c, {"Item": 5}))
print(eval(c, {"Item": 5}, {"Item": 6}))
print(exec(c, {"Item": 1}))
g = {}
exec(c, g, {"Item": 2})
print(sorted(g))
try:
    exec(c, {}, closure=(1,))
except TypeError as e:
    print(e)
U = TypeVar("U", bound="Item")
d = U.__bound__.__forward_code__
V = TypeVar("V", bound="Other")
print(c == d, c != d, c is d, c == V.__bound__.__forward_code__, c == 1, type(c).__eq__(c, d), type(c).__lt__(c, d))
try:
    c < d
except TypeError as e:
    print(e)
def f(): pass
print(f.__code__ == f.__code__, f.__code__ == c, hash(f.__code__) == hash(f.__code__))
for args, kw in [(("x", "<s>", "eval"), {"flags": 0x10000000}), (("x", "<s>", "evil"), {}), (("x", "<s>", 5), {}),
                 ((5, "<s>", "eval"), {}), (("x", "<s>", "eval"), {"optimize": 3}), (("x", "<s>", "eval"), {"module": 5}),
                 (("x", "<s>"), {}), (("x", "<s>", "eval", 0, 0, 0, 0), {}), (("x", "<s>", "eval"), {"bogus": 1}),
                 (("x", 5, "eval"), {}), (("x", "<s>", "eval", "a"), {}), (("x", "<s>", "eval", 2**40), {}),
                 ((), {"source": "x", "filename": "f", "mode": "eval", "flag": 1}),
                 (("x",), {"source": "y", "filename": "f", "mode": "eval"}), (("x", "a\0b", "eval"), {}), (("x", "<s>", "ev\0al"), {})]:
    try:
        compile(*args, **kw)
    except (TypeError, ValueError, OverflowError) as e:
        print(type(e).__name__, e)
"""

# what a staged compile's code object cannot give, and the compiles the build has no outcome for
STOPS = {
    "hash() of a code object a staged compile() made": 'from typing import TypeVar\nT = TypeVar("T", bound="X")\nhash(T.__bound__.__forward_code__)',
    "exec() of a function's code object": "def f():\n    pass\nexec(f.__code__, {})",
    "of a text the dry run did not stage": 'def later():\n    return compile("y", "<s>", "eval")\nif __name__ == "__main__":\n    later()',
    "compile() to an ast tree at ast:parse": 'import ast\nast.parse("x")',
}


def test_the_code_a_staged_compile_returns() -> None:
    same(PROBE)


def test_what_it_cannot_give_stops_by_name() -> None:
    if shutil.which("g++") is None:
        return
    for why, body in STOPS.items():
        with tempfile.TemporaryDirectory() as tmp:
            prog = Path(tmp, "prog.py")
            prog.write_text("print('start')\n" + body + "\nprint('not reached')\n", encoding="utf-8")
            got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, cwd=tmp)
        assert (got.returncode, got.stdout) == (70, "start\n") and why in got.stderr, (why, got)


OWN_TEXTS = """
def make(names):
    namespace = {}
    exec("def init(self, " + ", ".join(names) + "):\\n" + "".join(f"    self.{n} = {n}\\n" for n in names), namespace)
    return namespace["init"]
class Point:
    pass
Point.__init__ = make(("x", "y"))
doubled = eval("[n * 2 for n in range(3)]")
exec("total = 1 + 2", globals())
code = compile("x + y", "<made>", "eval")
point = Point(1, 2)
print(point.x, point.y, doubled, globals()["total"], eval(code, {"x": 3, "y": 4}), code.co_filename)
"""


def test_a_programs_own_texts_on_the_eval_legs() -> None:
    """eval1 and eval2 under `--modules program` (the corpora's runs) take a program's own staged texts from the dry run the
    build makes, at the program's first exec, eval or compile (RL-1102's eval legs; C-8-24 is the case, which the legs fail
    for a function's code object, as C-3-46): what a module body hands them runs, and a text only the run makes (the main
    block's) stops by name, as the compiled program's does."""
    root = Path(__file__).resolve().parents[2]
    later = 'if __name__ == "__main__":\n    print(eval("40 + 2"))\n'
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(OWN_TEXTS, encoding="utf-8")
        want = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, cwd=tmp)
        assert want.returncode == 0 and want.stdout, want
        for leg in ("l1", "l2"):
            prog.write_text(OWN_TEXTS, encoding="utf-8")
            got = subprocess.run([sys.executable, str(root / "pipeline" / leg / "run.py"), str(prog)], capture_output=True, text=True,
                                 check=False, cwd=tmp, stdin=subprocess.DEVNULL)
            assert (got.returncode, got.stdout) == (0, want.stdout), (leg, got)
            prog.write_text(OWN_TEXTS + later, encoding="utf-8")
            got = subprocess.run([sys.executable, str(root / "pipeline" / leg / "run.py"), str(prog)], capture_output=True, text=True,
                                 check=False, cwd=tmp, stdin=subprocess.DEVNULL)
            assert (got.returncode, got.stdout) == (70, want.stdout) and "did not stage" in got.stderr, (leg, got)


if __name__ == "__main__":
    test_the_code_a_staged_compile_returns()
    test_what_it_cannot_give_stops_by_name()
    test_a_programs_own_texts_on_the_eval_legs()


def test_embedded_nul() -> None:
    same(Path(__file__).with_name("staged_nul.txt").read_text(encoding="utf-8"))
