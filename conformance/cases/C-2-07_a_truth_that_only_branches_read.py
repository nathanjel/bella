# clause: C-2-07
# spec: section 2
# status: P1
# source: Python/bytecodes.c (TO_BOOL and its forms, UNARY_NOT, POP_JUMP_IF_TRUE, POP_JUMP_IF_FALSE, COPY), Python/codegen.c
#         (codegen_jump_if, codegen_boolop), Objects/object.c (PyObject_IsTrue)
"""A truth that only branches read: the truth of each operand of `and`, `or` and `not` in a condition, and the truth an `and`
or `or` that is a value asks of the operand that decides it. Shapes of two to six operands under every truth of each,
wherever a condition stands; what a truth asks of an object (`__bool__`, then `__len__`, and their errors); when an operand
that was asked dies; an error in the middle of a condition, which leaves every branch untaken; a comparison as an operand
of `and`, `or` and `not`, of numbers, of strs and of objects whose answer is the program's; and the bools a program keeps
(`not x`, the operand an `and` gives) beside the ones it only branches on."""
from collections.abc import Callable, Generator, Iterator

ASKED: list[str] = []


class Probe:
    def __init__(self, name: str, answer: bool) -> None:
        self.name = name
        self.answer = answer

    def __bool__(self) -> bool:
        ASKED.append(self.name)
        return self.answer


def probes(bits: int, count: int = 4) -> list[Probe]:
    return [Probe("abcdef"[i], bool(bits >> i & 1)) for i in range(count)]


def truths(bits: int, count: int = 4) -> str:
    """The truth of each operand in the operands' order: of a first."""
    return "".join("FT"[bits >> i & 1] for i in range(count))


def row(shape: str, bits: int, taken: bool, count: int = 4) -> str:
    asked = "".join(ASKED)
    ASKED.clear()
    return f"{shape} {truths(bits, count)}: asks {asked or '-'} -> {'taken' if taken else 'skipped'}"


# ---- thirteen shapes as the condition of an `if`, in a function's locals, under every truth of four operands
def by_if() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        taken = False
        if a and b:
            taken = True
        rows.append(row("a and b", bits, taken))
        taken = False
        if a or b:
            taken = True
        rows.append(row("a or b", bits, taken))
        taken = False
        if not a:
            taken = True
        rows.append(row("not a", bits, taken))
        taken = False
        if not not a:
            taken = True
        rows.append(row("not not a", bits, taken))
        taken = False
        if a and b or c:
            taken = True
        rows.append(row("a and b or c", bits, taken))
        taken = False
        if a or b and c:
            taken = True
        rows.append(row("a or b and c", bits, taken))
        taken = False
        if (a or b) and (c or d):
            taken = True
        rows.append(row("(a or b) and (c or d)", bits, taken))
        taken = False
        if (a and b) or (c and d):
            taken = True
        rows.append(row("(a and b) or (c and d)", bits, taken))
        taken = False
        if not (a and b) or not c:
            taken = True
        rows.append(row("not (a and b) or not c", bits, taken))
        taken = False
        if a and not b and c or d:
            taken = True
        rows.append(row("a and not b and c or d", bits, taken))
        taken = False
        if a or b or c or d:
            taken = True
        rows.append(row("a or b or c or d", bits, taken))
        taken = False
        if a and b and c and d:
            taken = True
        rows.append(row("a and b and c and d", bits, taken))
        taken = False
        if not (a or not (b and c)):
            taken = True
        rows.append(row("not (a or not (b and c))", bits, taken))
    return rows


IF_ROWS = by_if()
for text in IF_ROWS:
    print(text)

# ---- three of them wherever else a condition stands: the same operands asked, the same branch
MIXED = ("(a or b) and (c or d)", "a and not b and c or d", "not (a or not (b and c))")
EXPECTED = [text for text in IF_ROWS if text.startswith(MIXED)]


def report(where: str, rows: list[str], expected: list[str] = EXPECTED) -> None:
    if rows == expected:
        print(f"{where}: as the if statement's, {len(rows)} rows")
    else:
        print(f"{where}: differs")
        for text in rows:
            if text not in expected:
                print("  " + text)


def by_while() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        taken = False
        while (a or b) and (c or d):
            taken = True
            break
        rows.append(row(MIXED[0], bits, taken))
        taken = False
        while a and not b and c or d:
            taken = True
            break
        rows.append(row(MIXED[1], bits, taken))
        taken = False
        while not (a or not (b and c)):
            taken = True
            break
        rows.append(row(MIXED[2], bits, taken))
    return rows


def by_conditional_expression() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        taken = True if (a or b) and (c or d) else False
        rows.append(row(MIXED[0], bits, taken))
        taken = True if a and not b and c or d else False
        rows.append(row(MIXED[1], bits, taken))
        taken = True if not (a or not (b and c)) else False
        rows.append(row(MIXED[2], bits, taken))
    return rows


def by_filter() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        rows.append(row(MIXED[0], bits, bool([1 for _ in (0,) if (a or b) and (c or d)])))
        rows.append(row(MIXED[1], bits, bool({1 for _ in (0,) if a and not b and c or d})))
        rows.append(row(MIXED[2], bits, bool({at: 1 for at in (0,) if not (a or not (b and c))})))
    return rows


def by_two_filters() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        rows.append(row(MIXED[0], bits, bool([1 for _ in (0,) if a or b if c or d])))
    return rows


def by_lambda() -> list[str]:
    shapes: tuple[Callable[[Probe, Probe, Probe, Probe], bool], ...] = (
        lambda a, b, c, d: True if (a or b) and (c or d) else False,
        lambda a, b, c, d: True if a and not b and c or d else False,
        lambda a, b, c, d: True if not (a or not (b and c)) else False)
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        for name, shape in zip(MIXED, shapes, strict=True):
            rows.append(row(name, bits, shape(a, b, c, d)))
    return rows


def generated() -> Iterator[str]:
    for bits in range(16):
        a, b, c, d = probes(bits)
        taken = False
        if (a or b) and (c or d):
            taken = True
        yield row(MIXED[0], bits, taken)
        taken = False
        if a and not b and c or d:
            taken = True
        yield row(MIXED[1], bits, taken)
        taken = False
        while not (a or not (b and c)):
            taken = True
            break
        yield row(MIXED[2], bits, taken)


class Holder:
    def __init__(self, bits: int) -> None:
        self.a, self.b, self.c, self.d = probes(bits)

    def rows(self, bits: int) -> list[str]:
        found: list[str] = []
        taken = False
        if (self.a or self.b) and (self.c or self.d):
            taken = True
        found.append(row(MIXED[0], bits, taken))
        taken = False
        if self.a and not self.b and self.c or self.d:
            taken = True
        found.append(row(MIXED[1], bits, taken))
        taken = False
        if not (self.a or not (self.b and self.c)):
            taken = True
        found.append(row(MIXED[2], bits, taken))
        return found


def by_method() -> list[str]:
    return [text for bits in range(16) for text in Holder(bits).rows(bits)]


def closure_rows(bits: int) -> list[str]:
    a, b, c, d = probes(bits)
    rows: list[str] = []

    def inner() -> None:
        taken = False
        if (a or b) and (c or d):
            taken = True
        rows.append(row(MIXED[0], bits, taken))
        taken = False
        if a and not b and c or d:
            taken = True
        rows.append(row(MIXED[1], bits, taken))
        taken = False
        if not (a or not (b and c)):
            taken = True
        rows.append(row(MIXED[2], bits, taken))
    inner()
    return rows


def by_closure() -> list[str]:
    return [text for bits in range(16) for text in closure_rows(bits)]


def by_assert() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        try:
            assert (a or b) and (c or d)
            taken = True
        except AssertionError:
            taken = False
        rows.append(row(MIXED[0], bits, taken))
        try:
            assert a and not b and c or d, "never shown"
            taken = True
        except AssertionError:
            taken = False
        rows.append(row(MIXED[1], bits, taken))
        try:
            assert not (a or not (b and c))
            taken = True
        except AssertionError:
            taken = False
        rows.append(row(MIXED[2], bits, taken))
    return rows


def by_guard() -> list[str]:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        match bits:
            case _ if (a or b) and (c or d):
                taken = True
            case _:
                taken = False
        rows.append(row(MIXED[0], bits, taken))
        match bits:
            case _ if a and not b and c or d:
                taken = True
            case _:
                taken = False
        rows.append(row(MIXED[1], bits, taken))
        match bits:
            case _ if not (a or not (b and c)):
                taken = True
            case _:
                taken = False
        rows.append(row(MIXED[2], bits, taken))
    return rows


report("while", by_while())
report("conditional expression", by_conditional_expression())
report("comprehension filters", by_filter())
report("two filters of one comprehension", by_two_filters(), [text for text in IF_ROWS if text.startswith(MIXED[0])])
report("lambda", by_lambda())
report("generator", list(generated()))
report("method", by_method())
report("closure", by_closure())
report("assert", by_assert())
report("match guard", by_guard())

MODULE_ROWS: list[str] = []
for module_bits in range(16):
    ma, mb, mc, md = probes(module_bits)
    module_taken = False
    if (ma or mb) and (mc or md):
        module_taken = True
    MODULE_ROWS.append(row(MIXED[0], module_bits, module_taken))
    module_taken = False
    if ma and not mb and mc or md:
        module_taken = True
    MODULE_ROWS.append(row(MIXED[1], module_bits, module_taken))
    module_taken = False
    while not (ma or not (mb and mc)):
        module_taken = True
        break
    MODULE_ROWS.append(row(MIXED[2], module_bits, module_taken))
report("module", MODULE_ROWS)


class Body:
    rows: list[str] = []
    for bits in range(16):
        a, b, c, d = probes(bits)
        taken = False
        if (a or b) and (c or d):
            taken = True
        rows.append(row(MIXED[0], bits, taken))
        taken = False
        if a and not b and c or d:
            taken = True
        rows.append(row(MIXED[1], bits, taken))
        taken = False
        if not (a or not (b and c)):
            taken = True
        rows.append(row(MIXED[2], bits, taken))


report("class body", Body.rows)


# ---- six operands, nested five deep, under all 64 truths: the branch, and the operands asked in their order
def deep() -> None:
    cells: list[str] = []
    for bits in range(64):
        a, b, c, d, e, f = probes(bits, 6)
        taken = "skipped"
        if (a and (b or not (c and (d or not (e and not f))))) or (not a and (f or (e and not (d or (c and not b))))):
            taken = "taken"
        cells.append(f"{truths(bits, 6)} {''.join(ASKED)} {taken}")
        ASKED.clear()
    for at in range(0, 64, 4):
        print("six operands:", "; ".join(cells[at:at + 4]))


deep()


# ---- what a truth asks of an object
class Length:
    def __init__(self, length: int) -> None:
        self.length = length

    def __len__(self) -> int:
        ASKED.append("len")
        return self.length


class Both:
    def __bool__(self) -> bool:
        ASKED.append("bool")
        return False

    def __len__(self) -> int:
        ASKED.append("len")
        return 1


class Neither:
    pass


class NoBool:
    __bool__ = None

    def __len__(self) -> int:
        ASKED.append("len")
        return 1


class IntBool:
    def __bool__(self) -> int:
        ASKED.append("bool")
        return 1


class Raises:
    def __bool__(self) -> bool:
        ASKED.append("bool")
        raise KeyError("truth")


class LengthRaises:
    def __len__(self) -> int:
        ASKED.append("len")
        raise LookupError("length")


SUBJECTS: list[tuple[str, object]] = [
    ("None", None), ("True", True), ("False", False), ("0", 0), ("7", 7), ("2**70", 2**70), ("0.0", 0.0), ("-0.0", -0.0),
    ("5e-324", 5e-324), ("nan", float("nan")), ("0j", 0j), ("''", ""), ("'a'", "a"), ("b''", b""), ("()", ()), ("(0,)", (0,)),
    ("[]", []), ("[[]]", [[]]), ("{}", {}), ("{0: 0}", {0: 0}), ("set()", set()), ("frozenset({0})", frozenset({0})),
    ("range(0)", range(0)), ("range(1)", range(1)), ("Ellipsis", ...), ("NotImplemented", NotImplemented),
    ("Length(0)", Length(0)), ("Length(3)", Length(3)), ("Length(-1)", Length(-1)), ("Length(2**70)", Length(2**70)),
    ("Both()", Both()), ("Neither()", Neither()), ("NoBool()", NoBool()), ("IntBool()", IntBool()), ("Raises()", Raises()),
    ("LengthRaises()", LengthRaises()), ("a class", Neither), ("a function", deep)]


def asked_of(name: str, subject: object) -> None:
    answers: list[str] = []

    def answer(test: str, outcome: str) -> None:
        answers.append(f"{test}: {outcome} [{' '.join(ASKED) or '-'}]")
        ASKED.clear()

    try:
        if subject:
            answer("if x", "taken")
        else:
            answer("if x", "skipped")
    except Exception as error:
        answer("if x", type(error).__name__)
    try:
        if not subject:
            answer("if not x", "taken")
        else:
            answer("if not x", "skipped")
    except Exception as error:
        answer("if not x", type(error).__name__)
    try:
        while subject and subject:
            answer("while x and x", "taken")
            break
        else:
            answer("while x and x", "skipped")
    except Exception as error:
        answer("while x and x", type(error).__name__)
    try:
        chosen = "taken" if subject or not subject else "skipped"
        answer("x or not x", chosen)
    except Exception as error:
        answer("x or not x", type(error).__name__)
    print(f"{name}: {', '.join(answers)}")


for subject_name, subject_value in SUBJECTS:
    asked_of(subject_name, subject_value)


# ---- when an operand that was asked dies: before the next operand is made, and before the branch runs
class Mortal:
    def __init__(self, name: str, answer: bool) -> None:
        print(f"  {name} made")
        self.name = name
        self.answer = answer

    def __bool__(self) -> bool:
        print(f"  {self.name} asked")
        return self.answer

    def __del__(self) -> None:
        print(f"  {self.name} dies")


def deaths() -> None:
    print("one operand:")
    if Mortal("a", True):
        print("  taken")
    print("and, the first false:")
    if Mortal("a", False) and Mortal("b", True):
        print("  taken")
    else:
        print("  skipped")
    print("and, both true:")
    if Mortal("a", True) and Mortal("b", True):
        print("  taken")
    print("or with not:")
    if not Mortal("a", True) or Mortal("b", False) or not Mortal("c", False):
        print("  taken")
    print("while:")
    while Mortal("a", True) and not Mortal("b", True):
        print("  never")
    print("conditional expression:")
    print("  " + ("taken" if Mortal("a", False) or Mortal("b", True) else "skipped"))
    print("a value kept:")
    kept = Mortal("a", False) or Mortal("b", False)
    print("  kept", kept.name)
    kept = Mortal("c", True) and Mortal("d", True)
    print("  kept", kept.name)
    if kept:
        print("  taken")
    del kept
    print("a value tested and dropped:")
    if (Mortal("a", False) or Mortal("b", True)) and not (Mortal("c", True) and Mortal("d", False)):
        print("  taken")
    print("done")


deaths()


# ---- an error in the middle of a condition: no branch is taken, and the operands asked before it have died
class Fails:
    def __init__(self, name: str) -> None:
        print(f"  {name} made")
        self.name = name

    def __bool__(self) -> bool:
        print(f"  {self.name} asked")
        raise OverflowError(self.name)


def errors() -> None:
    try:
        if Mortal("a", True) and Fails("b") and Mortal("c", True):
            print("  taken")
        else:
            print("  skipped")
    except OverflowError as error:
        print("  if:", type(error).__name__, error.args)
    try:
        while Mortal("a", False) or not Fails("b") or Mortal("c", True):
            print("  taken")
            break
        else:
            print("  skipped")
    except OverflowError as error:
        print("  while:", type(error).__name__, error.args)
    try:
        print("  " + ("taken" if not (Mortal("a", True) and Fails("b")) else "skipped"))
    except OverflowError as error:
        print("  conditional expression:", type(error).__name__, error.args)
    try:
        value = Mortal("a", False) or Fails("b") or Mortal("c", True)
        print("  value", value.name)
    except OverflowError as error:
        print("  value:", type(error).__name__, error.args)
    try:
        print("  " + str([1 for _ in (0,) if Mortal("a", True) and not Fails("b")]))
    except OverflowError as error:
        print("  filter:", type(error).__name__, error.args)


print("errors:")
errors()


# ---- a comparison as an operand of `and`, `or` and `not`: numbers of every kind, each against each
NUMBERS: list[int | float] = [0, 1, -1, 2**53, 2**53 + 1, 2**62, 2**63, -(2**62) - 1, True, False, 0.0, -0.0, 0.5,
                              float(2**53), 2.0**62, 1e300, 5e-324, float("inf"), float("-inf"), float("nan")]


def ordered_operands() -> None:
    for a in NUMBERS:
        text = ""
        for b in NUMBERS:
            code = 0
            if a < b and not a >= b:
                code |= 1
            if a <= b or a > b:
                code |= 2
            if not a < b and not a > b and a == b:
                code |= 4
            if a != b and (a < b or a > b):
                code |= 8
            if not (a <= b and b <= a) or not a != b:
                code |= 16
            while a >= b and not (a > b or a < b):
                code |= 32
                break
            text += f"{code:02x}"
        print(text)


ordered_operands()

THINGS: list[object] = ["", "a", "b", "ab", "a" * 2, 0, 1, 1.0, 2**70, None, (), ("a",), b"a", [1]]


def equal_operands() -> None:
    for a in THINGS:
        text = ""
        for b in THINGS:
            code = 0
            if a == b and not a != b:
                code |= 1
            if a != b or not a == b:
                code |= 2
            if not (a == b or a != b):
                code |= 4
            text += str(code)
        print(text)


equal_operands()


# ---- and objects whose comparison and whose answer are the program's: the operands are let go of before the answer's
# truth is asked, the truth is asked once, and an error from either leaves every branch untaken
class Answer:
    def __init__(self, name: str, truth: object) -> None:
        self.name = name
        self.truth = truth

    def __bool__(self) -> bool:
        print(f"  ask the answer of {self.name}")
        if isinstance(self.truth, bool):
            return self.truth
        raise ValueError(self.name)

    def __del__(self) -> None:
        print(f"  the answer of {self.name} dies")


class Side:
    def __init__(self, name: str, mode: object) -> None:
        self.name = name
        self.mode = mode

    def __lt__(self, other: object) -> Answer:
        print(f"  compare {self.name}")
        if self.mode is None:
            raise LookupError(self.name)
        return Answer(self.name, self.mode)

    def __del__(self) -> None:
        print(f"  {self.name} dies")


def compared(mode: object, then: bool) -> None:
    try:
        if not (Side("left", mode) < Side("right", True)) or Mortal("extra", then):
            print("  taken")
        else:
            print("  skipped")
    except (ValueError, LookupError) as error:
        print("  " + type(error).__name__, error.args)
    try:
        while Side("first", True) < Side("other", True) and Side("second", mode) < Side("other", True):
            print("  taken")
            break
        else:
            print("  skipped")
    except (ValueError, LookupError) as error:
        print("  " + type(error).__name__, error.args)


for answer_mode in (True, False, 0, None):
    for then_truth in (True, False):
        print(f"compared, {answer_mode}, {then_truth}:")
        compared(answer_mode, then_truth)


# ---- the bools a program keeps: `not`'s answer is True or False itself, an `and` or `or` gives its operand
def kept_values() -> None:
    a, b = Probe("a", True), Probe("b", False)
    negated = not a
    print("not a:", negated is False, type(negated).__name__)
    twice = not not b
    print("not not b:", twice is False)
    print("a and b is b:", (a and b) is b, "a or b is a:", (a or b) is a, "b and a is b:", (b and a) is b)
    mixed = not (a and b) or a
    print("not (a and b) or a:", mixed is True)
    chosen = (b or a) and (a or b)
    print("(b or a) and (a or b) is a:", chosen is a, "asked", "".join(ASKED))
    ASKED.clear()
    print("(a and b) or a is a:", ((a and b) or a) is a, "(b and a) and a is b:", ((b and a) and a) is b,
          "(a and a) and b is b:", ((a and a) and b) is b, "(b or b) or a is a:", ((b or b) or a) is a, "asked", "".join(ASKED))
    ASKED.clear()
    flags = [not a, not b, not not a, not (a or b), not (a and b)]
    print("flags:", flags, [flag is True or flag is False for flag in flags])
    stored = {"yes": not b, "no": not a}
    print("stored:", stored)
    count = 0
    for flag in flags:
        if flag and not (flag is False or flag is None):
            count += 1
    print("true flags:", count, "asked", "".join(ASKED))
    ASKED.clear()


kept_values()


def beside(bits: int) -> None:
    """One chain as a value, its negation as a value, and as a condition: the same operands asked each time."""
    a, b, c = probes(bits, 3)
    value = a and not b or c
    first = "".join(ASKED)
    ASKED.clear()
    negated = not (a and not b or c)
    second = "".join(ASKED)
    ASKED.clear()
    taken = False
    if a and not b or c:
        taken = True
    third = "".join(ASKED)
    ASKED.clear()
    kept = "a" if value is a else "c" if value is c else str(value)
    print(f"beside {truths(bits, 3)}: value {kept} asks {first}, negation {negated} asks {second}, branch {taken} asks {third}")


for beside_bits in range(8):
    beside(beside_bits)


# ---- a conditional expression as a condition: its arms are truths, objects, or one of each
def chosen_conditions() -> None:
    for bits in range(8):
        a, b, c = probes(bits, 3)
        found: list[str] = []
        if (not a if b else not c):
            found.append("1")
        found.append("".join(ASKED))
        ASKED.clear()
        if (a if b else not c):
            found.append("2")
        found.append("".join(ASKED))
        ASKED.clear()
        if not (a if b else c):
            found.append("3")
        found.append("".join(ASKED))
        ASKED.clear()
        while (not a if b else c) and (a or not b if c else b and not a):
            found.append("4")
            break
        found.append("".join(ASKED))
        ASKED.clear()
        kept = (not a if b else not c) or (a if c else not b)
        found.append("True" if kept is True else "False" if kept is False else "a")
        found.append("".join(ASKED))
        ASKED.clear()
        print(f"chosen {truths(bits, 3)}:", " ".join(found))


chosen_conditions()


# ---- conditions in a try statement's body, handler, else and finally, and under a with: each is a region of its own
class Manager:
    def __init__(self, answer: bool) -> None:
        self.answer = answer

    def __enter__(self) -> Probe:
        return Probe("m", self.answer)

    def __exit__(self, *exc: object) -> bool:
        return self.answer


def in_regions(bits: int) -> None:
    a, b, c = probes(bits, 3)
    found: list[str] = []
    try:
        if a and not b:
            found.append("try")
        if c or not a:
            raise KeyError("c")
        if not c and b:
            found.append("try again")
    except KeyError:
        if b or not a:
            found.append("except")
    else:
        if not (a and b) or c:
            found.append("else")
        if a and b:
            found.append("else again")
    finally:
        if a or b or c:
            found.append("finally")
    with Manager(bool(bits & 1)) as m:
        if m and a or not b:
            found.append("with")
        if not m and c:
            raise KeyError("m")
    if a and b and c:
        found.append("after")
    print(f"regions {truths(bits, 3)}: {' '.join(found) or '-'}; asked {''.join(ASKED)}")
    ASKED.clear()


for region_bits in range(8):
    try:
        in_regions(region_bits)
    except KeyError as error:
        print(f"regions {truths(region_bits, 3)}: KeyError {error.args}; asked {''.join(ASKED)}")
        ASKED.clear()


# ---- an operand that is a `yield`: the generator stops in the middle of the condition and goes on from there
def suspended(a: object, b: object) -> Generator[str, object, str]:
    if a and (yield "first") or not ((yield "second") or b):
        return "taken"
    return "skipped"


def resumed(a: object, b: object, sent: tuple[object, ...]) -> str:
    walk = suspended(a, b)
    seen: list[str] = []
    try:
        seen.append(next(walk))
        for value in sent:
            seen.append(walk.send(value))
    except StopIteration as stop:
        seen.append(f"-> {stop.value}")
    walk.close()
    return " ".join(seen)


for yield_bits in range(4):
    ya, yb = probes(yield_bits, 2)
    print(f"yield {truths(yield_bits, 2)}:", resumed(ya, yb, (0, 0)), "|", resumed(ya, yb, (1, 0)), "|", resumed(ya, yb, (0, 1)),
          "|", resumed(ya, yb, ([], Probe("s", False))), "; asked", "".join(ASKED))
    ASKED.clear()


# ---- a program's own names beside the compiler's: locals called c2, truth2 and t2 are the program's
def named(c1: object, c2: object, truth1: object, truth2: object, t1: object) -> str:
    truth3 = c3 = not c1
    if c1 and not c2 or truth1 and not truth2:
        return f"first {truth3} {c3}"
    while t1 and (c2 or truth2):
        truth4 = not truth3
        return f"second {truth4} {c3}"

    def inner() -> bool:
        return bool(c2 and truth2 or not t1 and c3)
    return f"third {inner()} {truth3}"


for named_bits in range(32):
    na, nb, nc, nd, ne = probes(named_bits, 5)
    print(f"named {truths(named_bits, 5)}:", named(na, nb, nc, nd, ne), "asked", "".join(ASKED))
    ASKED.clear()


# ---- an assignment expression in a condition, and conditions around a loop over a range
def assigned_in_conditions(values: list[int]) -> None:
    found: list[str] = []
    at = 0
    while (at < len(values) and (n := values[at]) >= 0) or at == 1:
        if (half := n // 2) and half % 2 == 0 or not n:
            found.append(f"{n}:{half}")
        at += 1
    print("walrus:", found, "stopped at", at)


assigned_in_conditions([0, -1, 8, 5, 12, 3, -7, 4])


def negations_kept(values: list[object]) -> None:
    found: list[str] = []
    for value in values:
        twice: object = None
        if (negated := not value) or (twice := not negated) and not (both := negated or twice):
            found.append(f"taken {negated} {twice}")
        else:
            found.append(f"skipped {negated} {twice} {both}")
    print("negations kept:", found, "asked", "".join(ASKED))
    ASKED.clear()


negations_kept([0, 1, "", "x", Probe("p", True), Probe("q", False), None, [0]])


def around_a_loop(n: int, low: object, high: object) -> None:
    hits = 0
    if not low or high and n:
        hits += 100
    for i in range(n):
        if i % 3 == 0 and i % 2 == 0 or i == 7:
            hits += 1
        if low and not high:
            hits += 10
    if (low or high) and not (low and high):
        hits += 1000
    print("around a loop:", hits)


around_a_loop(12, 0, "x")
around_a_loop(12, [1], None)
around_a_loop(0, Probe("low", True), Probe("high", True))
print("asked", "".join(ASKED))
ASKED.clear()
around_a_loop(3, Probe("low", True), Probe("high", False))
around_a_loop(2, Probe("low", False), Probe("high", True))
print("asked", "".join(ASKED))
ASKED.clear()


def around_ints(n: int, limit: int, low: object, high: object) -> None:
    hits = 0
    if not low or high and n:
        hits += 100
    for i in range(n):
        hits += i * i
    if (low or high) and not (low and high):
        hits += 1000
    power = 1
    turns = 0
    while power < limit:
        power *= 3
        turns += 1
    if low and power or not high:
        hits += turns
    for i in range(n):
        hits += power
        if i > 2 and hits > limit:
            hits -= limit
    if not (low or high) or hits and not low:
        hits = -hits
    print("around ints:", hits, power, turns, "asked", "".join(ASKED))
    ASKED.clear()


for ints_bits in range(4):
    il, ih = probes(ints_bits, 2)
    around_ints(7, 1000, il, ih)
    around_ints(7, 2**62, il, ih)
    around_ints(9, 2**70, il, ih)
    around_ints(0, 2**64, il, ih)


# ---- beside the paths that count in machine ints: two `for` loops over `range` with conditions around them and inside
# one, and a function of an int that calls itself; each with an int, with a bool and with an int's subclass (the last two
# take the general statements)
class Count(int):
    pass


def beside_counted_loops(n: int, low: object, high: object) -> None:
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
    print("beside counted loops:", hits, "asked", "".join(ASKED))
    ASKED.clear()


for counted_bits in range(4):
    for bound in (6, 0, True, False, Count(5), Count(0)):
        cl, ch = probes(counted_bits, 2)
        beside_counted_loops(bound, cl, ch)


def descending(n: int) -> int:
    if n < 2:
        return n
    return descending(n - 1) + descending(n - 2)


print("descending:", [descending(n) for n in (12, 1, 0, -3, True, False, Count(9), Count(1))])
