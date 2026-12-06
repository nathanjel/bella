"""A list, set or dict comprehension runs where it stands (D12's B, 2026-12-06; RL-695's comprehension instance).

PEP 709 inlines these comprehensions into the enclosing code. Bella keeps each one a code of its own with a hidden frame, and
since D12's B calls that code directly (L2's CallInlined): no function object is made and there is no binding. The rows hold
what a program sees of a comprehension to CPython, compiled and under eval2: when the iterator, the loop variable and the
result's items go (the iterator at the loop's end, before the loop variable, as CPython's stack value goes: RL-695), on an
exception too; tracebacks through one; recursion through one and the limit; closures over its variables, `:=`, nesting;
`super()` and `__class__` in a method; a class body; a lambda, a default, a decorator, a `while` test, a `finally` block on
both ways out, a handler, a generator, a `with` block. And the emitted C++ makes no function for a comprehension. eval2 runs a
comprehension as a host function, a frame of its own, so the rows that see frames are the compiled program's (COMPILED_ROWS).
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from pipeline.tests.test_compiled import same

ROOT = Path(__file__).resolve().parents[2]

ROWS = r'''
import gc
import sys


class D:
    def __init__(self, label):
        self.label = label
    def __del__(self):
        print("del", self.label)
    def __repr__(self):
        return self.label


class It:
    """An iterator whose death is seen."""
    def __init__(self, label, items):
        self.label, self.items = label, list(items)
    def __iter__(self):
        return self
    def __next__(self):
        if not self.items:
            raise StopIteration
        return self.items.pop(0)
    def __del__(self):
        print("del iterator", self.label)


def show(label, f):
    try:
        print(label, "->", f())
    except Exception as e:
        print(label, "->", type(e).__name__)


# what dies when: the iterator, the loop variable, the result's items
def release_order():
    r = [x.label for x in It("i", [D("a"), D("b")])]
    print("list made", r)
    s = {x.label: x for x in It("j", [D("c")])}
    print("dict made", sorted(s))
    del s
    print("after del")
release_order()
def stops_early():
    it = It("m", [D("w"), D("x")])
    r = [y for y in it if y.label == "w"]
    print("kept", r)
    del it
    print("after it")
stops_early()
module_items = [y.label for y in It("n", [D("y"), D("z")])]
print("module", module_items)
r = [D("m" + str(i)) for i in range(2)]
del r
print("module rows")

# closures, cells, walrus, nesting
fs = [lambda: x for x in range(3)]
print("late binding", [f() for f in fs])
gs = [lambda x=x: x for x in range(3)]
print("defaults", [g() for g in gs])
def walrus(xs):
    ys = [last := x * 2 for x in xs]
    return ys, last
print("walrus", walrus([1, 2]))
total = 0
[total := total + x for x in range(4)]
print("module walrus", total)
print("nested", [[y for y in range(x)] for x in range(3)])
def nested_closure(n):
    return [[x + y + n for y in range(x)] for x in range(3)]
print("nested closure", nested_closure(10))
print("condition", [x for x in range(6) if x % 2 if [y for y in range(x) if y == 3]])
print("set", sorted({x % 3 for x in range(10)}))
print("dict", {x: [y for y in range(x)] for x in range(3)})

# in a method, with super()
class Base:
    def m(self):
        return "base"
class Sub(Base):
    def m(self):
        return [super().m() + str(i) for i in range(2)]
    def cls(self):
        return [__class__.__name__ for _ in range(1)]
print("super", Sub().m(), Sub().cls())

# in a class body
class Body:
    xs = [1, 2]
    ys = [x * 2 for x in xs]
print("class body", Body.ys, sorted(k for k in vars(Body) if not k.startswith("__")))
def outer_fn(k):
    class Inner:
        zs = [k + i for i in range(2)]
    return Inner.zs
print("class in function", outer_fn(7))

# in a lambda, a default, a decorator, a while test, a finally block, a handler, a generator, a with
lam = lambda n: [i * n for i in range(3)]
print("lambda", lam(2))
def dflt(a=[i for i in range(2)]):
    return a
print("default", dflt())
def deco(f):
    return f
@deco if [1 for _ in range(1)] else None
def decorated():
    return "decorated"
print(decorated())
n = 0
while [x for x in range(3) if x > n]:
    n += 1
print("while", n)
def fin(fail):
    try:
        if fail:
            raise KeyError("k")
        return "body"
    finally:
        print("finally", [i for i in range(2)])
print(fin(False))
show("finally on raise", lambda: fin(True))
try:
    raise ValueError
except ValueError:
    print("handler", [i for i in range(2)])
def gen():
    for i in range(2):
        yield [i * j for j in range(3)]
        print("resumed", [j for j in range(i)])
print("generator", list(gen()))
class Ctx:
    def __enter__(self):
        return [1, 2]
    def __exit__(self, *a):
        print("exit", [x for x in a if x is None])
with Ctx() as c:
    print("with", [x * 3 for x in c])
[print("statement", x) for x in range(2)]

# many calls
acc = 0
for i in range(1000):
    acc += len([j for j in range(i % 7)])
print("many", acc)
print("module names", [k for k in globals() if k.startswith(("_comp", "_res", "_it"))])
gc.collect()
print("end")
'''

# eval2 runs a comprehension's code as a function of the host's own, a frame of its own: it is in a traceback, counts towards
# the recursion limit, and lets go of its partial result and loop variable before the iterator when an exception leaves it.
# These rows are the compiled program's alone
COMPILED_ROWS = r'''
def failing():
    try:
        r = [x if x.label != "s" else 1 // 0 for x in It("k", [D("r"), D("s"), D("t")])]
    except ZeroDivisionError:
        print("caught in function")
failing()
try:
    r = {x.label: x if x.label != "v" else 1 // 0 for x in It("l", [D("u"), D("v")])}
except ZeroDivisionError:
    print("caught in module")
# an exception through a comprehension: the traceback's entries
def boom(x):
    return 1 // x
def through(xs):
    return [boom(x)
            for x in xs]
try:
    through([1, 0])
except ZeroDivisionError as e:
    import traceback
    print("traceback", [(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__)])
show("not iterable", lambda: [x for x in 5])
gone = 1
del gone
show("name error inside", lambda: [gone for x in [1]])

# recursion through a comprehension
def depth(n):
    return [depth(n - 1) for _ in [0]][0] + 1 if n else 0
print("depth", depth(50))
def deepest():
    count = [0]
    def down():
        count[0] += 1
        return [down() for _ in [0]]
    try:
        down()
    except RecursionError:
        return count[0]
old = sys.getrecursionlimit()
sys.setrecursionlimit(200)
print("recursion reached", deepest())
sys.setrecursionlimit(old)

'''


def test_comprehensions_compiled_answer_as_cpython() -> None:
    same(ROWS + COMPILED_ROWS)


def test_comprehensions_under_eval2_answer_as_cpython() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(textwrap.dedent(ROWS), encoding="utf-8")
        env = dict(os.environ, PYTHONHASHSEED="0")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, cwd=tmp, env=env)
        got = subprocess.run([sys.executable, "-P", str(ROOT / "pipeline" / "l2" / "run.py"), str(prog)], capture_output=True,
                             text=True, check=False, cwd=tmp, env=env)
    assert (got.stdout, got.returncode) == (ref.stdout, ref.returncode), (
        f"\n--- eval2 (exit {got.returncode})\n{got.stdout}{got.stderr}\n--- CPython (exit {ref.returncode})\n{ref.stdout}{ref.stderr}")


SHAPES = r'''
def f(xs, k):
    return [x + k for x in xs], {x for x in xs}, {x: k for x in xs}
class C:
    ys = [y for y in range(3)]
    def m(self):
        return [super().__repr__() for _ in range(1)]
g = lambda n: [i * n for i in range(3)]
def h(n):
    while [x for x in range(n)]:
        n -= 1
    try:
        pass
    finally:
        print([z for z in range(2)])
    return [[a + b for b in range(a)] for a in range(n)]
print([v for v in range(2)])
'''


def test_no_function_object_is_made_for_a_comprehension() -> None:
    """The emitted C++ calls each comprehension's code directly: nothing makes a function of one, and none is bound."""
    from pipeline.build import to_cpp
    text = to_cpp(SHAPES, "shapes.py", "m_shapes")
    comprehension_codes = [line for line in text.splitlines() if line.startswith("// function") and "an inlined comprehension" in line]
    assert len(comprehension_codes) == 11, comprehension_codes
    made = [line for line in text.splitlines() if "rt::make_function(" in line and "_comp" in line]
    assert not made, made
    assert "_comp" not in "".join(line for line in text.splitlines() if "rt::invoke" in line)


if __name__ == "__main__":
    test_no_function_object_is_made_for_a_comprehension()
    test_comprehensions_under_eval2_answer_as_cpython()
    test_comprehensions_compiled_answer_as_cpython()
    print("ok")
