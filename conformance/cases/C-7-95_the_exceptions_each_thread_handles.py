# clause: C-7-95
# spec: section 7 (the sys surface)
# status: P1
# source: Python/sysmodule.c (sys__current_exceptions_impl), Python/pystate.c (_PyThread_CurrentExceptions,
#         _PyErr_GetTopmostException)
"""sys._current_exceptions() (Question 76: A): a new dict from each thread's identifier to the exception that thread is
handling, None where it handles none, as sys.exception() says for the thread that asks. A program with one thread has one
entry, its own."""
import sys
import threading
from collections.abc import Callable, Iterator


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


me = threading.get_ident()
first = sys._current_exceptions()
print(type(first).__name__, first == {me: None}, sys._current_exceptions() is not first, attempt(lambda: sys._current_exceptions(1)))  # type: ignore[call-arg]
try:
    raise KeyError("outer")
except KeyError as outer:
    print(list(sys._current_exceptions()) == [me], sys._current_exceptions()[me] is outer)
    try:
        raise ValueError("inner")
    except ValueError as inner:
        print("inner", sys._current_exceptions()[me] is inner)
    print("outer again", sys._current_exceptions()[me] is outer)
print("after", sys._current_exceptions()[me])


def handles() -> Iterator[bool]:
    try:
        raise TypeError("in a generator")
    except TypeError as exc:
        yield sys._current_exceptions()[me] is exc
    yield sys._current_exceptions()[me] is None


print("a generator", list(handles()))
fn = sys._current_exceptions
print(type(fn).__name__, fn.__module__, fn.__qualname__, fn.__self__ is sys)  # type: ignore[attr-defined]
