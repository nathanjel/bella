"""Review A60 (codex gpt-6.3-astra and a Claude panel, `0319f73..701aec9`: RL-1208's order, folding's common constants, loop
regions): the findings fixed, those commits' own and two older, each a program compiled and run beside CPython, with the
regions the kept C++ shows.

* RL-1218: a method call whose object both arms of a conditional give, in a typed body or a region: the method's temporary
  is declared with the object, before the `if`, not in each arm (wf4 refused the build since RL-1208's fix, `0319f73`);
* RL-1219: a local an `except ... as` deleted is read with a check in a region (`UnboundLocalError`, not the old object);
* RL-1220: a region's CALL_LIST_APPEND guard (`list_tvN`) is one of the emitter's names, so a Python name of that spelling is
  escaped (the C++ did not compile);
* RL-1222 (older; the author's B on Question 91): a name's store, and a class body's own stores, at CPython's lines;
  its residue (Question 92): try/except*'s own work at no line, the original group let go of before the last match;
* RL-1223 (older, `de71c65`): a name narrowed to a program's subclass, as an arm of a conditional or boolean expression,
  builds (wf2 refused it)."""
from __future__ import annotations

from pipeline.tests.test_loop_regions import same_regions
from pipeline.tests.test_typed_slice import _HAVE_CXX


def test_rl_1218_a_conditional_object_of_a_method_call_in_a_region() -> None:
    """`(a if c else b).append(x)` and a nested conditional: L3 hoists the object both arms give, and now its method's
    temporary with it, declared first, so the load after the `if` assigns a declared name and an unwinding call lets go of the
    object before the method (RL-1208)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        def split(n: int) -> None:
            first: list[int] = []
            rest: list[int] = []
            for i in range(n):
                (first if i == 0 else rest).append(i)
            print(first, rest)


        def three(n: int) -> None:
            first: list[int] = []
            second: list[int] = []
            rest: list[int] = []
            for i in range(n):
                (first if i == 0 else (second if i == 1 else rest)).append(i)
            print(first, second, rest)


        class Noisy(list[int]):
            def append(self, item: int) -> None:
                print("append", item)
                super().append(item)


        def chosen(n: int, odd: list[int], even: list[int]) -> None:
            ends: list[int] = []
            for i in range(n):
                (odd if i % 2 == 1 else even).append(i + len(ends))
            print(odd, even)


        split(4)
        three(5)
        chosen(4, Noisy(), [])
        chosen(3, [], Noisy())
    ''', {"split": 1, "three": 1, "chosen": 1})
    # the same in a typed body (RL-1208's declaration is the typed lowering's, so `0319f73` reached typed bodies first)
    same_regions('''
        class Noisy(list[int]):
            def append(self, item: int) -> None:
                print("append", item)
                super().append(item)


        def pick(a: list[int], b: list[int], n: int) -> int:
            for i in range(n):
                (a if i == 0 else b).append(i)
            return n


        x: list[int] = []
        y: list[int] = Noisy()
        print(pick(x, y, 4), x, y)
    ''', {}, typed=frozenset({"pick"}))


def test_rl_1219_a_handlers_name_is_unbound_after_it_in_a_region() -> None:
    """Leaving `except E as err` deletes `err`, a parameter here: a region's read of it after the handler is checked, as the
    boxed loop's, so the second call raises UnboundLocalError at CPython's line (codex's program; mypy refuses a plain read
    of a variable an except clause deleted, not this one)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import traceback


        def read_after_handler(err: Exception, fail: bool) -> None:
            seen: list[object] = []
            if fail:
                try:
                    raise ValueError
                except ValueError as err:
                    pass
            for i in range(2):
                observed = err if i == 0 else None
                seen.append(i)
            print(seen)


        for fail in (False, True):
            try:
                read_after_handler(Exception("initial"), fail)
            except UnboundLocalError as exc:
                assert exc.__traceback__ is not None
                print("unbound", traceback.extract_tb(exc.__traceback__)[-1].lineno)
    ''', {"read_after_handler": 1})


def test_rl_1220_a_name_spelled_as_a_regions_guard_is_escaped() -> None:
    """Parameters named as the guards a region's `append` declares (`list_tvN`, whatever N the lowering gives) compile and keep
    their values."""
    if not _HAVE_CXX:
        return
    params = ", ".join(f"list_tv{k}: int" for k in range(1, 25))
    args = ", ".join(str(k) for k in range(1, 25))
    same_regions(f'''
        def collect({params}) -> list[int]:
            items: list[int] = []
            for i in range(2):
                items.append({" + ".join(f"list_tv{k}" for k in range(1, 25))} + i)
            return items


        print(collect({args}))
    ''', {"collect": 1})


def test_rl_1223_a_narrowed_name_in_a_conditional_expression() -> None:
    """A name mypy narrows to a program's subclass (by a store or `isinstance`) as an arm of a conditional or boolean
    expression typed as the base class: wf2 takes the load (the arm is within the claim), and an arm mypy finds unreachable,
    of a wider type, leaves the expression's temporary object's, as C1's rule says. The builds stopped in wf2."""
    if not _HAVE_CXX:
        return
    same_regions('''
        from __future__ import annotations


        class Node:
            def label(self) -> str:
                return "node"


        class Sub(Node):
            def label(self) -> str:
                return "sub"


        def stored(flag: bool) -> str:
            w = Node()
            w = Sub()
            return (w if flag else Node()).label()


        def walrus(flag: bool) -> str:
            w = Node()
            (w := Sub()).label()
            return (w if flag else Node()).label()


        def checked(w: Node, flag: bool) -> str:
            if isinstance(w, Sub):
                return (w if flag else Node()).label() + (w or Node()).label()
            return w.label()


        def unreachable(w: Node) -> str:
            chosen = Sub() if w is not None else w
            return chosen.label()


        print(stored(True), stored(False), walrus(True), walrus(False))
        print(checked(Sub(), True), checked(Sub(), False), checked(Node(), True), unreachable(Node()))
    ''', {})


def test_rl_1222_a_name_is_stored_at_its_targets_line() -> None:
    """Every kind of name store whose value ends on a later line than its target, the old value's finaliser warning with
    `stacklevel=2` (a `showwarning` printing the line): an assignment, an annotated one, a parenthesised tuple of targets
    over two lines, an augmented one, a `for` target, a `with ... as`, an `import ... as`, a walrus, a match capture, a
    `nonlocal` store, an `except ... as` whose type is on a later line, a module's global. CPython's STORE_FAST, STORE_DEREF,
    STORE_NAME and STORE_GLOBAL carry the target's position (an except clause's, the clause's); six of them said the
    value's last line before (RL-1222)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings
        from collections.abc import Iterator
        from types import TracebackType


        class Noisy:
            def __init__(self, label: str) -> None:
                self.label = label

            def __del__(self) -> None:
                warnings.warn(self.label, stacklevel=2)


        def shown(message: Warning | str, category: type[Warning], filename: str, lineno: int, file: object = None,
                  line: str | None = None) -> None:
            print("line", lineno, str(message))


        def make(label: str) -> Noisy:
            return Noisy(label)


        def several(n: int) -> list[Noisy]:
            return [Noisy(f"item {k}") for k in range(n)]


        class Managed:
            def __enter__(self) -> Noisy:
                return Noisy("entered")

            def __exit__(self, t: type[BaseException] | None, v: BaseException | None, tb: TracebackType | None) -> None:
                return None


        def assign() -> None:
            x: object = Noisy("assign old")
            x = (
                make("assign new")
            )


        def annotated() -> None:
            x: object = Noisy("annotated old")
            y: object = (
                make("y")
            )
            x = y


        def unpacked() -> None:
            a: object = Noisy("a old")
            b: object = Noisy("b old")
            (a,
             b) = make("a new"), make("b new")


        def augmented() -> None:
            s = "s"
            t = Noisy("aug")
            t = None  # type: ignore[assignment]
            s += (
                "t"
            )


        def looped() -> None:
            for x in several(
                2
            ):
                pass


        def within() -> None:
            x: object = Noisy("with old")
            with Managed(
            ) as x:
                pass


        def imported() -> None:
            p: object = Noisy("import old")
            from os import (
                path as p
            )


        def walrus() -> None:
            x: object = Noisy("walrus old")
            if (x := (
                make("walrus new")
            )):
                pass


        def captured(subject: list[object]) -> None:
            x: object = Noisy("capture old")
            match subject:
                case [
                    x
                ]:
                    pass


        def enclosing() -> None:
            x: object = Noisy("cell old")

            def inner() -> None:
                nonlocal x
                x = (
                    make("cell new")
                )
            inner()


        def handler() -> None:
            e: object = Noisy("except old")
            try:
                raise KeyError
            except (
                KeyError
            ) as e:
                pass


        warnings.showwarning = shown
        warnings.simplefilter("always")
        for f in (assign, annotated, unpacked, augmented, looped, within, imported, walrus, enclosing, handler):
            print(f.__name__)
            f()
        captured([make("subject")])
        g: object = Noisy("global old")
        g = (
            make("global new")
        )
        del g
        print("end")
    ''', {}, typed=frozenset({"Managed.__enter__", "Noisy.__init__", "annotated", "assign", "augmented", "make"}))


def test_rl_1222_a_signal_at_a_loops_turn_says_the_targets_line() -> None:
    """The finding's own program and its variants: a signal at a loop's turn, the body's last statement a multi-line store
    (a name, an augmented name, two names, a float, after a subscript store), in a region, a typed body and a boxed loop."""
    # Function entry and the call to range can each catch a tick before the first turn.
    # Wait for the same location twice, without assuming which line the loop reports.
    same_regions('''\
        import signal, traceback
        def interrupt(signum: int, frame: object) -> None:
            global armed, previous
            if not armed: return
            armed = False
            if (entry := traceback.extract_stack()[-2]).name == spin.__name__ and entry.lineno == previous:
                signal.setitimer(signal.ITIMER_REAL, 0)
                raise Interrupted
            previous = (entry.lineno or -1) if entry.name == spin.__name__ else -1; armed = True
        def assign(n: int) -> None:
            ends: list[int] = []
            for i in range(n):
                last = (
                    i
                )

        def augmented(n: int) -> int:
            total = 0
            for i in range(n):
                total += (
                    i
                )
            return total

        def unpacked(n: int) -> int:
            a = 0
            b = 0
            for i in range(n):
                a, b = (
                    i,
                    a
                )
            return a + b

        def floats(n: int) -> float:
            x = 0.0
            for i in range(n):
                x = (
                    x
                    + 1.5
                )
            return x

        def boxed(n: int) -> None:
            seen: dict[int, int] = {}
            for i in range(n):
                seen[0] = i
                last = (
                    seen
                )

        def nested(n: int) -> int:
            k = 0
            for i in range(1):
                for j in range(n):
                    k = (
                        j
                    )
            return k
        class Interrupted(Exception): pass
        armed = False; signal.signal(signal.SIGALRM, interrupt)
        for spin in (assign, augmented, unpacked, floats, boxed, nested, assign):
            try:
                previous = -1; signal.setitimer(signal.ITIMER_REAL, 0.05, 0.05); armed = True
                spin(10**14)
            except Interrupted as exc:
                tb = exc.__traceback__
                lines = []
                while tb is not None:
                    lines.append(tb.tb_lineno)
                    tb = tb.tb_next
                print(spin.__name__, lines)
            finally:
                armed = False
                signal.setitimer(signal.ITIMER_REAL, 0)
    ''', {"assign": 1, "boxed": 1}, typed=frozenset({"augmented"}))


def test_rl_1222_try_except_star_at_cpythons_lines() -> None:
    """RL-1222's residue (the author's fix, Question 92): try/except*'s own work after a clause runs at no line under CPython
    (a finaliser's warning says -1), the name's clean-up at the line in force; the original group dies when the reraise's
    preparation takes it, before the last match is given back (a function's catch lets go of it there, a generator's handler
    before its POP_EXCEPT). Every shape: the whole group matched, a partial match over two clauses, an unnamed clause after one
    that matches nothing, a clause that raises, what is left re-raised, else and finally, a generator that yields inside a
    clause, except* inside a clause and inside a plain handler, and a group thrown into a generator by a handler of it."""
    same_regions('''
        import warnings
        from collections.abc import Generator, Iterator


        def shown(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
            print(f"  line {lineno} {message}")


        warnings.showwarning = shown
        warnings.simplefilter("always")


        class Noisy(Exception):
            def __init__(self, label: str) -> None:
                super().__init__(label)
                self.label = label

            def __del__(self) -> None:
                warnings.warn(f"{self.label} dies", stacklevel=2)


        class Other(Exception):
            def __del__(self) -> None:
                warnings.warn("other dies", stacklevel=2)


        class Group(ExceptionGroup):
            def __del__(self) -> None:
                warnings.warn(f"group {self.message} dies", stacklevel=2)

            def derive(self, excs):  # type: ignore[no-untyped-def]
                return Group(self.message + "'", excs)


        def whole() -> None:
            try:
                raise Group("g", [Noisy("a")])
            except* Noisy as e:
                print("  caught", len(e.exceptions))
                x = 1
            print("  after", x)


        def partial() -> None:
            try:
                raise Group("g", [Noisy("a"), Other()])
            except* Noisy as e:
                print("  noisy", len(e.exceptions))
            except* Other as o:
                print("  other", len(o.exceptions))
            print("  after")


        def unnamed_and_none() -> None:
            try:
                raise Group("g", [Noisy("a")])
            except* Other:
                print("  never")
            except* Noisy:
                print("  noisy")
                y = 2
            print("  after", y)


        def body_raises() -> None:
            try:
                try:
                    raise Group("g", [Noisy("a")])
                except* Noisy as e:
                    print("  raising")
                    raise Noisy("b")
            except Exception as outer:
                tb = outer.__traceback__
                lines = []
                while tb is not None:
                    lines.append(tb.tb_lineno)
                    tb = tb.tb_next
                print("  outer", type(outer).__name__, lines)
                del outer
            print("  after")


        def left_over() -> None:
            try:
                try:
                    raise Group("g", [Noisy("a"), Other()])
                except* Noisy:
                    print("  noisy")
            except ExceptionGroup as rest:
                tb = rest.__traceback__
                lines = []
                while tb is not None:
                    lines.append(tb.tb_lineno)
                    tb = tb.tb_next
                print("  rest", len(rest.exceptions), lines)
                del rest
            print("  after")


        def with_else_finally() -> None:
            for k in range(2):
                try:
                    if k:
                        raise Group("g", [Noisy("a")])
                except* Noisy as e:
                    print("  caught")
                else:
                    print("  else")
                finally:
                    print("  finally")
            print("  after")


        def gen() -> Iterator[int]:
            try:
                raise Group("g", [Noisy("a")])
            except* Noisy as e:
                yield 1
                print("  resumed")
            yield 2


        def generator() -> None:
            for v in gen():
                print("  got", v)
            print("  after")


        def nested() -> None:
            try:
                raise Group("g", [Noisy("a")])
            except* Noisy as e:
                try:
                    raise Group("h", [Other()])
                except* Other as o:
                    print("  inner")
                print("  outer clause")
            print("  after")


        def inside_plain() -> None:
            try:
                raise ValueError
            except ValueError:
                try:
                    raise Group("g", [Noisy("a")])
                except* Noisy as e:
                    print("  caught in a handler")
                print("  handler goes on")
            print("  after")


        def receiver() -> Generator[int, None, None]:
            try:
                yield 1
            except* Noisy as e:
                print("  received", len(e.exceptions))
            yield 2


        def thrown() -> None:
            g = receiver()
            next(g)
            try:
                raise Group("g", [Noisy("t")])
            except Group as eg:
                print("  thrown in:", g.throw(eg))
                try:
                    raise
                except Group as again:
                    print("  re-raised", again.message)
                    del again
                del eg
            print("  after")


        for f in (whole, partial, unnamed_and_none, body_raises, left_over, with_else_finally, generator, nested, inside_plain, thrown):
            print(f.__name__)
            f()
    ''', {}, typed=frozenset())


def test_rl_1222_try_except_star_in_generators_and_a_stack_walk() -> None:
    """The residue's other ways out: in a generator, what is left re-raised out of it, a clause that raises, and a clause that
    yields and then raises (the original group still dies first; a generator's handler with a yield inside keeps what it
    caught in the generator, which prep_reraise_star lets go of there); and a finaliser walking the stack at the statement's
    own work, where CPython's frame has no line (f_lineno None in the walk, -1 in a warning)."""
    same_regions('''
        import logging
        import sys
        import traceback
        import warnings
        from collections.abc import Iterator


        def shown(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
            print(f"  line {lineno} {message}")


        warnings.showwarning = shown
        warnings.simplefilter("always")


        raising: bool = True


        class Noisy(Exception):
            def __init__(self, label: str) -> None:
                super().__init__(label)
                self.label = label

            def __del__(self) -> None:
                warnings.warn(f"{self.label} dies", stacklevel=2)


        class Other(Exception):
            def __del__(self) -> None:
                warnings.warn("other dies", stacklevel=2)


        class Group(ExceptionGroup):
            def __del__(self) -> None:
                warnings.warn(f"group {self.message} dies", stacklevel=2)

            def derive(self, excs):  # type: ignore[no-untyped-def]
                return Group(self.message + "'", excs)


        def partial_out() -> Iterator[int]:
            yield 0
            try:
                raise Group("g", [Noisy("a"), Other()])
            except* Noisy as e:
                print("  noisy in the generator")
            yield 1


        def raising_clause() -> Iterator[int]:
            yield 0
            try:
                raise Group("g", [Noisy("a")])
            except* Noisy as e:
                print("  raising in the generator")
                if raising:
                    raise Noisy("b")
            yield 1


        def unwinding_clause() -> Iterator[int]:
            try:
                raise Group("g", [Noisy("a")])
            except* Noisy as e:
                yield 0
                if raising:
                    raise Noisy("c")
            yield 1


        for make in (partial_out, raising_clause, unwinding_clause):
            print(make.__name__)
            try:
                for v in make():
                    print("  got", v)
            except Exception as exc:
                tb = exc.__traceback__
                lines = []
                while tb is not None:
                    lines.append(tb.tb_lineno)
                    tb = tb.tb_next
                print("  left with", type(exc).__name__, lines)
                del exc
            print("  after")


        class Walking(Exception):
            def __del__(self) -> None:
                for entry in traceback.extract_stack()[-3:-1]:
                    print("  stack", entry.name, entry.lineno)
                logging.getLogger("t").warning("dying")


        def star() -> None:
            try:
                raise ExceptionGroup("g", [Walking()])
            except* Walking as e:
                print("  caught")
            print("  after")


        logging.basicConfig(format="  log %(funcName)s %(lineno)s %(message)s", stream=sys.stdout)
        print("walking")
        star()
    ''', {}, typed=frozenset())


def test_rl_1222_a_class_bodys_own_stores_are_at_cpythons_lines() -> None:
    """A class body's stores of its own, seen by a namespace from `__prepare__` that warns at each store: `__module__`,
    `__qualname__` and `__firstlineno__` at the class code's first line (a decorator's), `__doc__` at the docstring's,
    `__static_attributes__`, `__classdictcell__` and `__classcell__` at the line of the body's last instruction (CPython
    gives them no line of their own)."""
    if not _HAVE_CXX:
        return
    same_regions('''
        import warnings


        class Recording(dict[str, object]):
            def __setitem__(self, key: str, value: object) -> None:
                warnings.warn(key, stacklevel=2)
                super().__setitem__(key, value)


        class Meta(type):
            @classmethod
            def __prepare__(mcs, name: str, bases: tuple[type, ...], /, **kw: object) -> Recording:
                return Recording()


        def deco(c: type) -> type:
            return c


        def shown(message: Warning | str, category: type[Warning], filename: str, lineno: int, file: object = None,
                  line: str | None = None) -> None:
            print("line", lineno, str(message))


        warnings.showwarning = shown
        warnings.simplefilter("always")


        @deco
        class Shown(metaclass=Meta):
            """the docstring"""
            x: int = 1

            def method(self) -> None:
                self.y = 2

            def other(self) -> str:
                return super().__repr__()


        class Plain(metaclass=Meta):
            z = (
                3
            )


        print("end")
    ''', {})
