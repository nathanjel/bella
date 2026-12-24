"""A `for` over `range(...)` counted where it stands (Emitter.counted_range; phase 2.5; review A78 of its plan; C-6-41, C-6-43).

In a function, the statements of `for v in range(a, b, c):` are the load of the global `range`, the arguments, the call, the
`Iter` of its result, that result's release and the loop that holds the iterator. Where the name gave the built-in type and
the arguments are immediate ints, the range and its iterator are objects no program can reach, and the emitter writes the
loop on a counter in their place (rt::range_here, rt::range_step); for anything else the statements run as they are. Held
here:

* which loops are written that way: one, two and three positional arguments, nested loops, loops with `break`, `else`, a
  `finally` and a `return`; and which are not: any other callable or iterable, a starred or keyword argument, a `range`
  that is a parameter, a local or an enclosing function's, a generator's loop, the module's and a class
  body's;
* how it is written: the loop once, its `ForNext` the only place that asks which; in the counted arm what the call would
  have taken is let go of in the hand-over's order, and in the other arm the statements stand as `BELLA_COUNTED=off`
  writes them;
* the recogniser by itself, on windows changed by hand: a second use of the iterator, a call that takes nothing over, a
  keyword, a callable that is not the load's temporary;
* the switch, and a program built both ways beside CPython.

Run under pytest or directly: python3 -m pipeline.tests.test_counted_range
"""
from __future__ import annotations

import dataclasses
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pipeline.l4 import control, unit
from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import lists, views

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None

SAMPLE = '''
from collections.abc import Callable, Iterator


def one(n: int) -> int:
    total = 0
    for i in range(n):
        total += i
    return total


def two(a: int, b: int) -> int:
    total = 0
    for i in range(a, b):
        total += i
    return total


def three(a: int, b: int, c: int) -> int:
    total = 0
    for i in range(a, b, c):
        total += i
    return total


def computed(xs: list[int]) -> int:
    total = 0
    for i in range(len(xs) - 1, abs(-9)):
        total += i
    return total


def nested(n: int) -> int:
    total = 0
    for i in range(n):
        for j in range(i + 1, n):
            total += i * j
    return total


def ways_out(n: int) -> int:
    for i in range(n):
        if i == 3:
            break
        if i == 1:
            continue
    else:
        return -1
    try:
        for j in range(n):
            if j == 2:
                return j
    finally:
        n = 0
    return i


def starred(args: tuple[int, ...]) -> int:
    total = 0
    for i in range(*args):
        total += i
    return total


def keyword(n: int) -> int:
    total = 0
    for i in range(n, step=2):
        total += i
    return total


def other_callable(n: int) -> int:
    total = 0
    for i in reversed(range(n)):
        total += i
    for j, k in enumerate(range(n)):
        total += j + k
    return total


def other_iterable(xs: list[int]) -> int:
    total = 0
    for x in xs:
        total += x
    return total


def named(n: int) -> int:
    total = 0
    r = range(n)
    for i in r:
        total += i
    return total


def parameter(range: Callable[[int], list[int]]) -> int:
    total = 0
    for i in range(3):
        total += i
    return total


def local(n: int) -> int:
    total = 0
    range = list
    for i in range((n,)):
        total += i
    return total


def enclosing(range: Callable[[int], list[int]]) -> Callable[[], int]:
    def inner() -> int:
        total = 0
        for i in range(3):
            total += i
        return total
    return inner


def generator(n: int) -> Iterator[int]:
    for i in range(n):
        yield i


def comprehension(n: int) -> list[int]:
    return [i for i in range(n)]


class Body:
    rows = []
    for i in range(3):
        rows.append(i)


for i in range(3):
    print(i)
'''

COUNTED = {"one": 1, "two": 1, "three": 1, "computed": 1, "nested": 2, "ways_out": 2}
NOT_COUNTED = ("starred", "keyword", "other_callable", "other_iterable", "named", "parameter", "local", "enclosing",
               "enclosing.<locals>.inner", "Body")


@contextmanager
def _switch(value: str, name: str = "BELLA_COUNTED") -> Iterator[None]:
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
    """The unit's C++. `typed`: with the typed paths (BELLA_TYPED), a simple loop at a function's top level is a loop region
    (pipeline/l3) and its boxed loop is left as it is; the rows here are about the boxed loops, so they are written without."""
    from pipeline.build import to_cpp
    with _switch(switch), _switch(typed, "BELLA_TYPED"):
        return to_cpp(source, "prog.py", "m_prog")


def _body(text: str, name: str) -> str:
    """The emitted code of `name` (a function by its qualified name, or a class body), up to the next unit's."""
    marks = [at for marker in (f"// function {name}  (", f"// the body of class {name}  (") if (at := text.find(marker)) >= 0]
    assert len(marks) == 1, (name, marks)
    end = text.find("\n// ", marks[0] + 1)
    while end > 0 and not text.startswith(("\n// function ", "\n// generator ", "\n// the "), end):
        end = text.find("\n// ", end + 1)
    return text[marks[0]:end if end > 0 else len(text)]


def test_which_loops_run_on_a_counter() -> None:
    on, off = _cpp(SAMPLE, "on"), _cpp(SAMPLE, "off")
    assert "rt::range_here(" not in off and "rt::range_step(" not in off and not re.search(r"\brng\d+_", off)
    for name, loops in COUNTED.items():
        body = _body(on, name)
        assert body.count("rt::range_here(") == loops, (name, body)
        assert body.count("rt::range_step(") == loops, (name, body)
    for name in NOT_COUNTED:
        assert _body(on, name) == _body(off, name), name
    # The comprehension's guard and its loop stand in different bodies (C-6-45).
    assert _body(on, "comprehension").count("rt::range_here(") == 1
    assert _body(on, "comprehension.<locals>._comp52").count("rt::range_step(") == 1
    assert on.count("rt::range_here(") == sum(COUNTED.values()) + 1          # the generator's and the module's own are none either
    assert "rt::for_next(" in on[on.index("// generator generator  ("):on.index("// function comprehension.__annotate__")]


def test_a_loop_region_keeps_its_boxed_loop() -> None:
    """With the typed paths, `one` and `two` are loop regions: the region is the fast loop, and the boxed loop it leaves to
    when a guard fails is written as it was (a jump to its labels would pass the counter's making). The loops a region
    refuses (a step, a computed bound, a nested loop, a `break`) are counted as without."""
    on, off = _cpp(SAMPLE, "on", "on"), _cpp(SAMPLE, "off", "on")
    for name in ("one", "two"):
        body = _body(on, name)
        assert len(re.findall(r"^after_\d+:;$", body, re.M)) == 1 and "rt::range_here(" not in body, (name, body)
        assert body == _body(off, name), name
    for name in ("three", "computed", "nested", "ways_out"):
        assert _body(on, name).count("rt::range_here(") == COUNTED[name], name


def _renumbered(lines: list[str]) -> list[str]:
    """The emitter's own numbered names (a counter takes a number of the same run) by the order they first stand in."""
    seen: dict[str, str] = {}

    def name(found: re.Match[str]) -> str:
        return seen.setdefault(found.group(0), f"{found.group(1)}#{len(seen)}")

    return [re.sub(r"\b(ended|raised|after|broke|taken|fin|e|h|u)\d+(?=_end\b|\b)", name, line) for line in lines]


def test_the_loop_is_written_once() -> None:
    """The counted text is the other text with the window's lines added: taken out again, the two are the same, so the loop,
    its exits, its `else` and its releases are the ones every loop has."""
    on, off = _cpp(SAMPLE, "on"), _cpp(SAMPLE, "off")
    for name in COUNTED:
        lines = _body(on, name).splitlines()
        kept: list[str] = []
        k = 0
        while k < len(lines):
            line = lines[k]
            if re.fullmatch(r"\s*bool rng\d+_on;", line):
                assert re.fullmatch(r"\s*std::int64_t rng\d+_at, rng\d+_step, rng\d+_left;", lines[k + 1]), lines[k + 1]
                assert re.fullmatch(r"\s*rng\d+_on = rt::range_here\(t\d+\.get\(\), \{.*\}, rng\d+_at, rng\d+_step, rng\d+_left\);",
                                    lines[k + 2]), lines[k + 2]
                assert re.fullmatch(r"\s*if \(rng\d+_on\) \{", lines[k + 3]), lines[k + 3]
                k += 4
                while not re.fullmatch(r"\s*\} else \{", lines[k]):      # the counted arm: only what the call would have taken
                    assert re.fullmatch(r"\s*t\d+ = Ref\{\};", lines[k]), lines[k]
                    k += 1
                k += 1
                for _ in range(3):                                       # the call, the Iter, the release: one level out
                    kept.append(lines[k][4:])
                    k += 1
                assert re.fullmatch(r"\s*\}", lines[k]), lines[k]
            else:
                kept.append(re.sub(r"\(rng\d+_on \? rt::range_step\(rng\d+_at, rng\d+_step, rng\d+_left\) : (rt::for_next\(t\d+\.get\(\)\))\)",
                                   r"\1", line))
            k += 1
        assert _renumbered(kept) == _renumbered(_body(off, name).splitlines()), name


def test_what_the_call_would_have_taken_is_let_go_of_in_its_order() -> None:
    """The arguments' temporaries last to first, then the callable (rt::Handed's order), and each of them: a temporary the
    call takes over has no release of its own after the call."""
    body = _body(_cpp(SAMPLE, "on"), "computed")
    test = re.search(r"rng\d+_on = rt::range_here\((t\d+)\.get\(\), \{(t\d+)\.get\(\), (t\d+)\.get\(\)\}", body)
    assert test is not None, body
    callable_, first, second = test.groups()
    arm = body[test.end():body.index("} else {", test.end())]
    assert re.findall(r"(t\d+) = Ref\{\};", arm) == [second, first, callable_], arm
    literal = _body(_cpp(SAMPLE, "on"), "nested")
    test = re.search(r"rng\d+_on = rt::range_here\((t\d+)\.get\(\), \{(t\d+)\.get\(\), (t\d+)\.get\(\)\}", literal)
    assert test is not None, literal
    arm = literal[test.end():literal.index("} else {", test.end())]
    assert re.findall(r"(t\d+) = Ref\{\};", arm) == [test.group(3), test.group(2), test.group(1)], arm
    constant = _cpp("def f() -> None:\n    for i in range(2, 9, 3):\n        print(i)\n", "on")
    test = re.search(r"rng\d+_on = rt::range_here\((t\d+)\.get\(\), \{Obj::small\(2\), Obj::small\(9\), Obj::small\(3\)\}", constant)
    assert test is not None, constant
    arm = constant[test.end():constant.index("} else {", test.end())]
    assert re.findall(r"(t\d+) = Ref\{\};", arm) == [test.group(1)], arm            # a constant is no temporary: the callable alone


def _codes(code: G.Code) -> Iterator[G.Code]:
    yield code
    for body in lists(code.body):
        for s in body:
            if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.MakeFunction, G.CallInlined)):
                yield from _codes(s.op.code)


def _windows(source: str) -> Iterator[tuple[tuple[G.Stmt, ...], int, frozenset[int]]]:
    """Each statement list of each function of `source` with the place of a window in it and the function's range loads."""
    module = views(lifetimes(to_l2(lower(source, "prog.py"))))

    for code in _codes(module.code):
        loads = control._range_loads(code)
        for body in lists(code.body):
            for k in range(len(body)):
                if control._counted_range(body, k, loads):
                    yield body, k, loads


def test_the_recogniser_refuses_a_window_changed_by_hand() -> None:
    found = list(_windows(SAMPLE))
    # every loop of the sample that is a call of the global `range` with positional arguments, in any code: a generator's is
    # one too, and is left out by its code's kind (Emitter.function), as the module's and a class body's are by their load
    assert sum(isinstance(b[i + 3], G.Loop) for b, i, _ in found) == sum(COUNTED.values()) + 1
    assert sum(isinstance(it := b[i + 1], G.Let) and isinstance(it.op, G.Runtime) for b, i, _ in found) == 1
    body, k, loads = found[0]
    call, it, release, loop = body[k:k + 4]
    assert isinstance(call, G.Let) and isinstance(call.op, G.Call) and isinstance(it, G.Let) and isinstance(loop, G.Loop)
    assert isinstance(call.op.func, G.Temp)

    def window(**changed: G.Stmt) -> tuple[G.Stmt, ...]:
        parts = {"call": call, "it": it, "release": release, "loop": loop} | changed
        return (*body[:k], parts["call"], parts["it"], parts["release"], parts["loop"], *body[k + 4:])

    def with_call(**fields: object) -> G.Stmt:
        return dataclasses.replace(call, op=dataclasses.replace(call.op, **fields))

    assert control._counted_range(window(), k, loads)
    assert not control._counted_range(window(), k, frozenset())                                  # the callable is no load of `range`
    assert not control._counted_range(window(call=with_call(kw=(("step", G.Const(2)),))), k, loads)
    assert not control._counted_range(window(call=with_call(moved=())), k, loads)               # the callable is released later
    assert not control._counted_range(window(call=with_call(args=())), k, loads)
    assert not control._counted_range(window(call=with_call(args=(G.Const(1),) * 4)), k, loads)
    assert not control._counted_range(window(call=with_call(method=True)), k, loads)
    assert not control._counted_range(window(it=dataclasses.replace(it, op=G.Iter(call.op.func))), k, loads)
    assert not control._counted_range(window(release=G.Release(it.t)), k, loads)
    assert not control._counted_range(window(loop=dataclasses.replace(loop, holds=())), k, loads)
    again = dataclasses.replace(loop, body=(*loop.body, G.Let(G.Temp(9999), G.ForNext(it.t))))
    assert not control._counted_range(window(loop=again), k, loads)                              # a second step of the iterator
    used = dataclasses.replace(loop, body=(*loop.body, G.Let(G.Temp(9999), G.Iter(it.t))))
    assert not control._counted_range(window(loop=used), k, loads)                               # the iterator read as an object
    assert not control._counted_range(body[k:], 0, loads)                                        # the load is in another list
    assert not control._counted_range(body, k + 1, loads) and not control._counted_range(body, len(body) - 1, loads)


def test_a_range_temporary_is_one_assigned_once_by_the_global_load() -> None:
    module = views(lifetimes(to_l2(lower(SAMPLE, "prog.py"))))
    by_name = {code.name: code for code in _codes(module.code)}
    assert len(control._range_loads(by_name["one"])) == 1 and len(control._range_loads(by_name["nested"])) >= 1
    for name in ("parameter", "local", "other_iterable"):
        assert not control._range_loads(by_name[name]), name
    assert not control._range_loads(module.code)                                                 # a name load, not a global's


_START = (
    r"^(?P<pad> *)rng(?P<n>\d+)_on = rt::range_here\((?P<f>\w+)\.get\(\), \{(?P<args>[^{}]*)\}, "
    r"rng(?P<a>\d+)_at, rng(?P<s>\d+)_step, rng(?P<l>\d+)_left\);\n"
    r"(?P=pad)if \(rng(?P<c>\d+)_on\) \{\n(?P<gone>(?:(?P=pad)    \w+ = Ref\{\};\n)+)"
    r"(?P=pad)\} else \{\n"
    r"(?P<call>(?P=pad)    (?P<r>\w+) = rt::invoke_moving\((?P<f2>\w+)\.release\(\), \{(?P<args2>[^{}]*)\}, 0x(?P<mask>[0-9a-f]+), true\);)\n"
)
_GUARD = re.compile(
    _START +
    r"(?P=pad)    (?P<it>\w+) = rt::iter\((?P<r2>\w+)\.get\(\)\);\n"
    r"(?P=pad)    (?P<r3>\w+) = Ref\{\};\n"
    r"(?P=pad)\}\n"
    r"(?:(?P=pad)bool (?:ended|broke)\d+ = false;\n)*"       # a loop with an `else`, and one a backward `break` leaves
    r"(?P=pad)for \(;; BELLA_LOOK\(\)\) \{\n"
    r"(?:(?P=pad)    frame\.line = \d+;(?: rt::detail::enclosing_line\(frame, frame\.line\);)?\n)?"
    r"(?P=pad)    \w+ = \(rng(?P<o>\d+)_on \? rt::range_step\(rng(?P<a2>\d+)_at, rng(?P<s2>\d+)_step, rng(?P<l2>\d+)_left\) : "
    r"rt::for_next\((?P<it2>\w+)\.get\(\)\)\);\n", re.M)


_HANDED = re.compile(
    _START +
    r'(?P=pad)    (?P<it>\w+) = rt::intrinsic_call\(BELLA_INTRINSIC\(\), "iter", \{(?P<r2>\w+)\.get\(\)\}\);\n'
    r"(?P=pad)    (?P<r3>\w+) = Ref\{\};\n"
    r"(?P=pad)    rng(?P<a2>\d+)_at = rng(?P<s2>\d+)_step = rng(?P<l2>\d+)_left = 0;\n"
    r"(?P=pad)\}\n"
    r"(?:(?P=pad)(?:frame\.line = .*|\w+ = Ref::share\(.*\);)\n)*"
    r"(?P=pad)\w+ = (?P<entry>\w+)\(M, std::move\((?P<it2>\w+)\)(?:, \w+\.get\(\))*, "
    r"rng(?P<o>\d+)_on, rng(?P<ha>\d+)_at, rng(?P<hs>\d+)_step, rng(?P<hl>\d+)_left\);", re.M)


def _handed_step(on: str, entry: str) -> None:
    """One direct definition per comprehension, even when called from both copies of a finally."""
    start = on.index(f"static Ref {entry}(", on.index("// the module body"))
    helper = on[start:on.index("\n}", start)]
    assert "bool rng0_on, std::int64_t rng0_at, std::int64_t rng0_step, std::int64_t rng0_left) {" in helper
    hidden = re.search(r" (\w+) = std::move\(handed\);", helper)
    assert hidden
    take = re.search(r"if \(!rng0_on\) \{\n +(?P<it>\w+) = (?:Ref::share|rt::load_fast)\((?P<arg>\w+).*\n"
                     r" +rt::delete_fast\((?P=arg), .*\n +\}\n +for \(;; BELLA_LOOK\(\)\) \{", helper)
    assert take and take["arg"] == hidden[1], helper
    step = f"(rng0_on ? rt::range_step(rng0_at, rng0_step, rng0_left) : rt::for_next({take['it']}.get()))"
    assert helper.count(step) == 1, helper


def _counters_whole(on: str, off: str) -> int:
    """How many counted loops `on` holds, each read whole (review A81: a step that reads another loop's counter, bounds
    given to the guard in another order than to the call, and a temporary not let go of each passed the counts above):
    one number in the guard, its test and its step; the guard's arguments those of the call it stands for, which is a
    line of the build without counters; what the call would have taken let go of last to first and then the callable;
    the mask naming just the temporaries; and the step, the loop's first statement, reading the iterator the other arm
    made."""
    found = 0
    entries: set[str] = set()
    handed = 0
    for m in (*_GUARD.finditer(on), *_HANDED.finditer(on)):
        if m.re is _HANDED:
            assert m["ha"] == m["hs"] == m["hl"] == m["n"], m[0]
            _handed_step(on, m["entry"])
            entries.add(m["entry"])
            handed += 1
        found += 1
        assert len({m[k] for k in ("n", "a", "s", "l", "c", "o", "a2", "s2", "l2")}) == 1, m[0]
        assert m["f"] == m["f2"] and m["r"] == m["r2"] == m["r3"] and m["it"] == m["it2"], m[0]
        args = [a.strip() for a in m["args"].split(",")]
        assert [a.replace(".get()", ".release()") for a in args] == [a.strip() for a in m["args2"].split(",")], m[0]
        temporaries = [(i, a.removesuffix(".get()")) for i, a in enumerate(args) if a.endswith(".get()")]
        assert int(m["mask"], 16) == sum(1 << i for i, _ in temporaries), m[0]
        gone = re.findall(r"(\w+) = Ref\{\};", m["gone"])
        assert gone == [t for _, t in reversed(temporaries)] + [m["f"]], m[0]
        assert m["call"].strip() in {line.strip() for line in off.split("\n")}, m["call"]
    assert found - handed + len(entries) == on.count("rt::range_step(")
    assert found == on.count("rt::range_here(") == len(re.findall(r"\bbool rng\d+_on;", on))
    return found


def test_each_counter_is_read_whole() -> None:
    cases = sorted((ROOT / "conformance" / "cases").glob("C-6-4[123]_*.py"))
    assert len(cases) == 3
    sources = [SAMPLE, RUN, *(case.read_text(encoding="utf-8") for case in cases)]
    total = sum(_counters_whole(_cpp(source, "on", typed), _cpp(source, "off", typed)) for source in sources
                for typed in ("off", "on"))
    assert total > 80, total
    three = _body(_cpp(SAMPLE, "on"), "three")                      # three temporaries and the callable: four let go of
    assert len(re.findall(r"^        \w+ = Ref\{\};$", three[:three.index("} else {")], re.M)) == 4


def test_the_switch_is_on_or_off() -> None:
    for value, expected in (("on", True), ("off", False), ("", True)):
        with _switch(value):
            assert unit.counted_on() is expected
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print(1)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                              check=False, env=dict(os.environ, BELLA_COUNTED="maybe"))
    assert done.returncode == 2 and "BELLA_COUNTED is 'maybe': it is on or off" in done.stderr


RUN = '''
class Index:
    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        print("index", self.value)
        return self.value


class Whole(int):
    pass


def rows(*args: object) -> list[object]:
    seen: list[object] = []
    if len(args) == 1:
        for i in range(args[0]):  # type: ignore[call-overload]
            seen.append(i)
    elif len(args) == 2:
        for i in range(args[0], args[1]):  # type: ignore[call-overload]
            seen.append(i)
    else:
        for i in range(args[0], args[1], args[2]):  # type: ignore[call-overload]
            seen.append(i)
    return seen


def refused(*args: object) -> str:
    try:
        return repr(rows(*args))
    except (TypeError, ValueError) as exc:
        return type(exc).__name__


def variable(n: int) -> list[int]:
    seen: list[int] = []
    for i in range(n):
        seen.append(i)
        i += 10
        seen.append(i)
    for j in range(0):
        pass
    try:
        seen.append(j)  # noqa: F821
    except UnboundLocalError:
        seen.append(-1)
    return [*seen, i]


def rebound(n: int) -> list[object]:
    global range
    seen: list[object] = []
    for i in range(n):
        range = lambda *a: ["x", "y"]  # type: ignore[assignment, misc] # noqa: E731
        for j in range(2):
            seen.append((i, j))
    del range
    for k in range(2):
        seen.append(k)
    return seen


def raised(n: int) -> str:
    try:
        for i in range(n):
            if i == 2:
                raise KeyError(i)
    except KeyError as exc:
        return f"KeyError {exc.args} at {i}"
    return "no error"


BIG = 2 ** 62
print(rows(5), rows(2, 7), rows(10, 0, -3), rows(0), rows(-3), rows(3, 3), rows(0, 10, 4), rows(0, -10, -4))
print(rows(BIG - 2, BIG), rows(BIG - 3, BIG + 1), rows(-BIG, -BIG + 2), rows(-BIG - 2, -BIG + 1), rows(-BIG + 1, -BIG - 2, -1))
print(rows(BIG - 1, -BIG, -BIG), rows(-BIG, BIG - 1, BIG - 1), rows(-BIG, BIG - 1, 2 ** 61), rows(2 ** 70, 2 ** 70 + 2))
print(rows(True), rows(False, 3), rows(Whole(2)), rows(Index(2)), rows(Index(1), Index(3), Index(1)))
print(refused(1.0), refused("3"), refused(0, 5, 0), refused(None), refused(0, 5, Index(0)))
print(variable(3), raised(5), raised(2))
print(rebound(2))
print(sum(len(rows(n)) for n in range(40)))
'''


def test_a_program_built_with_counters_and_without_prints_the_same() -> None:
    if not _HAVE_CXX:
        return
    import pipeline.build as B
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(RUN, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True).stdout
        with _switch("on"):
            counted = B.build(prog, "prog.py", keep=Path(tmp, "counted.cpp"))
        with _switch("off"):
            plain = B.build(prog, "prog.py", keep=Path(tmp, "plain.cpp"))
        # nine loops over range in the four functions; the last of `rebound` is a loop region in a typed build, whose boxed
        # loop stays as it was (test_a_loop_region_keeps_its_boxed_loop), so eight are counted here and nine in a boxed build
        assert Path(tmp, "counted.cpp").read_text(encoding="utf-8").count("rt::range_here(") == (8 if unit.typed_paths() else 9)
        assert "rt::range_here(" not in Path(tmp, "plain.cpp").read_text(encoding="utf-8")
        assert counted != plain and counted.exists() and plain.exists()
        for exe in (counted, plain):
            assert subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout == ref


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
