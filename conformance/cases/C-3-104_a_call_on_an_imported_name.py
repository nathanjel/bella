# clause: C-3-104
# spec: section 3
# status: P1
# source: Python/codegen.c (maybe_optimize_method_call, is_import_originated); Objects/object.c (PyObject_GetAttr)
"""A call of an attribute of a name that an import binds in the module's scope, `name.m(args)`, reads the attribute and
calls what it gives, as `f = name.m; f(args)` would: CPython's compiler makes no method call of it, whatever the name holds
where the call is (a function's parameter of that name too). An AttributeError raised by the read then has the name and the
object, where the same call on another name has neither, and an object whose dict was deleted gets an ordinary one back,
whose values let go in the order they were stored. Each row prints the error's name and whether its object is the one
called, or the order in which the stored values died."""
from __future__ import annotations

import json
from collections.abc import Callable

events: list[str] = []


class Value:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        events.append(self.label)


class Parent:
    def m(self) -> int:
        return 17


class Failing(Parent):
    @property
    def m(self) -> Callable[[], int]:
        raise AttributeError()


class Empty:
    __slots__ = ("m",)
    m: Callable[[], int]


def through_import_name(json: Failing) -> str:
    try:
        json.m()
    except AttributeError as e:
        return f"{e.name} {e.obj is json}"
    return "no error"


def through_other_name(other: Failing) -> str:
    try:
        other.m()
    except AttributeError as e:
        return f"{e.name} {e.obj is other}"
    return "no error"


def slot_through_import_name(json: Empty) -> str:
    try:
        json.m()
    except AttributeError as e:
        return f"{e.name} {e.obj is json}"
    return "no error"


def slot_through_other_name(other: Empty) -> str:
    try:
        other.m()
    except AttributeError as e:
        return f"{e.name} {e.obj is other}"
    return "no error"


def dict_order_import_name() -> list[str]:
    seed = Parent()
    seed.first = 0               # type: ignore[attr-defined]
    seed.second = 0              # type: ignore[attr-defined]
    json = Parent()
    del json.__dict__
    print("  the call gives", json.m())
    json.second = Value("second")    # type: ignore[attr-defined]
    json.first = Value("first")      # type: ignore[attr-defined]
    del json
    out = list(events)
    events.clear()
    return out


def dict_order_other_name() -> list[str]:
    seed = Parent()
    seed.first = 0               # type: ignore[attr-defined]
    seed.second = 0              # type: ignore[attr-defined]
    other = Parent()
    del other.__dict__
    print("  the call gives", other.m())
    other.second = Value("second")   # type: ignore[attr-defined]
    other.first = Value("first")     # type: ignore[attr-defined]
    del other
    out = list(events)
    events.clear()
    return out


print("a property's error, through a name the module imports:", through_import_name(Failing()))
print("a property's error, through another name:", through_other_name(Failing()))
print("an empty slot's error, through a name the module imports:", slot_through_import_name(Empty()))
print("an empty slot's error, through another name:", slot_through_other_name(Empty()))
print("a deleted dict, through a name the module imports:")
print("  died:", dict_order_import_name())
print("a deleted dict, through another name:")
print("  died:", dict_order_other_name())
print("the module itself:", json.dumps([1]))
