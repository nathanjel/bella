# clause: C-2-05
# spec: section 2
# status: P1
# source: Python/bytecodes.c (COMPARE_OP, then TO_BOOL and POP_JUMP_IF_FALSE; COMPARE_OP_INT, COMPARE_OP_FLOAT), Objects/longobject.c
#         (long_richcompare), Objects/floatobject.c (float_richcompare: an int against a float is compared exactly, never as
#         two doubles); review A74 (codex, 2026-12-21: the two conditions on a comparison that branches at once)
"""A comparison whose answer decides a branch, in every place a condition stands (`if`, `elif`, `while`, a conditional
expression, a comprehension's filter, `assert`, a `match` guard, a lambda, a generator, a method, a closure, the module). Its
operands are ints and floats of every size, each against each, and then objects whose comparison is the program's: the operands
are let go of before the answer's truth is asked, the truth is asked once, the answer is let go of before the branch runs, and
an error from the comparison or from the truth leaves the branch untaken."""
from collections.abc import Callable, Iterator

NUMBERS: list[int | float] = [
    0, 1, -1, 2, 2**53, 2**53 + 1, 2**62 - 1, 2**62, -(2**62), -(2**62) - 1, 2**63, 2**64, 10**30, -(10**30), True, False,
    0.0, -0.0, 1.0, -1.0, 0.5, 2.0**53, float(2**62), 2.0**256, 2.0**257, 2.0**-255, 2.0**-254, 5e-324, 1e308, -1e308,
    float("inf"), float("-inf"), float("nan")]


def code(less: bool, less_equal: bool, equal: bool, unequal: bool, greater: bool, greater_equal: bool) -> str:
    return f"{less + 2 * less_equal + 4 * equal + 8 * unequal + 16 * greater + 32 * greater_equal:02x}"


# ---- every number against every number, the six comparisons each deciding an `if`, in a function's locals
def by_if() -> list[str]:
    rows: list[str] = []
    for a in NUMBERS:
        row = ""
        for b in NUMBERS:
            less = less_equal = equal = unequal = greater = greater_equal = False
            if a < b:
                less = True
            if a <= b:
                less_equal = True
            if a == b:
                equal = True
            if a != b:
                unequal = True
            if a > b:
                greater = True
            if a >= b:
                greater_equal = True
            row += code(less, less_equal, equal, unequal, greater, greater_equal)
        rows.append(row)
    return rows


IF_ROWS = by_if()
for at, text in enumerate(IF_ROWS):
    print(f"{at:2} {text}")


# ---- the same answers wherever else a condition stands
def by_while() -> list[str]:
    rows: list[str] = []
    for a in NUMBERS:
        row = ""
        for b in NUMBERS:
            less = less_equal = equal = unequal = greater = greater_equal = False
            while a < b:
                less = True
                break
            while a <= b:
                less_equal = True
                break
            while a == b:
                equal = True
                break
            while a != b:
                unequal = True
                break
            while a > b:
                greater = True
                break
            while a >= b:
                greater_equal = True
                break
            row += code(less, less_equal, equal, unequal, greater, greater_equal)
        rows.append(row)
    return rows


def by_expression() -> list[str]:
    return ["".join(code(True if a < b else False, True if a <= b else False, True if a == b else False,
                         True if a != b else False, True if a > b else False, True if a >= b else False) for b in NUMBERS)
            for a in NUMBERS]


def by_filter() -> list[str]:
    return ["".join(code(bool([0 for _ in "x" if a < b]), bool([0 for _ in "x" if a <= b]), bool([0 for _ in "x" if a == b]),
                         bool([0 for _ in "x" if a != b]), bool([0 for _ in "x" if a > b]), bool([0 for _ in "x" if a >= b]))
                    for b in NUMBERS) for a in NUMBERS]


def asserted(test: Callable[[], None]) -> bool:
    try:
        test()
    except AssertionError:
        return False
    return True


def asserts(a: int | float, b: int | float) -> tuple[Callable[[], None], ...]:
    def less() -> None:
        assert a < b

    def less_equal() -> None:
        assert a <= b, "with a message"

    def equal() -> None:
        assert a == b

    def unequal() -> None:
        assert a != b

    def greater() -> None:
        assert a > b

    def greater_equal() -> None:
        assert a >= b
    return less, less_equal, equal, unequal, greater, greater_equal


def by_assert() -> list[str]:
    rows: list[str] = []
    for a in NUMBERS:
        row = ""
        for b in NUMBERS:
            tests = asserts(a, b)
            row += code(asserted(tests[0]), asserted(tests[1]), asserted(tests[2]), asserted(tests[3]), asserted(tests[4]),
                        asserted(tests[5]))
        rows.append(row)
    return rows


def by_guard() -> list[str]:
    rows: list[str] = []
    for a in NUMBERS:
        row = ""
        for b in NUMBERS:
            flags: list[bool] = []
            for which in range(6):
                match which:
                    case 0 if a < b:
                        flags.append(True)
                    case 1 if a <= b:
                        flags.append(True)
                    case 2 if a == b:
                        flags.append(True)
                    case 3 if a != b:
                        flags.append(True)
                    case 4 if a > b:
                        flags.append(True)
                    case 5 if a >= b:
                        flags.append(True)
                    case _:
                        flags.append(False)
            row += code(flags[0], flags[1], flags[2], flags[3], flags[4], flags[5])
        rows.append(row)
    return rows


LESS: Callable[[int | float, int | float], bool] = lambda a, b: True if a < b else False       # noqa: E731
EQUAL: Callable[[int | float, int | float], bool] = lambda a, b: True if a == b else False     # noqa: E731


def by_generator() -> Iterator[str]:
    for a in NUMBERS:
        row = ""
        for b in NUMBERS:
            less = less_equal = equal = unequal = greater = greater_equal = False
            if a < b:
                less = True
            if a <= b:
                less_equal = True
            if a == b:
                equal = True
            if a != b:
                unequal = True
            if a > b:
                greater = True
            if a >= b:
                greater_equal = True
            row += code(less, less_equal, equal, unequal, greater, greater_equal)
        yield row


class Pair:
    def __init__(self, a: int | float, b: int | float) -> None:
        self.a = a
        self.b = b

    def code(self) -> str:
        less = less_equal = equal = unequal = greater = greater_equal = False
        if self.a < self.b:
            less = True
        elif self.a == self.b:
            equal = True
        elif self.a > self.b:
            greater = True
        if self.a <= self.b:
            less_equal = True
        if self.a != self.b:
            unequal = True
        if self.a >= self.b:
            greater_equal = True
        return code(less, less_equal, equal, unequal, greater, greater_equal)


def closed_over(a: int | float, b: int | float) -> Callable[[], str]:
    def six() -> str:
        less = less_equal = equal = unequal = greater = greater_equal = False
        if a < b:
            less = True
        if a <= b:
            less_equal = True
        if a == b:
            equal = True
        if a != b:
            unequal = True
        if a > b:
            greater = True
        if a >= b:
            greater_equal = True
        return code(less, less_equal, equal, unequal, greater, greater_equal)
    return six


def by_closure() -> list[str]:
    return ["".join(closed_over(a, b)() for b in NUMBERS) for a in NUMBERS]


print("while:", by_while() == IF_ROWS)
print("conditional expression:", by_expression() == IF_ROWS)
print("filter:", by_filter() == IF_ROWS)
print("assert:", by_assert() == IF_ROWS)
print("guard:", by_guard() == IF_ROWS)
print("lambda:", all((LESS(a, b), EQUAL(a, b)) == (IF_ROWS[i][2 * j:2 * j + 2] in ("03", "0b", "23", "2b"),
                                                   IF_ROWS[i][2 * j:2 * j + 2] in ("26", "06"))
                     for i, a in enumerate(NUMBERS) for j, b in enumerate(NUMBERS)))
print("generator:", list(by_generator()) == IF_ROWS)
print("method:", ["".join(Pair(a, b).code() for b in NUMBERS) for a in NUMBERS] == IF_ROWS)
print("closure:", by_closure() == IF_ROWS)
MODULE_ROWS: list[str] = []
for left in NUMBERS:
    line = ""
    for right in NUMBERS:
        line += code(True if left < right else False, True if left <= right else False, True if left == right else False,
                     True if left != right else False, True if left > right else False, True if left >= right else False)
    MODULE_ROWS.append(line)
print("module:", MODULE_ROWS == IF_ROWS)


# ---- against a constant, on either side, and in a chain
def by_constant() -> str:
    row = ""
    for a in NUMBERS:
        flags = 0
        if a < 0:
            flags += 1
        if a <= 1:
            flags += 2
        if a == 4611686018427387904:
            flags += 4
        if a != 0.0:
            flags += 8
        if a > -1.5:
            flags += 16
        if 1 >= a:
            flags += 32
        if 0.5 < a:
            flags += 64
        if 4611686018427387903 < a:
            flags += 128
        if 0 <= a < 2:
            flags += 256
        if -1.0 < a <= 2**62 < 1e300:
            flags += 512
        row += f"{flags:03x}"
    return row


print("constants:", by_constant())


# ---- as a value the answer is the bool itself
def as_values() -> None:
    kinds: set[str] = set()
    for a in NUMBERS:
        for b in NUMBERS:
            for answer in (a < b, a <= b, a == b, a != b, a > b, a >= b):
                kinds.add("True" if answer is True else "False" if answer is False else type(answer).__name__)
    print("values:", sorted(kinds))


as_values()


# ---- comparisons of the program's: what happens, in order
class Refused(Exception):
    pass


class Answer:
    """a comparison's result with a truth of its own"""

    def __init__(self, name: str, value: bool, refuses: bool = False) -> None:
        self.name = name
        self.value = value
        self.refuses = refuses

    def __bool__(self) -> bool:
        print(f"  {self.name}: truth asked")
        if self.refuses:
            name = self.name
            del self                             # so that the error's traceback, which keeps this frame, keeps no operand
            raise Refused(name)
        return self.value

    def __del__(self) -> None:
        print(f"  {self.name}: ended")


class Logged:
    def __init__(self, name: str, answer: object = None, refuses: bool = False) -> None:
        self.name = name
        self.answer = answer
        self.refuses = refuses

    def __lt__(self, other: object) -> object:
        print(f"  {self.name}: < asked")
        if self.refuses:
            name = self.name
            del self, other
            raise Refused(name)
        return self.answer

    def __gt__(self, other: object) -> object:
        print(f"  {self.name}: > asked")
        return self.answer

    def __eq__(self, other: object) -> bool:
        print(f"  {self.name}: == asked")
        return bool(self.answer)

    def __del__(self) -> None:
        print(f"  {self.name}: ended")


class Bare:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        print(f"  {self.name}: ended")


class Backwards(int):
    """an int whose `<` is its own"""

    def __lt__(self, other: int) -> bool:
        print("  Backwards: < asked")
        return int(self) > other

    def __gt__(self, other: int) -> bool:
        print("  Backwards: > asked")
        return int(self) < other


class Plain(int):
    pass


class Size(float):
    pass


def events() -> None:
    print("if, a true answer")
    if Logged("left", Answer("answer", True)) < Logged("right"):
        print("  taken")
    else:
        print("  skipped")
    print("if, a false answer")
    if Logged("left", Answer("answer", False)) < Logged("right"):
        print("  taken")
    else:
        print("  skipped")
    print("elif")
    if Logged("first", Answer("first answer", False)) < Logged("right"):
        print("  first taken")
    elif Logged("second", Answer("second answer", True)) < Logged("right"):
        print("  second taken")
    print("while")
    turns = 0
    while Logged("left", Answer("answer", turns < 2)) < Logged("right"):
        turns += 1
        print("  turn", turns)
    else:
        print("  its else")
    print("conditional expression")
    print("  taken" if Logged("left", Answer("answer", True)) < Logged("right") else "  skipped")
    print("filter")
    print(" ", [n for n in (1, 2) if Logged("left", Answer("answer", n == 2)) < Logged("right")])
    print("assert")
    try:
        assert Logged("left", Answer("answer", False)) < Logged("right"), "the message"
    except AssertionError as e:
        print("  AssertionError", e.args)
    print("reflected")
    if 5 < Logged("right", Answer("answer", True)):
        print("  taken")
    print("the truth refuses")
    try:
        if Logged("left", Answer("answer", True, refuses=True)) < Logged("right"):
            print("  taken")
        else:
            print("  skipped")
    except Refused as e:
        print("  refused by", e.args[0])
    print("the comparison refuses")
    try:
        if Logged("left", refuses=True) < Logged("right"):
            print("  taken")
        else:
            print("  skipped")
    except Refused as e:
        print("  refused by", e.args[0])
    print("no comparison")
    try:
        if Bare("left") < Bare("right"):                                   # type: ignore[operator]
            print("  taken")
        else:
            print("  skipped")
    except TypeError as e:
        print(" ", type(e).__name__)
    print("answers that are no bools")
    plain: tuple[object, ...] = (0, 1, 2**70, 0.0, 0.5, float("nan"), "", "x", None, [], [0], NotImplemented.__class__)
    for answer in plain:
        if Logged("left", answer) < Logged("right"):
            print("  taken")
        else:
            print("  skipped")
    print("equality of the program's")
    if Logged("left", 1) == 1:
        print("  taken")
    if 1 == Logged("right", 0):
        print("  taken")
    else:
        print("  skipped")
    if Logged("left", 0) != 1:
        print("  taken")
    print("subclasses of int and float")
    if Backwards(3) < 4:
        print("  taken")
    else:
        print("  skipped")
    if 4 < Backwards(3):
        print("  taken")
    else:
        print("  skipped")
    if 4 > Backwards(3):
        print("  taken")
    else:
        print("  skipped")
    print(" ", "taken" if Plain(3) < 4 else "skipped", "taken" if 4 < Plain(3) else "skipped",
          "taken" if Plain(3) == 3 else "skipped", "taken" if Size(0.5) < 1 else "skipped",
          "taken" if 0.5 == Size(0.5) else "skipped", "taken" if Size(0.5) > Plain(0) else "skipped")
    print("a comparison kept as a value is not asked")
    kept = Logged("left", Answer("answer", True)) < Logged("right")
    print(" ", type(kept).__name__)
    del kept
    print("done")


events()
