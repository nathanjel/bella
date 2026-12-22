# clause: C-2-08
# spec: section 2
# status: P1
# source: Python/codegen.c (codegen_compare: SWAP 2 and COPY 2 before every comparison of a chain but the last, the
#         cleanup's SWAP 2 and POP_TOP), Python/bytecodes.c (COMPARE_OP, CONTAINS_OP, IS_OP, TO_BOOL), Python/ceval.c
#         (exception_unwind)
"""When the operands of a chained comparison die. `a < b < c` keeps `b` for the second comparison, and keeps it below `a`
among the values the interpreter holds: a first comparison that raises lets go of `a` and then of `b`, and so does every
comparison of a chain but the last, whose two operands go as any comparison's do, the right one first. Here: the
comparison that raises, first, middle and last, in chains of two, three and four comparisons and under each operator
whose method a program writes; a comparison that answers false, which ends the chain; an answer whose truth raises; an
operand whose own evaluation raises while the ones before it are held; operands that are variables, which stay; and the
places a chain stands in: a condition, an operand of `and` and `or`, an argument, a comprehension, a generator, a
`try` whose handler or `finally` runs after the operands are gone."""
from collections.abc import Callable, Generator

events: list[str] = []


class Refused(Exception):
    pass


class Answer:
    """What a comparison gives when its answer is no bool: its truth is asked, and may raise."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __bool__(self) -> bool:
        events.append("truth of " + self.name)
        raise Refused(self.name)

    def __del__(self) -> None:
        events.append("end " + self.name)


class Operand:
    """An operand whose comparisons say what they were asked and then answer, or raise, holding no operand any more: the
    method lets go of both first, so that the values the comparison itself holds are the last."""

    def __init__(self, name: str, answer: bool = True, raises: bool = False) -> None:
        self.name = name
        self.answer = answer
        self.raises = raises

    def plan(self, sign: str, other: object) -> tuple[str, bool, bool]:
        events.append(f"{self.name} {sign} {other.name if isinstance(other, Operand) else 'other'}")
        return self.name, self.answer, self.raises

    def __lt__(self, other: object) -> bool:
        plan = self.plan("<", other)
        del self, other
        return settled(plan)

    def __le__(self, other: object) -> bool:
        plan = self.plan("<=", other)
        del self, other
        return settled(plan)

    def __gt__(self, other: object) -> bool:
        plan = self.plan(">", other)
        del self, other
        return settled(plan)

    def __ge__(self, other: object) -> bool:
        plan = self.plan(">=", other)
        del self, other
        return settled(plan)

    def __eq__(self, other: object) -> bool:
        plan = self.plan("==", other)
        del self, other
        return settled(plan)

    def __ne__(self, other: object) -> bool:
        plan = self.plan("!=", other)
        del self, other
        return settled(plan)

    def __contains__(self, other: object) -> bool:
        plan = self.plan("holds", other)
        del self, other
        return settled(plan)

    def __or__(self, other: Operand) -> Operand:
        events.append(f"{self.name} | {other.name}")
        return Operand(self.name + other.name, self.answer, self.raises)

    def __del__(self) -> None:
        events.append("end " + self.name)


class Rich(Operand):
    """Its `<` answers with an object, whose truth the chain asks."""

    def __lt__(self, other: object) -> Answer:  # type: ignore[override]
        events.append(f"{self.name} < {other.name if isinstance(other, Operand) else 'other'}")
        return Answer("answer of " + self.name)


class Plain:
    """No comparison of its own: `<` between two is the interpreter's TypeError, and so is `in`."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        events.append("end " + self.name)


def settled(plan: tuple[str, bool, bool]) -> bool:
    name, answer, raises = plan
    if raises:
        raise Refused(name)
    return answer


def op(name: str, answer: bool = True, raises: bool = False) -> Operand:
    events.append("made " + name)
    return Operand(name, answer, raises)


def failing(name: str) -> Operand:
    events.append("failing " + name)
    raise Refused(name)


def show(label: str, run: Callable[[], object]) -> None:
    events.clear()
    try:
        result = run()
        events.append("gives " + (repr(result) if isinstance(result, (bool, int, str)) else type(result).__name__))
        del result
    except Refused as refused:
        events.append("refused by " + str(refused.args[0]))
    except TypeError:
        events.append("TypeError")
    print(label + ":", ", ".join(events))


def the_first_raises() -> None:
    show("< <", lambda: op("a", raises=True) < op("b") < op("c"))
    show("<= <", lambda: op("a", raises=True) <= op("b") < op("c"))
    show("> <", lambda: op("a", raises=True) > op("b") < op("c"))
    show(">= <", lambda: op("a", raises=True) >= op("b") < op("c"))
    show("== <", lambda: op("a", raises=True) == op("b") < op("c"))
    show("!= <", lambda: op("a", raises=True) != op("b") < op("c"))
    show("in <", lambda: op("a") in op("b", raises=True) < op("c"))
    show("not in <", lambda: op("a") not in op("b", raises=True) < op("c"))
    show("in is", lambda: op("a") in op("b", raises=True) is None)
    show("< in", lambda: op("a", raises=True) < op("b") in op("c"))
    show("of three", lambda: op("a", raises=True) < op("b") < op("c") < op("d"))
    show("of four", lambda: op("a", raises=True) < op("b") < op("c") < op("d") < op("e"))


def the_interpreter_raises() -> None:
    show("no <, the first", lambda: Plain("a") < Plain("b") < Plain("c"))  # type: ignore[operator]
    show("no <, the last", lambda: op("a") < Plain("b") < Plain("c"))  # type: ignore[operator]
    show("no <, the second of three", lambda: op("a") < Plain("b") < Plain("c") < Plain("d"))  # type: ignore[operator]
    show("no in, the first", lambda: Plain("a") in Plain("b") is None)  # type: ignore[operator]
    show("no in, the first of three", lambda: Plain("a") in Plain("b") in Plain("c") is None)  # type: ignore[operator]
    show("no in, the last", lambda: op("a") < op("b") in Plain("c"))  # type: ignore[operator]
    show("no in, the second of three", lambda: op("a") < op("b") in Plain("c") in Plain("d"))  # type: ignore[operator]


def a_later_one_raises() -> None:
    show("the last of two", lambda: op("a") < op("b", raises=True) < op("c"))
    show("the last of two, in", lambda: op("a") < op("b") in op("c", raises=True))
    show("the second of three", lambda: op("a") < op("b", raises=True) < op("c") < op("d"))
    show("the second of three, in", lambda: op("a") < op("b") in op("c", raises=True) < op("d"))
    show("the last of three", lambda: op("a") < op("b") < op("c", raises=True) < op("d"))
    show("the second of four", lambda: op("a") < op("b", raises=True) < op("c") < op("d") < op("e"))
    show("the third of four", lambda: op("a") < op("b") < op("c", raises=True) < op("d") < op("e"))
    show("the last of four", lambda: op("a") < op("b") < op("c") < op("d", raises=True) < op("e"))
    show("after is", lambda: op("a") is not op("b") < op("c", raises=True))
    show("after is, the second of three", lambda: op("a") is not op("b", raises=True) < op("c") < op("d"))


def an_answer_ends_the_chain() -> None:
    show("all true, two", lambda: op("a") < op("b") < op("c"))
    show("all true, three", lambda: op("a") < op("b") < op("c") < op("d"))
    show("the first false", lambda: op("a", answer=False) < op("b") < op("c"))
    show("the second false", lambda: op("a") < op("b", answer=False) < op("c"))
    show("the second of three false", lambda: op("a") < op("b", answer=False) < op("c") < op("d"))
    show("the last of three false", lambda: op("a") < op("b") < op("c", answer=False) < op("d"))
    show("is, false", lambda: op("a") is op("b") < op("c"))
    show("in, false", lambda: op("a") in op("b", answer=False) < op("c"))
    show("not in, false", lambda: op("a") not in op("b") < op("c"))


def a_truth_raises() -> None:
    show("the first answer's truth", lambda: Rich("a") < op("b") < op("c"))
    show("the second answer's truth", lambda: op("a") < Rich("b") < op("c") < op("d"))
    show("the last answer is the value", lambda: op("a") < Rich("b") < op("c"))


def an_operand_raises() -> None:
    show("the middle one", lambda: op("a") < failing("b") < op("c"))
    show("the last one", lambda: op("a") < op("b") < failing("c"))
    show("the third of four", lambda: op("a") < op("b") < failing("c") < op("d"))
    show("the last of four", lambda: op("a") < op("b") < op("c") < failing("d"))
    show("inside the middle one", lambda: op("a") < (op("b") | failing("x")) < op("c"))
    show("the middle one's answer", lambda: op("a", raises=True) < (op("b") | op("x")) < op("c"))


def with_variables(left: Operand, middle: Operand, right: Operand) -> None:
    show("the left a variable", lambda: left < op("b") < op("c"))
    show("the middle a variable", lambda: op("a", raises=True) < middle < op("c"))
    show("the middle a variable, the last raises", lambda: op("a") < middle < op("c"))
    show("both variables", lambda: left < middle < op("c"))
    show("the right a variable", lambda: op("a") < op("b", raises=True) < right)


def variables_stay() -> None:
    kept = {"left": op("left", raises=True), "middle": op("middle", raises=True), "right": op("right")}
    with_variables(kept["left"], kept["middle"], kept["right"])
    events.clear()
    del kept["left"]
    del kept["middle"]
    del kept["right"]
    print("the variables:", ", ".join(events))


def in_a_condition() -> str:
    if op("a", raises=True) < op("b") < op("c"):
        return "taken"
    return "not taken"


def in_a_condition_the_second() -> str:
    if op("a") < op("b", raises=True) < op("c") < op("d"):
        return "taken"
    return "not taken"


def in_a_condition_under_not() -> str:
    if not op("a", raises=True) < op("b") < op("c"):
        return "taken"
    return "not taken"


def in_a_condition_after_and() -> str:
    if op("x") and op("a", raises=True) < op("b") < op("c"):
        return "taken"
    return "not taken"


def in_a_condition_before_or() -> str:
    if op("a", raises=True) < op("b") < op("c") or op("x"):
        return "taken"
    return "not taken"


def in_a_condition_false() -> str:
    if op("a", answer=False) < op("b") < op("c"):
        return "taken"
    return "not taken"


def in_a_conditional_expression() -> str:
    return "taken" if op("a", raises=True) < op("b") < op("c") else "not taken"


def in_an_assert() -> str:
    assert op("a", raises=True) < op("b") < op("c"), "never asked"
    return "held"


def in_a_comprehensions_if() -> list[str]:
    return [name for name in ("1", "2", "3") if op("a" + name, raises=name == "2") < op("b" + name) < op("c" + name)]


def in_a_loop_the_first() -> str:
    turns = 0
    while op("a", raises=turns == 1) < op("b") < op("c"):
        turns += 1
    return f"{turns} turns"


def in_a_loop() -> str:
    turns = 0
    while op("a") < op("b", answer=turns < 1, raises=turns == 1) < op("c"):
        turns += 1
    return f"{turns} turns"


def under_not() -> bool:
    return not op("a", raises=True) < op("b") < op("c")


def beside_and() -> object:
    return op("x") and op("a", raises=True) < op("b") < op("c")


def beside_or() -> object:
    return op("a", raises=True) < op("b") < op("c") or op("x")


def after_and() -> object:
    return op("a") < op("b") < op("c") and op("d", raises=True) < op("e") < op("f")


def took(*values: object) -> int:
    return len(values)


def as_an_argument() -> int:
    return took(op("x"), op("a", raises=True) < op("b") < op("c"), op("y"))


def in_a_comprehension() -> list[bool]:
    return [op("a" + name, raises=name == "2") < op("b" + name) < op("c" + name) for name in ("1", "2", "3")]


def in_a_generator() -> Generator[bool]:
    yield op("a") < op("b") < op("c")
    yield op("d", raises=True) < op("e") < op("f")


def across_a_yield() -> Generator[Operand, Operand, bool]:
    return op("a", raises=True) < (yield op("asked")) < op("c")


def handled_here() -> str:
    try:
        answer = op("a", raises=True) < op("b") < op("c")
    except Refused:
        events.append("handler")
        return "handled"
    return f"no error, {answer}"


def with_a_finally() -> str:
    try:
        return "gives " + str(op("a") < op("b", raises=True) < op("c") < op("d"))
    finally:
        events.append("finally")


def a_chain_in_a_chain() -> bool:
    return op("a") < (op("b", raises=True) < op("c") < op("d")) < op("e")


def a_chain_in_a_chain_raises_outside() -> bool:
    return op("a", raises=True) < (op("b") < op("c") < op("d")) < op("e")


def drained(gen: Generator[bool]) -> list[bool]:
    return list(gen)


def sent() -> bool:
    gen = across_a_yield()
    asked = next(gen)
    events.append("got " + asked.name)
    del asked
    try:
        gen.send(op("b"))
    except StopIteration as stop:
        return bool(stop.value)
    return False


def thrown() -> bool:
    gen = across_a_yield()
    next(gen)
    try:
        gen.throw(Refused("thrown"))
    except StopIteration as stop:
        return bool(stop.value)
    return False


def closed() -> str:
    gen = across_a_yield()
    next(gen)
    gen.close()
    return "closed"


def where_a_chain_stands() -> None:
    show("a condition", in_a_condition)
    show("a condition, the second of three", in_a_condition_the_second)
    show("a condition under not", in_a_condition_under_not)
    show("a condition after and", in_a_condition_after_and)
    show("a condition before or", in_a_condition_before_or)
    show("a condition, false", in_a_condition_false)
    show("a conditional expression", in_a_conditional_expression)
    show("an assert", in_an_assert)
    show("a comprehension's if", in_a_comprehensions_if)
    show("a loop's condition, the first", in_a_loop_the_first)
    show("a loop's condition", in_a_loop)
    show("under not", under_not)
    show("after and", beside_and)
    show("before or", beside_or)
    show("two chains", after_and)
    show("an argument", as_an_argument)
    show("a comprehension", in_a_comprehension)
    show("a generator", lambda: drained(in_a_generator()))
    show("sent into a generator", sent)
    show("thrown into a generator", thrown)
    show("a generator closed", closed)
    show("a handler", handled_here)
    show("a finally", with_a_finally)
    show("a chain in a chain", a_chain_in_a_chain)
    show("a chain in a chain, the outer raises", a_chain_in_a_chain_raises_outside)


the_first_raises()
the_interpreter_raises()
a_later_one_raises()
an_answer_ends_the_chain()
a_truth_raises()
an_operand_raises()
variables_stay()
where_a_chain_stands()
