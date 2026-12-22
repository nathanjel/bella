# clause: C-3-118
# spec: section 3 (functions: a call's arguments bound to the parameters), section 9 (lifetimes; Question 30: A)
# status: P1
# source: Python/ceval.c (initialize_locals: positional arguments first, then keywords, then defaults; _PyEvalFramePushAndInit
#         consumes the references of the arguments), Objects/call.c
"""A call that gives a function exactly its positional parameters, beside the other calls of the same functions. The plain
call is the commonest one, and its binding is the shortest: each parameter takes its argument. Every other call of the same
function (a keyword, a default, a star, too few, too many) binds as it always did, and a function with another kind of
parameter (keyword-only, `*args`, `**kwargs`) binds every call that way. The rows give each function each call and print
what the parameters got, or the exception's class; then the same calls with arguments that say when they die. An argument
the call's own expression made, given by a call written in Python to a function written in Python, belongs to the parameter
alone, so a function that lets go of its parameter ends it there; a caller that is C (`map`, `sorted`, `functools.partial`,
an instance's `__call__`) holds what it gives until the function returns, and so does a name."""
import functools
from collections.abc import Callable, Iterator

log: list[str] = []


class X:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append("dies " + self.name)

    def __repr__(self) -> str:
        return "X(" + self.name + ")"


def none() -> str:
    return "none()"


def one(a: object) -> str:
    return f"one({a!r})"


def two(a: object, b: object) -> str:
    return f"two({a!r}, {b!r})"


def three(a: object, b: object, c: object) -> str:
    return f"three({a!r}, {b!r}, {c!r})"


def defaulted(a: object, b: object = "B", c: object = "C") -> str:
    return f"defaulted({a!r}, {b!r}, {c!r})"


def only(a: object, b: object, /) -> str:
    return f"only({a!r}, {b!r})"


def mixed(a: object, /, b: object, c: object = "C") -> str:
    return f"mixed({a!r}, {b!r}, {c!r})"


def keyword(a: object, *, k: object = "K") -> str:
    return f"keyword({a!r}, k={k!r})"


def star(a: object, *rest: object) -> str:
    return f"star({a!r}, *{rest!r})"


def named(a: object, **others: object) -> str:
    return f"named({a!r}, **{sorted(others.items())!r})"


def wide(a1: int, a2: int, a3: int, a4: int, a5: int, a6: int, a7: int, a8: int, a9: int, a10: int, a11: int, a12: int,
         a13: int, a14: int, a15: int, a16: int, a17: int, a18: int, a19: int, a20: int, a21: int, a22: int, a23: int,
         a24: int, a25: int, a26: int, a27: int, a28: int, a29: int, a30: int, a31: int, a32: int, a33: int) -> str:
    return f"wide({a1}, {a2}, {a17}, {a30}, {a31}, {a32}, {a33})"


def attempt(label: str, call: Callable[[], object]) -> None:
    try:
        print(f"{label}: {call()}")
    except TypeError as e:
        print(f"{label}: {type(e).__name__}")


print("-- what the parameters get")
attempt("none()", lambda: none())
attempt("none(1)", lambda: none(1))  # type: ignore[call-arg]
attempt("none(*())", lambda: none(*()))
attempt("none(**{})", lambda: none(**{}))
attempt("one(1)", lambda: one(1))
attempt("one()", lambda: one())  # type: ignore[call-arg]
attempt("one(1, 2)", lambda: one(1, 2))  # type: ignore[call-arg]
attempt("one(a=1)", lambda: one(a=1))
attempt("one(b=1)", lambda: one(b=1))  # type: ignore[call-arg]
attempt("one(1, a=2)", lambda: one(1, a=2))  # type: ignore[misc]
attempt("one(*[1])", lambda: one(*[1]))
attempt("one(*[1, 2])", lambda: one(*[1, 2]))
attempt("one(**{'a': 1})", lambda: one(**{"a": 1}))
attempt("two(1, 2)", lambda: two(1, 2))
attempt("two(1)", lambda: two(1))  # type: ignore[call-arg]
attempt("two(1, 2, 3)", lambda: two(1, 2, 3))  # type: ignore[call-arg]
attempt("two(1, b=2)", lambda: two(1, b=2))
attempt("two(b=2, a=1)", lambda: two(b=2, a=1))
attempt("two(1, a=2)", lambda: two(1, a=2))  # type: ignore[call-arg, misc]
attempt("two(*(1, 2))", lambda: two(*(1, 2)))
attempt("two(1, *[2])", lambda: two(1, *[2]))
attempt("two(*[1], **{'b': 2})", lambda: two(*[1], **{"b": 2}))
attempt("two(None, None)", lambda: two(None, None))
attempt("two(a name, one(two(1, 2)))", lambda: two(type(two).__name__, one(two(1, 2))))
attempt("three(1, 2, 3)", lambda: three(1, 2, 3))
attempt("three(1, 2)", lambda: three(1, 2))  # type: ignore[call-arg]
attempt("three(1, 2, 3, 4)", lambda: three(1, 2, 3, 4))  # type: ignore[call-arg]
attempt("three(1, 2, c=3)", lambda: three(1, 2, c=3))
attempt("defaulted(1)", lambda: defaulted(1))
attempt("defaulted(1, 2)", lambda: defaulted(1, 2))
attempt("defaulted(1, 2, 3)", lambda: defaulted(1, 2, 3))
attempt("defaulted(1, 2, 3, 4)", lambda: defaulted(1, 2, 3, 4))  # type: ignore[call-arg]
attempt("defaulted()", lambda: defaulted())  # type: ignore[call-arg]
attempt("defaulted(1, c=3)", lambda: defaulted(1, c=3))
attempt("only(1, 2)", lambda: only(1, 2))
attempt("only(1)", lambda: only(1))  # type: ignore[call-arg]
attempt("only(1, b=2)", lambda: only(1, b=2))  # type: ignore[call-arg]
attempt("only(*[1, 2])", lambda: only(*[1, 2]))
attempt("mixed(1, 2)", lambda: mixed(1, 2))
attempt("mixed(1, 2, 3)", lambda: mixed(1, 2, 3))
attempt("mixed(1, b=2)", lambda: mixed(1, b=2))
attempt("mixed(a=1, b=2)", lambda: mixed(a=1, b=2))  # type: ignore[call-arg]
attempt("keyword(1)", lambda: keyword(1))
attempt("keyword(1, k=2)", lambda: keyword(1, k=2))
attempt("keyword(1, 2)", lambda: keyword(1, 2))  # type: ignore[call-arg]
attempt("star(1)", lambda: star(1))
attempt("star(1, 2, 3)", lambda: star(1, 2, 3))
attempt("star()", lambda: star())  # type: ignore[call-arg]
attempt("named(1)", lambda: named(1))
attempt("named(1, z=2, y=3)", lambda: named(1, z=2, y=3))
attempt("named(1, 2)", lambda: named(1, 2))  # type: ignore[call-arg]
attempt("wide(1..33)", lambda: wide(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26,
                                    27, 28, 29, 30, 31, 32, 33))
attempt("wide(1..32)", lambda: wide(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23,  # type: ignore[call-arg]
                                    24, 25, 26, 27, 28, 29, 30, 31, 32))

print("-- the defaults given later")
defaulted.__defaults__ = ("x", "y")
attempt("defaulted(1)", lambda: defaulted(1))
attempt("defaulted(1, 2, 3)", lambda: defaulted(1, 2, 3))
defaulted.__defaults__ = None
attempt("defaulted(1, 2, 3) with none", lambda: defaulted(1, 2, 3))
attempt("defaulted(1, 2) with none", lambda: defaulted(1, 2))
two.__defaults__ = ("late",)
attempt("two(1) with one", lambda: two(1))  # type: ignore[call-arg]
attempt("two(1, 2) with one", lambda: two(1, 2))
two.__defaults__ = ("x", "y", "z")
attempt("two() with three", lambda: two())  # type: ignore[call-arg]
attempt("two(1) with three", lambda: two(1))  # type: ignore[call-arg]
attempt("two(1, 2) with three", lambda: two(1, 2))
two.__defaults__ = None
attempt("two(1) again", lambda: two(1))  # type: ignore[call-arg]
two.__kwdefaults__ = {"b": "keyword's", "k": "other"}
attempt("two(1) with keyword defaults", lambda: two(1))  # type: ignore[call-arg]
attempt("two(1, 2) with keyword defaults", lambda: two(1, 2))
two.__kwdefaults__ = None

print("-- through other callers")
attempt("partial(two, 1)(2)", lambda: functools.partial(two, 1)(2))
attempt("partial(two, 1)()", lambda: functools.partial(two, 1)())  # type: ignore[call-arg]
attempt("map(one, [1, 2])", lambda: list(map(one, [1, 2])))
attempt("map(two, [1], [2])", lambda: list(map(two, [1], [2], strict=True)))
attempt("sorted([10, 9, 2], key=one)", lambda: sorted([10, 9, 2], key=one))
attempt("max([10, 9, 2], key=one)", lambda: max([10, 9, 2], key=one))
attempt("filter(one, [0, 1])", lambda: list(filter(one, [0, 1])))
attempt("reduce(two)", lambda: functools.reduce(two, [1, 2, 3], "start"))


class Holder:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append("dies " + self.name)

    def method(self, a: object, b: object) -> str:
        return f"{self.name}.method({a!r}, {b!r})"

    def keeps(self, a: object) -> None:
        del a
        log.append("after a")

    def leaves(self) -> None:
        del self
        log.append("after self")

    @staticmethod
    def static(a: object, b: object) -> str:
        return f"static({a!r}, {b!r})"

    @classmethod
    def of_class(cls, a: object) -> str:
        return f"{cls.__name__}.of_class({a!r})"


holder = Holder("h")
attempt("h.method(1, 2)", lambda: holder.method(1, 2))
attempt("h.method(1)", lambda: holder.method(1))  # type: ignore[call-arg]
attempt("Holder.method(h, 1, 2)", lambda: Holder.method(holder, 1, 2))
attempt("Holder.method(1, 2)", lambda: Holder.method(1, 2))  # type: ignore[call-arg]
attempt("h.static(1, 2)", lambda: holder.static(1, 2))
attempt("Holder.static(1)", lambda: Holder.static(1))  # type: ignore[call-arg]
attempt("h.of_class(1)", lambda: holder.of_class(1))
attempt("Holder.of_class(1, 2)", lambda: Holder.of_class(1, 2))  # type: ignore[call-arg]
bound = holder.method
attempt("bound(1, 2)", lambda: bound(1, 2))
alias = two
attempt("alias(1, 2)", lambda: alias(1, 2))
attempt("alias(1)", lambda: alias(1))  # type: ignore[call-arg]


class Called:
    def __call__(self, a: object, b: object) -> str:
        return f"called({a!r}, {b!r})"


class Gives:
    def __get__(self, obj: object, cls: type | None = None) -> Callable[[object, object], str]:
        return two


class Has:
    given = Gives()


attempt("Called()(1, 2)", lambda: Called()(1, 2))
attempt("Called()(1)", lambda: Called()(1))  # type: ignore[call-arg]
attempt("Has().given(1, 2)", lambda: Has().given(1, 2))
attempt("Has.given(1, 2)", lambda: Has.given(1, 2))
attempt("(lambda a, b: ...)(1, 2)", lambda: (lambda a, b: f"lambda({a!r}, {b!r})")(1, 2))
attempt("(lambda a, b: ...)(1)", lambda: (lambda a, b: f"lambda({a!r}, {b!r})")(1))  # type: ignore[call-arg]


def drops(a: object, b: object) -> None:
    del a
    log.append("after a")
    del b
    log.append("after b")


def rebinds(a: object, b: object) -> None:
    a = None
    log.append("a rebound")
    b = a
    log.append("b rebound" if b is None else "b kept")


def passes(a: object) -> None:
    drops(a, X("made inside"))
    log.append("back in passes")


def captured(a: object) -> Callable[[], object]:
    def inner() -> object:
        return a
    log.append("captured")
    return inner


def drops_default(a: object, b: object = None) -> None:
    del a
    log.append("after a")


def drops_star(a: object, *rest: object) -> None:
    del a
    log.append("after a")
    del rest
    log.append("after rest")


def drops_keyword(a: object, *, k: object) -> None:
    del a
    log.append("after a")
    del k
    log.append("after k")


def down(n: int, x: object) -> None:
    if n:
        down(n - 1, x)
        log.append(f"back at {n}")
        return
    del x
    log.append("bottom")


def yields(a: object, b: object) -> Iterator[str]:
    del a
    yield "first"
    del b
    yield "second"


def drops_one(a: object) -> str:
    del a
    log.append("after a")
    return "key"


def ends(a1: object, a2: object, a3: object, a4: object, a5: object, a6: object, a7: object, a8: object, a9: object,
         a10: object, a11: object, a12: object, a13: object, a14: object, a15: object, a16: object, a17: object,
         a18: object, a19: object, a20: object, a21: object, a22: object, a23: object, a24: object, a25: object,
         a26: object, a27: object, a28: object, a29: object) -> None:
    del a29
    log.append("after the last")
    del a1
    log.append("after the first")


def ends_thirty(a1: object, a2: object, a3: object, a4: object, a5: object, a6: object, a7: object, a8: object, a9: object,
                a10: object, a11: object, a12: object, a13: object, a14: object, a15: object, a16: object, a17: object,
                a18: object, a19: object, a20: object, a21: object, a22: object, a23: object, a24: object, a25: object,
                a26: object, a27: object, a28: object, a29: object, a30: object) -> None:
    del a30
    log.append("after the last")
    del a1
    log.append("after the first")


def ends_packed(a1: object, a2: object, a3: object, a4: object, a5: object, a6: object, a7: object, a8: object, a9: object,
                a10: object, a11: object, a12: object, a13: object, a14: object, a15: object, a16: object, a17: object,
                a18: object, a19: object, a20: object, a21: object, a22: object, a23: object, a24: object, a25: object,
                a26: object, a27: object, a28: object, a29: object, a30: object, a31: object) -> None:
    del a31
    log.append("after the last")
    del a1
    log.append("after the first")


class Drops:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        log.append("dies " + self.name)

    def __call__(self, a: object) -> None:
        del a
        log.append("after a")

    @staticmethod
    def static(a: object) -> None:
        del a
        log.append("after a")

    @classmethod
    def of_class(cls, a: object) -> None:
        del a
        log.append("after a")


def both(a: object, b: object) -> object:
    drops(a, b)
    return None


def new_xs(names: str) -> Iterator[object]:
    for n in names:
        yield X(n)


def raising() -> X:
    log.append("raises")
    raise ValueError


def events(label: str, run: Callable[[], object]) -> None:
    log.clear()
    try:
        run()
    except (TypeError, ValueError) as e:
        log.append(type(e).__name__)
    log.append("row ends")
    print(f"{label}: {', '.join(log)}")
    log.clear()


def with_names() -> None:
    x = X("named")
    drops(x, X("made"))
    log.append("after the call")


def with_cell() -> None:
    inner = captured(X("celled"))
    log.append("returned")
    del inner
    log.append("inner gone")


def generator_row() -> None:
    it = yields(X("a"), X("b"))
    log.append("made")
    for word in it:
        log.append(word)


def saved_method() -> None:
    keeps = Holder("r").keeps
    log.append("saved")
    keeps(X("a"))
    log.append("called")
    del keeps
    log.append("method gone")


def alias_row() -> None:
    lets_go = drops
    lets_go(X("a"), X("b"))
    log.append("after the call")


print("-- when the arguments die")
events("drops(X, X)", lambda: drops(X("a"), X("b")))
events("drops(name, X)", with_names)
events("drops(*[X, X])", lambda: drops(*[X("a"), X("b")]))
events("drops(*(X, X))", lambda: drops(*(X("a"), X("b"))))
events("drops(X, *[X])", lambda: drops(X("a"), *[X("b")]))
events("drops(a=X, b=X)", lambda: drops(a=X("a"), b=X("b")))
events("drops(X, b=X)", lambda: drops(X("a"), b=X("b")))
events("drops(b=X, a=X)", lambda: drops(b=X("b"), a=X("a")))
events("drops(X)", lambda: drops(X("a")))  # type: ignore[call-arg]
events("drops(X, X, X)", lambda: drops(X("a"), X("b"), X("c")))  # type: ignore[call-arg]
events("drops(X, raising()), never called", lambda: drops(X("a"), raising()))
events("rebinds(X, X)", lambda: rebinds(X("a"), X("b")))
events("passes(X)", lambda: passes(X("a")))
events("captured(X)", with_cell)
events("drops_default(X)", lambda: drops_default(X("a")))
events("drops_default(X, X)", lambda: drops_default(X("a"), X("b")))
events("drops_star(X)", lambda: drops_star(X("a")))
events("drops_star(X, X, X)", lambda: drops_star(X("a"), X("b"), X("c")))
events("drops_keyword(X, k=X)", lambda: drops_keyword(X("a"), k=X("k")))
events("down(3, X)", lambda: down(3, X("deep")))
events("yields(X, X)", generator_row)
events("partial(drops, X)(X)", lambda: functools.partial(drops, X("a"))(X("b")))
events("map(drops, [X], [X])", lambda: list(map(drops, [X("a")], [X("b")], strict=True)))
events("Holder().keeps(X)", lambda: Holder("r").keeps(X("a")))
events("h.keeps(X)", lambda: holder.keeps(X("a")))
events("Holder().leaves()", lambda: Holder("r").leaves())
events("Holder.leaves(Holder())", lambda: Holder.leaves(Holder("r")))
events("(lambda a, b: log.append(...))(X, X)", lambda: (lambda a, b: log.append("in the lambda"))(X("a"), X("b")))
events("an alias of drops", alias_row)
events("a saved bound method", saved_method)
events("partial(drops)(X, X)", lambda: functools.partial(drops)(X("a"), X("b")))
events("Drops()(X)", lambda: Drops("i")(X("a")))
events("Drops.static(X)", lambda: Drops.static(X("a")))
events("Drops.of_class(X)", lambda: Drops.of_class(X("a")))
events("map(drops_one, new Xs)", lambda: list(map(drops_one, (X(n) for n in "uv"))))
events("filter(drops_one, new Xs)", lambda: len(list(filter(drops_one, (X(n) for n in "uv")))))
events("sorted(new Xs, key=drops_one)", lambda: len(sorted((X(n) for n in "uv"), key=drops_one)))
events("max(new Xs, key=drops_one)", lambda: log.append("max " + max((X(n) for n in "uv"), key=drops_one).name))
events("reduce(both, new Xs)", lambda: functools.reduce(both, new_xs("uvw")))
events("ends(X, 27 numbers, X)", lambda: ends(X("first"), 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20,
                                               21, 22, 23, 24, 25, 26, 27, 28, X("last")))
events("ends_thirty(X, 28 numbers, X)", lambda: ends_thirty(X("first"), 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17,
                                                             18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, X("last")))
events("ends_packed(X, 29 numbers, X)", lambda: ends_packed(X("first"), 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17,
                                                             18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, X("last")))
events("ends(X, 26 numbers, X)", lambda: ends(X("first"), 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,  # type: ignore[call-arg]
                                               16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, X("last")))
