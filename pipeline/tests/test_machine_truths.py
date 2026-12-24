"""A truth that only branches read, held in a machine bool (`_truths` in pipeline/backend/cpp.py; phase 2.5; C-2-07).

A condition's operands are asked for their truth (`Truth`), negated (`Not`), copied where one decides an `and` or `or`
(`Copy`) and tested (`If`). A temporary that is assigned by those three operations alone and read by nothing but a test, a
`Truth`, a `Not`, such a copy and its release holds True or False and nothing else reads it, so the emitter writes it as a
C++ `bool`: `rt::truth_here` asks what `rt::truth_ref` asked, and no bool object is held, shared or let go of. Held here:

* which temporaries are written that way: a condition's in an `if`, a `while`, a conditional expression, a comprehension's
  filter, the module and a class body; the truth a value's `and`, `or` and `not` ask; and which are not: a generator's, one a
  program keeps (`x = not y`), one a loop region's or a typed body's label stands in;
* how it is written: a truth's variable is declared with its region's temporaries, assigned before it is read, and stands
  only where a bool can; an ordering whose answer is such a truth answers it in place (`rt::order_here`) wherever the truth
  goes next;
* the analysis by itself, on statements written by hand that the L2 checker passes: a truth that is stored, returned,
  raised, called, given to a call, unpacked or copied into an object's temporary is an object, and so is the copy of an
  object; and against a second walk of every code of the cases, written apart from it;
* an ordering's two ways: the same operation on the same operands into the same truth, the same releases in the same order;
* its name: one of the emitter's own, which no local of a program's can have (review A80);
* the switch, and a program built both ways beside CPython.

Run under pytest or directly: python3 -m pipeline.tests.test_machine_truths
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

from pipeline.l4 import control, layout, unit
from pipeline.l1.frontend import lower
from pipeline.l2 import grammar as G
from pipeline.l2 import wf as wf2
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.lower import to_l2
from pipeline.l2.views import lists, views

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None

SAMPLE = '''
from collections.abc import Iterator


def condition(a: object, b: object, c: object) -> int:
    if a and not b or c:
        return 1
    return 0


def loop(a: object, b: object) -> int:
    turns = 0
    while a and not b:
        turns += 1
        if turns > 2 or not a:
            break
    return turns


def chosen(a: object, b: object) -> object:
    return 1 if a or b else 2


def filtered(xs: list[object], a: object) -> list[object]:
    return [x for x in xs if x and not a]


def value(a: object, b: object) -> object:
    return a and b


def kept(a: object) -> bool:
    negated = not a
    return negated


def ordered(i: int, j: int, k: float) -> int:
    if i < j and j != 7 or k >= 0.5:
        return 1
    return 0


def region(n: int, a: object) -> int:
    hits = 0
    if a or n:
        hits += 1
    for i in range(n):
        hits += i
    if not a and hits:
        hits += 100
    return hits


def generator(a: object, b: object) -> Iterator[int]:
    if a and not b:
        yield 1
    while a or b:
        yield 2
        break


class Body:
    if len("ab") and not len(""):
        found = 1


if len("ab") and not len(""):
    FOUND = 1
'''
# each unit of the sample that asks truths in its own code, every one a machine bool (`value` asks one and gives an object,
# `kept` asks one and keeps the `not` of it; the filter of `filtered` is its comprehension's code)
ALL_BOOLS = ("condition", "loop", "chosen", "value", "kept", "ordered", "region", "Body")


@contextmanager
def _switch(value: str, name: str = "BELLA_TRUTHS") -> Iterator[None]:
    saved = os.environ.get(name)
    try:
        os.environ[name] = value
        yield
    finally:
        if saved is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = saved


@contextmanager
def _as_the_harness_builds() -> Iterator[None]:
    """The tests' own switches put aside (the oracle is off under the tests, and a test here may have left the typed
    paths off): a build inside is the harness's, with the oracle's types and the typed paths."""
    saved = {name: os.environ.pop(name, None) for name in ("BELLA_ORACLE", "BELLA_TYPED")}
    try:
        yield
    finally:
        for name, value in saved.items():
            os.environ.pop(name, None)
            if value is not None:
                os.environ[name] = value


def _cpp(source: str, switch: str, typed: str = "off") -> str:
    from pipeline.build import to_cpp
    with _switch(switch), _switch(typed, "BELLA_TYPED"):
        return to_cpp(source, "prog.py", "m_prog")


def _body(text: str, name: str) -> str:
    """The emitted code of `name` (a function by its qualified name, or a class body), up to the next unit's: a function
    with a typed body is its entry and, under a comment of its own, the body the entry and the direct calls enter."""
    marks = [at for marker in (f"// function {name}  (", f"// the body of class {name}  (", f"// generator {name}  (")
             if (at := text.find(marker)) >= 0]
    assert len(marks) == 1, (name, marks)
    end = text.find("\n// ", marks[0] + 1)
    while end > 0 and (not text.startswith(("\n// function ", "\n// generator ", "\n// the "), end)
                       or text.startswith(f"\n// the body of {name}: ", end)):
        end = text.find("\n// ", end + 1)
    return text[marks[0]:end if end > 0 else len(text)]


def test_which_truths_are_machine_bools() -> None:
    on, off = _cpp(SAMPLE, "on"), _cpp(SAMPLE, "off")
    assert "rt::truth_here(" not in off and not re.search(r"\bbool truth\d", off)
    for name in ALL_BOOLS:
        body = _body(on, name)
        assert "rt::truth_ref(" not in body and "rt::test(" not in body, (name, body)
        assert re.search(r"\bbool truth\d", body), (name, body)
    # a comprehension's filter is in its own code, and the module's body is one too: no truth is an object but a generator's
    assert "rt::truth_ref(" not in on.replace(_body(on, "generator"), "") and "rt::test(" not in on.replace(_body(on, "generator"), "")
    # a generator's temporaries are the generator's slots: as without the step
    assert _body(on, "generator") == _body(off, "generator") and "rt::truth_ref(" in _body(on, "generator")
    # the bool a program keeps is the object, made from the machine bool that was asked
    assert re.search(r"t\d+ = Ref::steal\(rt::boolean\(!truth\d+\)\);", _body(on, "kept"))
    # and the operand an `and` gives is the operand: one truth asked, its copy shared
    assert _body(on, "value").count("rt::truth_here(") == 1 and "Ref::share(" in _body(on, "value")


_ALLOWED = (re.compile(r"^bool truth\d+(, truth\d+)*;$"),                                    # declared, no initialiser
            re.compile(r"^truth\d+ = (!?truth\d+|true|false|rt::truth_here\((?!.*\btruth\d).+\)|!rt::is_true_obj\((?!.*\btruth\d).+\));$"),
            re.compile(r"^(\} else )?if \(truth\d+\) \{$"),                                  # tested
            re.compile(r"^if \(!?rt::order_here<rt::CmpOp::\w+>\((?!.*\btruth\d.*\btruth\d).+, truth\d+\)\) \{$"),   # answered by an ordering
            re.compile(r"^if \(!?rt::in_here<(true|false)>\((?!.*\btruth\d.*\btruth\d).+, truth\d+\)\) \{$"),    # by two strs' membership
            re.compile(r"^truth\d+ = !?rt::is_here\((?!.*\btruth\d).+\);$"),                 # by an identity
            re.compile(r"^t\d+ = Ref::steal\(rt::boolean\(!?truth\d+\)\);$"),                # made into the object a program keeps
            # by the comparison that ends a stretch of doubles in machine locals (pipeline/l3/doubles.py): two machine doubles,
            # each a temporary of the stretch or a constant, compared as CPython compares two floats
            re.compile(r"^truth\d+ = (f_dt\d+|-?0x[0-9a-f.]+p[+-]\d+) (==|!=|<|<=|>|>=) (f_dt\d+|-?0x[0-9a-f.]+p[+-]\d+);$"))


def _cases() -> list[str]:
    """The four cases of a condition's truths (C-2-04 to C-2-07)."""
    found = [p.read_text(encoding="utf-8") for n in (4, 5, 6, 7) for p in sorted((ROOT / "conformance/cases").glob(f"C-2-0{n}_*.py"))]
    assert len(found) == 4
    return found


_LITERAL = re.compile(r'"(?:[^"\\]|\\.)*"')


def _truth_lines(text: str) -> Iterator[str]:
    """The lines that name a truth's variable in their code: a str literal (a program's own name, kept as written in its
    code object's names) and a comment are no code."""
    for line in text.splitlines():
        if re.search(r"\btruth\d+\b", _LITERAL.sub('""', line).split("//")[0]):
            yield line.strip()


def test_a_truth_stands_only_where_a_bool_can() -> None:
    sources = [SAMPLE, NAMES, ORDERS, *_cases()]
    sources += [p.read_text(encoding="utf-8") for p in sorted((ROOT / "pipeline/examples").glob("*.py"))]
    seen = 0
    for source in sources:
        for typed in ("off", "on"):
            for line in _truth_lines(_cpp(source, "on", typed)):
                seen += 1
                assert any(form.match(line) for form in _ALLOWED), line
    assert seen > 500


NAMES = '''
def parameter(c2: object, truth2: object, t2: object) -> int:
    if c2 and truth2 or not t2:
        return 1
    return 0


def local(a: object) -> int:
    c3 = truth3 = a
    found = 0
    try:
        if c3 or not truth3:
            found = 1
    finally:
        if not c3 and truth3:
            found += 2
    return found


def captured(truth4: object, c4: object) -> int:
    def inner() -> int:
        if truth4 and not c4:
            return 1
        return 0
    return inner()
'''


def test_a_truths_variable_is_no_name_of_the_programs() -> None:
    """Review A80: a truth's variable is one of the emitter's own names (`truth<slot>`, in `_COMPILER_NAME`), so a
    program's local of that name is escaped (`pytruth2`) and one called `c2` is written as it is."""
    assert unit.cpp_name("truth2") == "pytruth2" and unit.cpp_name("c2") == "c2" and unit.cpp_name("truth") == "truth"
    for typed in ("off", "on"):
        on, off = _cpp(NAMES, "on", typed), _cpp(NAMES, "off", typed)
        for text in (on, off):
            assert "Ref pytruth2;" in text and "Ref c2;" in text and "Ref pytruth3;" in text and "Ref c3;" in text
            assert not re.search(r"\bRef truth\d", text) and not re.search(r"\btruth\d+\.get\(\)", text)
        for line in _truth_lines(on):
            assert any(form.match(line) for form in _ALLOWED), line
        assert len(list(_truth_lines(on))) > 10 and not list(_truth_lines(off))


def _codes(code: G.Code) -> Iterator[G.Code]:
    yield code
    for body in lists(code.body):
        for s in body:
            if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.MakeFunction, G.CallInlined)):
                yield from _codes(s.op.code)


def _stands(code: G.Code) -> tuple[dict[int, set[str]], list[tuple[int, int]]]:
    """How each temporary stands in a code, by a walk written apart from the analysis: "made" where a `Truth` or a `Not`
    assigns it, "copy" where a copy of a temporary does, "asked" as the operand of a `Truth` or a `Not`, "copied" as such a
    copy's source, "tested" as an `If`'s test, "released", and "object" anywhere else: an `IfEnd`'s temporary, a loop's
    holds, a handler's type, an operand or a result of any other operation, any other statement. With the copies, each as
    (the copy, its source)."""
    stands: dict[int, set[str]] = {}
    copies: list[tuple[int, int]] = []

    def note(x: object, how: str) -> None:
        if isinstance(x, G.Temp):
            stands.setdefault(x.n, set()).add(how)
        elif isinstance(x, tuple):
            for y in x:
                note(y, how)
        elif dataclasses.is_dataclass(x) and not isinstance(x, (type, G.Code)):
            for f in dataclasses.fields(x):
                note(getattr(x, f.name), how)

    def walk(body: tuple[G.Stmt, ...]) -> None:
        for s in body:
            if isinstance(s, G.Let) and isinstance(s.op, (G.Truth, G.Not)):
                note(s.t, "made")
                note(s.op.a, "asked")
            elif isinstance(s, G.Let) and isinstance(s.op, G.Copy) and isinstance(s.op.a, G.Temp):
                note(s.t, "copy")
                note(s.op.a, "copied")
                copies.append((s.t.n, s.op.a.n))
            elif isinstance(s, G.Release):
                note(s.t, "released")
            elif isinstance(s, G.If):
                note(s.test, "tested")
                walk(s.body)
                walk(s.orelse)
            elif isinstance(s, G.IfEnd):
                note(s.t, "object")
                walk(s.body)
                walk(s.orelse)
            elif isinstance(s, G.Loop):
                note(s.holds, "object")
                walk(s.body)
                walk(s.orelse)
            elif isinstance(s, G.Try):
                for part in (s.body, s.orelse, s.finalbody):
                    walk(part)
                for h in s.handlers:
                    walk(h.match)
                    walk(h.body)
                    note(h.type, "object")
            else:
                note(s, "object")

    walk(code.body)
    return stands, copies


def test_every_use_of_a_truth_is_a_bools() -> None:
    """The analysis against a second walk, for every code of the samples and of the four cases: the temporaries it names
    are those that are assigned by `Truth`, `Not` or a copy alone and stand nowhere as an object, less each copy whose
    source is an object and each source copied into an object; none in a generator."""
    named = made_objects = 0
    for source in (SAMPLE, NAMES, ORDERS, *_cases()):
        module = views(lifetimes(to_l2(lower(source, "prog.py"))))
        for code in _codes(module.code):
            with _switch("on"):
                truths = layout._truths(code, set())
            if code.kind == "generator":
                assert not truths
                continue
            stands, copies = _stands(code)
            expected = {n for n, how in stands.items() if how & {"made", "copy"} and "object" not in how}
            while gone := ({c for c, a in copies if c in expected and a not in expected}
                           | {a for c, a in copies if a in expected and c not in expected}):
                expected -= gone
            assert truths == expected, (code.qualname, sorted(truths ^ expected))
            named += len(truths)
            made_objects += sum(1 for n, how in stands.items() if "made" in how and n not in truths)
            for n in truths:                          # and each stands only where a bool can
                assert stands[n] <= {"made", "copy", "asked", "copied", "tested", "released"}, (code.qualname, n, stands[n])
    assert named > 1000 and made_objects > 20, (named, made_objects)


def _function(body: tuple[G.Stmt, ...], kind: str = "function") -> G.Code:
    """A function's code with statements written by hand, which the L2 checker passes with its lifetimes."""
    module = views(lifetimes(to_l2(lower("def f() -> None:\n    pass\n", "prog.py"))))
    code = dataclasses.replace(next(c for c in _codes(module.code) if c.name == "f"), body=body, kind=kind)
    checker = wf2._Checker(True)
    checker.code(code)
    assert not checker.errors, (checker.errors, body)
    return code


def test_the_analysis_by_itself() -> None:
    t = [G.Temp(n) for n in range(10)]
    x = G.NameRef("global", "x")
    made = G.Let(t[1], G.Builtin("print"))
    asked = (made, G.Let(t[2], G.Truth(t[1])), G.Release(t[1]))
    end = (G.Return(G.Const(None)),)

    def truths(*body: G.Stmt, barriers: frozenset[int] = frozenset(), kind: str = "function") -> frozenset[int]:
        return layout._truths(_function(body if isinstance(body[-1], (G.Return, G.Raise)) else body + end, kind), set(barriers))

    with _switch("on"):
        # asked and tested: a truth
        assert truths(*asked, G.If(t[2], (), ())) == {2}
        # asked, negated, the `not` tested: both
        negated = (*asked, G.Let(t[3], G.Not(t[2])), G.Release(t[2]))
        assert truths(*negated, G.If(t[3], (), ())) == {2, 3}
        # the `not` stored: the truth is one, the `not` an object
        assert truths(*negated, G.Store(x, t[3])) == {2}
        # the truth itself stored, returned, raised, an item, called, given to a call, an operand, unpacked: an object
        uses: tuple[tuple[G.Stmt, ...], ...] = (
            (G.Store(x, t[2]),), (G.Return(t[2]),), (G.Raise(t[2]),),
            (G.Let(t[4], G.BuildTuple((t[2],))), G.Release(t[2]), G.Release(t[4])),
            (G.Let(t[4], G.Call(t[2], ())), G.Release(t[2]), G.Release(t[4])),
            (G.Let(t[4], G.Builtin("print")), G.Let(t[5], G.Call(t[4], (t[2],))), G.Release(t[2]), G.Release(t[4]), G.Release(t[5])),
            (G.Let(t[4], G.Binary("+", t[2], t[2])), G.Release(t[2]), G.Release(t[4])),
            (G.Unpack((t[5], t[4]), t[2]), G.Release(t[5]), G.Release(t[4])))
        for use in uses:
            assert truths(*asked, *use) == frozenset(), use
        # an `and`'s first operand decides it: its truth is asked again, and copied where it is the answer
        decided = (*asked, G.Let(t[3], G.Truth(t[2])),
                   G.If(t[3], (G.Release(t[2]), G.Let(t[4], G.Truth(G.Const(True)))), (G.Let(t[4], G.Copy(t[2])), G.Release(t[2]))))
        assert truths(*decided, G.If(t[4], (), ())) == {2, 3, 4}
        # the answer stored: the copy is an object, so is its source; what asked the source's truth is still one
        assert truths(*decided, G.Store(x, t[4])) == {3}
        # through two copies: all of them, or none
        twice = (*decided, G.Let(t[5], G.Copy(t[4])), G.Release(t[4]), G.Let(t[6], G.Copy(t[5])), G.Release(t[5]))
        assert truths(*twice, G.If(t[6], (), ())) == {2, 3, 4, 5, 6}
        assert truths(*twice, G.Store(x, t[6])) == {3}
        # the copy of an object is an object, and what was asked of it stays a truth
        mixed = (made, G.Let(t[2], G.Truth(t[1])),
                 G.If(t[2], (G.Let(t[3], G.Copy(t[1])), G.Release(t[1])), (G.Release(t[1]), G.Let(t[3], G.Truth(G.Const(False))))),
                 G.Let(t[4], G.Truth(t[3])), G.Release(t[3]), G.If(t[4], (), ()))
        assert truths(*mixed) == {2, 4}
        # a temporary assigned once as a truth and once as an object
        both = (made, G.Let(t[2], G.Truth(t[1])), G.Release(t[2]), G.Let(t[2], G.Copy(t[1])), G.Release(t[2]), G.Release(t[1]))
        assert truths(*both) == frozenset()
        # a loop that holds it, a handler whose type it is, an end marker: an object
        assert truths(*asked, G.Loop((G.EndLoop(),), (t[2],))) == frozenset()
        assert truths(G.Try((), (G.Handler(asked, t[2], None, ()),), (), ())) == frozenset()
        assert truths(*asked, G.IfEnd(t[2], (), (G.Release(t[2]),))) == frozenset()
        # a label of the boxed body inside its span (between the statement that asks and the one that tests): an object
        spanned = (*asked, G.If(t[2], (), ()))
        assert truths(*spanned, barriers=frozenset({3})) == frozenset() and truths(*spanned, barriers=frozenset({2})) == frozenset()
        assert truths(*spanned, barriers=frozenset({1})) == {2} and truths(*spanned, barriers=frozenset({4})) == {2}
        # asked and tested inside one statement of the body: no label of the body is inside
        inside = (G.Let(t[8], G.Builtin("print")), G.Let(t[9], G.Truth(t[8])), G.Release(t[8]), G.If(t[9], spanned, ()))
        assert truths(*inside, barriers=frozenset({0, 1, 2, 3})) == {2} and truths(*inside, barriers=frozenset({4})) == {2, 9}
        # a generator's are its slots
        assert truths(*spanned, kind="generator") == frozenset()
    with _switch("off"):
        assert truths(*spanned) == frozenset()


ORDERS = '''
def f(a: int) -> int:
    return a


def owned(a: int, b: int) -> int:
    if f(a) < f(b) and not f(b) > f(a) or f(a) == f(b):
        return 1
    return 0


def mixed(a: int, b: float) -> int:
    while not f(a) >= b and a != f(a) + 1:
        return 1
    return 2 if a <= f(a) or not b < a else 3
'''
_ORDER = re.compile(r"^( *)if \((!?)rt::order_here<rt::CmpOp::(\w+)>\((.+), (truth\d+)\)\) \{$")
_RELEASE = re.compile(r"^t\d+ = Ref\{\};$")


def _orderings(text: str) -> Iterator[tuple[str, list[str], list[str]]]:
    """Each ordering answered in place: the truth it answers, the statements where the plain way answered (the operands'
    releases), and those where it did not. Checked here: the other way is the same operation on the same operands, its
    answer asked for its truth once, into the same bool, and let go of."""
    lines = text.splitlines()
    for at, line in enumerate(lines):
        found = _ORDER.match(line)
        if found is None:
            continue
        indent, only_other, op, operands, truth = found.groups()
        close = next(k for k in range(at + 1, len(lines)) if lines[k] == indent + "}")
        block = [x.strip() for x in lines[at + 1:close]]
        assert all(x.startswith(indent + "    ") or x == indent + "} else {" for x in lines[at + 1:close]), lines[at:close + 1]
        if only_other:
            plain, other = [], block
        else:
            split = block.index("} else {")
            plain, other = block[:split], block[split + 1:]
        made = re.match(rf"^(t\d+) = rt::order<rt::CmpOp::{op}>\({re.escape(operands)}\);$", other[0])
        assert made is not None, (line, other)
        answer = made.group(1)
        assert other[-2:] == [f"{truth} = rt::truth_here({answer}.get());", f"{answer} = Ref{{}};"], (line, other)
        assert f"{answer} = Ref{{}};" not in other[1:-2] and f"{answer}.get()" not in operands, (line, other)
        yield truth, plain, other[1:-2]


def test_an_orderings_two_ways_do_the_same() -> None:
    """Review A80: where the plain way answers, the operands are let go of as the other way lets go of them, in its order;
    where there is nothing to let go of, the plain way has no statement at all."""
    owned = list(_orderings(_body(_cpp(ORDERS, "on"), "owned")))
    assert len(owned) == 3 and all(len(plain) == 2 for _, plain, _ in owned), owned      # both operands a call's result
    seen = 0
    for source in (SAMPLE, NAMES, ORDERS, *_cases()):
        for typed in ("off", "on"):
            for _, plain, other in _orderings(_cpp(source, "on", typed)):
                seen += 1
                assert plain == other and all(_RELEASE.match(x) for x in plain), (plain, other)
    assert seen > 100, seen


def test_an_ordering_answers_its_truth_in_place() -> None:
    on = _body(_cpp(SAMPLE, "on"), "ordered")
    # `i < j and j != 7 or k >= 0.5`: three orderings, each answered into a bool where the operands are plain numbers
    assert on.count("rt::order_here<") == 3 and len(re.findall(r"rt::order_here<rt::CmpOp::\w+>\([^;]*, truth\d+\)", on)) == 3
    assert "taken" not in on and "rt::test(" not in on
    # the comparison itself stands once more for other operands, with its truth asked there
    assert on.count("rt::order<") == 3 and on.count("rt::truth_here(") == 3
    off = _body(_cpp(SAMPLE, "off"), "ordered")
    assert "rt::order_here<" not in off or "taken" in off        # without the step only an `if`'s own comparison branches at once
    module = views(lifetimes(to_l2(lower(SAMPLE, "prog.py"))))
    code = next(c for c in _codes(module.code) if c.name == "ordered")
    with _switch("on"):
        truths = layout._truths(code, set())
    windows = [(body, k) for body in lists(code.body) for k in range(len(body)) if control._branch_on_order(body, k, truths)]
    assert len(windows) == 3
    for body, k in windows:
        n = control._branch_on_order(body, k, truths)
        assert isinstance(body[k + n - 1], G.Release) and not isinstance(body[k + n - 1], G.If)
        assert control._branch_on_order(body, k) in (0, n + 1)       # with no truths named: the window with its `if`, or none


def test_a_loop_region_and_a_typed_body_keep_their_labels() -> None:
    """With the typed paths the function `region` has a loop region: the conditions before and after it are bools, declared
    before the region's code (a goto may cross a bool that has no initialiser, and none crosses these)."""
    typed = _body(_cpp(SAMPLE, "on", "on"), "region")
    assert len(re.findall(r"^after_\d+:;$", typed, re.M)) == 1 and "goto " in typed
    assert typed.index("bool truth") < typed.index("goto ")
    assert "rt::truth_ref(" not in typed and "rt::test(" not in typed
    assert not re.search(r"\bbool truth\d+ = ", _cpp(SAMPLE, "on", "on"))


def test_the_switch_is_on_or_off() -> None:
    for value, expected in (("on", True), ("off", False), ("", True)):
        with _switch(value):
            assert layout.truths_on() is expected
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print(1)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                              check=False, env=dict(os.environ, BELLA_TRUTHS="maybe"))
    assert done.returncode == 2 and "BELLA_TRUTHS is 'maybe': it is on or off" in done.stderr
    # every key of a build holds the switch when it is off (the lowered units', the preludes', the link's and the note of a
    # program's binary: `_ways`), and nothing when it is on, so a build with it on has the keys it had
    import pipeline.build as B
    names = dict(B.SWITCH_NAMES)
    assert names["BELLA_TRUTHS"] is layout.truths_on and dict(B.SWITCHES)[layout.truths_on] == b"no machine truths"
    with _switch("on"):
        on_ways, on_note = B._ways(), B._pointer(Path("prog.py"), "exact", settings=B._switches())
    with _switch("off"):
        off_ways, off_note = B._ways(), B._pointer(Path("prog.py"), "exact", settings=B._switches())
    assert b"no machine truths" not in on_ways and off_ways == [*on_ways, b"no machine truths"] and on_note != off_note


RUN = '''
class Probe:
    def __init__(self, name: str, answer: object) -> None:
        self.name = name
        self.answer = answer

    def __bool__(self) -> bool:
        print("asked", self.name)
        if isinstance(self.answer, bool):
            return self.answer
        raise LookupError(self.name)

    def __del__(self) -> None:
        print("gone", self.name)


def shapes(a: object, b: object, c: object) -> list[object]:
    found: list[object] = []
    if a and b or not c:
        found.append("if")
    turns = 0
    while (a or b) and not (b and c):
        turns += 1
        if turns == 2 or not a:
            break
    found.append(turns)
    found.append("yes" if not a or b and c else "no")
    found.append([n for n in (0, 1, 2) if n and a or n == 0 and not b])
    found.append(not a)
    found.append((a and b) is b)
    found.append(type(a or b).__name__)
    return found


class Reply:
    def __init__(self, name: str, answer: object) -> None:
        self.name = name
        self.answer = answer

    def __bool__(self) -> bool:
        print("asked the reply of", self.name)
        if isinstance(self.answer, bool):
            return self.answer
        raise LookupError(self.name)

    def __del__(self) -> None:
        print("gone the reply of", self.name)


class Side:
    def __init__(self, name: str, answer: object) -> None:
        self.name = name
        self.answer = answer

    def __lt__(self, other: object) -> Reply:
        print("compare", self.name)
        return Reply(self.name, self.answer)

    def __del__(self) -> None:
        print("gone", self.name)


def compared(answer: object, c2: object, truth2: object) -> str:
    c3 = truth3 = "none"
    if not (Side("left", answer) < Side("right", True)) or c2 and not truth2:
        c3 = "first"
    while Side("l", True) < Side("r", True) and (Side("m", answer) < Side("r", True) or truth2):
        truth3 = "second"
        break
    return c3 + " " + truth3


def collatz(n: int, limit: int) -> int:
    steps = 0
    while n != 1 and steps < limit or steps == 0 and n > 1:
        if n % 2 == 0 and not n % 3 == 1:
            n //= 2
        elif n % 2 or n > limit:
            n = 3 * n + 1
        else:
            n //= 2
        steps += 1
    if not steps or n == 1 and steps > 3:
        return -steps
    return steps


class Count(int):
    pass


def around(n: int, low: object, high: object) -> int:
    hits = 0
    if not low or high and n:
        hits += 100
    for i in range(n):
        if i % 2 == 0:
            hits += i
        else:
            hits += 7
    if (low or high) and not (low and high):
        hits += 1000
    for i in range(n):
        hits += i + 1
    if not (low or high) or hits and not low:
        hits = -hits
    return hits


def descending(n: int) -> int:
    if n < 2:
        return n
    return descending(n - 1) + descending(n - 2)


for bits in range(8):
    print(shapes(bits & 1, [] if bits & 2 else [0], "" if bits & 4 else "x"))
for answer in (True, False, None):
    for c2 in (0, 1):
        for truth2 in ("", "x"):
            try:
                print(compared(answer, c2, truth2))
            except LookupError as error:
                print("error", error.args)
print([collatz(n, limit) for n, limit in ((27, 1000), (1, 5), (2**64 + 1, 50), (2**62 - 1, 500), (6, 3), (2**61 + 3, 2**70))])
for bound in (6, 0, True, False, Count(5), Count(0)):
    print([around(bound, low, high) for low in (0, "x") for high in (None, 2**70)])
    try:
        print(around(bound, Probe("low", True), Probe("high", None)))
    except LookupError as error:
        print("error", error.args)
print([descending(n) for n in (12, 1, 0, -3, True, False, Count(9), Count(1))])
for answers in ((True, False, True), (False, True, False), (True, None, True), (None, True, True), (False, False, None)):
    try:
        print(shapes(*(Probe("abc"[at], answer) for at, answer in enumerate(answers))))
    except LookupError as error:
        print("error", error.args)
print(shapes(2**70, 0.0, float("nan")), shapes(1e300, -0.0, None), shapes((), {}, NotImplemented.__class__))
'''


def test_a_program_built_with_machine_truths_and_without_prints_the_same() -> None:
    """Built as the harness builds (the oracle's types and the typed paths: `around` has two loop regions and `descending`
    a typed body, each entered with an int and, by a bool and an int's subclass, left for the boxed statements; `collatz`
    has ints past the machine word in its conditions), with the truths and without: what is printed, what is written to
    stderr and the exit status are CPython's. (No compiler, no run: the module's other tests are on the emitted text.)"""
    if not _HAVE_CXX:
        return
    import pipeline.build as B
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(RUN, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False)
        assert ref.returncode == 0 and not ref.stderr and ref.stdout.count("\n") > 100, ref
        with _as_the_harness_builds(), _switch("on"):
            bools = B.build(prog, "prog.py", keep=Path(tmp, "bools.cpp"))
        with _as_the_harness_builds(), _switch("off"):
            objects = B.build(prog, "prog.py", keep=Path(tmp, "objects.cpp"))
        on, off = Path(tmp, "bools.cpp").read_text(encoding="utf-8"), Path(tmp, "objects.cpp").read_text(encoding="utf-8")
        assert "rt::truth_here(" not in off and not list(_truth_lines(off))
        for name in ("shapes", "compared", "collatz", "around", "descending"):
            body = _body(on, name)
            assert "rt::truth_here(" in body and "rt::truth_ref(" not in body and "rt::test(" not in body, name
            for line in _truth_lines(body):
                assert any(form.match(line) for form in _ALLOWED), line
        # the typed paths are there, with the labels where the boxed statements take over, in both builds
        for text in (on, off):
            around, descending = _body(text, "around"), _body(text, "descending")
            assert around.count("// loop region of around") == 2 and "// typed body of descending" in descending
            assert len(re.findall(r"^boxed_\d+:;$", around, re.M)) == 2 and len(re.findall(r"^after_\d+:;$", around, re.M)) == 2
            assert re.search(r"^boxed_0:;$", descending, re.M)
        assert "Ref c2" in _body(on, "compared") and "Ref pytruth2" in _body(on, "compared")
        assert bools != objects and bools.exists() and objects.exists()
        for exe in (bools, objects):
            ran = subprocess.run([str(exe)], capture_output=True, text=True, check=False)
            assert (ran.returncode, ran.stdout, ran.stderr) == (ref.returncode, ref.stdout, ref.stderr), exe


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
