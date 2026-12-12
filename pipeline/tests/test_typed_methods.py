"""Typed method bodies over a program's classes (phase 2, the methods row; Question 87, the author's 1 A first, 2026-12-11).

Each row is compiled with the oracle on and run beside CPython (pipeline/tests/test_typed_slice.py's same_typed): the outputs
are the same, and the kept C++ shows which functions got a typed body. The rows: the benchmark's methods row; the case
C-3-108 as a whole (what may change between the runs of a place: ints past 63 bits, an int subclass, a subclass's own method,
the method replaced by a finaliser in the middle of a loop, an attribute named as the method on one instance, an attribute
deleted, `__dict__` written to, a property over an attribute, `__init__` returning something, `__slots__`); its class attribute
row without the comparison that keeps it boxed there; recursion through direct method calls to the limit, and a traceback
through them; a typed `__init__` entered directly that returns something or raises. And D-45 and D-46 through typed bodies, both
sides held as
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


# The walks and run have a loop; the constructors and methods they call are entered directly. Not typed, each for the first
# refusal typed_body meets (read from it, with the oracle's types, 2026-12-12): logged, failed, Shifted.moved, Mover.__del__,
# stand_in, Answers.__getattr__ and Counted.__add__ format strings (no constant but an int lowers yet; Counted's base is int
# besides, so no call enters it directly); Point.where builds a tuple; step_by_ten multiplies; Defaulted.moved compares an
# attribute's value (no exact int there); returns_one lowers, but has no loop and no call enters it (only setattr reaches it).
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
    CPython's entries and lines (down's last call generic: fail's keyword call keeps it boxed; the next row has it typed)."""
    if not _HAVE_CXX:
        return
    same_typed(WALKER.replace('int("x")', 'int("x", base=10)'), {"Walker.deep", "Walker.down"})


def test_recursion_through_direct_method_calls_to_the_end() -> None:
    """The same with fail's body typed too (a str constant is an atom): the traceback through three direct calls, the last
    raising in a generic call of a builtin."""
    if not _HAVE_CXX:
        return
    same_typed(WALKER, {"Walker.deep", "Walker.down", "Walker.fail"})


WALKER = '''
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
    '''


def test_the_names_a_direct_call_makes_are_the_compilers() -> None:
    """A method load's site and function and a direct call's holder are declared in the function the program's locals are
    declared in: a local of one of those names is written as the emitter writes any name of its own form."""
    from pipeline.backend.cpp import cpp_name
    made = ("site_tv3", "fn_tv12", "held_tv0", "init_tv10", "hold_tv10_f", "hold_tv10_1", "init_tvb2", "hold_tvb4_0")
    assert all(cpp_name(n) == "py" + n.replace("_", "_1") for n in made), [cpp_name(n) for n in made]
    assert [cpp_name(n) for n in ("site_tv", "fn_t1", "hold_tv1", "hold_tv1_g", "init_x")] == [
        "site_tv", "fn_t1", "hold_tv1", "hold_tv1_g", "init_x"]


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


def test_a_typed_init_that_returns_something_or_raises() -> None:
    """construct_direct's two other ways out, from typed bodies: `__init__` returning something (init_not_none's TypeError) and
    `__init__` raising (an AttributeError, whose `obj` holds the instance until the handler's end). What dies when: the instance
    before the call's argument at every run compiled, as CPython's first run at the place; from its second run CPython's
    specialised call has given the argument to `__init__`'s frame, which lets go of it first (D-45)."""
    if not _HAVE_CXX:
        return
    ref, got, cpp = _both('''
        class Temp:
            def __init__(self, n: int) -> None:
                self.n = n

            def __del__(self) -> None:
                print("temp", self.n, "dies")


        class Returns:
            def __init__(self, t: Temp, k: int) -> None:
                self.k = k
                return k  # type: ignore[return-value]

            def __del__(self) -> None:
                print("returns", self.k, "dies")


        class Raises:
            def __init__(self, t: Temp, k: int) -> None:
                self.k = k
                self.t = self.missing  # type: ignore[attr-defined]

            def __del__(self) -> None:
                print("raises", self.k, "dies")


        def make_returns(k: int) -> int:
            r = Returns(Temp(k), k)
            return k


        def make_raises(k: int) -> int:
            r = Raises(Temp(10 + k), k)
            return k


        for k in range(3):
            try:
                make_returns(k)
            except TypeError as e:
                print("TypeError", k, e)
            try:
                make_raises(k)
            except AttributeError:
                print("AttributeError", k)
    ''')
    shown = {line.split("typed body of ", 1)[1].split(" (", 1)[0] for line in cpp.splitlines() if "// typed body of " in line}
    assert shown == {"Temp.__init__", "Returns.__init__", "Raises.__init__", "make_returns", "make_raises"}, shown
    assert "rt::construct_direct" in cpp

    def run(k: int, specialised: bool) -> str:
        made = f"temp {k} dies\nreturns {k} dies\n" if specialised else f"returns {k} dies\ntemp {k} dies\n"
        return (f"{made}TypeError {k} __init__() should return None, not 'int'\n"
                f"AttributeError {k}\ntemp {10 + k} dies\nraises {k} dies\n")
    assert got.stdout == "".join(run(k, False) for k in range(3)), got
    assert ref.stdout == "".join(run(k, k > 0) for k in range(3)), ref


def test_a_class_attribute_then_the_instances() -> None:
    """C-3-108's last row without its comparison, so that its method has a typed body: a read the class attribute answers, then
    the instance's own after the typed store gives it one; the class attribute written between the walks."""
    if not _HAVE_CXX:
        return
    assert same_typed('''
        class Defaulted:
            x = 5

            def moved(self, d: int) -> Defaulted:
                made = Defaulted()
                made.x = self.x + d
                return made


        def walk_defaulted(p: Defaulted, n: int) -> int:
            for _ in range(n):
                p = p.moved(1)
            return p.x


        print(walk_defaulted(Defaulted(), 4))
        d = Defaulted()
        print(d.moved(2).x, Defaulted.x)
        Defaulted.x = 100
        print(walk_defaulted(Defaulted(), 3), walk_defaulted(d, 2))
    ''', {"Defaulted.moved", "walk_defaulted"}) == "9\n7 5\n103 102\n"
