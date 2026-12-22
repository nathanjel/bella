# clause: C-3-122
# spec: section 3 (calls: a keyword argument given through `**mapping` is bound by its name's text)
# status: P1
# source: Python/getargs.c (find_keyword: the name's pointer, then its text), Python/ceval.c (CALL_FUNCTION_EX),
#         Objects/clinic/bytesobject.c.h, Objects/clinic/unicodeobject.c.h, Objects/listobject.c (list_sort_impl)
"""A keyword's name from a mapping. `data.decode(**options)` gives each value to the parameter its key names, and the key
is a str like any other: one read from a file or put together at run time is equal to the parameter's name without being
the same object. CPython's parser looks for the very object first and compares the text when that misses, so every
callable binds such a name, a built-in's method as a function of the program's. The cases call the built-ins that take
keywords with names made at run time: the codecs' `encoding` and `errors`, the bytes methods' `sep`, `maxsplit`, `keepends`,
`count`, `tabsize`, `delete` and `bytes_per_sep`, `str()`, `bytes()` and `bytearray()` with `object` and `source`, and the
sorts' `key` and `reverse`. A name no parameter has is a TypeError, as is one given by position too; and a function that
takes `**rest` gets the very key the mapping held.
"""
import builtins
from collections.abc import Callable, Mapping
from typing import Protocol


class Called(Protocol):
    def __call__(self, *args: object, **names: object) -> object: ...


def made(name: str) -> str:
    """A str equal to the name and not the object the source's literal is."""
    return "".join([name[:1], name[1:]])


def outcome(call: Callable[[], object]) -> str:
    try:
        return ascii(call())
    except TypeError:
        return "TypeError"
    except ValueError:
        return "ValueError"
    except LookupError:
        return "LookupError"


def method(target: object, name: str) -> Called:
    """The attribute by its name, which tells a checker nothing of its parameters."""
    found: Called = getattr(target, name)
    return found


def through(function: Called, names: Mapping[str, object], *args: object) -> str:
    """The call with the mapping's keywords, for a callable whose parameters are of several types (a checker wants one
    type for a mapping's values)."""
    return outcome(lambda: function(*args, **names))


def codecs_by_name() -> None:
    names: dict[str, str] = {made("encoding"): "ascii", made("errors"): "replace"}
    only_errors: dict[str, str] = {made("errors"): "ignore"}
    print("decode", outcome(lambda: b"a\xffb".decode(**names)), outcome(lambda: b"a\xffb".decode("ascii", **only_errors)))
    print("bytearray decode", outcome(lambda: bytearray(b"a\xffb").decode(**names)))
    print("encode", outcome(lambda: "a\xe9b".encode(**names)), outcome(lambda: "a\xe9b".encode("ascii", **only_errors)))
    print("str", outcome(lambda: str(b"a\xffb", **names)), outcome(lambda: str(b"ab", **only_errors)))
    print("bytes", outcome(lambda: bytes("a\xe9b", **names)), outcome(lambda: bytearray("a\xe9b", **names)))
    source: dict[str, bytes] = {made("source"): b"xy"}
    print("source", outcome(lambda: bytes(**source)), outcome(lambda: bytearray(**source)))
    as_object: dict[str, bytes] = {made("object"): b"xy"}
    print("object", outcome(lambda: str(**as_object)))


def bytes_methods_by_name() -> None:
    sep: dict[str, bytes] = {made("sep"): b" "}
    most: dict[str, int] = {made("maxsplit"): 1}
    print("split", through(method(b"a b c", "split"), sep), through(method(b"a b c", "split"), most),
          outcome(lambda: b"a b c".rsplit(b" ", **most)), through(method(bytearray(b"a b c"), "split"), sep),
          through(method(b"a b c", "rsplit"), {made("sep"): b" ", made("maxsplit"): 1}))
    keep: dict[str, bool] = {made("keepends"): True}
    print("splitlines", outcome(lambda: b"a\nb".splitlines(**keep)), outcome(lambda: bytearray(b"a\nb").splitlines(**keep)))
    count: dict[str, int] = {made("count"): 2}
    print("replace", outcome(lambda: b"aaa".replace(b"a", b"b", **count)), outcome(lambda: bytearray(b"aaa").replace(b"a", b"b", **count)))
    tab: dict[str, int] = {made("tabsize"): 3}
    print("expandtabs", outcome(lambda: b"a\tb".expandtabs(**tab)))
    gone: dict[str, bytes] = {made("delete"): b"b"}
    print("translate", outcome(lambda: b"abc".translate(None, **gone)))
    between: dict[str, str] = {made("sep"): ":"}
    group: dict[str, int] = {made("bytes_per_sep"): 2}
    print("hex", through(method(b"abcd", "hex"), between), outcome(lambda: b"abcd".hex(":", **group)),
          through(method(bytearray(b"abcd"), "hex"), between), through(method(memoryview(b"abcd"), "hex"), between),
          through(method(b"abcd", "hex"), {made("sep"): ":", made("bytes_per_sep"): 2}))


def magnitude(value: int) -> int:
    return abs(value)


def sorts_by_name() -> None:
    by: dict[str, Callable[[int], int]] = {made("key"): magnitude}
    down: dict[str, bool] = {made("reverse"): True}
    values = [1, -3, 2]
    print("sort", through(method(values, "sort"), by), values)
    print("sort reversed", through(method(values, "sort"), down), values)
    print("sort both", through(method(values, "sort"), {made("key"): magnitude, made("reverse"): True}), values)
    print("sorted", through(method(builtins, "sorted"), by, [1, -3, 2]), through(method(builtins, "sorted"), down, [1, -3, 2]),
          outcome(lambda: sorted([1, -3, 2], key=magnitude, **down)))


def names_no_parameter_has() -> None:
    wrong: dict[str, str] = {made("encodings"): "ascii"}
    twice: dict[str, str] = {made("encoding"): "ascii"}
    print("unknown", outcome(lambda: b"x".decode(**wrong)), outcome(lambda: "x".encode(**wrong)), outcome(lambda: bytes("x", **wrong)),
          outcome(lambda: str(b"x", **wrong)))
    print("twice", outcome(lambda: b"x".decode("ascii", **twice)), outcome(lambda: "x".encode("ascii", **twice)),
          outcome(lambda: bytes("x", "ascii", **twice)), outcome(lambda: str(b"x", "ascii", **twice)))
    flag: dict[str, bool] = {made("reversed"): True}
    print("sort", through(method([2, 1], "sort"), flag), through(method(builtins, "sorted"), flag, [2, 1]))
    both: dict[str, str] = {made("encoding"): "ascii", made("errors"): "strict", made("more"): "x"}
    print("too many", outcome(lambda: b"x".decode(**both)))


def program_function(first: str, second: str = "b", *, third: str = "c", **rest: str) -> tuple[str, str, str, list[str]]:
    return first, second, third, sorted(rest)


def the_key_itself(**rest: int) -> list[str]:
    return list(rest)


def functions_of_the_program() -> None:
    given: dict[str, str] = {made("first"): "1", made("third"): "3", made("fourth"): "4"}
    print("function", program_function(**given))
    name = made("counted")
    keys = the_key_itself(**{name: 1})
    print("the key", keys, keys[0] is name)


if __name__ == "__main__":
    codecs_by_name()
    bytes_methods_by_name()
    sorts_by_name()
    names_no_parameter_has()
    functions_of_the_program()
