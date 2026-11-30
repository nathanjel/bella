# clause: C-7-101
# spec: section 7
# status: P1
# source: Question 80 (2026-11-30, answered A; spec v0.73): E-02 no longer names inspect.getsource, which reads the source file as CPython does; Lib/inspect.py over co_filename, co_firstlineno and __firstlineno__
"""inspect's source functions (getsource, getsourcelines, getsourcefile, getfile, getcomments, getdoc) over what a program
defines and over the library: functions, nested and decorated ones, lambdas, generator and coroutine functions, a generator
object, classes, nested and local ones, methods through the class and bound, static and class methods, a property and its
getter, a dataclass and the __init__ it generates, a named tuple and its __new__ (no source under CPython either),
functools.wraps and lru_cache, a function after a comment and a one-line one, the module itself, and objects of the library:
a function and a class of textwrap, a built-in function, a C module's function, a built-in type, an int and a code object."""
import collections
import dataclasses
import functools
import inspect
import math
import os
import sys
import textwrap
from collections.abc import Callable, Iterator


def plain(a: int) -> int:
    return a + 1


def decorate(f: Callable[[int], int]) -> Callable[[int], int]:
    return f


@decorate
def decorated(x: int) -> int:
    # a comment in the body
    return x


def outer() -> Callable[[int], int]:
    y = 3

    def inner(z: int) -> int:
        return y + z
    return inner


square: Callable[[int], int] = lambda v: v * v  # noqa: E731
pair: tuple[Callable[[int], int], Callable[[int], int]] = (lambda a: a, lambda b: b)


def gen() -> Iterator[int]:
    yield 1


class Shape:
    """A shape."""
    sides = 0

    def area(self) -> int:
        return 0

    @staticmethod
    def make() -> Shape:
        return Shape()

    @classmethod
    def build(cls) -> Shape:
        return cls()

    @property
    def size(self) -> int:
        return 1

    class Inner:
        pass


@dataclasses.dataclass
class Point:
    x: int
    y: int = 0


Pt = collections.namedtuple("Pt", "a b")


@functools.wraps(plain)
def wrapper(a: int) -> int:
    return plain(a)


@functools.lru_cache
def cached(n: int) -> int:
    return n


# a comment before the function
# on two lines
def commented() -> None:
    pass


def oneliner() -> int: return 1


async def coro() -> int:
    return 1


def keep() -> type:
    class Local:
        def m(self) -> int:
            return 2
    return Local


def own(path: str | None) -> str | None:
    """The file's base name, or `own` for this case's file, wherever the case is run from."""
    if path is None:
        return None
    return "own" if os.path.basename(path) == os.path.basename(__file__) else os.path.basename(path)


def show(name: str, obj: object, whole: bool) -> None:
    try:
        text = inspect.getsource(obj)  # type: ignore[arg-type]
        lines = text.splitlines()
        print(name, "getsource", repr(text) if whole else (len(lines), lines[0]))
    except (OSError, TypeError) as e:
        print(name, "getsource", type(e).__name__)
    try:
        found, first = inspect.getsourcelines(obj)  # type: ignore[arg-type]
        print(name, "getsourcelines", len(found), first, repr(found[0]))
    except (OSError, TypeError) as e:
        print(name, "getsourcelines", type(e).__name__)
    try:
        print(name, "getsourcefile", own(inspect.getsourcefile(obj)))  # type: ignore[arg-type]
    except TypeError as e:
        print(name, "getsourcefile", type(e).__name__)
    try:
        print(name, "getfile", own(inspect.getfile(obj)))  # type: ignore[arg-type]
    except TypeError as e:
        print(name, "getfile", type(e).__name__)
    comments = inspect.getcomments(obj)
    print(name, "getcomments", repr(comments) if whole or comments is None else len(comments))
    doc = inspect.getdoc(obj)
    print(name, "getdoc", repr(doc) if whole or doc is None else doc.splitlines()[0])


Local = keep()
OWN: list[tuple[str, object]] = [
    ("plain", plain), ("decorated", decorated), ("inner", outer()), ("square", square), ("pair[0]", pair[0]),
    ("pair[1]", pair[1]), ("gen", gen), ("gen()", gen()), ("Shape", Shape), ("Shape.area", Shape.area),
    ("Shape().area", Shape().area), ("Shape.make", Shape.make), ("Shape.__dict__['make']", Shape.__dict__["make"]),
    ("Shape.build", Shape.build), ("Shape.size", Shape.size), ("Shape.size.fget", Shape.__dict__["size"].fget),
    ("Shape.Inner", Shape.Inner), ("Point", Point), ("Point.__init__", Point.__init__), ("Pt", Pt), ("Pt.__new__", Pt.__new__),
    ("wrapper", wrapper), ("cached", cached), ("commented", commented), ("oneliner", oneliner), ("coro", coro),
    ("Local", Local), ("Local.m", vars(Local)["m"]), ("plain.__code__", plain.__code__),
]
LIBRARY: list[tuple[str, object]] = [
    ("this module", sys.modules[__name__]), ("textwrap.dedent", textwrap.dedent), ("textwrap.TextWrapper", textwrap.TextWrapper),
    ("textwrap", textwrap), ("len", len), ("math.sqrt", math.sqrt), ("math", math), ("int", int), ("3", 3),
]
for name, obj in OWN:
    show(name, obj, True)
for name, obj in LIBRARY:
    show(name, obj, False)
