# clause: C-6-44
# spec: section 6 (comparisons: `is`, `is not`, `in`, `not in`), section 2 (conditions)
# status: P1
# source: Python/bytecodes.c (IS_OP, CONTAINS_OP, TO_BOOL), Python/codegen.c (codegen_compare, codegen_jump_if), Objects/unicodeobject.c
#         (PyUnicode_Contains), Objects/abstract.c (PySequence_Contains, _PySequence_IterSearch), Objects/typeobject.c (slot_sq_contains)
"""`is` and `is not`, and `in` and `not in` of two strs, in every place a test stands.

`a is b` asks nothing of either object (no `__eq__`, no `__ne__`, no `__bool__`, no `__hash__`), takes its operands left
to right, and lets a temporary operand go before the branch it decides runs. `a in b` of two strs is the str's own search,
which asks nothing either; a str subclass's `__contains__`, a needle that is no str, and every other container are asked as
they always are. The rows are the forms a test has (a condition, a value, an operand of `and`, `or` and `not`, a chain, a
loop's test, a filter, an argument), with what was asked and what died printed beside each answer.

Identity is printed only where the language fixes it: the singletons, one object under two names, and two objects that
both live. A compiled program may answer an identity where it stands and ask two strs' membership before the protocol
(phase 2.5), and every row here is a way to tell that from CPython's IS_OP and CONTAINS_OP: review A84's rows are the
subclasses in conditions (one that answers, one that fails, one whose class gains `__contains__` after it was made, ones
that only inherit), an answer that is an object, needles that are no str, strs made at run time, and the statements a
test can stand in (`assert`, `match`, a handler, `finally`, `with`, the module).
"""
import sys
from collections.abc import Callable, Iterator

LOG: list[str] = []


def flush(label: str, *values: object) -> None:
    print(label, *values, "|", " ".join(LOG) if LOG else "-")
    LOG.clear()


class Loud:
    """Says every question it is asked: an identity test asks none."""

    def __init__(self, name: str, truth: bool = False) -> None:
        self.name = name
        self.truth = truth

    def __eq__(self, other: object) -> bool:
        LOG.append(f"{self.name}.eq")
        return True

    def __ne__(self, other: object) -> bool:
        LOG.append(f"{self.name}.ne")
        return True

    def __bool__(self) -> bool:
        LOG.append(f"{self.name}.bool")
        return self.truth

    def __hash__(self) -> int:
        LOG.append(f"{self.name}.hash")
        return 7


class Drop:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        LOG.append(f"-{self.name}")


def noted(name: str, value: object) -> object:
    LOG.append(name)
    return value


def fresh(name: str) -> Drop:
    LOG.append(f"+{name}")
    return Drop(name)


def nothing(name: str) -> object:
    LOG.append(name)
    return None


def numbered(name: str, value: int) -> int:
    LOG.append(name)
    return value


def worded(name: str, value: str) -> str:
    LOG.append(name)
    return value


# ---- identity: what is asked ----------------------------------------------------------------------------------------
def kinds(x: object) -> str:
    out = ""
    out += "N" if x is None else "n"
    out += "T" if x is True else "t"
    out += "F" if x is False else "f"
    out += "I" if x is NotImplemented else "i"
    out += "E" if x is ... else "e"
    out += "n" if x is not None else "N"
    out += "t" if x is not True else "T"
    out += "f" if x is not False else "F"
    return out


def asked_nothing() -> None:
    a, b = Loud("a"), Loud("b")
    same = a
    row = [a is a, a is b, a is same, a is not b, a is not same, a is None, None is a, a is not None]
    flush("two objects", row)
    if a is b:
        LOG.append("wrong")
    if a is not same:
        LOG.append("wrong")
    if a is same and b is not a:
        LOG.append("right")
    flush("as conditions")
    left: list[int] = [1, 2]
    right: list[int] = [1, 2]
    flush("equal lists", left == right, left is right, left is not right, left is left)


def singletons() -> None:
    values: list[object] = [None, True, False, NotImplemented, ..., 0, 1, "", [], (), Loud("x")]
    flush("kinds", [kinds(v) for v in values])


# ---- identity: the forms a test has ---------------------------------------------------------------------------------
def as_values(x: object, y: object) -> list[object]:
    first = x is y
    second = x is not y
    third: object = (x is y) is (x is y)
    return [first, second, third, type(first).__name__, x is y or "other", x is not y and "other", not x is y, not (x is not y)]  # noqa: E714  # `not` of an identity is the row


def in_order(x: object, y: object) -> None:
    flush("order", noted("left", x) is noted("right", y))
    flush("order not", noted("left", x) is not noted("right", y))
    if noted("left", x) is noted("right", y):
        LOG.append("then")
    else:
        LOG.append("else")
    flush("order if")
    flush("chain", noted("a", x) is noted("b", y) is noted("c", x))
    flush("chain cut", noted("a", x) is not noted("b", x) is noted("c", x))
    flush("chain mixed", numbered("a", 1) < numbered("b", 2) is not noted("c", None), noted("d", x) is noted("e", x) == noted("f", x))
    flush("and", noted("a", x) is noted("b", y) and noted("c", x) is noted("d", x))
    flush("or", noted("a", x) is noted("b", y) or noted("c", x) is noted("d", x))
    flush("not", not noted("a", x) is noted("b", y), not (noted("a", x) is not noted("b", y)))  # noqa: E714  # `not` of an identity is the row
    flush("conditional", "yes" if noted("a", x) is noted("b", y) else "no", "yes" if noted("a", x) is not noted("b", y) else "no")


def raising(name: str) -> object:
    LOG.append(name)
    raise LookupError(name)


def operands_that_fail(x: object) -> None:
    try:
        flush("never", raising("left") is noted("right", x))
    except LookupError:
        flush("left failed")
    try:
        if noted("left", x) is not raising("right"):
            LOG.append("never")
    except LookupError:
        flush("right failed")


def loops(items: list[object]) -> None:
    seen = 0
    position = 0
    while items[position] is not None:
        seen += 1
        position += 1
    flush("while", seen, position)
    flush("filter", [i for i, item in enumerate(items) if item is None], [i for i, item in enumerate(items) if item is not None])
    flush("all and any", all(item is not None for item in items), any(item is None for item in items))
    count = 0
    for i in range(len(items)):
        if items[i] is None:
            count += i
        elif items[i] is items[0]:
            count += 100
    flush("counted", count)
    picker: Callable[[object], bool] = lambda item: item is None  # noqa: E731  # a lambda's test is the row
    flush("lambda", [picker(item) for item in items])


def typed_beside(n: int, marker: object) -> int:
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
    if marker is not None and marker is marker:
        total += 5
    return total


def stream(items: list[object]) -> Iterator[bool]:
    for item in items:
        yield item is None
        if item is not None:
            yield item is item


# ---- identity: what dies when -----------------------------------------------------------------------------------------
def deaths(kept: Drop) -> None:
    if fresh("left") is None:
        LOG.append("then")
    else:
        LOG.append("else")
    flush("temporary on the left")
    if kept is not fresh("right"):
        LOG.append("then")
    flush("temporary on the right")
    if fresh("a") is fresh("b"):
        LOG.append("then")
    else:
        LOG.append("else")
    flush("two temporaries")
    flush("as a value", fresh("a") is fresh("b"), fresh("c") is not None)
    flush("in a chain", fresh("a") is not fresh("b") is not None)
    flush("in and", fresh("a") is None and fresh("b") is None, fresh("c") is not None and fresh("d") is None)
    while fresh("turn") is None:
        LOG.append("never")
    flush("while")
    flush("nothing made", nothing("a") is nothing("b"), nothing("c") is not None)


class Body:
    LOG.append("body")
    marker: object = None
    answer = marker is None
    other = marker is not None
    if marker is None:
        chosen = "none"
    else:
        chosen = "some"


flush("the class body ran")


def names() -> None:
    flush("class body", Body.answer, Body.other, Body.chosen)
    value: object = None
    del value
    try:
        if value is None:  # noqa: F821  # the deleted local is the row
            LOG.append("never")
    except UnboundLocalError:
        flush("unbound local")
    cell: object = None

    def inner() -> bool:
        return cell is None and cell is not NotImplemented

    flush("cell", inner())
    cell = NotImplemented
    flush("cell changed", inner())


# ---- membership of two strs ------------------------------------------------------------------------------------------
WORDS: list[str] = ["", "a", "b", "ab", "ba", "abc", "aab", "\u0105", "\u0104\u0145", "a\u0105b", "\u0105\u0105", "\U0001f600",
                    "a\U0001f600", "\U0001f600\U0001f601", "\ud800", "\udc00", "\ud800\udc00", "\U00010000", "x" * 40 + "y", "y" * 3]


def table() -> None:
    for hay in WORDS:
        row = "".join("1" if needle in hay else "0" for needle in WORDS)
        other = "".join("0" if needle not in hay else "1" for needle in WORDS)
        print("in", WORDS.index(hay), row, row == other)


def str_forms(needle: str, hay: str) -> None:
    flush("value", needle in hay, needle not in hay, type(needle in hay).__name__)
    if needle in hay:
        LOG.append("then")
    else:
        LOG.append("else")
    if needle not in hay:
        LOG.append("then")
    else:
        LOG.append("else")
    flush("conditions")
    flush("order", worded("needle", needle) in worded("hay", hay), worded("needle", needle) not in worded("hay", hay))
    flush("and or", needle in hay and hay in needle, needle in hay or hay in needle, not needle in hay)  # noqa: E713  # `not` of a membership is the row
    held = [hay]
    flush("chain", needle in hay in [hay], needle in hay not in [hay], needle < hay in [hay], needle in hay in held, needle < hay in held)
    if needle in hay in held:
        LOG.append("in in")
    if needle < hay in held:
        LOG.append("less in")
    if needle in hay is not None:
        LOG.append("in is-not")
    if worded("needle", needle) not in worded("hay", hay) is not None:
        LOG.append("not-in is-not")
    flush("chains as conditions")
    flush("filter", [w for w in ("a", "q", "", "abc") if w in hay], sum(1 for ch in hay if ch in "abc"), sum(1 for ch in hay if ch not in "abc"))
    position = 0
    while position < len(hay) and hay[position] not in needle:
        position += 1
    flush("while", position)


class Shout(str):
    def __contains__(self, item: object) -> bool:
        LOG.append(f"contains {item!r}")
        return item == "never there"


class Quiet(str):
    def __eq__(self, other: object) -> bool:
        LOG.append("eq")
        return False

    def __hash__(self) -> int:
        LOG.append("hash")
        return 1


class Dying(str):
    def __del__(self) -> None:
        LOG.append(f"-{self}")


def subclasses() -> None:
    flush("a container that answers", "b" in Shout("abc"), "never there" in Shout("abc"), "b" not in Shout("abc"))
    flush("a needle with methods", Quiet("b") in "abc", Quiet("q") in "abc", Quiet("b") not in "abc", "b" in Quiet("abc"))
    if Dying("b") in "abc":
        LOG.append("then")
    flush("a needle that dies")
    if "b" not in Dying("abc"):
        LOG.append("never")
    else:
        LOG.append("else")
    flush("a container that dies")
    flush("both die", Dying("b") in Dying("abc"), Dying("q") not in Dying("abc"))


class Refuses(str):
    def __contains__(self, item: object) -> bool:
        LOG.append(f"refuses {item!r}")
        raise LookupError(item)


class Plain(str):
    pass


class Slotted(str):
    __slots__ = ()


class Late(str):
    pass


def late_answer(self: Late, item: object) -> bool:
    LOG.append(f"late {item!r}")
    return False


def subclasses_in_conditions() -> None:
    hay = Shout("abc")
    if "b" in hay:
        LOG.append("never")
    else:
        LOG.append("else")
    if "never there" in hay:
        LOG.append("then")
    if "b" not in hay:
        LOG.append("then")
    if Shout("b") in hay or "b" in Shout("b"):
        LOG.append("never")
    flush("a container that answers, as conditions")
    if Quiet("b") in "abc" and Quiet("q") not in "abc" and "b" in Quiet("abc"):
        LOG.append("then")
    flush("a needle with methods, as conditions")
    try:
        if "b" in Refuses("abc"):
            LOG.append("never")
    except LookupError:
        flush("a container that fails")
    try:
        if "b" not in Refuses("abc"):
            LOG.append("never")
    except LookupError:
        flush("a container that fails, not in")
    row = ""
    for container in (Plain("abc"), Slotted("abc"), Late("abc")):
        if "b" in container:
            row += "1"
        if "q" not in container:
            row += "2"
        if Plain("b") in container and Slotted("c") in container:
            row += "3"
        if container in "xabcx" and container not in "ab":
            row += "4"
    flush("subclasses that inherit", row)
    late = Late("abc")
    if "b" in late:
        LOG.append("before")
    setattr(Late, "__contains__", late_answer)  # noqa: B010  # a method given to a class that has instances is the row
    if "b" in late:
        LOG.append("never")
    else:
        LOG.append("after")
    if "b" not in late and "b" in "abc" and late in "abc":
        LOG.append("as a needle it is searched for")
    flush("a class that gains its answer")
    delattr(Late, "__contains__")  # noqa: B043  # and taken away again
    if "b" in late:
        LOG.append("again")
    flush("and loses it")


def made_at_run_time() -> None:
    whole = "hay with a needle in it"
    parts = ["nee", "dle"]
    escaped = b"n\xffd".decode("utf-8", "surrogateescape")
    needles: list[str] = ["".join(parts), whole[11:17], "naadla".translate({ord("a"): "e"}), b"needle".decode(), sys.intern("needle"),
                          parts[0] + parts[1], f"{parts[0]}dle", str(b"needle", "ascii"), "NEEDLE".lower(), "needle\0"[:-1], "%s" % "needle"]  # noqa: UP031  # a str made by %-formatting
    row = ""
    for needle in needles:
        row += "1" if needle in whole else "0"
        if needle not in whole:
            row += "!"
        if needle in whole.upper().lower() and whole[4:] not in needle:
            row += "+"
    flush("needles made at run time", row)
    row = ""
    for needle, hay in (("\0", "a\0b"), ("a\0", "a\0b"), ("\0b", "a\0"), ("", "\0"), ("\0\0", "\0"), ("b", "a\0b"), ("\0c", "a\0b\0c"),
                        (escaped, "x" + escaped), ("\udcff", escaped), ("\xff", escaped), (escaped[1:], escaped), ("n", escaped)):
        row += "1" if needle in hay else "0"
        if needle not in hay:
            row += "!"
    flush("NUL and escaped bytes", row)


class Gate:
    def __enter__(self) -> Gate:
        LOG.append("enter")
        return self

    def __exit__(self, *args: object) -> None:
        LOG.append("exit")


def statements(x: object, word: str) -> None:
    assert x is x, "never"
    assert word in word + "s" and word not in "", "never"
    try:
        assert x is None, "an object"
        LOG.append("was none")
    except AssertionError:
        LOG.append("assert failed")
    try:
        assert word not in "words", "found"
        LOG.append("not found")
    except AssertionError:
        LOG.append("assert found")
    flush("assert")
    match x:
        case None:
            LOG.append("case none")
        case _ if x is not None and word in "words":
            LOG.append("guard")
        case _:
            LOG.append("other")
    match word:
        case "none" if x is None:
            LOG.append("guarded none")
        case _ if word not in "sword":
            LOG.append("guard not in")
        case _:
            LOG.append("other word")
    flush("match")
    try:
        if x is None:
            raise KeyError(word)
        if word in "words":
            raise IndexError(word)
    except (KeyError if x is None else IndexError):  # noqa: B030  # a handler's class written as an expression with a test in it
        if x is not None or word in "none":
            LOG.append("handler")
    else:
        if x is not None and word not in "words":
            LOG.append("else")
    finally:
        if x is not None:
            LOG.append("finally an object")
        if word in "none" or word not in "words":
            LOG.append("finally a word")
    flush("try")
    with Gate() as gate:
        if gate is not x and word in "words and nouns":
            LOG.append("with")
        if gate is x or word not in "words and nouns":
            LOG.append("not among them")
    flush("with")
    if noted("a", x) is noted("b", x) is not noted("c", NotImplemented):
        LOG.append("then")
    if numbered("a", 1) < numbered("b", 2) is not noted("c", x):
        LOG.append("less and differs")
    if noted("a", x) is not noted("b", None) == noted("c", None):
        LOG.append("differs and equals")
    flush("chains as conditions")


def members_beside(n: int, word: str, hay: str) -> int:
    total = 0
    for i in range(n):
        if i % 2 == 0:
            total += i
        else:
            total += 7
    if word in hay:
        total += 1000
    for i in range(n):
        total += i + 1
    if word not in hay or hay in word:
        total += 5
    return total


def not_strs() -> None:
    needles: list[object] = [1, None, b"a", ("a",), 1.5, Loud("needle")]
    for needle in needles:
        try:
            flush("never", needle in "abc")   # type: ignore[operator]
        except TypeError:
            flush("refused", type(needle).__name__)
        try:
            if needle not in "abc":   # type: ignore[operator]
                LOG.append("never")
        except TypeError:
            flush("refused not in", type(needle).__name__)
        try:
            if needle in "abc":   # type: ignore[operator]
                LOG.append("never")
            else:
                LOG.append("never either")
        except TypeError:
            flush("refused in a condition", type(needle).__name__)


class Answers:
    """A container whose answer is an object: its truth is asked once."""

    def __init__(self, answer: object) -> None:
        self.answer = answer

    def __contains__(self, item: object) -> object:
        LOG.append("contains")
        return self.answer


class Walked:
    def __iter__(self) -> Iterator[str]:
        LOG.append("iter")
        return iter(("a", "b"))


class Indexed:
    def __getitem__(self, index: int) -> str:
        LOG.append(f"item {index}")
        if index > 1:
            raise IndexError
        return "ab"[index]


def other_containers() -> None:
    flush("list", "a" in ["a", "b"], "ab" in ["a", "b"], "a" not in ["a", "b"])
    flush("tuple", "a" in ("a", "b"), "ab" in ("a", "b"), "ab" not in ("a", "b"))
    flush("set", "a" in {"a", "b"}, "ab" not in {"a", "b"})
    keyed: dict[object, int] = {"a": 1}
    flush("dict", "a" in keyed, 1 in keyed, "b" not in keyed)
    flush("bytes", b"a" in b"abc", 97 in b"abc", b"q" not in b"abc")
    flush("range", 3 in range(5), 7 not in range(5))
    letters: list[str] = ["a", "b"]
    pair: tuple[str, ...] = ("a", "b")
    chosen: set[str] = {"a", "b"}
    flush("a list made before", "a" in letters, "ab" in letters, "a" not in letters)
    flush("a tuple made before", "a" in pair, "ab" in pair, "ab" not in pair)
    flush("a set made before", "a" in chosen, "ab" not in chosen)
    if "a" in letters and "ab" not in pair and "b" in chosen and "a" in keyed:
        LOG.append("then")
    flush("made before, as conditions")
    flush("an object's answer", "a" in Answers(Loud("yes", True)), "a" not in Answers(Loud("no")), "a" in Answers([0]), "a" in Answers(""),
          "a" not in Answers(Loud("yes", True)), "a" in Answers(Loud("no")))
    if "a" in Answers(Loud("yes", True)):
        LOG.append("then")
    if "a" not in Answers(Loud("no")):
        LOG.append("then")
    if "a" in Answers(Loud("no")):
        LOG.append("never")
    else:
        LOG.append("else")
    if "a" not in Answers(Drop("answer")):
        LOG.append("never")
    else:
        LOG.append("else")
    flush("an object's answer, as conditions")
    flush("walked", "b" in Walked(), "q" not in Walked())
    flush("indexed", "b" in Indexed(), "q" in Indexed())   # type: ignore[operator]
    try:
        flush("never", "a" in Loud("no protocol"))   # type: ignore[operator]
    except TypeError:
        flush("no protocol")


asked_nothing()
singletons()
flush("values", as_values(None, None), as_values(None, NotImplemented))
marker = Loud("marker")
in_order(marker, marker)
in_order(marker, None)
operands_that_fail(marker)
loops([marker, Loud("other"), None, marker, None])
flush("typed beside", [typed_beside(n, m) for n in (0, 1, 6) for m in (None, marker)])
flush("generator", list(stream([None, marker, None])))
deaths(Drop("kept"))
flush("after deaths")
names()
table()
str_forms("b", "abc")
str_forms("q", "abc")
str_forms("", "")
str_forms("\U0001f600", "a\U0001f600")
str_forms("a", "ba")
subclasses()
subclasses_in_conditions()
not_strs()
other_containers()
made_at_run_time()
statements(marker, "word")
statements(None, "none")
statements(marker, "noun")
flush("beside two loops", [members_beside(n, word, hay) for n in (0, 1, 6) for word, hay in (("a", "abc"), ("q", "abc"), ("", ""))])
flush("module", marker is marker, marker is not None, "a" in "abc", "q" not in "abc")
if marker is not None and "a" in "abc" and marker is marker:
    LOG.append("then")
if marker is None or "q" in "abc":
    LOG.append("never")
else:
    LOG.append("else")
flush("module conditions")
