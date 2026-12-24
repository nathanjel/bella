# clause: C-7-108
# spec: section 7 (traceback, formatting from source maps), section 2 (statements) (D-06)
# status: P1
# source: Python/codegen.c (the location each instruction of a statement is given: RETURN_VALUE, TO_BOOL and UNARY_NOT,
#         LIST_EXTEND, LIST_APPEND, SET_UPDATE, SET_ADD, DICT_UPDATE, DICT_MERGE, MAP_ADD), Lib/traceback.py (extract_stack)
"""The line a statement written over several lines stands at when its own action runs. The value of a `return`, the
operand of a `not` and the items of a display or of a call may each lie on a later line than the statement or expression
they belong to; once they are evaluated the action itself (the return and what it lets go of, the truth `not` asks for,
a starred item's unpacking, an item's or a key's storing, the merging of `**`) is at the line of the statement or of the
expression that owns it, and not at the line of the last thing evaluated. Each row is a function of one such shape; a
method the action calls (`__bool__`, `__iter__`, `__len__`, `keys`, `__getitem__`, `__enter__`) and a finaliser it runs
print the function that was running and its line. A case of the compiled leg alone: the evaluators' stack is the host
interpreter's (review A82's finding in a `return`, and the session's sweep of its class: RL-1283)."""
import traceback
from collections.abc import Iterator


def caller() -> str:
    e = traceback.extract_stack()[-3]
    return f"{e.name}@{e.lineno}"


def one() -> int:
    return 1


class Once:
    def __init__(self, name: str) -> None:
        self.name = name
        self.left = True

    def __iter__(self) -> Once:
        return self

    def __next__(self) -> int:
        if self.left:
            self.left = False
            return 2
        raise StopIteration

    def __del__(self) -> None:
        e = traceback.extract_stack()[-2]
        print("  iterator", self.name, f"{e.name}@{e.lineno}")


class Seen:
    def __init__(self, name: str) -> None:
        self.name = name

    def __bool__(self) -> bool:
        print("  bool", caller())
        return True

    def __len__(self) -> int:
        print("  len", caller())
        return 2

    def __iter__(self) -> Iterator[int]:
        print("  iter", caller())
        return iter((1, 2))

    def keys(self) -> list[str]:
        print("  keys", caller())
        return ["a", "b"]

    def __getitem__(self, key: str) -> int:
        print("  getitem", key, caller())
        return 1

    def __enter__(self) -> Seen:
        print("  enter", caller())
        return self

    def __exit__(self, *args: object) -> None:
        print("  exit", caller())


def taking(*args: object, **kwargs: object) -> int:
    return len(args) + len(kwargs)


# ---- a return out of loops ------------------------------------------------------------------------------------------
def return_a_call() -> int:
    for x in Once("a call"):
        return max(
            one(),
            x,
        )
    return 0


def return_a_name_far() -> int:
    for x in Once("a name"):
        return (
            x
        )
    return 0


def return_a_conditional(s: Seen) -> int:
    for x in Once("a conditional"):
        return (
            one()
            if s
            else x
        )
    return 0


def return_from_a_while() -> int:
    turns = 0
    while turns < 1:
        for x in Once("in a while"):
            return (
                one()
                + x
            )
        turns += 1
    return 0


def return_through_finally() -> int:
    for x in Once("through finally"):
        try:
            return (
                one()
                + x
            )
        finally:
            print("  finally")
    return 0


def return_through_with(s: Seen) -> int:
    for x in Once("through with"):
        with s:
            return (
                one()
                + x
            )
    return 0


def return_nothing_after_lines() -> None:
    for x in Once("nothing"):
        y = (  # noqa: F841  # a statement of several lines before the bare return is the row
            one()
            + x
        )
        return
    return None


def break_in_two_loops() -> int:
    total = 0
    for x in Once("outer of the break"):  # noqa: B007  # the outer loop only holds its iterator
        for y in Once("inner of the break"):
            total = (
                one()
                + y
            )
            break
        total += (
            one()
        )
    return total


def continue_after_lines() -> int:
    total = 0
    for x in Once("continued"):
        total = (
            one()
            + x
        )
        continue
    return total


def raise_in_a_loop() -> int:
    for x in Once("raised"):
        raise LookupError(
            one(),
            x,
        )
    return 0


def a_lambda_returns() -> int:
    return (lambda: [
        one()
        for x in Once("in a lambda")
    ])()[0]


def a_generator_returns() -> Iterator[int]:
    for x in Once("in a generator"):
        yield (
            one()
            + x
        )
        return


# ---- not --------------------------------------------------------------------------------------------------------------
def not_as_a_value(s: Seen) -> None:
    value = not (
        s
    )
    print("  value", value)


def not_as_a_condition(s: Seen) -> None:
    if not (
        s
    ):
        print("  never")


def not_in_a_while(s: Seen) -> None:
    while not (
        s
    ):
        print("  never")


def not_twice(s: Seen) -> None:
    print("  twice", not (
        not (
            s
        )
    ))


def not_of_a_call(s: Seen) -> None:
    print("  call", not max(
        [s],
        key=id,
    ))


def not_in_and(s: Seen) -> None:
    if (not s
            and not (
                s
            )):
        print("  never")


def not_of_a_comparison(s: Seen) -> None:
    print("  compared", not (
        one()
        < 2
    ), not (s is  # noqa: E714  # `not` over an identity written on two lines is the row
            None))


def a_conditional_far(s: Seen) -> None:
    print("  conditional", (
        one()
        if not (
            s
        )
        else 2
    ))


def an_assert_of_not(s: Seen) -> None:
    try:
        assert not (
            s
        ), "expected"
    except AssertionError as e:
        tb = traceback.extract_tb(e.__traceback__)
        print("  assert", f"{tb[-1].name}@{tb[-1].lineno}")


# ---- starred items ----------------------------------------------------------------------------------------------------
def a_list(s: Seen) -> None:
    print("  list", [
        *s,
    ], [
        one(),
        *s,
        *s,
    ])


def a_tuple(s: Seen) -> None:
    print("  tuple", (
        one(),
        *s,
    ))


def a_set(s: Seen) -> None:
    print("  set", sorted({
        one(),
        *s,
    }))


def a_dict(s: Seen) -> None:
    print("  dict", {
        "z": one(),
        **s,
    })


def a_call(s: Seen) -> None:
    print("  call", taking(
        one(),
        *s,
    ), taking(
        *s,
        *s,
    ))


def a_call_with_a_mapping(s: Seen) -> None:
    print("  call", taking(
        one(),
        **s,
    ), taking(
        *s,
        z=one(),
        **s,
    ))


def an_assignment(s: Seen) -> None:
    first, *rest = (
        s
    )
    print("  assigned", first, rest)
    (a,
     *b) = [
        *s,
        one(),
    ]
    print("  assigned", a, b)


def a_loop_target(s: Seen) -> None:
    for (a,
         *b) in [
            s,
    ]:
        print("  target", a, b)


def a_string(s: Seen) -> None:
    print("  joined", "-".join(
        str(item)
        for item in [
            *s,
        ]
    ))


def a_print(s: Seen) -> None:
    print(
        "  printed",
        *s,
        sep=" ",
    )


def shows(e: BaseException) -> str:
    return " ".join(f"{x.name}@{x.lineno}" for x in traceback.extract_tb(e.__traceback__))


def main() -> None:
    s = Seen("s")
    for run in (return_a_call, return_a_name_far, return_from_a_while, return_through_finally, return_nothing_after_lines,
                break_in_two_loops, continue_after_lines, a_lambda_returns):
        print(run.__name__)
        print("  ->", run())
    for use in (return_a_conditional, return_through_with, not_as_a_value, not_as_a_condition, not_in_a_while, not_twice,
                not_of_a_call, not_in_and, not_of_a_comparison, a_conditional_far, an_assert_of_not, a_list, a_tuple, a_set,
                a_dict, a_call, a_call_with_a_mapping, an_assignment, a_loop_target, a_string, a_print):
        print(use.__name__)
        print("  ->", use(s))
    print("raise_in_a_loop")
    try:
        raise_in_a_loop()
    except LookupError as e:
        print("  raised", shows(e))
    print("a_generator_returns")
    print("  ->", list(a_generator_returns()))


main()
