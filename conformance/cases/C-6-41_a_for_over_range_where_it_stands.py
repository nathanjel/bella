# clause: C-6-41
# spec: section 6 (range), section 2 (the for statement)
# status: P1
# source: Objects/rangeobject.c (range_new, range_from_array, validate_step, compute_range_length, range_iter, rangeiter_next), Python/bytecodes.c (LOAD_GLOBAL, CALL, GET_ITER, FOR_ITER, FOR_ITER_RANGE, END_FOR), Python/codegen.c (codegen_for)
"""A `for` over a call of `range` written where the loop stands, in code with no typed body: the values of each form of the
call, what is left in the variable, and everything a program can put in the way. The name `range` is looked up when the
statement starts and the object found is called, whatever it is: another object under that name in the module, in a
parameter or in a closure is called instead, and one put there by an argument's evaluation or by the body is not (the
builtins' own name given another object is C-6-43). The arguments are converted in order by `__index__` once each; a bool, an int subclass and an int past 62 bits count as
ints. The loop's values come from the iterator and not from the variable, so a store to the variable, its deletion and a
nested loop over the same name change nothing. A compiled program may count such a loop of a function or a lambda in a
register (phase 2.5); a generator's, the module's and a loop with a typed path of its own are stepped as before."""
from collections.abc import Callable, Generator, Iterator


def line(*parts: object) -> None:
    print(*parts)


class Indexed:
    """An argument that is no int: `__index__` gives the number, and says that it ran."""

    def __init__(self, name: str, value: object) -> None:
        self.name = name
        self.value = value

    def __index__(self) -> int:
        line("  __index__", self.name)
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value  # type: ignore[return-value]


class Count(int):
    """An int subclass with an `__index__` of its own, which `range` does not ask (an int is taken as it is)."""

    def __index__(self) -> int:
        line("  Count.__index__")
        return 99


class Noisy:
    def __init__(self, n: int) -> None:
        self.n = n

    def __del__(self) -> None:
        line("  gone", self.n)


def said(name: str, value: int) -> int:
    line("  evaluated", name)
    return value


# ---- the forms of the call --------------------------------------------------------------------

def one(n: int) -> list[object]:
    seen: list[object] = []
    for i in range(n):
        seen.append(i)
    return seen


def two(a: int, b: int) -> list[object]:
    seen: list[object] = []
    for i in range(a, b):
        seen.append(i)
    return seen


def three(a: object, b: object, c: object) -> list[object]:
    seen: list[object] = []
    for i in range(a, b, c):  # type: ignore[call-overload]
        seen.append(i)
        if len(seen) == 6:
            break
    return seen


def forms() -> None:
    line("forms")
    line(" ", one(0), one(1), one(4), one(-3))
    line(" ", two(2, 5), two(5, 2), two(-2, 2), two(3, 3))
    line(" ", three(0, 10, 3), three(10, 0, -3), three(0, 10, -1), three(10, 0, 1), three(1, 2, 100), three(-1, -8, -2))
    edge = 2 ** 61
    for a, b, c in ((edge - 3, edge + 3, 1), (edge - 3, edge, 1), (-edge - 2, -edge + 2, 1), (-edge, -edge - 4, -1),
                    (edge - 1, -edge, -(edge - 1)), (-edge, edge - 1, edge - 1), (0, 2 ** 70, 2 ** 68), (2 ** 64, 2 ** 64 + 3, 1),
                    (2 ** 62 - 2, 2 ** 62 + 2, 1), (-(2 ** 62) + 1, -(2 ** 62) - 3, -1), (0, 5, 2 ** 80), (5, 0, -(2 ** 80)),
                    (2 ** 63 - 2, 2 ** 63 + 2, 1), (0, 2 ** 63, 2 ** 62)):
        got = three(a, b, c)
        line(" ", [v - a for v in got if isinstance(v, int)], [type(v).__name__ for v in got][:2])


def prefix(a: int, b: int, c: int) -> None:
    """The first three values, or all of them when there are fewer: the ranges that lie at the ends of what one word holds."""
    seen: list[int] = []
    for i in range(a, b, c):
        seen.append(i)
        if len(seen) == 3:
            break
    else:
        line("  all of them", [v - a for v in seen])
        return
    line("  the first three", [v - a for v in seen])


def the_ends() -> None:
    line("the ends")
    for bits in (61, 62, 63):
        h = 1 << bits
        prefix(-h + 1, -h, -h)                  # one value, the step the lowest of all
        prefix(h - 2, h - 1, h - 1)             # one value, the step the highest
        prefix(-h, h - 1, 1)                    # the longest range upward
        prefix(h - 1, -h, -1)                   # and downward
        prefix(h - 1, -h, -h)
        prefix(-h, h - 1, h - 1)
        prefix(-h, -h + 1, 1)
        prefix(h - 1, h - 2, -1)
        prefix(h - 1, h, 1)
        prefix(-h, -h - 1, -1)
        prefix(0, h - 1, h - 2)
        prefix(-1, -h, -(h - 1))


def left_over(n: int) -> None:
    for i in range(n):  # noqa: B007 (read after the loop)
        pass
    try:
        line("  after", n, "the variable is", i)
    except UnboundLocalError as exc:
        line("  after", n, type(exc).__name__)


# ---- arguments that are not plain ints ----------------------------------------------------------

def attempt(label: str, *args: object) -> None:
    try:
        seen: list[object] = []
        for i in range(*args):  # type: ignore[call-overload]
            seen.append(i)
            if len(seen) == 5:
                break
        line(" ", label, seen, [type(v).__name__ for v in seen][:1])
    except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        line(" ", label, type(exc).__name__)


def written(label: str, a: object, b: object, c: object) -> None:
    """The three-argument call written out, each argument as it is given."""
    try:
        seen: list[object] = []
        for i in range(a, b, c):  # type: ignore[call-overload]
            seen.append(i)
            if len(seen) == 5:
                break
        line(" ", label, seen, [type(v).__name__ for v in seen][:1])
    except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        line(" ", label, type(exc).__name__)
    try:
        line("  the variable:", i)
    except UnboundLocalError as exc:
        line("  the variable:", type(exc).__name__)


def arguments() -> None:
    line("arguments")
    written("bools", False, True, True)
    written("a bool as the stop", 0, True, 1)
    written("an int subclass", Count(1), Count(4), Count(1))
    written("__index__ three times", Indexed("start", 1), Indexed("stop", 7), Indexed("step", 2))
    written("__index__ once", 0, Indexed("stop", 3), 1)
    written("an __index__ that raises", Indexed("start", 0), Indexed("stop", ZeroDivisionError()), Indexed("step", 1))
    written("an __index__ that gives no int", 0, Indexed("stop", "3"), 1)
    written("a float", 0, 3.0, 1)
    written("a str", 0, "3", 1)
    written("None", 0, None, 1)
    written("a zero step", 0, 3, 0)
    written("a zero step that is False", 0, 3, False)
    written("a zero step from __index__", Indexed("start", 0), Indexed("stop", 3), Indexed("step", 0))
    attempt("no argument")
    attempt("four arguments", 1, 2, 3, 4)
    try:
        for i in range(stop=3):  # type: ignore[call-overload]
            line("  never", i)
    except TypeError as exc:
        line("  a keyword", type(exc).__name__)
    try:
        for i in range(0, 3, step=1):  # type: ignore[call-overload]
            line("  never", i)
    except TypeError as exc:
        line("  a keyword after two", type(exc).__name__)


def written_calls() -> None:
    line("calls as they are written")
    try:
        for i in range():  # type: ignore[call-overload]
            line("  never", i)
    except TypeError as exc:
        line("  no argument, written", type(exc).__name__)
    try:
        for i in range(0, 1, 2, 3):  # type: ignore[call-overload]
            line("  never", i)
    except TypeError as exc:
        line("  four arguments, written", type(exc).__name__)
    for args in ((1, 4), (3, 0, -1), (2,)):
        seen: list[int] = []
        for i in range(*args):
            seen.append(i)
        line("  starred", args, seen)
    bounds = {"start": 1}
    try:
        for i in range(**bounds):  # type: ignore[call-overload]
            line("  never", i)
    except TypeError as exc:
        line("  starred keywords", type(exc).__name__)


def site(n: object) -> list[object]:
    """One loop, given in turn what a counter can take and what it cannot."""
    seen: list[object] = []
    for i in range(n):  # type: ignore[call-overload]
        seen.append(i)
        if len(seen) == 3:
            break
    return seen


def one_site() -> None:
    line("one site")
    for n in (2, Indexed("n", 2), 3, True, 2, 2 ** 70, Count(2), 1, 2 ** 62, 2 ** 62 - 1, 0, -(2 ** 70), 2):
        line(" ", site(n))


def order() -> None:
    line("order")
    for i in range(said("start", 1), said("stop", 4), said("step", 2)):
        line("  turn", i)
    try:
        for i in range(said("start", 0), 1 // said("zero", 0), said("step", 1)):
            line("  never", i)
    except ZeroDivisionError as exc:
        line(" ", type(exc).__name__)


class Bound:
    """An argument that says when it is asked and when it ends."""

    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        line("  index", self.value)
        return self.value

    def __del__(self) -> None:
        line("  the bound", self.value, "ends")


class Walked:
    def __iter__(self) -> Iterator[int]:
        line("  iter")
        return iter([8, 9])


class Standing:
    """An object under the name `range` that says when it is called and when it ends."""

    def __call__(self, n: int) -> Walked:
        line("  called with", n)
        return Walked()

    def __del__(self) -> None:
        line("  the callable ends")


def remove(fail: bool) -> int:
    del globals()["range"]                      # the name held the callable alone: the call's own reference is the last
    if fail:
        raise LookupError
    return 2


def vanishing(fail: bool) -> None:
    globals()["range"] = Standing()
    try:
        for i in range(remove(fail)):
            line("  body", i)
    except LookupError:
        line("  caught")
    finally:
        line("  finally")


def argument_objects() -> None:
    line("arguments that are objects")
    for i in range(Bound(0), Bound(3), Bound(2)):
        line("  turn", i)
    vanishing(False)
    vanishing(True)


def nested_arguments(a: int, b: int) -> None:
    line("arguments with statements of their own")
    for i in range(a if b else 2, (b := b + 1), 1):
        line("  turn", i, b)
    for i in range(len([j for j in range(a + 2)])):
        line("  turn", i)
    for i in range(sum(k for k in range(3)), max(range(6)) + 1):
        for j in range(i - (0 if i else 1), i + (lambda n: n * 2)(1), 2 if i % 2 else 1):
            line("  turn", i, j)


# ---- the name range ----------------------------------------------------------------------------

def other(*args: int) -> list[str]:
    line("  the other range is called with", args)
    return ["x", "y"]


def counting(*args: int) -> Iterator[int]:
    line("  a generator stands for range", args)
    yield 10
    yield 20


def plain() -> list[object]:
    seen: list[object] = []
    for i in range(3):
        seen.append(i)
    return seen


def put(value: object) -> int:
    """Puts another object under the module's name `range` while the call's arguments are evaluated."""
    globals()["range"] = value
    return 3


def restore() -> None:
    globals().pop("range", None)


def during_arguments() -> list[object]:
    seen: list[object] = []
    for i in range(put(other)):                 # the name was looked up before the argument ran
        seen.append(i)
    return seen


def during_the_body() -> list[object]:
    seen: list[object] = []
    for i in range(4):
        if i == 1:
            globals()["range"] = other
        seen.append(i)
    return seen


def as_parameter(range: Callable[[int], list[str]]) -> list[object]:
    seen: list[object] = []
    for i in range(3):
        seen.append(i)
    return seen


def in_a_closure() -> list[object]:
    range = other

    def inner() -> list[object]:
        seen: list[object] = []
        for i in range(2, 4):
            seen.append(i)
        return seen
    return inner()


def assigned_later(n: int) -> list[object]:
    seen: list[object] = []
    try:
        for i in range(n):  # type: ignore[used-before-def]  # noqa: F823 (a local of this function, not yet bound)
            seen.append(i)
    except UnboundLocalError as exc:
        seen.append(type(exc).__name__)
    range = other
    for name in range(n):
        seen.append(name)
    return seen


def the_name() -> None:
    line("the name")
    line(" ", plain())
    globals()["range"] = other
    line(" ", plain())
    globals()["range"] = counting
    line(" ", plain())
    restore()
    line(" ", plain())
    line(" ", during_arguments())
    line(" ", plain())
    restore()
    line(" ", during_the_body())
    line(" ", plain())
    restore()
    line(" ", as_parameter(other))
    line(" ", in_a_closure())
    line(" ", assigned_later(2))


# ---- the variable ------------------------------------------------------------------------------

total = 0
i_global = -1


class Holder:
    def __init__(self) -> None:
        self.at = -1
        self.items = [-1, -1]


def stored_in_the_body() -> list[object]:
    seen: list[object] = []
    for i in range(5):
        seen.append(i)
        i = 100
        seen.append(i)
    return seen


def deleted_in_the_body() -> list[object]:
    seen: list[object] = []
    for i in range(3):
        seen.append(i)
        del i
    try:
        seen.append(i)  # noqa: F821 (deleted above: the error is the row)
    except UnboundLocalError as exc:
        seen.append(type(exc).__name__)
    return seen


def the_same_name_inside() -> list[object]:
    seen: list[object] = []
    for i in range(3):
        for i in range(10, 12):                 # noqa: B020 (the same name is the row)
            seen.append(i)
        seen.append(i)
    return seen


def bounds_from_the_variable() -> list[object]:
    seen: list[object] = []
    for i in range(4):
        for j in range(i + 1, 4):
            seen.append((i, j))
    return seen


def a_bound_changed_in_the_body() -> list[object]:
    seen: list[object] = []
    n = 4
    for i in range(n):
        n = 1
        seen.append(i)
    return seen


def a_global_variable() -> int:
    global i_global
    for i_global in range(3):  # noqa: B007 (read after the loop)
        pass
    return i_global


def a_closure_variable() -> list[object]:
    seen: list[Callable[[], int]] = []
    for i in range(3):
        seen.append(lambda: i)  # noqa: B023 (the cell's last value is the row)
    return [f() for f in seen]


def an_attribute_and_an_item(h: Holder) -> list[object]:
    for h.at in range(3):
        pass
    for h.items[1] in range(5, 7):
        pass
    return [h.at, h.items]


def unpacked() -> str:
    try:
        for a, b in range(2):  # type: ignore[misc]  # noqa: B007 (an int unpacked: the error is the row)
            line("  never")
    except TypeError as exc:
        return type(exc).__name__
    return "no error"


def the_variable() -> None:
    line("the variable")
    for n in (0, 1, 3):
        left_over(n)
    line(" ", stored_in_the_body())
    line(" ", deleted_in_the_body())
    line(" ", the_same_name_inside())
    line(" ", bounds_from_the_variable())
    line(" ", a_bound_changed_in_the_body())
    line(" ", a_global_variable(), i_global)
    line(" ", a_closure_variable())
    line(" ", an_attribute_and_an_item(Holder()))
    line(" ", unpacked())


# ---- the ways out ------------------------------------------------------------------------------

def ways(n: int, stop_at: int, how: str) -> list[object]:
    seen: list[object] = []
    try:
        for i in range(n):
            if i == stop_at:
                if how == "break":
                    break
                if how == "return":
                    return [*seen, "returned"]
                if how == "raise":
                    raise KeyError(i)
                if how == "continue":
                    continue
            seen.append(i)
        else:
            seen.append("else")
    except KeyError as exc:
        seen.append(("caught", exc.args[0]))
    finally:
        seen.append("finally")
    return seen


def nested_ways() -> list[object]:
    seen: list[object] = []
    for i in range(3):
        for j in range(3):
            if j == i:
                break
            if j == 0:
                continue
            seen.append((i, j))
        else:
            seen.append(("else", i))
        try:
            for k in range(i):
                if k == 1:
                    raise IndexError(k)
        except IndexError:
            seen.append(("caught at", i))
        finally:
            seen.append(("finally", i))
    return seen


def through_finally(stop: int) -> list[object]:
    seen: list[object] = []
    for i in range(3):
        try:
            if i == stop:
                break
            continue
        finally:
            seen.append(("leaving", i))
    else:
        seen.append("done")
    return seen


def inner_finally(a: int, b: int) -> list[object]:
    seen: list[object] = []
    for i in range(a, b):
        for j in range(i):
            try:
                if j:
                    break
                seen.append((i, j))
            finally:
                seen.append(("finally", i, j))
        else:
            seen.append("inner")
    else:
        seen.append("outer")
    return seen


def typed_and_general(n: int) -> list[object]:
    """Loops over ints alone beside a loop whose body is general: a compiled function may run the first kind typed."""
    seen: list[object] = []
    total = 0
    for i in range(n):
        total += i
    for j in range(n):
        seen.append(j)
    else:
        seen.append("done")
    for k in range(n):
        total += k * 2
    seen.append(total)
    return seen


def finalisers() -> None:
    for i in range(3):
        held = Noisy(i)
        line("  turn", i, held.n)
    line("  the loop is over")
    del held


def depth(n: int) -> list[object]:
    seen: list[object] = []
    for i in range(n):
        seen.append(i)
        seen.extend(depth(i))
    return seen


def generated(n: int) -> Generator[int, bool | None]:
    for i in range(n):
        yield i
    for i in range(n, 0, -1):
        got = yield -i
        if got:
            break


def the_ways_out() -> None:
    line("the ways out")
    for how in ("break", "return", "raise", "continue", "none"):
        line(" ", how, ways(4, 2, how), ways(0, 2, how))
    line(" ", nested_ways())
    line(" ", through_finally(1), through_finally(4))
    line(" ", inner_finally(1, 3))
    line(" ", typed_and_general(3), typed_and_general(0))
    finalisers()
    line(" ", depth(4))
    line(" ", list(generated(3)))
    g = generated(2)
    line(" ", next(g), next(g), next(g))
    try:
        g.send(True)
    except StopIteration:
        line("  the generator ended at the break")
    line(" ", [i * j for i in range(3) for j in range(i)], {i: [j for j in range(i, 0, -1)] for i in range(3)})
    line(" ", (lambda n: [i for i in range(n)])(3), sum(i for i in range(5)))


class Body:
    squares: list[int] = []
    for i in range(4):
        squares.append(i * i)
    last = i


for total in range(1, 4):  # noqa: B007 (read after the loop)
    pass

forms()
the_ends()
arguments()
written_calls()
one_site()
order()
argument_objects()
nested_arguments(1, 2)
the_name()
the_variable()
the_ways_out()
line("module and class body", total, Body.squares, Body.last)
