"""Loop regions (C3's, Question 87's 2 A; the author's B on Question 89; docs/typed-slice.md section 7): a `for v in
range(...)` at the top level of a function with no typed body, lowered typed by itself, before the boxed loop it stands for.

Each row is a program compiled with the oracle on and run beside CPython: the outputs are the same, and the kept C++ shows which
functions have a region (and which a typed body), so a row that passes because its loop stayed boxed fails. The rows: which
loops are regions (two in one function, none in a typed body, inside a try, in a function with cells, with a loop nested in its
body); the bound's guard (an int past 63 bits, `True`, an int subclass); a local the loop reads that may be unbound before it;
`range` rebound inside the region, so that its next run takes the boxed loop; a signal's handler raising at a region's turn,
with CPython's traceback; the specialised calls with their guards failing; the shapes a region takes and refuses (a `return`
inside it, bounds from locals; a bound that is a call, the variable stored in the body, `break`, `else`), and the boxed build
with none. C-3-109 and C-3-110 hold the rest on the corpus's legs.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from pipeline.tests.test_typed_slice import _HAVE_CXX


def same_regions(src: str, regions: dict[str, int], typed: frozenset[str] = frozenset(), timeout: int = 120) -> str:
    """The program compiled and run beside CPython; `regions`: how many loop regions each function has (the others none);
    `typed`: the functions with a typed body."""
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
    found: dict[str, int] = {}
    for line in cpp.splitlines():
        if "// loop region of " in line:
            name = line.split("// loop region of ", 1)[1].split(" (", 1)[0]
            found[name] = found.get(name, 0) + 1
    shown = {line.split("typed body of ", 1)[1].split(" (", 1)[0] for line in cpp.splitlines() if "// typed body of " in line}
    assert found == regions, f"loop regions: {found}, wanted {regions}"
    assert shown == typed, f"typed bodies: {sorted(shown)}, wanted {sorted(typed)}"
    assert (got.stdout, got.returncode) == (ref.stdout, ref.returncode), (
        f"\n--- compiled (exit {got.returncode})\n{got.stdout}{got.stderr}\n--- CPython (exit {ref.returncode})\n{ref.stdout}{ref.stderr}")
    return ref.stdout


def test_which_loops_are_regions() -> None:
    if not _HAVE_CXX:
        return
    same_regions('''
        from collections.abc import Callable


        def strings(n: int) -> int:
            parts: list[str] = []
            for i in range(n):
                parts.append(str(i) + "-" + hex(i))
            return len("".join(parts))


        def two(n: int) -> str:
            parts: list[str] = []
            for i in range(n):
                parts.append(hex(i))
            for j in range(n, 0, -1):
                parts.append(str(j))
            return ",".join(parts) + " " + str(i) + " " + str(j)


        def typed(n: int) -> int:
            total = 0
            for i in range(n):
                total += i % 7
            return total


        def guarded(n: int) -> str:
            parts: list[str] = []
            try:
                for i in range(n):
                    parts.append(hex(i))
            finally:
                parts.append("end")
            return ",".join(parts)


        def captured(n: int) -> list[str]:
            parts: list[str] = []
            for i in range(n):
                parts.append(hex(i))
            read: Callable[[], int] = lambda: n
            return parts + [str(read())]


        def nested(n: int) -> str:
            parts: list[str] = []
            for i in range(n):
                for j in range(i):
                    parts.append(str(i) + str(j))
            return ",".join(parts)


        print(strings(1000), two(5), two(0) if False else "", typed(100), guarded(3), captured(3), nested(4))
    ''', {"strings": 1, "two": 2}, frozenset({"typed"}))


def test_the_bounds_guard() -> None:
    """A bound that is no immediate takes the boxed loop: past 63 bits, `True`, an int subclass; a negative and an empty range
    stay typed."""
    if not _HAVE_CXX:
        return
    same_regions('''
        class Wide(int):
            pass


        def spans(a: int, b: int) -> str:
            parts: list[str] = []
            for i in range(a, b):
                parts.append(str(i))
            return " ".join(parts)


        print(spans(2 ** 63 - 2, 2 ** 63 + 1), "|", spans(-(2 ** 62) - 1, -(2 ** 62) + 1), "|", spans(True, 3), "|",
              spans(0, Wide(3)), "|", spans(-3, 2), "|", spans(5, 5), "|", spans(5, 2))
    ''', {"spans": 1})


def test_a_local_the_loop_reads_may_be_unbound() -> None:
    """A local bound on one path to the loop only: its load in the region is checked, and the UnboundLocalError is CPython's,
    at the loop body's line."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import traceback


        def maybe(n: int, given: bool) -> str:
            if given:
                sep = "-"
            parts: list[str] = []
            for i in range(n):
                parts.append(hex(i) + sep)
            return "".join(parts)


        print(maybe(3, True))
        try:
            maybe(3, False)
        except UnboundLocalError as exc:
            print(type(exc).__name__, [(e.name, e.lineno) for e in traceback.extract_tb(exc.__traceback__)])
    ''', {"maybe": 1})


def test_range_rebound_inside_a_region() -> None:
    """The global range rebound from inside the region's loop: the loop runs on (it holds no range object), the next run's
    guard finds the global no longer the builtin and runs the boxed loop, which calls what the program put there."""
    if not _HAVE_CXX:
        return
    same_regions('''
        from collections.abc import Iterator


        def fake(n: int) -> Iterator[int]:
            yield 7
            yield 8


        def rebind(i: int) -> str:
            if i == 1:
                globals()["range"] = fake
            return hex(i)


        def ranging(n: int) -> str:
            parts: list[str] = []
            for i in range(n):
                parts.append(rebind(i))
            return ",".join(parts)


        print(ranging(4), ranging(4))
        del globals()["range"]
        print(ranging(3))
    ''', {"ranging": 1})


def test_a_signal_handler_interrupts_a_region() -> None:
    """A timer's signal at a region's turn: the handler raises, and the exception leaves the region with CPython's traceback
    (the region looks for signals where the boxed loop does, at each turn)."""
    if not _HAVE_CXX:
        return
    # Function entry and the call to range can each catch a tick before the first turn.
    # Wait for the same location twice, without assuming which line the loop reports.
    same_regions('''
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
        def spin(n: int) -> str:
            last = ""
            for i in range(n):
                last = hex(i)
            return last[:2]
        armed = False; previous = -1
        signal.signal(signal.SIGALRM, handler)
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.05, 0.05)
            armed = True
            spin(10 ** 15)
            print("not interrupted")
        except Stop as exc:
            print([(entry.name, entry.lineno) for entry in traceback.extract_tb(exc.__traceback__)])   # the source text: D-06
        finally:
            armed = False
            signal.setitimer(signal.ITIMER_REAL, 0)
        print(spin(100))
    ''', {"spin": 1})


def test_a_regions_specialised_calls_and_their_guards() -> None:
    """Inside a region, `str(x)`, a built-in's call and `o.append(x)` are made directly where CPython specialises them, and
    `o[k] = v` is the generic store: a dict subclass's own `__setitem__`, a list subclass's own `append`, and `str` and `hex`
    replaced in the globals in the middle of the loop take the generic call at the same place, in CPython's order."""
    if not _HAVE_CXX:
        return
    same_regions('''
        events: list[str] = []


        class LoudDict(dict[str, int]):
            def __setitem__(self, key: str, value: int) -> None:
                events.append("set " + key)
                super().__setitem__(key, value)


        class Noisy(list[str]):
            def append(self, item: str) -> None:
                events.append("append " + item)
                super().append(item)


        def fake_str(x: object) -> str:
            events.append("fake str")
            return "s"


        def fake_hex(x: int) -> str:
            events.append("fake hex")
            return "h"


        def switch(i: int) -> int:
            if i == 2:
                globals()["str"] = fake_str
                globals()["hex"] = fake_hex
            if i == 4:
                del globals()["str"]
                del globals()["hex"]
            return i


        def filling(d: dict[str, int], n: int) -> list[tuple[str, int]]:
            ends: list[int] = []                 # a display: no typed body for the function, a region for its loop
            for i in range(n):
                d["k" + str(i % 3)] = d.get("k" + str(i % 2), 0) + i
            return sorted(d.items()) + [(str(ends), n)]


        def into(parts: list[str], n: int) -> int:
            ends: list[int] = []
            for i in range(n):
                parts.append(str(switch(i)) + "-" + hex(i) + ":" + str(len(parts)))
            return len(parts) + len(ends)


        print(filling({}, 6), filling(LoudDict(), 4), events)
        events.clear()
        plain: list[str] = []
        print(into(plain, 6), plain, events)
        events.clear()
        noisy = Noisy()
        print(into(noisy, 6), noisy, events)
    ''', {"filling": 1, "into": 1})


EXITS = '''
    class Sub(int):
        pass


    def noisy(v: int) -> int:
        print("noisy", type(v).__name__)
        return v


    def with_return(n: int) -> int:
        ends: list[int] = []
        total = 0
        for i in range(n):
            if i == 3:
                return total + 1000
            total += i
        return total + len(ends)


    def from_local(n: int) -> int:
        ends: list[int] = []
        stop = n + 1
        total = 0
        for i in range(1, stop, 2):
            total += i
        return total + len(ends)


    def big_span(lo: int) -> int:
        ends: list[int] = []
        hi = lo + 3
        total = 0
        for i in range(lo, hi):
            total += i - lo
        return total + len(ends)


    def with_break(n: int) -> int:
        ends: list[int] = []
        total = 0
        for i in range(n):
            if i == 5:
                break
            total += i
        else:
            total += 100
        return total + len(ends)


    def bound_call(v: int) -> int:
        ends: list[int] = []
        total = 0
        for i in range(noisy(v)):
            total += i
        return total + len(ends)


    def rebound(n: int) -> int:
        ends: list[int] = []
        i = -5
        for i in range(n):
            i = i + 100
        return i + len(ends)


    for v in (0, 3, 8):
        print(with_return(v), from_local(v), big_span(v), with_break(v), bound_call(v), rebound(v))
    print(with_return(True), from_local(Sub(5)), big_span(2**64), big_span(2**63 - 1), with_break(Sub(7)), bound_call(True))
'''


def test_the_shapes_a_region_takes_and_refuses() -> None:
    """A `return` inside a region, bounds read from locals (past 63 bits from the start or only at the stop, `True`, an int
    subclass: the boxed loop) are regions. A bound that is a call or an attribute's read, the loop's variable stored in the
    body, `break`, `continue` and `for ... else` are not, so a bound is never evaluated twice (the guard resumes the boxed
    loop after its load of range only). `BELLA_TYPED=off` writes no region, and both builds print CPython's output."""
    if not _HAVE_CXX:
        return
    ref = same_regions(EXITS, {"with_return": 1, "from_local": 1, "big_span": 1})
    from pipeline.build import build
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(textwrap.dedent(EXITS), encoding="utf-8")
        saved = {k: os.environ.pop(k, None) for k in ("BELLA_TYPED", "BELLA_ORACLE")}
        try:
            os.environ["BELLA_TYPED"] = "off"
            exe = build(prog, "prog.py", keep=Path(tmp, "boxed.cpp"))
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
        assert "loop region of" not in Path(tmp, "boxed.cpp").read_text(encoding="utf-8")
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        got = subprocess.run([str(exe)], capture_output=True, text=True, check=False, cwd=tmp, env=env, timeout=120)
        assert (got.stdout, got.returncode) == (ref, 0), got.stdout + got.stderr
