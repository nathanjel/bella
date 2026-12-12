"""Typed method bodies over a program's classes (phase 2, the methods row; Question 87, the author's 1 A first, 2026-12-11).

Each row is compiled with the oracle on and run beside CPython (pipeline/tests/test_typed_slice.py's same_typed): the outputs
are the same, and the kept C++ shows which functions got a typed body. The rows: the benchmark's methods row; the case
C-3-108 as a whole (what may change between the runs of a place: ints past 63 bits, an int subclass, a subclass's own method,
the method replaced by a finaliser in the middle of a loop, an attribute named as the method on one instance, an attribute
deleted, `__dict__` written to, a property over an attribute, `__init__` returning something, `__slots__`); recursion through
direct method calls to the limit, and a traceback through them. And D-45 and D-46 through typed bodies, both sides held as
review A56's rows hold them: a typed `__init__` entered directly keeps the call's arguments until it returns, and a typed store
keeps its value until the store returns, at every run, where CPython's specialised instructions do otherwise from a place's
second run."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX, ROOT, same_typed

METHODS_ROW = '''
    class Point:
        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

        def moved(self, d: int) -> Point:
            return Point(self.x + d, self.y - d)


    def methods() -> int:
        p = Point(0, 0)
        for _ in range(300_000):
            p = p.moved(1)
        return p.x


    print(methods())
'''


def test_the_methods_row() -> None:
    if not _HAVE_CXX:
        return
    assert same_typed(METHODS_ROW, {"Point.__init__", "Point.moved", "methods"}) == "300000\n"


def test_c_3_108_with_typed_bodies() -> None:
    """The case's rows through typed bodies: its walks, the methods they call, the __init__s those calls enter."""
    if not _HAVE_CXX:
        return
    src = (ROOT / "conformance" / "cases" / "C-3-108_a_programs_class_through_its_methods.py").read_text(encoding="utf-8")
    same_typed(src, TYPED_IN_C_3_108)


# The walks and run have a loop; the constructors and methods they call are entered directly. Not typed, each for its own
# reason: logged, failed, Shifted.moved, Mover.__del__, stand_in and Answers.__getattr__ format strings (no constant but an
# int lowers yet); Counted.__add__ is a method of a class whose base is int; Point.where builds a tuple; returns_one is reached
# only through setattr; step_by_ten multiplies; Defaulted.moved compares an attribute's value (no exact int there).
TYPED_IN_C_3_108 = {
    "Point.__init__", "Point.moved", "walk",
    "Mover.__init__", "Mover.step", "run",
    "Named.__init__", "Named.moved", "walk_named",
    "Later.__init__", "Later.moved", "walk_later",
    "Slotted.__init__", "Slotted.moved", "walk_slotted",
    "walk_defaulted",
}


def test_recursion_through_direct_method_calls() -> None:
    """A method calling itself on its object: RecursionError at CPython's depth, and a traceback through the direct calls with
    CPython's entries and lines (down's last call generic: fail's string constant keeps it boxed)."""
    if not _HAVE_CXX:
        return
    same_typed('''
        import traceback


        class Walker:
            def __init__(self) -> None:
                self.depth = 0

            def deep(self, k: int) -> int:
                self.depth = k
                return self.deep(k + 1) + 1

            def down(self, k: int) -> int:
                if k > 0:
                    return self.down(k - 1) + 1
                return self.fail()

            def fail(self) -> int:
                return int("x")


        w = Walker()
        try:
            w.deep(0)
        except RecursionError:
            print("depth", w.depth)
        try:
            w.down(4)
        except ValueError as e:
            print([(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__)])
    ''', {"Walker.deep", "Walker.down"})


def test_the_names_a_direct_call_makes_are_the_compilers() -> None:
    """A method load's site and function and a direct call's holder are declared in the function the program's locals are
    declared in: a local of one of those names is written as the emitter writes any name of its own form."""
    from pipeline.backend.cpp import cpp_name
    assert [cpp_name(n) for n in ("site_tv3", "fn_tv12", "held_tv0", "site_tv", "fn_t1")] == [
        "pysite_1tv3", "pyfn_1tv12", "pyheld_1tv0", "site_tv", "fn_t1"]


def _both(src: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str], str]:
    """CPython's run and the compiled one (the oracle on), and the kept C++."""
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(textwrap.dedent(src), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "BELLA_ORACLE"}
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, cwd=tmp, env=env)
        kept = Path(tmp, "prog.cpp")
        saved = os.environ.pop("BELLA_ORACLE", None)
        try:
            exe = build(prog, "prog.py", keep=kept)
        finally:
            if saved is not None:
                os.environ["BELLA_ORACLE"] = saved
        got = subprocess.run([str(exe)], capture_output=True, text=True, check=False, cwd=tmp, env=env)
        return ref, got, kept.read_text(encoding="utf-8")


def test_d45_a_typed_init_entered_directly_keeps_the_calls_arguments() -> None:
    """D-45: `__init__` rebinding its parameter, the argument a temporary nothing else holds. CPython lets it go at the rebinding
    from the place's second run (CALL_ALLOC_AND_ENTER_INIT gives it to the frame alone) and after `__init__` returns at the
    first; the compiled call, entered directly into the typed `__init__`, keeps it to the end at every run."""
    if not _HAVE_CXX:
        return
    ref, got, cpp = _both('''
        class Temp:
            def __init__(self, n: int) -> None:
                self.n = n

            def __del__(self) -> None:
                print("temp", self.n, "dies")


        def done(k: int) -> None:
            print("init", k, "done")


        class Made:
            def __init__(self, t: Temp, k: int) -> None:
                t = Temp(100 + k)
                done(k)


        def make(n: int) -> int:
            m = Made(Temp(-1), -1)
            for k in range(n):
                m = Made(Temp(k), k)
            return n


        make(3)
    ''')
    assert "typed body of Made.__init__" in cpp and "rt::construct_direct" in cpp
    # each run: the argument held by the call through __init__, let go of after the frame's own value
    assert got.stdout == "".join(f"init {k} done\ntemp {100 + k} dies\ntemp {k} dies\n" for k in range(-1, 3)), got
    # CPython's first run at a place is the generic call's, the same (the two places' first runs: k = -1 and 0); from a
    # place's second run the argument dies at the rebinding (k = 1, 2)
    assert ref.stdout == ("init -1 done\ntemp 99 dies\ntemp -1 dies\ninit 0 done\ntemp 100 dies\ntemp 0 dies\n"
                          "temp 1 dies\ninit 1 done\ntemp 101 dies\ntemp 2 dies\ninit 2 done\ntemp 102 dies\n"), ref


def test_d46_a_typed_store_keeps_its_value_until_it_returns() -> None:
    """D-46: a store's new value, a temporary nothing else holds, where the old value's finaliser deletes the attribute. CPython's
    specialised store (from the place's second run) gives the object the value first, so it dies inside the finaliser; the
    compiled store, typed, holds it until the store returns at every run, as CPython's first run does."""
    if not _HAVE_CXX:
        return
    ref, got, cpp = _both('''
        class Incoming:
            def __del__(self) -> None:
                print("incoming dies")


        class Outgoing:
            def __init__(self, box: Box) -> None:
                self.box = box

            def __del__(self) -> None:
                del self.box.x
                print("outgoing done")


        class Box:
            def __init__(self) -> None:
                self.x: object = None

            def put(self) -> None:
                self.x = Incoming()


        def run(box: Box, n: int) -> int:
            for _ in range(n):
                box.x = Outgoing(box)
                box.put()
            return n


        run(Box(), 4)
    ''')
    assert "typed body of Box.put" in cpp
    assert got.stdout == "outgoing done\nincoming dies\n" * 4, got
    assert ref.stdout == "outgoing done\nincoming dies\n" + "incoming dies\noutgoing done\n" * 3, ref
