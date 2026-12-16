"""Review A61 (codex gpt-6.3-astra, `20c92f8..6ee4f05`: name stores' lines, typed bodies' specialised calls, try/except*'s
lines and release, an instance's death, the collector's walks): the findings fixed, each a program compiled and run beside
CPython.

* RL-1225 (`82d39dd`): PREP_RERAISE_STAR lets go of the original group in the handler that caught it, which the emitter
  names (a catch's PyError, or a generator's row), not one found by identity: a `finally`'s pending exception re-raised
  into a nested except* is the same object, and its row was emptied (a generator's abort);
* RL-1226, RL-1228, RL-1230 (older; RL-1222's class): an augmented name's load and store, an unpacking, a name's deletion at
  the target's position, swept over every kind of store, delete and unpacking with its target on another line;
* RL-1224, RL-1234 (older): a match's own work keeps the line in force (a class's closing stores, an except* clause's name
  clean-up after a case body), and a temporary subject dies where CPython's stack lets it go; the line in force after each
  kind of compound statement, swept; a guarded last case failing in a sub-pattern on a later line, swept for D-52;
* RL-1227, RL-1232 (older, exotic; the model first): a class's shared keys in its `__static_attributes__` tuple's order,
  exact strs only; a split dict given a key it has as a str subclass's object stays split;
* RL-1233 (older, exotic): a class body's `del name` turns any failure of its namespace's `__delitem__` into NameError."""
from __future__ import annotations

from pipeline.tests.test_loop_regions import same_regions
from pipeline.tests.test_typed_slice import _HAVE_CXX


def test_rl_1225_the_handler_that_caught_the_original_lets_it_go() -> None:
    """The finding (a `finally` with a yield re-raises its pending exception into an except* with none) and its three
    controls; two rows holding the same object (the except* clause yields too); a generator resumed by `throw` inside the
    caller's handler of the very exception it catches, with and without a yield in the clause: the caller's exception stays
    handled. A finaliser on the exception shows where it dies."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import sys
        from collections.abc import Callable, Generator, Iterator


        class Loud(ValueError):
            def __del__(self) -> None:
                print("  loud dies")


        def reraising() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise
                    except* ValueError:
                        pass
            except ValueError:
                yield 2


        def raising_anew() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise Loud
                    except* ValueError:
                        pass
            except ValueError:
                yield 2


        def plain_except() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise
                    except ValueError:
                        pass
            except ValueError:
                yield 2


        def two_rows() -> Iterator[int]:
            try:
                try:
                    raise Loud
                finally:
                    yield 1
                    try:
                        raise
                    except* ValueError:
                        yield 10
            except ValueError:
                yield 2


        def nested_finally() -> Iterator[int]:
            try:
                try:
                    try:
                        raise Loud
                    finally:
                        yield 1
                        try:
                            raise
                        except* ValueError:
                            pass
                finally:
                    yield 3
            except ValueError:
                yield 2


        makers: list[Callable[[], Iterator[int]]] = [reraising, raising_anew, plain_except, two_rows, nested_finally]
        for make in makers:
            print(make.__name__)
            print(" ", list(make()))
            print("  after")


        def catching() -> Generator[int]:
            while True:
                try:
                    yield 0
                except* ValueError:
                    print("  caught in the generator")


        def catching_with_a_yield() -> Generator[int]:
            try:
                yield 0
            except* ValueError:
                yield 1
            yield 2


        print("thrown")
        g = catching()
        next(g)
        try:
            raise Loud
        except ValueError as e:
            print("  gave", g.throw(e))
            print("  still handled:", sys.exception() is e)
        print("  after")
        g.close()

        print("thrown into a clause with a yield")
        h = catching_with_a_yield()
        next(h)
        try:
            raise Loud
        except ValueError as e:
            print("  gave", h.throw(e))
            print("  still handled:", sys.exception() is e)
            print("  gave", next(h))
            print("  still handled:", sys.exception() is e)
        print("  after")
        h.close()
    ''', {}, typed=frozenset())


def test_rl_1226_1228_1230_stores_deletes_and_unpackings_at_their_targets_lines() -> None:
    """Each row replaces or deletes a value whose finaliser warns at stacklevel=2, or fails an unpacking, with the target on
    another line than the statement's start and the value's: plain, augmented, tuple, starred, nested, for and with targets,
    deletes, a global, a cell, a class body and the module (generated by the session's sweep, 2026-12-15)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings
        from collections.abc import Iterator
        from contextlib import contextmanager


        def shown(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
            print(f"  {message} at {lineno}")


        warnings.showwarning = shown
        warnings.simplefilter("always")


        class Old:
            def __init__(self, label: str) -> None:
                self.label = label

            def __add__(self, other: int) -> "Old":
                return Old(self.label + "+")

            def __del__(self) -> None:
                warnings.warn(self.label + " dies", stacklevel=2)


        @contextmanager
        def pair() -> Iterator[tuple[Old, Old]]:
            yield Old("w1"), Old("w2")


        def failing(f: "object") -> None:
            try:
                f()  # type: ignore[operator]
            except ValueError as e:
                tb = e.__traceback__
                lines: list[int] = []
                while tb is not None:
                    lines.append(tb.tb_lineno)
                    tb = tb.tb_next
                print("  ValueError at", lines[1:])


        g: Old = Old("g0")


        def row0() -> None:
            x: Old = Old("p0")
            n: int = 0
            (
                x
            ) = (
                Old("p1")
            )


        print('plain')
        row0()


        def row1() -> None:
            x: Old = Old("a0")
            n: int = 0
            (
                x
            ) += 1


        print('augmented')
        row1()


        def row2() -> None:
            x: Old = Old("t0")
            y: Old = Old("u0")
            n: int = 0
            (
                x,
                y,
            ) = (
                Old("t1"), Old("u1")
            )


        print('tuple')
        row2()


        def row3() -> None:
            x: Old = Old("s0")
            y: list[Old] = [Old("r0")]
            n: int = 0
            (x,
             *y) = [
                Old("s1"), Old("r1")]


        print('starred')
        row3()


        def row4() -> None:
            x: Old = Old("n0")
            y: Old = Old("m0")
            z: Old = Old("k0")
            n: int = 0
            (x, (
                y,
                z)) = (
                Old("n1"), (Old("m1"), Old("k1")))


        print('nested')
        row4()


        def row5() -> None:
            x: Old = Old("f0")
            y: Old = Old("e0")
            n: int = 0
            for (
                x,
                y
            ) in [(Old("f1"), Old("e1")), (Old("f2"), Old("e2"))]:
                n = n


        print('for')
        row5()


        def row6() -> None:
            x: Old = Old("c0")
            y: Old = Old("d0")
            n: int = 0
            with pair() as (
                x,
                y
            ):
                n = n


        print('with')
        row6()


        def row7() -> None:
            x: Old = Old("x0")
            y: Old = Old("y0")
            n: int = 0
            del (
                x,
                y)


        print('delete')
        row7()


        def row8() -> None:
            x: Old = Old("o0")
            n: int = 0
            del (
                x
            )


        print('delete one')
        row8()


        def row9() -> None:
            global g
            n: int = 0
            (
                g
            ) = (
                Old("g1"))
            (
                g
            ) += 1


        print('global')
        row9()


        def row10() -> None:
            x: Old = Old("l0")
            n: int = 0

            def inner() -> Old:
                return x
            (
                x
            ) = (
                Old("l1"))
            del (
                x
            )


        print('cell')
        row10()


        def row11() -> None:
            n: int = 0

            def f() -> None:
                values: list[int] = [1]
                (
                    left,
                    right,
                ) = (
                    values
                )
            failing(f)


        print('unpack short')
        row11()


        def row12() -> None:
            n: int = 0

            def f() -> None:
                values: list[int] = [1]
                (left, middle,
                 *right) = (
                    values)
            failing(f)


        print('unpack starred short')
        row12()


        def row13() -> None:
            n: int = 0

            def f() -> None:
                for (
                    left,
                    right
                ) in (
                    [[1]]
                ):
                    pass
            failing(f)


        print('unpack for')
        row13()


        class Body:
            x: Old = Old("b0")
            (
                x
            ) = (
                Old("b1"))
            (
                x
            ) += 1
            del (
                x
            )


        print("module")
        (
            g
        ) = (
            Old("g2"))
        del (
            g
        )
        print("end")
    ''', {}, typed=frozenset({"Old.__add__", "Old.__init__", "row0", "row1"}))


def test_rl_1224_1234_a_match_keeps_the_line_in_force() -> None:
    """A temporary subject's death where CPython's stack lets it go (the body's first line after a case that works on a
    copy; the last case's pattern line, matched or not), the line in force after a function's, a class body's and an except*
    clause's last match, matched and not."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings
        from collections.abc import Iterator


        def shown(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
            print(f"  {message} at {lineno}")


        warnings.showwarning = shown
        warnings.simplefilter("always")


        class Old:
            __match_args__ = ("label",)

            def __init__(self, label: str) -> None:
                self.label = label

            def __del__(self) -> None:
                warnings.warn(self.label + " dies", stacklevel=2)


        class Leaf(ValueError):
            def __del__(self) -> None:
                warnings.warn("leaf dies", stacklevel=2)


        class Recording(dict[str, object]):
            def __setitem__(self, key: str, value: object) -> None:
                if key == "__static_attributes__":
                    warnings.warn("class closes", stacklevel=2)
                super().__setitem__(key, value)


        class Watching(type):
            @classmethod
            def __prepare__(mcs, name: str, bases: tuple[type, ...], /, **kw: object) -> Recording:
                return Recording()


        def make(label: str) -> object:
            return Old(label)


        def subjects(k: int, flag: bool) -> None:
            match make(
                "s" + str(k)
            ):
                case Old(
                    "s0"
                ):
                    print("  value")
                    print("  value, second line")
                case Old(label=
                         "s1") if (
                    flag
                ):
                    print("  guarded")
                case Old(label=x) if x == "s2":
                    print("  captured", x)
                case [
                    a,
                    b
                ]:
                    print("  sequence")
            print("  after")


        def no_case(k: int) -> None:
            match make(
                "n" + str(k)
            ):
                case 1:
                    print("  one")
                case Old(
                    label="never"
                ):
                    print("  never")
            print("  after")


        def guard_fails(k: int) -> None:
            match [make("q" + str(k))]:
                case [
                    a
                ] if (
                    k > 5
                ):
                    print("  big")


        def ending(k: int) -> None:
            held = Old("h" + str(k))
            match k:
                case 0:
                    print("  zero")
                    held = held
                case _:
                    print("  other")


        def star(k: int) -> None:
            try:
                raise ExceptionGroup("g", [Leaf()])
            except* ValueError as caught:
                caught = ExceptionGroup("eg", [Leaf()])
                match k:
                    case 1:
                        pass
                    case 2:
                        print("  two")


        for k in range(4):
            print("subjects", k)
            subjects(k, k == 1)
        for k in range(2):
            print("no case", k)
            no_case(k)
        for k in (3, 7):
            print("guard", k)
            guard_fails(k)
        for k in range(2):
            print("ending", k)
            ending(k)
        for k in (1, 2, 3):
            print("star", k)
            star(k)

        print("class")


        class Closing(metaclass=Watching):
            match 1:
                case 1:
                    value = True
                    other = False


        class Unmatched(metaclass=Watching):
            match int("2"):
                case 1:
                    value = True
        print("end")
    ''', {}, typed=frozenset({"Old.__init__", "make"}))


def test_rl_1224_the_line_in_force_after_each_compound_statement() -> None:
    """A class body ending with each kind of compound statement: its closing stores see the line CPython has in force there,
    through a namespace that warns at stacklevel=2."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings


        def shown(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
            print(f"  {message} at {lineno}")


        warnings.showwarning = shown
        warnings.simplefilter("always")


        class Recording(dict[str, object]):
            def __setitem__(self, key: str, value: object) -> None:
                if key == "__static_attributes__":
                    warnings.warn("closes", stacklevel=2)
                super().__setitem__(key, value)


        class Watching(type):
            @classmethod
            def __prepare__(mcs, name: str, bases: tuple[type, ...], /, **kw: object) -> Recording:
                return Recording()


        class Quiet:
            def __enter__(self) -> "Quiet":
                return self

            def __exit__(self, *args: object) -> None:
                return None


        print("for")


        class EndsInFor(metaclass=Watching):
            for i in range(
                2
            ):
                j = i


        print("for else")


        class EndsInForElse(metaclass=Watching):
            for i in range(2):
                j = i
            else:
                k = 1


        print("while")


        class EndsInWhile(metaclass=Watching):
            n = 2
            while (
                n
            ):
                n -= 1


        print("if")


        class EndsInIf(metaclass=Watching):
            if (
                True
            ):
                a = 1
                b = 2


        print("else")


        class EndsInElse(metaclass=Watching):
            if bool(int("0")):
                a = 1
            else:
                b = 2


        print("with")


        class EndsInWith(metaclass=Watching):
            with Quiet() as (
                q
            ):
                a = 1


        print("try")


        class EndsInTry(metaclass=Watching):
            try:
                a = 1
            except ValueError:
                b = 2


        print("try caught")


        class EndsInCaught(metaclass=Watching):
            try:
                raise ValueError
            except ValueError:
                b = 2


        print("try else")


        class EndsInTryElse(metaclass=Watching):
            try:
                a = 1
            except ValueError:
                b = 2
            else:
                c = 3


        print("finally")


        class EndsInFinally(metaclass=Watching):
            try:
                a = 1
            finally:
                b = 2


        print("named handler")


        class EndsInNamed(metaclass=Watching):
            try:
                raise ValueError
            except ValueError as e:
                b = 2


        print("nested match")


        class EndsInNested(metaclass=Watching):
            match 1:
                case 1:
                    match int("2"):
                        case 3:
                            a = 1


        print("end")
    ''', {}, typed=frozenset())



def test_rl_1224_a_guarded_last_case_lets_its_subject_go_at_cpythons_line() -> None:
    """D-52's measure (Question 93, 2026-12-16): a temporary subject that warns at its death, the last case guarded and
    failing in a sub-pattern written on a later line (a class keyword's list, a second keyword, a mapping key, an
    or-pattern, a list class pattern, a class sub-pattern, a starred item, an as-capture) or in a guard on a later line:
    each lets the subject go at the case pattern's line, as CPython's fail pop does (`emit_and_reset_fail_pop` at the
    pattern's location). The residue drafted for the question in this shape was inferred from the desugaring's code and
    is none; D-52 has the other one alone."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings


        class Inner:
            def __init__(self, n: int) -> None:
                self.n = n


        class Subject:
            def __init__(self, items: list[int], extra: dict[str, int], inner: Inner) -> None:
                self.items = items
                self.extra = extra
                self.inner = inner

            def __del__(self) -> None:
                warnings.warn("subject", stacklevel=2)


        def show(message: Warning | str, category: type[Warning], filename: str, lineno: int, file: object = None,
                 line: str | None = None) -> None:
            print("  let go at line", lineno)


        warnings.showwarning = show
        warnings.simplefilter("always")


        class K:
            TWO = 2
            NAME = "b"


        def yes() -> bool:
            return True


        def make() -> Subject:
            return Subject([1, 3], {"a": 1}, Inner(5))


        print("a class keyword's list on a later line")
        match make():
            case Subject(
                    items=[
                        1,
                        K.TWO]) if yes():
                print("matched")
        print("a second keyword on a later line")
        match make():
            case Subject(items=[1, 3],
                         extra={
                             "a": 2}) if yes():
                print("matched")
        print("a mapping key on a later line")
        match make():
            case Subject(extra={
                    "a": 1,
                    K.NAME: 2}) if yes():
                print("matched")
        print("an or-pattern's alternatives on later lines")
        match make():
            case Subject(items=(
                    [2, 3]
                    | [1, 2])) if yes():
                print("matched")
        print("a list class pattern on the case's line")
        match make():
            case Subject(items=list(
                    [1, 2])) if yes():
                print("matched")
        print("a class sub-pattern starting on a later line")
        match make():
            case Subject(items=[1, 3],
                         inner=Inner(
                             n=6)) if yes():
                print("matched")
        print("a starred item, the failing item on a later line")
        match make():
            case Subject(items=[
                    1,
                    *rest,
                    2]) if yes():
                print("matched", rest)
        print("an as-capture on a later line")
        match make():
            case Subject(items=(
                    [1, 2] as pair)) if yes():
                print("matched", pair)
        print("a guard failing on a later line")
        match make():
            case Subject(items=[1, 3]) if (
                    not yes()):
                print("matched")
        print("done")
    ''', {})

def test_rl_1227_1232_shared_keys_and_a_split_dicts_keys() -> None:
    """A metaclass's `__static_attributes__` out of sorted order, with a str subclass's entry, twice, and as a list; an
    instance's exposed dict given a key it has, and a new one, as a str subclass's object, by store and by setdefault: the
    values die in CPython's order."""
    if not _HAVE_CXX:
        return
    same_regions('''
        class Logged:
            def __init__(self, label: str) -> None:
                self.label = label

            def __del__(self) -> None:
                print("  del", self.label)


        class Name(str):
            pass


        class Reordering(type):
            def __new__(cls, name: str, bases: tuple[type, ...], ns: dict[str, object]) -> type:
                given = ns.get("given")
                if given is not None:
                    ns["__static_attributes__"] = given
                return super().__new__(cls, name, bases, ns)


        class Reversed(metaclass=Reordering):
            given = ("second", "first")

            def __init__(self) -> None:
                self.first = Logged("first")
                self.second = Logged("second")


        class SubclassEntry(metaclass=Reordering):
            given = (Name("second"), "first")

            def __init__(self) -> None:
                self.first = Logged("first")
                self.second = Logged("second")


        class Twice(metaclass=Reordering):
            given = ("second", "first", "second")

            def __init__(self) -> None:
                self.first = Logged("first")
                self.second = Logged("second")


        class AList(metaclass=Reordering):
            given = ["second", "first"]

            def __init__(self) -> None:
                self.first = Logged("first")
                self.second = Logged("second")


        for cls in (Reversed, SubclassEntry, Twice, AList):
            print(cls.__name__, vars(cls)["__static_attributes__"])
            obj = cls()
            del obj


        class Pair:
            def __init__(self) -> None:
                self.b = Logged("b")
                self.a = Logged("old")


        print("replaced by an equal subclass key")
        pair = Pair()
        pair.__dict__[Name("a")] = Logged("a")
        print(list(pair.__dict__))
        del pair
        print("setdefault of a key it has")
        pair = Pair()
        pair.__dict__.setdefault(Name("a"), Logged("unused"))
        print(list(pair.__dict__))
        del pair
        print("a new subclass key")
        pair = Pair()
        pair.__dict__[Name("c")] = Logged("c")
        print(list(pair.__dict__))
        del pair
        print("setdefault of a new subclass key")
        pair = Pair()
        pair.__dict__.setdefault(Name("c"), Logged("c"))
        print(list(pair.__dict__))
        del pair
        print("end")
    ''', {}, typed=frozenset({"AList.__init__", "Logged.__init__", "Pair.__init__", "Reversed.__init__",
                                  "SubclassEntry.__init__", "Twice.__init__"}))


def test_rl_1233_a_class_bodys_del_name_raises_name_error_for_any_failure() -> None:
    """A namespace whose `__delitem__` raises RuntimeError or KeyError, at a plain `del`, an except* clause's name clean-up
    and a `del` inside a handler: NameError with the name, the handled exception its context, as CPython's."""
    if not _HAVE_CXX:
        return
    same_regions('''
        class Raising(dict[str, object]):
            def __delitem__(self, key: str) -> None:
                raise RuntimeError("from delitem")


        class Missing(dict[str, object]):
            def __delitem__(self, key: str) -> None:
                raise KeyError(key)


        class Checking(type):
            @classmethod
            def __prepare__(mcs, name: str, bases: tuple[type, ...], /, **kw: object) -> dict[str, object]:
                return Raising() if name.startswith("R") else Missing()


        def shown(e: BaseException) -> None:
            lines: list[int | None] = []
            tb = e.__traceback__
            while tb is not None:
                lines.append(tb.tb_lineno)
                tb = tb.tb_next
            print(" ", type(e).__name__, str(e), repr(getattr(e, "name", None)), type(e.__context__).__name__, lines)


        try:
            class RaisingDel(metaclass=Checking):
                x = 1
                del x
        except Exception as e:
            shown(e)

        try:
            class MissingDel(metaclass=Checking):
                x = 1
                del x
        except Exception as e:
            shown(e)

        try:
            class RaisingStar(metaclass=Checking):
                try:
                    raise ValueError
                except* ValueError as caught:
                    pass
        except Exception as e:
            shown(e)

        try:
            class RaisingHandled(metaclass=Checking):
                try:
                    raise KeyError("k")
                except KeyError:
                    x = 1
                    del x
        except Exception as e:
            shown(e)
        print("end")
    ''', {}, typed=frozenset())
