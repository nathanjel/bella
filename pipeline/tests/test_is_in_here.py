"""`is` and `is not` answered where they stand, and two strs' `in` and `not in` asked before the protocol (phase 2.5; C-6-44).

An identity test is IS_OP: the two words compared, nothing asked of either object. The emitter wrote it as
`rt::compare(rt::CmpOp::Is, a, b)`, a call that looks at the native stack and answers with the bool object, whose truth the
condition then asked; it now writes `rt::is_here(a, b)`, into the machine bool of a condition (`_truths`) or into the bool
object a program keeps. A membership test whose answer only decides a branch asks `rt::in_here` first, which answers for two
exact strs (PyUnicode_Contains: nothing of the program's runs) and leaves every other pair to the statements as written.
Held here:

* the emitted text with the step is the text without it, rewritten: each identity's comparison, truth and release become
  one assignment of the same operands, with the operands' releases where they were; each membership window, unwrapped, is
  the statements that stood there (the cases of a condition's truths and of this step, the examples, with the typed paths
  and without, with machine truths and without);
* no identity goes through `rt::compare` in any of them, and a generator's and a truths-off build's conditions have the
  same operands in the same order;
* the switch, and a program built both ways beside CPython.

Run under pytest or directly: python3 -m pipeline.tests.test_is_in_here
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

from pipeline.l4 import control
from pipeline.tests.test_machine_truths import _as_the_harness_builds, _body, _switch

ROOT = Path(__file__).resolve().parents[2]
_HAVE_CXX = shutil.which("g++") is not None

SAMPLE = '''
from collections.abc import Iterator


def make() -> object:
    return None


def condition(x: object, y: object) -> int:
    if x is None:
        return 1
    if x is not y and y is not None:
        return 2
    if make() is None or make() is not make():
        return 3
    while x is y:
        return 4
    return 5 if x is not None else 6


def value(x: object, y: object) -> list[object]:
    first = x is y
    return [first, x is not y, not x is y, x is y is None, [type(item).__name__ for item in (x, y) if item is not None]]


def texts(needle: str, hay: str, other: object) -> int:
    count = 0
    if needle in hay:
        count += 1
    if needle not in hay and hay not in "abc":
        count += 2
    for ch in hay:
        if ch in "aeiou":
            count += 4
    if make() in [make()]:
        count += 8
    kept = needle in hay
    return count + (16 if kept else 0) + (32 if other in (None, hay) else 0)


def stream(items: list[object], hay: str) -> Iterator[bool]:
    for item in items:
        if item is None:
            yield True
        elif item is not items[0]:
            yield item is items[-1]
        if "a" in hay:
            yield False


class Body:
    marker: object = None
    if marker is None:
        chosen = "none"
    found = "a" in "abc"
'''


def _cpp(source: str, is_in: str, truths: str = "on", typed: str = "off") -> str:
    from pipeline.build import to_cpp
    with _switch(is_in, "BELLA_IS_IN"), _switch(truths), _switch(typed, "BELLA_TYPED"):
        return to_cpp(source, "prog.py", "m_prog")


def _sources() -> list[str]:
    found = [p.read_text(encoding="utf-8") for n in (4, 5, 6, 7) for p in sorted((ROOT / "conformance/cases").glob(f"C-2-0{n}_*.py"))]
    found += [p.read_text(encoding="utf-8") for p in sorted((ROOT / "conformance/cases").glob("C-6-44_*.py"))]
    assert len(found) == 5
    return [SAMPLE, *found, *(p.read_text(encoding="utf-8") for p in sorted((ROOT / "pipeline/examples").glob("*.py")))]


_COMPARE = re.compile(r"^( *)(t\d+) = rt::compare\(rt::CmpOp::(Is|IsNot), (.+)\);$")
_RELEASE = re.compile(r"^ *(t\d+ = Ref\{\};|rt::release_held\(t\d+\);)$")
# the emitter's numbered names of its own (`Emitter.aux`): a window without machine bools takes a number, so the names
# after it in its unit are numbered one on; compared without their numbers
_AUX = re.compile(r"\b(taken|after|ended|fin|raised|broke|rng|e|h|u)\d+(?=\b|_)")


def _unnumbered(text: str) -> str:
    return _AUX.sub(r"\1", text)


def _identities_rewritten(text: str) -> tuple[str, int, int, int]:
    """The text of a build without the step, with each identity written as the step writes it: the comparison, the
    operands' releases, the truth and the comparison's release as one assignment and the releases (a machine bool); the
    same with the test that follows as a `bool taken` (no machine bool: a generator, or the truths off); and any other
    identity as the bool object. Returns the text and how many of each."""
    lines = text.split("\n")
    out: list[str] = []
    bools = tests = values = 0
    k = 0
    while k < len(lines):
        m = _COMPARE.match(lines[k])
        if not m:
            out.append(lines[k])
            k += 1
            continue
        indent, temp, op, operands = m.groups()
        same = ("!" if op == "IsNot" else "") + f"rt::is_here({operands})"
        j = k + 1
        while j < len(lines) and _RELEASE.match(lines[j]) and not lines[j].strip().startswith(f"{temp} = "):
            j += 1
        truth = re.match(rf"^{indent}(truth\d+) = rt::truth_here\({temp}\.get\(\)\);$", lines[j]) if j < len(lines) else None
        kept = re.match(rf"^{indent}(t\d+) = rt::truth_ref\({temp}\.get\(\)\);$", lines[j]) if j < len(lines) else None
        gone = j + 1 < len(lines) and lines[j + 1] == f"{indent}{temp} = Ref{{}};"
        if truth and gone:
            out += [f"{indent}{truth[1]} = {same};", *lines[k + 1:j]]
            bools += 1
            k = j + 2
        elif kept and gone and j + 2 < len(lines) and lines[j + 2] == f"{indent}if (rt::test({kept[1]})) {{":
            out += [f"{indent}bool taken;", f"{indent}taken = {same};", *lines[k + 1:j], f"{indent}if (taken) {{"]
            tests += 1
            k = j + 3
        else:
            out.append(f"{indent}{temp} = Ref::steal(rt::boolean({same}));")
            values += 1
            k += 1
    return "\n".join(out), bools, tests, values


_IN = re.compile(r"^( *)if \((!?)rt::in_here<(true|false)>\((.+), (truth\d+|taken\d+)\)\) \{$")
_ASKED = re.compile(r"^(t\d+) = rt::compare\(rt::CmpOp::(In|NotIn), (.+)\);$")


def _memberships_unwrapped(text: str) -> tuple[str, int]:
    """The text of a build with the step, with each membership window taken away: what is left is the statements of the
    arm that asks the protocol, where they stood. Each window is read whole on the way (review A84: a window with its
    operands exchanged, the other operator's helper, another truth's variable or a release dropped where the strs answer
    passed a reading of the arm alone): the helper asks what the arm's comparison asks, the same operator of the same
    operands in their order, into the truth the arm assigns; where it answers, the operands' releases are the arm's, in
    their order (none where its test is written negated); and a `bool taken` is declared before the window and read by
    the `if` after it."""
    lines = text.split("\n")
    out: list[str] = []
    seen = 0
    k = 0
    while k < len(lines):
        m = _IN.match(lines[k])
        if not m:
            out.append(lines[k])
            k += 1
            continue
        indent, negated, negate, operands, answer = m.groups()
        seen += 1
        if answer.startswith("taken"):           # declared on the line before, tested on the line after the window
            assert out and out[-1] == f"{indent}bool {answer};", lines[k - 1]
            out.pop()
        k += 1
        fast: list[str] = []
        if not negated:                          # the releases where the strs answered, then the other arm
            while lines[k] != f"{indent}}} else {{":
                assert _RELEASE.match(lines[k]), lines[k]
                fast.append(lines[k].strip())
                k += 1
            k += 1
        arm: list[str] = []
        while lines[k] != f"{indent}}}":
            assert lines[k].startswith(indent + "    "), lines[k]
            arm.append(lines[k][4:])
            k += 1
        k += 1
        said = [line.strip() for line in arm]
        asked = _ASKED.match(said[0])
        assert asked and asked[3] == operands and (asked[2] == "NotIn") == (negate == "true"), (m[0], said[0])
        temp = asked[1]
        j = 1
        while _RELEASE.match(said[j]) and not said[j].startswith(f"{temp} = "):
            j += 1
        assert fast == said[1:j] and (not negated or not fast), (m[0], fast, said[1:j])
        if answer.startswith("truth"):
            assert said[j:] == [f"{answer} = rt::truth_here({temp}.get());", f"{temp} = Ref{{}};"], (m[0], said[j:])
        else:
            kept = re.match(rf"^(t\d+) = rt::truth_ref\({temp}\.get\(\)\);$", said[j])
            assert kept and said[j + 1:] == [f"{temp} = Ref{{}};", f"{answer} = rt::test({kept[1]});"], (m[0], said[j:])
            assert lines[k] == f"{indent}if ({answer}) {{", (m[0], lines[k])
            arm[-1] = f"{indent}if (rt::test({kept[1]})) {{"
            k += 1
        out += arm
    return "\n".join(out), seen


_DECLARED = re.compile(r"^( *)bool (taken\d+);$")


def _flags_read_where_set(text: str) -> int:
    """Each `bool takenN` is assigned by the statement after its declaration (an identity) or by both arms of the window
    after it (a membership, an ordering), and the next `if` of a flag at its depth reads that one: said of the text
    before its numbers are taken away."""
    lines = text.split("\n")
    seen = 0
    for k, line in enumerate(lines):
        m = _DECLARED.match(line)
        if not m:
            continue
        indent, name = m.groups()
        after = lines[k + 1]
        assert after.startswith(f"{indent}{name} = ") or after.endswith(f", {name})) {{"), (line, after)
        j = k + 1
        while not re.match(rf"^{indent}if \(taken\d+\) \{{$", lines[j]):
            assert not _DECLARED.match(lines[j]) or not lines[j].startswith(f"{indent}bool "), (line, lines[j])
            j += 1
        assert lines[j] == f"{indent}if ({name}) {{", (line, lines[j])
        assert sum(1 for other in lines[k + 1:j] if re.match(rf"^ *{name} = ", other)) == 1, line     # the identity, or the arm that asks
        seen += 1
    return seen


def test_the_text_with_the_step_is_the_text_without_it_rewritten() -> None:
    bools = tests = values = windows = flags = 0
    for source in _sources():
        for truths in ("on", "off"):
            for typed in ("off", "on"):
                on, off = _cpp(source, "on", truths, typed), _cpp(source, "off", truths, typed)
                assert "rt::is_here(" not in off and "rt::in_here<" not in off
                assert "rt::compare(rt::CmpOp::Is" not in on
                want, b, t, v = _identities_rewritten(off)
                got, w = _memberships_unwrapped(on)
                flags += _flags_read_where_set(on)
                assert _unnumbered(got) == _unnumbered(want), (truths, typed, _first_difference(got, want))
                bools, tests, values, windows = bools + b, tests + t, values + v, windows + w
    assert bools > 100 and tests > 80 and values > 30 and windows > 60 and flags > tests, (bools, tests, values, windows, flags)


def _first_difference(got: str, want: str) -> tuple[str, str]:
    for a, b in zip(_unnumbered(got).split("\n"), _unnumbered(want).split("\n"), strict=False):
        if a != b:
            return a, b
    return "", ""


def test_which_tests_are_answered_in_place() -> None:
    text = _cpp(SAMPLE, "on")
    condition, value, texts, stream, body = (_body(text, name) for name in ("condition", "value", "texts", "stream", "Body"))
    # every condition's identity is the machine bool's own assignment, a temporary operand let go of after it
    assert len(re.findall(r"^ *truth\d+ = !?rt::is_here\(", condition, re.M)) == 7 and "rt::truth_here(" not in condition
    assert re.search(r"truth\d+ = rt::is_here\((t\d+)\.get\(\), rt::None\(\)\);\n *\1 = Ref\{\};", condition)
    # a value is the bool object; a chain's and a filter's condition a machine bool
    assert len(re.findall(r"Ref::steal\(rt::boolean\(!?rt::is_here\(", value)) >= 2
    # two strs' membership as a condition asks rt::in_here; as a value, and beside a truth that is no machine bool, it does not
    assert len(re.findall(r"if \(!?rt::in_here<false>\(", texts)) == 4 and len(re.findall(r"if \(!?rt::in_here<true>\(", texts)) == 2
    assert len(re.findall(r"rt::compare\(rt::CmpOp::(In|NotIn), ", texts)) == 7     # each window's other arm, and the value
    # the windows whole: two locals (nothing to let go of, so the helper's test is negated and the arm is the statements
    # as they were), `not in` with the other template argument, and two temporaries let go of in both arms, last made first
    assert re.search(r"\n( *)if \(!rt::in_here<false>\(needle\.get\(\), hay\.get\(\), (truth\d+)\)\) \{\n"
                     r"\1    (t\d+) = rt::compare\(rt::CmpOp::In, needle\.get\(\), hay\.get\(\)\);\n"
                     r"\1    \2 = rt::truth_here\(\3\.get\(\)\);\n\1    \3 = Ref\{\};\n\1\}\n\1if \(\2\) \{\n", texts)
    assert re.search(r"\n( *)if \(!rt::in_here<true>\(needle\.get\(\), hay\.get\(\), (truth\d+)\)\) \{\n"
                     r"\1    (t\d+) = rt::compare\(rt::CmpOp::NotIn, needle\.get\(\), hay\.get\(\)\);\n"
                     r"\1    \2 = rt::truth_here\(\3\.get\(\)\);\n\1    \3 = Ref\{\};\n\1\}\n", texts)
    assert re.search(r"\n( *)if \(rt::in_here<false>\((t\d+)\.get\(\), (t\d+)\.get\(\), (truth\d+)\)\) \{\n"
                     r"\1    \3 = Ref\{\};\n\1    \2 = Ref\{\};\n\1\} else \{\n"
                     r"\1    (t\d+) = rt::compare\(rt::CmpOp::In, \2\.get\(\), \3\.get\(\)\);\n"
                     r"\1    \3 = Ref\{\};\n\1    \2 = Ref\{\};\n"
                     r"\1    \4 = rt::truth_here\(\5\.get\(\)\);\n\1    \5 = Ref\{\};\n\1\}\n\1if \(\4\) \{\n", texts)
    # a generator's conditions have no machine bool: the identity is a `bool taken`, the membership asks into one
    assert len(re.findall(r"^ *taken\d+ = !?rt::is_here\(", stream, re.M)) == 2 and not re.search(r"\btruth\d", stream)
    assert len(re.findall(r"rt::in_here<false>\(.+, taken\d+\)", stream)) == 1
    assert re.search(r"\n( *)bool (taken\d+);\n\1\2 = !rt::is_here\((t\d+)\.get\(\), (t\d+)\.get\(\)\);\n"
                     r"\1\4 = Ref\{\};\n\1\3 = Ref\{\};\n\1if \(\2\) \{\n", stream)
    assert re.search(r"\n( *)bool (taken\d+);\n\1if \(rt::in_here<false>\((K_\d+), (t\d+)\.get\(\), \2\)\) \{\n"
                     r"\1    \4 = Ref\{\};\n\1\} else \{\n"
                     r"\1    (t\d+) = rt::compare\(rt::CmpOp::In, \3, \4\.get\(\)\);\n\1    \4 = Ref\{\};\n"
                     r"\1    (t\d+) = rt::truth_ref\(\5\.get\(\)\);\n\1    \5 = Ref\{\};\n"
                     r"\1    \2 = rt::test\(\6\);\n\1\}\n\1if \(\2\) \{\n", stream)
    assert "rt::is_here(" in body and "rt::in_here<false>(" not in body               # the class body keeps `found`
    off = _cpp(SAMPLE, "off")
    assert "rt::is_here(" not in off and "rt::in_here<" not in off and off.count("rt::compare(rt::CmpOp::Is") == 17


def test_the_switch_is_on_or_off() -> None:
    for setting, expected in (("on", True), ("off", False), ("", True)):
        with _switch(setting, "BELLA_IS_IN"):
            assert control.is_in_on() is expected
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print(1)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                              check=False, env=dict(os.environ, BELLA_IS_IN="maybe"))
    assert done.returncode == 2 and "BELLA_IS_IN is 'maybe': it is on or off" in done.stderr
    import pipeline.build as B
    names = dict(B.SWITCH_NAMES)
    assert names["BELLA_IS_IN"] is control.is_in_on and dict(B.SWITCHES)[control.is_in_on] == b"no is and in here"
    with _switch("on", "BELLA_IS_IN"):
        on_ways, on_note = B._ways(), B._pointer(Path("prog.py"), "exact", settings=B._switches())
    with _switch("off", "BELLA_IS_IN"):
        off_ways, off_note = B._ways(), B._pointer(Path("prog.py"), "exact", settings=B._switches())
    assert b"no is and in here" not in on_ways and off_ways == [*on_ways, b"no is and in here"] and on_note != off_note


RUN = SAMPLE + '''

class Loud:
    def __init__(self, name: str) -> None:
        self.name = name

    def __eq__(self, other: object) -> bool:
        print("asked", self.name)
        return True

    def __bool__(self) -> bool:
        print("truth", self.name)
        return False

    def __hash__(self) -> int:
        return 1

    def __del__(self) -> None:
        print("gone", self.name)


class Shout(str):
    def __contains__(self, item: object) -> bool:
        print("contains", item)
        return item == "never there"


class Refuses(str):
    def __contains__(self, item: object) -> bool:
        print("refuses", item)
        raise LookupError(item)


class Plain(str):
    __slots__ = ()


def branches(needle: object, hay: object) -> str:
    out = ""
    try:
        if needle in hay:   # type: ignore[operator]
            out += "in "
        if needle not in hay:   # type: ignore[operator]
            out += "not-in "
        while needle in hay:   # type: ignore[operator]
            out += "while "
            break
        out += "yes" if needle in hay and not needle not in hay else "no"   # type: ignore[operator]
    except (TypeError, LookupError) as e:
        out += type(e).__name__
    return out


def fresh(name: str) -> Loud:
    print("made", name)
    return Loud(name)


def deaths(kept: object) -> list[object]:
    out: list[object] = []
    if fresh("left") is None:
        out.append("never")
    if kept is not fresh("right"):
        out.append("differs")
    if fresh("a") is fresh("b"):
        out.append("never")
    out.append(fresh("c") is not fresh("d") is not None)
    while fresh("turn") is None:
        out.append("never")
    return out


def counted(n: int, marker: object, hay: str) -> int:
    total = 0
    for i in range(n):
        if i % 2 == 0:
            total += i
        else:
            total += 7
    if marker is None:
        total += 1000
    for i in range(n):
        total += i + 1
    if marker is not None and "a" in hay:
        total += 5
    return total


WORDS = ["", "a", "b", "ab", "abc", "\\u0105", "a\\u0105b", "\\U0001f600", "a\\U0001f600", "\\ud800", "\\ud800\\udc00", "\\U00010000", "x" * 40 + "y"]
marker = Loud("marker")
for x in (None, marker, NotImplemented, True, 0):
    for y in (None, marker, False):
        print(condition(x, y), value(x, y))
print(deaths(marker))
print([counted(n, m, hay) for n in (0, 1, 6, True) for m in (None, marker) for hay in ("abc", "xyz")])
for hay in WORDS:
    print("".join("1" if needle in hay else "0" for needle in WORDS), "".join("1" if needle not in hay else "0" for needle in WORDS))
print([texts(needle, hay, other) for needle in ("a", "q", "") for hay in ("abc", "queue", "") for other in (None, "abc", marker)])
print("b" in Shout("abc"), "b" not in Shout("abc"), Shout("b") in "abc")
for box in ("abc", Shout("abc"), Refuses("abc"), Plain("abc"), ["b"], {"b": 1}, 5):
    for probe in ("b", "never there", Shout("b"), Plain("q"), 1, None):
        print(type(box).__name__, type(probe).__name__, branches(probe, box))
for needle in (1, None, b"a", marker):
    try:
        print(needle in "abc")   # type: ignore[operator]
    except TypeError:
        print("refused", type(needle).__name__)
print(list(stream([None, marker, 1, None], "abc")), Body.chosen, Body.found)
del needle
del marker
print("end")
'''


def test_a_program_built_with_the_step_and_without_prints_the_same() -> None:
    """Built as the harness builds (the oracle's types and the typed paths: `counted` has two loop regions beside its
    identity and membership tests), with the step and without, and with the step and no machine truths: what is printed,
    what is written to stderr and the exit status are CPython's, run twice (the program prints no address and lets go of
    its marker itself: review A84). `branches` asks each membership in a condition of a str, of subclasses that answer,
    fail and only inherit, and of containers that are no str, with needles that are and are not strs. That the helper
    answers at all for two strs is not in what a program prints: the emitted text holds its call, and the step's
    measurement its effect. (No compiler, no run: the module's other tests are on the emitted text.)"""
    if not _HAVE_CXX:
        return
    import pipeline.build as B
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(RUN, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False)
        again = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=False)
        assert ref.returncode == 0 and not ref.stderr and ref.stdout.count("\n") > 100 and ref.stdout == again.stdout, ref
        assert ref.stdout.endswith("gone marker\nend\n") and "contains b" in ref.stdout and "refuses b" in ref.stdout
        with _as_the_harness_builds(), _switch("on", "BELLA_IS_IN"):
            here = B.build(prog, "prog.py", keep=Path(tmp, "here.cpp"))
        with _as_the_harness_builds(), _switch("off", "BELLA_IS_IN"):
            called = B.build(prog, "prog.py", keep=Path(tmp, "called.cpp"))
        with _as_the_harness_builds(), _switch("on", "BELLA_IS_IN"), _switch("off"):
            flagged = B.build(prog, "prog.py", keep=Path(tmp, "flagged.cpp"))
        assert "bool taken" in _body(Path(tmp, "flagged.cpp").read_text(encoding="utf-8"), "branches")
        on, off = Path(tmp, "here.cpp").read_text(encoding="utf-8"), Path(tmp, "called.cpp").read_text(encoding="utf-8")
        assert "rt::is_here(" in on and "rt::in_here<" in on and "rt::compare(rt::CmpOp::Is" not in on
        assert "rt::is_here(" not in off and "rt::in_here<" not in off
        for text in (on, off):
            assert _body(text, "counted").count("// loop region of counted") == 2
        assert len({here, called, flagged}) == 3 and here.exists() and called.exists() and flagged.exists()
        for exe in (here, called, flagged):
            ran = subprocess.run([str(exe)], capture_output=True, text=True, check=False)
            assert (ran.returncode, ran.stdout, ran.stderr) == (ref.returncode, ref.stdout, ref.stderr), exe


def _tests() -> Iterator[tuple[str, object]]:
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            yield name, test


if __name__ == "__main__":
    for _, run in _tests():
        run()   # type: ignore[operator]
    print("ok")
