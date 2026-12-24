# clause: C-3-92
# spec: section 3 (calls: `f(*t)` hands an exact tuple to a callable written in C as itself; Question 29: A) (D-03)
# status: P1
# source: Python/ceval.c (_DO_CALL_FUNCTION_EX: PyObject_Call(func, callargs, kwargs)), Objects/exceptions.c
#         (BaseException_new: self->args = Py_NewRef(args); BaseException_vectorcall), Modules/_functoolsmodule.c
#         (lru_cache_make_key's short path, partial_call), Modules/_operator.c (itemgetter_new)
"""A starred tuple reaches the callee as itself. `f(*t)` with an exact tuple and no keywords hands `t` itself to a callable
written in C that takes its arguments as a tuple, and three keep it: an exception's `args` (of a class of the program's,
and of the built-in classes whose `__new__` and `__init__` are not both BaseException's), the untyped `lru_cache`'s key with
no keywords, which keeps the hash the tuple has, and `operator.itemgetter`'s items. The built-in exception classes CPython
gives a vectorcall make a new tuple, and so does a call with two stars, a list, a tuple subclass, keywords, or a function
written in Python."""
import functools
import operator
from collections.abc import Callable
from typing import Protocol


class MyError(Exception):
    pass


class Wrapped(Exception):
    def __init__(self, *args: object) -> None:
        super().__init__(*args)
        self.same = self.args is args


class Key:
    calls = 0

    def __init__(self, n: int) -> None:
        self.n = n

    def __hash__(self) -> int:
        Key.calls += 1
        return self.n

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Key) and other.n == self.n


class Sub(tuple[object, ...]):
    pass


def row(label: str, test: Callable[[], object]) -> None:
    try:
        print(label, test())
    except Exception as e:
        print(label, type(e).__name__)


t: tuple[object, ...] = (1, "two")
u: tuple[object, ...] = (3,)

row("program's class", lambda: MyError(*t).args is t)
row("StopIteration", lambda: StopIteration(*t).args is t)
row("super().__init__", lambda: Wrapped(*t).same)
e = MyError()
e.__init__(*t)  # type: ignore[misc]
row("__init__ again", lambda: e.args is t)
row("reduce", lambda: MyError(*t).__reduce__()[1] is t)
row("itemgetter reduce", lambda: operator.itemgetter(*t).__reduce__()[1] is t)
row("partial", lambda: functools.partial(MyError)(*t).args is t)
row("Exception", lambda: Exception(*t).args is t)
row("KeyError", lambda: KeyError(*t).args is t)
row("OSError", lambda: OSError(*t).args is t)
row("BaseException.__new__", lambda: BaseException.__new__(BaseException, *t).args is t)
row("two stars", lambda: MyError(*t, *u).args is t)
row("a list", lambda: MyError(*list(t)).args is t)
row("a tuple subclass", lambda: MyError(*Sub(t)).args is Sub(t))
row("keywords", lambda: MyError(*t, **{}).args is t)


def collect(*args: object) -> tuple[object, ...]:
    return args


row("Python function", lambda: collect(*t) is t)


@functools.lru_cache
def untyped(*args: object) -> int:
    return len(args)


@functools.lru_cache(maxsize=2)
def bounded(*args: object) -> int:
    return len(args)


@functools.lru_cache(typed=True)
def typed(*args: object) -> int:
    return len(args)


@functools.lru_cache
def keyed(*args: object, **kw: object) -> int:
    return len(args)


class Cached(Protocol):
    def __call__(self, *args: object, **kw: object) -> int: ...


def hashes(f: Cached, args: tuple[object, ...], **kw: object) -> int:
    f(*args, **kw)                               # the tuple's hash is made once, and kept by it
    Key.calls = 0
    f(*args, **kw)
    f(*args, **kw)
    return Key.calls


two = (Key(1), Key(2))
one = (Key(3),)
row("cache, two items", lambda: hashes(untyped, two))
row("cache, one item", lambda: hashes(untyped, one))
row("bounded cache", lambda: hashes(bounded, (Key(4), Key(5))))
row("typed cache", lambda: hashes(typed, (Key(6), Key(7))))
row("keyword cache", lambda: hashes(keyed, (Key(8), Key(9)), k=1))
row("cache, list", lambda: hashes(untyped, tuple([Key(10), Key(11)])))
