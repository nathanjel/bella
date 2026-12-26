"""The integer-loop slice (phase 2; the author's order of 2026-12-09, refinement C): a typed body is exact from the start.

Each row is a program compiled with the oracle on (the tests' switch cleared) and run beside CPython: the outputs are the same,
and the kept C++ shows which functions got a typed body, so a row that passes because its function stayed boxed fails. The rows:
the benchmark's loop; an int that leaves the tagged immediate's 63 bits inside the loop; `True` and an int subclass given to a
typed parameter (the boxed body, the author's decision of 2026-11-03); `range` rebound in the module's globals while the
program runs (the loop's guard, the boxed loop from there); a negative step (Python's floor modulo); a traceback out of the
typed loop, from a signal's handler at a loop's turn, with the frame's values as CPython's frame has them. C4's: `fib` by
direct calls, with bool, an int subclass and a big int; its name rebound halfway down the recursion; mutual recursion; the
recursion limit and a traceback through direct calls.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None


def same_typed(src: str, typed: set[str], timeout: int = 120, kept_cpp: list[str] | None = None) -> str:
    """The program compiled with its types and run beside CPython; `typed`: the functions that must have a typed body;
    `kept_cpp`, given, receives the program's C++."""
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(textwrap.dedent(src), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "BELLA_ORACLE"}
        env["PYTHONHASHSEED"] = "0"
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False, cwd=tmp, env=env,
                             timeout=timeout)
        kept = Path(tmp, "prog.cpp")
        saved = os.environ.pop("BELLA_ORACLE", None)
        try:
            exe = build(prog, "prog.py", keep=kept)
        finally:
            if saved is not None:
                os.environ["BELLA_ORACLE"] = saved
        got = subprocess.run([str(exe)], capture_output=True, text=True, check=False, cwd=tmp, env=env, timeout=timeout)
        cpp = kept.read_text(encoding="utf-8")
    shown = {line.split("typed body of ", 1)[1].split(" (", 1)[0] for line in cpp.splitlines() if "// typed body of " in line}
    assert shown == typed, f"typed bodies: {sorted(shown)}, wanted {sorted(typed)}"
    if kept_cpp is not None:
        kept_cpp.append(cpp)
    assert (got.stdout, got.returncode) == (ref.stdout, ref.returncode), (
        f"\n--- compiled (exit {got.returncode})\n{got.stdout}{got.stderr}\n--- CPython (exit {ref.returncode})\n{ref.stdout}{ref.stderr}")
    return ref.stdout


def test_the_benchmarks_loop() -> None:
    if not _HAVE_CXX:
        return
    same_typed('''
        def loops() -> int:
            total = 0
            for i in range(3_000_000):
                total += i % 7
            return total


        def upto(n: int) -> int:
            total = 0
            for i in range(n):
                total += i % 7
            return total


        print(loops(), upto(0), upto(1), upto(10), upto(-5), type(loops()).__name__)
    ''', {"loops", "upto"})


def test_an_int_past_63_bits_inside_the_loop() -> None:
    """The tagged immediate holds 63 bits: past them the add is int's own and the value a big int, the loop going on."""
    if not _HAVE_CXX:
        return
    same_typed('''
        def grow(start: int, n: int) -> int:
            total = start
            for i in range(n):
                total += i % 7
            return total


        edge = 2 ** 62 - 4
        for n in (0, 3, 4, 5, 20):
            r = grow(edge, n)
            print(n, r, r - edge, r > 2 ** 62 - 1, type(r).__name__)
        print(grow(-(2 ** 62), 3), grow(2 ** 70, 9) - 2 ** 70, grow(-(2 ** 70), 2) + 2 ** 70)
    ''', {"grow"})


def test_bool_and_an_int_subclass_take_the_boxed_body() -> None:
    """`int` admits bool and subclasses: they take the boxed body, so a subclass's own operator runs, as under CPython."""
    if not _HAVE_CXX:
        return
    same_typed('''
        class Loud(int):
            def __add__(self, other: int) -> int:
                print("Loud.__add__", int(self), other)
                return int(self) + other


        def run(start: int, n: int) -> int:
            total = start
            for i in range(n):
                total += i % 7
            return total


        print(run(1, 4))
        print(run(Loud(1), 3))
        print(run(True, 3), run(0, True), run(False, False))
        print(type(run(Loud(5), 0)).__name__, type(run(True, 0)).__name__)
    ''', {"run"})


def test_range_rebound_while_the_program_runs() -> None:
    """The loop asks, each time it starts, whether `range` is the builtin: rebound in the module's globals, the boxed loop runs
    what the program put there; deleted again, the typed loop."""
    if not _HAVE_CXX:
        return
    same_typed('''
        from collections.abc import Iterator


        def loops() -> int:
            total = 0
            for i in range(5):
                total += i % 7
            return total


        def fake(n: int) -> Iterator[int]:
            print("fake range", n)
            yield 100
            yield 200


        print(loops())
        globals()["range"] = fake
        print(loops())
        del globals()["range"]
        print(loops())
    ''', {"loops"})


def test_negative_steps_and_floor_modulo() -> None:
    if not _HAVE_CXX:
        return
    same_typed('''
        def down(a: int, b: int) -> int:
            total = 0
            for i in range(a, b, -3):
                total += i % 7
            return total


        def mods() -> int:
            total = 0
            for i in range(-20, 20, 1):
                total += i % -7
            return total


        print(down(10, -10), down(-1, -30), down(5, 5), down(0, 1), mods())
    ''', {"down", "mods"})


def test_a_signal_handler_interrupts_the_typed_loop() -> None:
    """A timer's signal at a loop's turn: the handler raises, and the exception leaves the typed loop with CPython's traceback
    (its entries' functions and lines: where CPython's eval loop looks, after the loop's body). The frame's values are no
    program's to read in a compiled program (`tb_frame` is E-02's); the typed body keeps them in the frame anyway. The function
    runs again from the start afterwards, typed, as the boxed one would."""
    if not _HAVE_CXX:
        return
    # Function entry and the call to range can each catch a tick before the first turn.
    # Wait for the same location twice, without assuming which line the loop reports.
    same_typed('''
        import signal, traceback
        from types import FrameType
        class Stop(Exception): pass

        def handler(signum: int, frame: FrameType | None) -> None:
            global armed, previous
            if not armed: return
            armed = False
            if (entry := traceback.extract_stack()[-2]).name == spin.__name__ and entry.lineno == previous:
                signal.setitimer(signal.ITIMER_REAL, 0)
                raise Stop()
            previous = (entry.lineno or -1) if entry.name == spin.__name__ else -1
            armed = True
        def spin(n: int) -> int:
            total = 0
            for i in range(n):
                total += i % 7
            return total
        armed = False; previous = -1
        signal.signal(signal.SIGALRM, handler)
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.05, 0.05)
            armed = True
            spin(10 ** 12)
            print("not interrupted")
        except Stop as exc:
            print([(entry.name, entry.lineno) for entry in traceback.extract_tb(exc.__traceback__)])   # the source text: D-06
        finally:
            armed = False
            signal.setitimer(signal.ITIMER_REAL, 0)
        print(spin(100))
    ''', {"spin"})


def test_fib_by_direct_calls() -> None:
    """C4: `fib` calls itself directly while the module's `fib` is the function of that code; with bool, an int subclass or a big
    int the entry's guard or int's own operations decide, as under CPython."""
    if not _HAVE_CXX:
        return
    same_typed('''
        class Loud(int):
            def __sub__(self, other: int) -> int:
                print("Loud.__sub__", int(self), other)
                return int(self) - other

            def __lt__(self, other: int) -> bool:
                print("Loud.__lt__", int(self), other)
                return int(self) < other


        def fib(n: int) -> int:
            return n if n < 2 else fib(n - 1) + fib(n - 2)


        print(fib(0), fib(1), fib(2), fib(20), type(fib(20)).__name__)
        print(fib(True), fib(False), type(fib(True)).__name__)
        print(fib(Loud(3)))


        def drop(n: int) -> int:
            return n if n < 2 else drop(n - (n - 1)) + n


        print(drop(2 ** 70) - 2 ** 70, drop(2 ** 62) - 2 ** 62, drop(-(2 ** 64)), type(drop(2 ** 70)).__name__)
    ''', {"fib", "drop"})


def test_the_name_rebound_during_the_recursion() -> None:
    """The guard asks at each call whether the global still holds a function of that code: rebound halfway down, the rest of the
    recursion calls what the program put there (CPython's LOAD_GLOBAL then CALL), and restored, the direct calls again. Two
    functions that call each other are entered directly both ways."""
    if not _HAVE_CXX:
        return
    same_typed('''
        def fib(n: int) -> int:
            return n if n < 2 else fib(n - 1) + fib(n - 2)


        real = fib


        def counting(n: int) -> int:
            global fib
            print("counting", n)
            fib = real
            return 100


        def swap() -> None:
            global fib
            fib = counting


        def even(n: int) -> int:
            return 1 if n == 0 else odd(n - 1)


        def odd(n: int) -> int:
            return 0 if n == 0 else even(n - 1)


        swap()
        print(real(6))
        print(fib(6), real(6))
        swap()
        print(fib(6), real(6))
        print(even(10), even(7), odd(7))
    ''', {"fib", "even", "odd"})


def test_recursion_limit_and_traceback_through_direct_calls() -> None:
    """Each direct call is a frame of CPython's: counted against the recursion limit, an entry in a traceback (its function and
    line), and a RecursionError where CPython's is."""
    if not _HAVE_CXX:
        return
    same_typed('''
        import sys
        import traceback


        def boom(n: int) -> int:
            return 1 // n


        def down(n: int) -> int:
            return boom(n - 2) if n < 3 else down(n - 1) + 0


        def deep(n: int) -> int:
            return n if n < 1 else deep(n - 1) + 1


        try:
            down(6)
        except ZeroDivisionError as exc:
            print([(entry.name, entry.lineno) for entry in traceback.extract_tb(exc.__traceback__)])
        sys.setrecursionlimit(200)
        try:
            print(deep(150))
            deep(400)
        except RecursionError:
            print("RecursionError")
        depth = 0

        def probe() -> int:
            global depth
            depth += 1
            return probe()

        try:
            probe()
        except RecursionError:
            print("probe limit", depth)
        depth = 0

        def via_deep(n: int) -> int:
            return deep(n)

        try:
            via_deep(190)
            print("190 fits")
            via_deep(199)
        except RecursionError:
            print("RecursionError at 199")
    ''', {"down", "deep", "via_deep"})


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok")


def _function(cpp: str, name: str) -> list[str]:
    """The lines of one C++ function of the kept unit, from its definition's opening line to its closing brace."""
    lines = cpp.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("static ") and f" {name}(" in line and line.endswith("{"))
    end = next(i for i in range(start, len(lines)) if lines[i] == "}")
    return lines[start:end + 1]


def test_a_typed_return_lets_go_of_no_boxed_temporary() -> None:
    """C4's per-call costs (the gate's fib row, DECISIONS 2026-12-11): where the typed body's guards resume the boxed body only
    at its entry, its temporaries are declared after the entry's label, so a typed return runs no `Ref` destructor of theirs;
    a loop's guard resumes inside the boxed body, and there they are declared before the typed body (a goto crosses no
    declaration). The program's output is CPython's either way."""
    if not _HAVE_CXX:
        return
    kept: list[str] = []
    same_typed('''
        def fib(n: int) -> int:
            return n if n < 2 else fib(n - 1) + fib(n - 2)


        def total(n: int) -> int:
            t = 0
            for i in range(n):
                t += i % 7
            return t


        print(fib(20), fib(True), total(100))
    ''', {"fib", "total"}, kept_cpp=kept)
    body = _function(kept[0], "f_fib_body")
    declared = [i for i, line in enumerate(body) if re.match(r"Ref t\d+[,;]", line.strip())]
    label = body.index("boxed_0:;")
    assert declared == [label + 1], body
    loop = _function(kept[0], "f_total_body")
    declared = [i for i, line in enumerate(loop) if re.match(r"Ref t\d+[,;]", line.strip())]
    typed = next(i for i, line in enumerate(loop) if "// typed body of total" in line)
    assert len(declared) == 1 and declared[0] < typed, loop


def test_a_marked_frame_returns_and_raises_as_cpythons() -> None:
    """C4's per-call costs: a function with a typed body has a MarkedFrameGuard, whose normal exits the emitter marks (its typed
    body's returns, its boxed body's, the end). An int subclass takes the boxed body through the recursion and raises at one
    depth: the frames that returned record no traceback entry, those the exception leaves do, and the objects the frames held
    die as CPython's frames let them go; an exact int raising RecursionError the same through the typed body."""
    if not _HAVE_CXX:
        return
    same_typed('''
        import sys
        import traceback


        class Bomb(int):
            def __lt__(self, other: int) -> bool:
                if int(self) == 3:
                    raise ValueError("at 3")
                return int(self) < other

            def __sub__(self, other: int) -> "Bomb":
                return Bomb(int(self) - other)

            def __del__(self) -> None:
                print("Bomb", int(self), "dies")


        def fib(n: int) -> int:
            if n < 2:
                return n
            return fib(n - 1) + fib(n - 2)


        print(fib(10))
        try:
            fib(Bomb(5))
        except ValueError as e:
            print([(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__)])
            print("handled")
        print("after")


        def deep(n: int) -> int:
            if n < 1:
                return 0
            return deep(n - 1) + 1


        sys.setrecursionlimit(200)
        try:
            deep(500)
        except RecursionError as e:
            entries = traceback.extract_tb(e.__traceback__)
            print(len(entries) > 100, {f.name for f in entries}, deep(50))
    ''', {"fib", "deep"})


def test_a_failed_range_guard_reads_the_global_once() -> None:
    """codex's point on C3's question (DECISIONS 2026-12-11): when `range` is not the builtin, the typed loop's guard hands the
    value it loaded to the boxed loop, which goes on from after its own load. Reading it again would run, a second time, the
    `__eq__` of a namespace key whose hash collides with the name's, where CPython's LOAD_GLOBAL probes once."""
    if not _HAVE_CXX:
        return
    same_typed('''
        class K(str):
            def __hash__(self) -> int:
                return hash("range")

            def __eq__(self, other: object) -> bool:
                print("eq", other)
                return False


        def total(n: int) -> int:
            t = 0
            for i in range(n):
                t += i
            return t


        print(total(5))
        globals()[K("other")] = 1
        print(total(5))


        def mine(n: int) -> list[int]:
            print("mine", n)
            return [1, 2]


        globals()["range"] = mine
        print(total(5))
        del globals()["range"]
        print(total(5))
    ''', {"total"})
