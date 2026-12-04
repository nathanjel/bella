# clause: C-8-29
# spec: section 8 (program model), section 3 (dicts)
# status: P1
# source: Python/ceval.c (LOAD_GLOBAL, STORE_GLOBAL, DELETE_GLOBAL, LOAD_NAME), Objects/dictobject.c (insertdict, dictiter)
"""A module's globals are the entries of its namespace, whoever binds them: its own code, at its top level or from a function,
the program through globals() or vars(), another module through the module's attributes. A name bound again after a delete
goes last in the namespace's order; binding a new global while the namespace is iterated changes its size, and binding one it
has does not. A name the module does not bind is the builtins'. A module's body run again into a second namespace (an import
after the module left sys.modules, or exec_module of a module made outside the import system) has its own globals, and the
functions made in the first read the first. A key that is no exact str (a str subclass's object, an int) changes nothing a
global's read finds."""
import importlib.util
import sys
from collections.abc import Callable
from typing import cast

from globalspkg import counter

x = 1
y = 2
w = 0


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except NameError as exc:
        return f"NameError {exc.name}"
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


def read_x() -> object:
    return x


def read_w() -> object:
    return w


def bind_x(v: int) -> None:
    global x
    x = v


def drop_x() -> None:
    global x
    del x


print("read:", read_x(), y)
bind_x(5)
print("bound:", x, read_x())
drop_x()
print("dropped:", attempt(read_x), attempt(lambda: x))
x = 3
print("order:", [k for k in globals() if k in ("x", "y")])

globals()["x"] = 30
print("dict write:", read_x())
del globals()["x"]
print("dict delete:", attempt(read_x))
globals().setdefault("x", 31)
print("setdefault:", read_x(), globals().setdefault("x", 0))
globals().update(x=32, y=33)
print("update:", read_x(), y, [k for k in globals() if k in ("x", "y")])

try:
    for _ in globals():
        fresh = 1
    print("a new name while iterated: no error")
except RuntimeError:
    print("a new name while iterated: RuntimeError")
try:
    for _ in globals():
        x = 34
    print("a name it has, while iterated:", x)
except RuntimeError:
    print("a name it has, while iterated: RuntimeError")

print("builtin:", len("ab"))
globals()["len"] = lambda o: -1
print("the module's own:", len("ab"), counter.size("ab"))
del globals()["len"]
print("builtin again:", len("abc"))

print("another module's:", counter.bump(), counter.bump())
counter.count = 10
print("set from outside:", counter.bump(), counter.get_count())
del counter.count
print("deleted from outside:", attempt(counter.get_count), attempt(counter.bump))
vars(counter)["count"] = 20
print("through vars:", counter.bump(), list(vars(counter))[-1])
key, value = vars(counter).popitem()
print("popitem:", key, value, attempt(counter.get_count))
counter.count = 0

first_bump = counter.bump
del sys.modules["globalspkg.counter"]
second = importlib.import_module("globalspkg.counter")
print("second namespace:", second is not counter, second.bump(), second.bump(), first_bump(), counter.get_count(),
      second.get_count())
spec = importlib.util.find_spec("globalspkg.counter")
assert spec is not None and spec.loader is not None
made = importlib.util.module_from_spec(spec)
spec.loader.exec_module(made)
print("exec_module:", made.bump(), made.bump(), made.get_count(), second.get_count())


class Name(str):
    __slots__ = ()


del globals()["w"]
globals()[Name("w")] = 7
print("a str subclass's key:", read_w(), [type(k).__name__ for k in globals() if k == "w"], read_x())
keyed = cast(dict[object, object], globals())   # the namespace's keys need not be str
keyed[1] = "one"
x = 40
print("an int key:", keyed[1], read_x(), read_w())
del globals()[Name("w")]
print("deleted by an equal key:", attempt(read_w))
w = 8
print("bound again:", read_w(), [type(k).__name__ for k in globals() if k == "w"])


class K:
    seen = x
    global y
    y = 50


print("a class body:", K.seen, y, [x + i for i in range(2)])
print("a function's globals:", read_x.__globals__ is globals(), first_bump.__globals__ is vars(counter),
      second.bump.__globals__ is vars(second))
