"""A function's entry for the plain call (phase 2.5; C-3-118, C-7-107; review A79 of the plan).

Two things at the start and the end of a function are written for the commonest case:

* the binding: a function or lambda whose parameters are all positional (positional-only or positional-or-keyword) and
  that CPython runs in a frame of its own binds with `rt::bind_here`, which places the arguments itself where a call
  gives exactly that many, no keyword, and nothing a starred call left to let go of, and is `rt::bind` for any other
  call. A function with a keyword-only parameter, `*args` or `**kwargs` and a generator bind with `rt::bind` as before;
  a `try` in the function changes nothing here.
* the frame: a function or lambda with no `try` statement of its own (a `with` is one; a nested function's is its own)
  and none of the frontend's stack values has a `rt::MarkedFrameGuard`, which is told of each return
  (`frame.returning();` before it) and so asks for no `std::uncaught_exceptions()` at entry and at exit; every other
  frame is a `rt::FrameGuard`. A function with a typed body had the marked frame before this step, and keeps it with
  the switch off.

Held here: which functions get which; that every return written inside a marked frame is marked and returns a value
whose making cannot raise (a temporary moved, a constant shared), for each occurrence of each function, with typed paths
and without, in the sample (which has a typed body's return, a loop region's and its boxed copy's), in the committed
examples and in the two cases; the import system's functions that have CPython's frames (a prelude's, shown); the
switch (`BELLA_ENTRIES=off` writes neither); and a program built both ways beside CPython.

Run under pytest or directly: python3 -m pipeline.tests.test_plain_entries
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pipeline.l4.unit import entries_on

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None

SAMPLE = '''
from collections.abc import Callable, Iterator


def none() -> int:
    return 0


def two(a: object, b: object) -> object:
    return a if a else b


def positional_only(a: object, b: object, /) -> object:
    return a or b


def defaulted(a: object, b: object = None) -> object:
    return a or b


def captured(a: object) -> Callable[[], object]:
    def inner() -> object:
        return a
    return inner


def keyword_only(a: object, *, k: object = None) -> object:
    return a or k


def star(a: object, *rest: object) -> object:
    return a or rest


def named(a: object, **others: object) -> object:
    return a or others


def generator(a: object, b: object) -> Iterator[object]:
    yield a
    yield b


def falls_off(xs: list[object], x: object) -> None:
    if x:
        xs.append(x)


def returns_in_loops(n: int, limit: object) -> object:
    for i in range(n):
        while i:
            if i == limit:
                return i
            i -= 1
    return None


def with_try(a: object) -> object:
    try:
        return a
    except ValueError:
        return None


def with_finally(a: object) -> object:
    try:
        return a
    finally:
        print("done")


def with_with(a: object, lock: object) -> object:
    with lock:  # type: ignore[attr-defined]
        return a


def try_in_a_loop(xs: list[object]) -> object:
    for x in xs:
        if x:
            try:
                return x
            except ValueError:
                pass
    return None


def comprehension(xs: list[object]) -> list[object]:
    return [x for x in xs if x]


def matching(a: object) -> object:
    match a:
        case int():
            return 1
        case _:
            return 2


class Body:
    def method(self, a: object) -> object:
        return a

    @property
    def value(self) -> object:
        return self

    @staticmethod
    def static(a: object, b: object) -> object:
        return a or b


twice = lambda a, b: (a, b)  # noqa: E731


def typed_body() -> int:
    total = 0
    for i in range(6):
        total += i % 7
    return total


def region_returns(n: int) -> str:
    parts: list[str] = []
    for i in range(n):
        parts.append(str(i))
        return "found"
    return ",".join(parts)


def outside(n: int) -> int:
    def inside() -> int:
        try:
            return 5 // n
        except ZeroDivisionError:
            return -1
    return inside()


def leaves_a_loop(xs: Iterator[object]) -> object:
    for x in xs:
        return x
    return None
'''

# the functions that bind in place, and those that do not
BIND_HERE = ("none", "two", "positional_only", "defaulted", "captured", "captured.<locals>.inner", "falls_off", "returns_in_loops",
             "with_try", "with_finally", "with_with", "try_in_a_loop", "comprehension", "matching", "Body.method", "Body.value",
             "Body.static", "<lambda>", "typed_body", "region_returns", "outside", "outside.<locals>.inside", "leaves_a_loop")
BIND = ("keyword_only", "star", "named")
# the functions whose frame is marked, and those that keep the guard that asks
MARKED = ("none", "two", "positional_only", "defaulted", "captured", "captured.<locals>.inner", "keyword_only", "star", "named",
          "falls_off", "returns_in_loops", "Body.method", "Body.value", "Body.static", "<lambda>", "typed_body", "region_returns",
          "outside", "leaves_a_loop")
ASKING = ("with_try", "with_finally", "with_with", "try_in_a_loop", "outside.<locals>.inside")
# what a marked frame returns: a temporary moved, a constant shared (Emitter.const: None, a bool, the ellipsis, an immediate
# int, or one the module made when it started, K_n), None; a typed body's own value moved or shared
SAFE = re.compile(r"(?:std::move\(tv?\d+\)|rt::Owned::share\(tv?\d+\)|rt::none_ref\(\)|Ref::share\((?:rt::None\(\)"
                  r"|rt::boolean\((?:true|false)\)|Obj::of\(rt::ELLIPSIS\)|Obj::small\(-?\d+(?:LL)?\)|K_\d+)\))")


@contextmanager
def _switch(value: str, name: str = "BELLA_ENTRIES") -> Iterator[None]:
    saved = os.environ.get(name)
    try:
        os.environ[name] = value
        yield
    finally:
        if saved is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = saved


def _cpp(source: str, switch: str, typed: str = "off") -> str:
    from pipeline.build import to_cpp
    with _switch(switch), _switch(typed, "BELLA_TYPED"):
        return to_cpp(source, "prog.py", "m_prog")


def _occurrences(text: str) -> list[tuple[str, str]]:
    """The emitted code of each function and lambda with its qualified name, each occurrence (two lambdas are two; an entry,
    its typed body and its loop regions are one unit with the function)."""
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^// (?:function|lambda) (\S+)  \(", text, re.M)]
    ends = sorted({m.start() for m in re.finditer(r"^// (?:function|lambda|generator|the body of class|module) ", text, re.M)}
                  | {len(text)})
    return [(name, text[at:next(e for e in ends if e > at)]) for at, name in starts]


def _units(text: str) -> dict[str, str]:
    """The same by name, for a text whose functions have each a name of its own (the sample)."""
    found = _occurrences(text)
    assert len({name for name, _ in found}) == len(found), [name for name, _ in found]
    return dict(found)


def _returns(unit: str) -> list[tuple[str, str]]:
    """Each C++ return written after a marked frame's guard: the statement before it and the value it returns."""
    lines = [code for line in unit[unit.index("rt::MarkedFrameGuard frame("):].splitlines() if (code := line.split("//")[0].strip())]
    found: list[tuple[str, str]] = []
    for before, line in zip(lines, lines[1:], strict=False):
        for m in re.finditer(r"\breturn\b([^;]*);", line):
            found.append((before if line.startswith("return") else line[:m.start()].strip(), m.group(1).strip()))
    return found


def _wrong_returns(unit: str) -> list[tuple[str, str]]:
    """The returns of a marked frame that no mark stands before, or whose value's making could raise: none, if the frame's
    every exit is told and nothing can raise after the telling."""
    return [(before, value) for before, value in _returns(unit) if before != "frame.returning();" or not SAFE.fullmatch(value)]


def test_which_functions_bind_in_place() -> None:
    on, off = _units(_cpp(SAMPLE, "on")), _units(_cpp(SAMPLE, "off"))
    for name in BIND_HERE:
        assert on[name].count("rt::bind_here(fn, args, {") == 1 and "rt::bind(fn" not in on[name], (name, on[name][:400])
    for name in BIND:
        assert on[name].count("rt::bind(fn, args, {") == 1 and "rt::bind_here(" not in on[name], (name, on[name][:400])
    assert all("rt::bind_here(" not in unit for unit in off.values())
    assert all(off[name].count("rt::bind(fn, args, {") == 1 for name in (*BIND_HERE, *BIND))
    whole = _cpp(SAMPLE, "on")
    start = whole.index("// generator generator  (")
    generator = whole[start:whole.index("\n// function ", start)]
    assert generator.count("rt::bind(fn, args, {") == 1 and "rt::bind_here(" not in generator


def test_which_frames_are_marked() -> None:
    on, off = _units(_cpp(SAMPLE, "on")), _units(_cpp(SAMPLE, "off"))
    for name in MARKED:
        assert on[name].count("rt::MarkedFrameGuard frame(") == 1 and "rt::FrameGuard frame(" not in on[name], (name, on[name][:600])
        assert _returns(on[name]) and _wrong_returns(on[name]) == [], (name, _wrong_returns(on[name]))
    for name in ASKING:
        assert on[name].count("rt::FrameGuard frame(") == 1 and "MarkedFrameGuard" not in on[name], (name, on[name][:600])
        assert "frame.returning();" not in on[name], name
    # the frontend's stack values (a comprehension's iterator, a match's subject) have a guard that asks: so does the frame
    for name in ("comprehension", "matching"):
        assert ("rt::StackValues" in on[name]) == ("rt::FrameGuard frame(" in on[name]), (name, on[name][:600])
        assert ("rt::StackValues" in on[name]) != ("rt::MarkedFrameGuard frame(" in on[name]), (name, on[name][:600])
    assert all("MarkedFrameGuard" not in unit and "frame.returning();" not in unit for unit in off.values())
    whole = _cpp(SAMPLE, "on")
    for header in ("// generator generator  (", "// the body of class Body  ("):
        start = whole.index(header)
        assert "rt::MarkedFrameGuard" not in whole[start:whole.index("\n// function ", start)], header
    # a loop's iterator is let go of while the function is still the running one: before the mark
    lines = [line.strip() for line in on["leaves_a_loop"].splitlines()]
    at = lines.index("frame.returning();")
    assert re.fullmatch(r"t\d+ = Ref\{\};", lines[at - 1]) and re.fullmatch(r"return std::move\(t\d+\);", lines[at + 1]), lines[at - 2:at + 2]


def test_the_typed_paths_returns_are_marked() -> None:
    """A typed body's returns and a loop region's are L4's (`_returning`, held by wf4): the sample has one of each, the
    region's early return beside the boxed loop's copy of it, and a function with a typed body keeps its marked frame with
    the switch off, as before this step."""
    on, off = _units(_cpp(SAMPLE, "on", "on")), _units(_cpp(SAMPLE, "off", "on"))
    for units in (on, off):
        assert units["typed_body"].count("rt::MarkedFrameGuard frame(") == 1, units["typed_body"][:800]
        assert _returns(units["typed_body"]) and _wrong_returns(units["typed_body"]) == []
    region = on["region_returns"]
    assert len(re.findall(r"^after_\d+:;$", region, re.M)) == 1, region[:1200]             # the loop is a region
    shared = [value for _, value in _returns(region) if value.startswith("Ref::share(K_")]
    assert len(shared) == 2 and shared[0] == shared[1], shared                           # the region's return and the boxed copy's
    assert _wrong_returns(region) == [], _wrong_returns(region)
    assert "MarkedFrameGuard" not in off["region_returns"] and "frame.returning();" not in off["region_returns"]


def test_every_return_of_a_marked_frame_is_marked() -> None:
    """Each occurrence of each function, in the sample, the committed examples and the step's two cases, with the typed
    paths and without: a marked frame's every return is marked and returns what cannot raise; no other frame has a mark."""
    sources = [SAMPLE, *(p.read_text(encoding="utf-8") for p in sorted((ROOT / "pipeline" / "examples").glob("*.py"))),
               *(next((ROOT / "conformance" / "cases").glob(f"{case}_*.py")).read_text(encoding="utf-8")
                 for case in ("C-3-118", "C-7-107"))]
    marked = returns = 0
    for source in sources:
        for typed in ("on", "off"):
            for name, unit in _occurrences(_cpp(source, "on", typed)):
                if "rt::MarkedFrameGuard frame(" in unit:
                    marked += 1
                    returns += len(_returns(unit))
                    assert _wrong_returns(unit) == [], (name, typed, _wrong_returns(unit))    # none at all: it always raises
                else:
                    assert "frame.returning();" not in unit, (name, typed)
    assert marked >= 400 and returns >= marked, (marked, returns)


def test_the_slots_are_the_parameters_in_their_order_and_a_mark_is_a_returns() -> None:
    """Review A82 (two faults the counts above let through: the slots given to the binding in another order, and a mark
    with something other than a `return` after it, which would tell of a normal exit before a statement that can raise).
    In each unit of the sample, the committed examples and the step's two cases, with the typed paths and without: the
    slots a binding is given are the first of the frame's variables, in the frame's order, which is the parameters'; and
    what follows each `frame.returning();` is a `return`."""
    sources = [SAMPLE, *(p.read_text(encoding="utf-8") for p in sorted((ROOT / "pipeline" / "examples").glob("*.py"))),
               *(next((ROOT / "conformance" / "cases").glob(f"{case}_*.py")).read_text(encoding="utf-8")
                 for case in ("C-3-118", "C-7-107"))]
    bound = marks = 0
    for source in sources:
        for typed in ("on", "off"):
            for name, unit in _occurrences(_cpp(source, "on", typed)):
                code = "\n".join(line.split("//")[0].rstrip() for line in unit.splitlines())
                for m in re.finditer(r"rt::bind(?:_here)?\(fn, args, \{([^{}]*)\}\);\n\s*rt::(?:Marked)?FrameGuard frame\(\w+, M((?:, \w+)*)\);",
                                     code):
                    slots = [x.strip().removeprefix("&") for x in m.group(1).split(",") if x.strip()]
                    variables = [x.strip() for x in m.group(2).split(",") if x.strip()]
                    assert variables[:len(slots)] == slots, (name, typed, slots, variables)
                    bound += 1
                for m in re.finditer(r"frame\.returning\(\);\s*(\w+)", code):
                    assert m.group(1) == "return", (name, typed, code[m.start():m.start() + 120])
                    marks += 1
    assert bound >= 400 and marks >= 400, (bound, marks)
    two = _units(_cpp(SAMPLE, "on"))
    assert "rt::bind_here(fn, args, {&a, &b});" in two["two"] and "rt::bind_here(fn, args, {&a, &b});" in two["positional_only"]


def test_the_import_systems_functions_with_frames_are_plain_entries_too() -> None:
    """The functions of the two bootstrap preludes that have CPython's frames are Python in CPython (shown): they bind in
    place and their frames are marked as a program's are, so the switch changes a prelude's text, and the prelude's key
    holds it (test_runtime_members). A prelude that stands for C has neither."""
    import pipeline.build as B
    texts = {}
    for name in ("bootstrap.py", "_string.py"):
        path = next(p for p in B._prelude_modules() if p.name == name)
        for switch in ("on", "off"):
            with _switch(switch):
                texts[name, switch] = B.to_cpp(path.read_text(encoding="utf-8"), f"<bella prelude {name}>",
                                               f"bella::prelude_{path.stem.lstrip('_')}", prelude=True,
                                               frames=B.bootstrap_frames().get(name), class_lines=B.bootstrap_class_lines().get(name))
    assert texts["bootstrap.py", "on"].count("rt::bind_here(") > 20 and "rt::bind_here(" not in texts["bootstrap.py", "off"]
    assert "rt::MarkedFrameGuard frame(" in texts["bootstrap.py", "on"] and "MarkedFrameGuard" not in texts["bootstrap.py", "off"]
    for name, unit in _occurrences(texts["bootstrap.py", "on"]):
        if "rt::MarkedFrameGuard frame(" in unit:
            assert _wrong_returns(unit) == [], (name, _wrong_returns(unit))
    assert texts["_string.py", "on"] == texts["_string.py", "off"]
    assert "rt::bind_here(" not in texts["_string.py", "on"] and "MarkedFrameGuard" not in texts["_string.py", "on"]


def test_the_switch_is_on_or_off() -> None:
    for value, expected in (("on", True), ("off", False), ("", True)):
        with _switch(value):
            assert entries_on() is expected
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print(1)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                              check=False, env=dict(os.environ, BELLA_ENTRIES="maybe"))
    assert done.returncode == 2 and "BELLA_ENTRIES is 'maybe': it is on or off" in done.stderr


RUN = '''
import traceback
from collections.abc import Callable


class Logged:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        print("dies", self.name)


def fails(n: int) -> int:
    return 10 // n


def middle(n: int, held: object) -> int:
    return fails(n) + 1


def drops(a: object, b: object = None) -> str:
    del a
    print("after a")
    return "dropped"


def star(a: object, *rest: object) -> int:
    return len(rest)


def attempt(run: Callable[[], object]) -> None:
    try:
        print("returned", run())
    except Exception as e:
        print(type(e).__name__, [f.name for f in traceback.extract_tb(e.__traceback__)])


attempt(lambda: middle(5, Logged("a")))
attempt(lambda: middle(0, Logged("b")))
attempt(lambda: middle(0))  # type: ignore[call-arg]
attempt(lambda: middle(1, 2, 3))  # type: ignore[call-arg]
attempt(lambda: middle(n=2, held=Logged("c")))
attempt(lambda: middle(*[2, Logged("d")]))
attempt(lambda: drops(Logged("e")))
attempt(lambda: drops(Logged("f"), Logged("g")))
attempt(lambda: star(1, 2, 3))
attempt(lambda: [f.name for f in traceback.extract_stack()][-3:])
attempt(lambda: middle(0, None))
'''


def test_a_program_built_with_plain_entries_and_without_prints_the_same() -> None:
    if not _HAVE_CXX:
        return
    import pipeline.build as B
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(RUN, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True).stdout
        with _switch("on"):
            plain = B.build(prog, "prog.py", keep=Path(tmp, "plain.cpp"))
        with _switch("off"):
            general = B.build(prog, "prog.py", keep=Path(tmp, "general.cpp"))
        assert "rt::bind_here(" in Path(tmp, "plain.cpp").read_text(encoding="utf-8")
        assert "rt::bind_here(" not in Path(tmp, "general.cpp").read_text(encoding="utf-8")
        assert plain != general and plain.exists() and general.exists()
        for exe in (plain, general):
            assert subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout == ref


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
