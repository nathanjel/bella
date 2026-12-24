# clause: C-3-95
# spec: section 3; section 8 (Resources), D-17 (D-11)
# status: P1
# source: Python/bltinmodule.c (builtin_print_impl: "lost sys.stdout"; builtin_breakpoint), Objects/typeobject.c
#         (object_richcompare's wrappers), Python/ceval.c (DELETE_NAME, DELETE_GLOBAL, DELETE_DEREF:
#         _PyEval_FormatExcCheckArg, _PyEval_FormatExcUnbound), Objects/abstract.c (object_recursive_isinstance,
#         object_issubclass: _Py_EnterRecursiveCall), Python/ceval.c (_PyEval_CheckExceptTypeValid)
"""The exception a program meets where a name is gone (review S22, RL-498 to RL-500, RL-506, RL-509; the final round's B5)
and where a check walks nested tuples (C11). `print()` with sys.stdout deleted and `breakpoint()` with sys.breakpointhook
deleted raise RuntimeError; object's comparisons called by name take one argument and no keyword; `del` of a name that is
not bound raises NameError with the name, in a function's globals, a class body and an exec'd text; a local deleted and
then read in a comprehension is an UnboundLocalError (the comprehension runs in its function's frame), and a nonlocal
deleted twice a NameError with the name. `isinstance` and `issubclass` over tuples nested two million deep raise
RecursionError where the program would otherwise end; an `except` naming a nested tuple is a TypeError."""
import sys
from collections.abc import Callable


def show(label: str, run: Callable[[], object]) -> None:
    try:
        run()
        print(label, "no error")
    except Exception as e:
        print(label, type(e).__name__, getattr(e, "name", "-"))


def lost_stdout() -> None:
    saved = sys.stdout
    del sys.stdout
    try:
        print("x")
    finally:
        sys.stdout = saved


def lost_breakpointhook() -> None:
    saved = sys.breakpointhook
    del sys.breakpointhook
    try:
        breakpoint()
    finally:
        sys.breakpointhook = saved


show("print after del sys.stdout", lost_stdout)
show("breakpoint after del sys.breakpointhook", lost_breakpointhook)
show("object.__lt__()", lambda: object.__lt__())  # type: ignore[operator]
show("object.__lt__(o)", lambda: object.__lt__(object()))  # type: ignore[operator]
show("object.__le__(o, o, o)", lambda: object.__le__(object(), object(), object()))  # type: ignore[operator]
show("object.__gt__(o, other=o)", lambda: object.__gt__(object(), other=object()))  # type: ignore[operator]
show("object.__ge__(o, o)", lambda: type(object.__ge__(object(), object())).__name__)  # type: ignore[operator]


def del_global() -> None:
    global never_bound
    del never_bound  # type: ignore[name-defined]  # noqa: F821


show("del an unbound global", del_global)


def class_body() -> None:
    class C:
        del missing  # type: ignore[name-defined]  # noqa: F821


show("del an unbound name in a class body", class_body)
show("del an unbound name in exec", lambda: exec("del gone", {}))  # noqa: S102


def deleted_in_comprehension() -> object:
    x = 1
    del x
    return [x for _ in range(1)]  # type: ignore[misc]  # noqa: F821


show("a deleted local read in a comprehension", deleted_in_comprehension)


def nonlocal_twice() -> object:
    y = 1

    def inner() -> None:
        nonlocal y
        del y
        del y  # noqa: F821

    inner()
    return y


show("a nonlocal deleted twice", nonlocal_twice)


def nested(depth: int) -> object:
    data: object = int
    for _ in range(depth):
        data = (data,)
    return data


def nested_rows() -> None:
    deep = nested(2_000_000)
    show("isinstance over tuples nested 2 000 000 deep", lambda: isinstance("x", deep))  # type: ignore[arg-type]
    show("issubclass over tuples nested 2 000 000 deep", lambda: issubclass(str, deep))  # type: ignore[arg-type]


nested_rows()


def nested_except() -> None:
    try:
        raise ValueError("v")
    except ((ValueError,),):  # type: ignore[misc]  # noqa: B013, B030
        pass


show("except a nested tuple", nested_except)
