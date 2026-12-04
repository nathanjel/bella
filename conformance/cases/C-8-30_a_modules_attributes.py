# clause: C-8-30
# spec: section 8 (program model), section 3 (attribute lookup)
# status: P1
# source: Objects/moduleobject.c (_Py_module_getattro_impl), Python/specialize.c (specialize_module_load_attr), Python/ceval.c (LOAD_ATTR)
"""A module's attribute is its namespace's entry, read the same at one place of the program whichever module it is given:
bound by the module's own code or from outside, deleted (the module's `__getattr__` then, or AttributeError), in a second
namespace of the same module (an import after it left sys.modules, exec_module), under a key that is a str subclass's object.
The names the module type keeps for itself (`__class__`, `__dict__`) are its own whatever the namespace holds: each is read
once at its place, since CPython 3.15.2's specialised read of a later visit gives the namespace's entry instead (D-38). A
subclass of the module type is not here: its instances stop compiled (step 3b), and a module's class changed to one stops
([P2+] `__class__` assignment)."""
import builtins
import importlib
import importlib.util
import sys
import types

from globalspkg import counter, hooked


def read_value(module: object) -> object:
    try:
        return module.value  # type: ignore[attr-defined]  # one place, every module it is given
    except AttributeError as exc:
        return f"AttributeError {exc.name}"


def read_class(module: types.ModuleType) -> object:
    return module.__class__


def read_dict(module: types.ModuleType) -> object:
    return module.__dict__


def read_len(module: types.ModuleType) -> object:
    return module.len


print("first:", read_value(hooked), read_value(hooked))
hooked.set_value(2)
print("bound inside:", read_value(hooked))
hooked.value = 3
print("bound outside:", read_value(hooked))
del hooked.value
print("deleted, the hook:", read_value(hooked), read_value(hooked))
hooked.value = 4
print("bound again:", read_value(hooked), list(vars(hooked))[-1])

counter.value = 5  # type: ignore[attr-defined]  # a name the module's code never names
print("from outside only:", read_value(counter))
del counter.value  # type: ignore[attr-defined]
print("deleted, no hook:", read_value(counter))

first = hooked
del sys.modules["globalspkg.hooked"]
second = importlib.import_module("globalspkg.hooked")
second.set_value(6)
print("two namespaces:", [read_value(m) for m in (first, second, first, second, counter)])
spec = importlib.util.find_spec("globalspkg.hooked")
assert spec is not None and spec.loader is not None
made = importlib.util.module_from_spec(spec)
spec.loader.exec_module(made)
made.set_value(7)
print("exec_module:", [read_value(m) for m in (made, first, made, second)])

vars(first)["__class__"] = "an entry"
vars(first)["__dict__"] = "an entry"
print("the type's own:", read_class(first) is types.ModuleType, read_dict(first) is vars(first), vars(first)["__class__"])
del vars(first)["__class__"], vars(first)["__dict__"]


class Name(str):
    __slots__ = ()


del first.value
vars(first)[Name("value")] = 8
print("a str subclass's key:", read_value(first), [type(k).__name__ for k in vars(first) if k == "value"])
print("other objects:", read_value(types.SimpleNamespace(value=9)), read_value(object()))
print("builtins:", read_len(builtins) is len, read_len(builtins) is len)
