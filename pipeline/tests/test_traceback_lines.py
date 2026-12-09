"""E1 (phase 2's work list; RL-494, the final round's B1): a traceback entry's line inside a statement of several lines is the
line of the instruction CPython's compiler gives it (Python/codegen.c, 3.15.2), compiled as under CPython:

* a method call CPython makes as one (maybe_optimize_method_call) is at its name's line when the call ends on a later line than
  it starts (update_start_location_to_match_attr); a call it does not make as one is at its start: the object a name the
  module's scope imports (is_import_originated, whatever the name is bound to where the call is), a starred argument, `**`, 30
  items on the stack (_PY_STACK_USE_GUIDELINE);
* a decorator's call at the decorator's line (codegen_apply_decorators), a function's, a class's, a generic function's;
* a failed `assert` at its test's line (codegen_assert's RAISE_VARARGS at LOC(test));
* `raise` at the statement's line after its operands (RAISE_VARARGS at LOC(s)).

Each row prints the line, counted from the function's `def`, of the entry the function's frame gives, beside the rows that
already matched (calls with arguments on later lines, nested calls, binary operators, subscripts, attribute chains).
"""
from __future__ import annotations

import shutil

from pipeline.tests.test_compiled import same

_HAVE_CXX = shutil.which("g++") is not None

PRELUDE = '''
import os
from collections.abc import Callable


def boom(*a: object, **k: object) -> object:
    raise ValueError("b")


class O:
    def chain(self) -> "O":
        return self

    def meth(self, *a: object, **k: object) -> "O":
        raise ValueError("m")

    @property
    def prop(self) -> int:
        raise ValueError("p")


class Base:
    def meth(self, *a: object) -> None:
        raise ValueError("s")


def lineno(fn: Callable[[], object]) -> int:
    try:
        fn()
    except Exception as e:
        tb = e.__traceback__
        assert tb is not None and tb.tb_next is not None
        return tb.tb_next.tb_lineno - fn.__code__.co_firstlineno
    return -1
'''


def test_method_calls_over_several_lines() -> None:
    if not _HAVE_CXX:
        return
    same(PRELUDE + '''

def chain_meth():
    O().chain(
    ).meth(
        1,
    )


def chain_keywords():
    O().chain(
    ).meth(
        a=1,
    )


def chain_starred():
    O().chain(
    ).meth(*[1])


def chain_double_star():
    O().chain(
    ).meth(**{"a": 1})


def chain_many():
    O().chain(
    ).meth(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30)


def chain_twenty_nine():
    O().chain(
    ).meth(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28)


def imported_name():
    os \\
        .getcwd(1)


def imported_name_shadowed():
    os = O()
    os \\
        .meth(1)


def attribute_of_imported():
    os.path \\
        .join(1)


def backslash_meth():
    O() \\
        .chain() \\
        .meth()


def attribute_chain():
    O().chain(
    ).chain(
    ).prop


class Sub(Base):
    def call_super(self) -> None:
        super() \\
            .meth(1)


def super_call():
    Sub().call_super()


def method_args_later():
    O().meth(
        1
    )


def nested_method():
    print(
        O().chain()
        .meth(
            1
        )
    )


for f in (chain_meth, chain_keywords, chain_starred, chain_double_star, chain_many, chain_twenty_nine, imported_name,
          imported_name_shadowed, attribute_of_imported, backslash_meth, attribute_chain, method_args_later, nested_method):
    print(f.__name__, lineno(f))
try:
    super_call()
except ValueError as e:
    tb = e.__traceback__
    while tb is not None and tb.tb_next is not None and tb.tb_next.tb_next is not None:
        tb = tb.tb_next
    assert tb is not None
    print("super_call", tb.tb_lineno - Sub.call_super.__code__.co_firstlineno)
''')


def test_decorators_assert_and_raise_over_several_lines() -> None:
    if not _HAVE_CXX:
        return
    same(PRELUDE + '''

def decorated():
    @boom
    def inner():
        pass


def decorated_two():
    @O
    @boom
    def inner():
        pass


def decorated_paren():
    @(
        boom
    )
    def inner():
        pass


def decorated_class():
    @boom
    class C:
        pass


def decorated_class_two():
    @O
    @boom
    class C:
        pass


def decorated_generic():
    @boom
    def inner[T](x: T) -> T:
        return x


def decorated_outer_raises():
    @boom
    @O
    def inner():
        pass


def assert_paren():
    assert (
        False
    ), "msg"


def assert_test_later():
    x = 0
    assert (x
            == 1), "m"


def assert_message_later():
    assert 1 == 2, (
        "a message"
    )


def assert_message_raises():
    assert False, boom(
        1
    )


def raise_paren():
    raise (
        ValueError
    )


def raise_call_later():
    raise ValueError(
        "x"
    )


def raise_from_later():
    raise ValueError(
        "x"
    ) from (
        None
    )


def raise_from_raising():
    raise ValueError("x") from boom(
        1
    )


def binop():
    x = (1
         + "a")


def subscript():
    d = {}
    print(d[
        "k"
    ])


for f in (decorated, decorated_two, decorated_paren, decorated_class, decorated_class_two, decorated_generic,
          decorated_outer_raises, assert_paren, assert_test_later, assert_message_later, assert_message_raises, raise_paren,
          raise_call_later, raise_from_later, raise_from_raising, binop, subscript):
    print(f.__name__, lineno(f))
''')


if __name__ == "__main__":
    test_method_calls_over_several_lines()
    test_decorators_assert_and_raise_over_several_lines()
    print("ok")
