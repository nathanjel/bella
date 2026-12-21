# clause: C-6-40
# spec: section 6
# status: P1
# source: Objects/unicodeobject.c (unicode_richcompare, unicode_eq, unicodeiter_next, unicode_getitem, PyUnicode_Contains);
#         Python/bytecodes.c (COMPARE_OP_STR, FOR_ITER); phase 2.5
"""Two strs compared with `==` and `!=`, where the answer decides a branch and where it is a value; a str walked character
by character and read by index; `in` between strs. Strs of every width (ASCII, Latin-1, the BMP, beyond it, a lone
surrogate), empty ones, equal strs that are not one object (built while the program runs), a str's subclass with and
without an `__eq__` of its own, and a str against what is no str. Whether two equal strs are one object is not printed."""
import functools
import operator
from collections.abc import Callable, Iterator

TEXTS: list[str] = ["", "a", "b", "A", "ab", "ba", "abc", "abd", "ab ", " ", ",", ".", "\x00", "a\x00", "a\x00b", "\x7f", "\x80",
                    "\xe9", "e\u0301", "\xdf", "ss", "\xff", "\u0100", "\u20ac", "a\u20ac", "\uffff", "\U00010000",
                    "\U0001f600", "a\U0001f600", "\ud800", "\udfff", "a\ud800", "x" * 100, "x" * 99 + "y", "y" + "x" * 99,
                    "x" * 99, "\xe9" * 40, "\xe9" * 39 + "e", "\u20ac" * 40, "\U0001f600" * 40]


def fresh(text: str) -> str:
    """An equal str that is another object where the implementation can make one."""
    return "".join([ch for ch in text + "!"][:-1])


class Name(str):
    pass


class Folded(str):
    calls: list[str] = []

    def __eq__(self, other: object) -> bool:
        Folded.calls.append(f"eq {str.lower(self)}")
        return isinstance(other, str) and str.lower(self) == str.lower(other)

    def __ne__(self, other: object) -> bool:
        Folded.calls.append(f"ne {str.lower(self)}")
        return not (isinstance(other, str) and str.lower(self) == str.lower(other))

    def __hash__(self) -> int:
        return hash(str.lower(self))


class Declining(str):
    calls = 0

    def __eq__(self, other: object) -> bool:
        Declining.calls += 1
        return NotImplemented

    def __hash__(self) -> int:
        return 0


class Agreeing:
    calls = 0

    def __eq__(self, other: object) -> bool:
        Agreeing.calls += 1
        return True

    def __hash__(self) -> int:
        return 0


class Spelled(str):
    def __iter__(self) -> Iterator[str]:
        return iter(["<", *str.__iter__(self), ">"])

    def __contains__(self, item: object) -> bool:
        return item == "never"


def branches(a: object, b: object) -> str:
    """`==` and `!=` of two values in the places a condition stands: a mark for each."""
    marks = ""
    if a == b:
        marks += "="
    else:
        marks += "-"
    if a != b:
        marks += "!"
    else:
        marks += "-"
    turns = 0
    while a == b and turns < 1:
        turns += 1
    marks += str(turns)
    marks += "t" if a == b else "f"
    marks += str(len([1 for _ in range(2) if a != b]))
    if not a == b:
        marks += "n"
    if a == b or a != b:
        marks += "o"
    if a == b and a != b:
        marks += "X"
    return marks


def values(a: object, b: object) -> str:
    """The same as values, kept and tested afterwards, and through the operator module."""
    same = a == b
    other = a != b
    return f"{same}/{other}/{operator.eq(a, b)}/{operator.ne(a, b)}/{(a == b) is True or (a == b) is False}"


def scan(text: str) -> tuple[int, int, int]:
    """Words, vowels and stops of a text, read character by character."""
    count = 0
    inside = False
    vowels = 0
    stops = 0
    for ch in text:
        if ch in "aeiou":
            vowels += 1
        if ch == " " or ch == "," or ch == ".":
            inside = False
            stops += 1
        elif not inside:
            inside = True
            count += 1
    return count, vowels, stops


def within(needle: object, hay: object) -> bool:
    return needle in hay  # type: ignore[operator]


def at(text: str, index: int) -> str:
    return text[index]


def outcome(f: Callable[[], object]) -> str:
    try:
        return ascii(f())
    except Exception as error:
        return type(error).__name__


def main() -> None:
    print("every pair, a str against an equal one made again:")
    copies = [fresh(t) for t in TEXTS]
    for i, a in enumerate(TEXTS):
        equal = [j for j, b in enumerate(copies) if a == b]
        unequal = sum(1 for b in copies if a != b)
        agree = all(branches(a, b) == ("=-1t0o" if i == j else "-!0f2no") for j, b in enumerate(copies))
        kept = all(values(a, b) == (f"{i == j}/{i != j}/{i == j}/{i != j}/True") for j, b in enumerate(copies))
        print(" ", ascii(a)[:24], len(a), "equal to", equal, "unequal", unequal, "branches", agree, "values", kept)
    print("  itself", all(branches(t, t) == "=-1t0o" and values(t, t) == "True/False/True/False/True" for t in TEXTS))

    print("a str's subclass:")
    for label, left, right in (("name-str", Name("ab"), "ab"), ("str-name", "ab", Name("ab")), ("name-name", Name("ab"), Name("ab")),
                               ("name-other", Name("ab"), "ac"), ("folded-str", Folded("AB"), "ab"), ("str-folded", "ab", Folded("AB")),
                               ("folded-folded", Folded("Ab"), Folded("aB")), ("folded-other", Folded("AB"), "ac"),
                               ("str-folded-other", "ac", Folded("AB")), ("name-folded", Name("ab"), Folded("AB")),
                               ("declining-str", Declining("ab"), "ab"), ("str-declining", "ab", Declining("ab")),
                               ("declining-other", Declining("ab"), "ac")):
        Folded.calls.clear()
        Declining.calls = 0
        print(" ", label, branches(left, right), values(left, right), "folded", len(Folded.calls), Folded.calls[:3],
              "declining", Declining.calls)

    print("a str and what is no str:")
    others: list[object] = [1, 0, 1.5, None, True, b"a", bytearray(b"a"), ("a",), ["a"], {"a"}, {"a": 1}, object, len, 97,
                            Agreeing()]
    for other in others:
        Agreeing.calls = 0
        name = type(other).__name__ if not isinstance(other, type) else "type"
        print(" ", name, branches("a", other), branches(other, "a"), values("a", other), values(other, "a"),
              "agreeing", Agreeing.calls)

    print("walked:")
    for t in TEXTS:
        if len(t) > 8:
            t = t[:3] + t[-3:]
        walked = [ch for ch in t]
        by_index = [t[i] for i in range(len(t))]
        from_end = [t[i] for i in range(-len(t), 0)]
        it = iter(t)
        first = next(it, "none")
        rest = list(it)
        print(" ", ascii(t), len(walked), [ascii(ch) for ch in walked][:6], walked == by_index == from_end == list(t),
              "".join(walked) == t, ascii(first), len(rest), next(it, "over"), [len(ch) for ch in walked] == [1] * len(t),
              list(reversed(t)) == walked[::-1], all(ch == t[i] and not ch != t[i] for i, ch in enumerate(t)),
              sorted(set(walked)) == sorted(set(t)), outcome(functools.partial(at, t, len(t))), outcome(functools.partial(at, t, -len(t) - 1)))
    spelled = Spelled("ab")
    print("  subclass", list(Name("ab")), [ch for ch in Name("ab")], list(spelled), [ch for ch in spelled], spelled[0], len(spelled),
          "".join(spelled), sorted(spelled), tuple(spelled))
    stopped = []
    for ch in "abcdef":
        if ch == "d":
            break
        if ch == "b":
            continue
        stopped.append(ch)
    print("  break and continue", stopped)

    print("in:")
    for needle in ("", "a", "e", "ab", "bc", "abc", "abcd", " ", "\xe9", "\u20ac", "\U0001f600", "\ud800", "x" * 99, "y"):
        print(" ", ascii(needle)[:12], [needle in t for t in TEXTS].count(True), [needle not in t for t in TEXTS].count(True),
              needle in "aeiou", needle in "", needle in needle, needle in Name("abc"), needle in spelled)
    for wrong in (1, None, b"a", ("a",)):
        print(" ", type(wrong).__name__, outcome(functools.partial(within, wrong, "abc")), outcome(functools.partial(within, "a", wrong)))
    print("  never", "never" in spelled, Name("never") in spelled, Folded("NEVER") in spelled, "a" in spelled)

    print("a text read character by character:")
    for text in ("the quick brown fox jumps over the lazy dog, and then it sleeps. " * 3, "", " ", "a", "a.b,c d", "\xe9t\xe9, o\xf9 es-tu.",
                 "\u20ac 5, \U0001f600 ok.", "aeiou" * 7, Name("one two"), fresh("one, two. three")):
        print(" ", ascii(text)[:20], scan(text))


main()
