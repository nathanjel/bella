"""Review F48, RL-1082 and RL-1085: `getattr` with a default and `hasattr` (PyObject_GetOptionalAttr) found a name absent by
raising an AttributeError and catching it, about 21 microseconds a miss against CPython's 0.1, where design.md said such a
look-up never raises. They now ask the lookup for absence without an error, as CPython's suppress paths do (the generic
lookup of an instance, a class, a C type's object, a module); what user code raises is still caught.

Generated: every object of KINDS against every name of NAMES, read three ways (`hasattr`, `getattr` with a default, and
`getattr` without one, whose error is the throwing path's), with the calls a `__getattr__` and a property received, under
CPython and compiled, in one program. A kind or a name added to the lists is a row at once.

Run under pytest or directly: python3 -m pipeline.tests.test_optional_attributes
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build
from pipeline.tests.test_compiled_imports import same

PROGRAM = '''\
import math
from collections.abc import Callable

calls: list[str] = []


class Plain:
    shared = "class value"

    def __init__(self) -> None:
        self.x = 1

    def method(self) -> int:
        return 2


class Slotted:
    __slots__ = ("a", "b")

    def __init__(self) -> None:
        self.b = 3


class Hooked:
    def __init__(self) -> None:
        self.x = 4

    def __getattr__(self, name: str) -> object:
        calls.append("hook " + name)
        if name == "dyn":
            return "from the hook"
        if name == "bad":
            raise KeyError(name)
        raise AttributeError(name)


class SlottedHooked:
    __slots__ = ("a",)

    def __getattr__(self, name: str) -> object:
        calls.append("slot hook " + name)
        if name == "a":
            return "the hook for an empty slot"
        raise AttributeError(name)


class Props:
    @property
    def p_attr(self) -> object:
        calls.append("p_attr")
        raise AttributeError("from the property")

    @property
    def p_value(self) -> object:
        calls.append("p_value")
        raise ValueError("from the property")

    @property
    def p_ok(self) -> object:
        return "property value"


class PropsHooked(Props):
    def __getattr__(self, name: str) -> object:
        calls.append("props hook " + name)
        return "hook after " + name


class Meta(type):
    def __getattr__(cls, name: str) -> object:
        calls.append("meta hook " + name)
        if name == "dyn":
            return "from the metaclass"
        raise AttributeError(name)


class WithMeta(metaclass=Meta):
    shared = "class value"


def function() -> None:
    pass


function.attr_on_func = "a function's attribute"  # type: ignore[attr-defined]

KINDS: dict[str, object] = {
    "instance": Plain(), "slotted": Slotted(), "hooked": Hooked(), "slotted hooked": SlottedHooked(), "props": Props(),
    "props hooked": PropsHooked(), "class": Plain, "class with meta": WithMeta, "builtin class": list, "list": [1],
    "int": 5, "none": None, "function": function, "method": Plain().method, "module": math, "builtin": len,
    "str": "text",
}
NAMES = ("x", "a", "b", "dyn", "bad", "missing", "shared", "method", "p_attr", "p_value", "p_ok", "attr_on_func",
         "append", "pi", "__name__", "__doc__", "__dict__", "__qualname__", "real")
MISSING = object()


def show(value: object) -> str:
    if value is MISSING:
        return "<default>"
    if isinstance(value, str) and len(value) > 40:   # a docstring: its text is not what these rows hold
        return "<str>"
    if isinstance(value, (str, int, float, bool)) or value is None:
        return repr(value)
    return "<" + type(value).__name__ + ">"


def read(how: Callable[[], object]) -> str:
    try:
        return show(how())
    except Exception as e:
        return "raised " + type(e).__name__


for kind, obj in KINDS.items():
    for name in NAMES:
        calls.clear()
        has = read(lambda: hasattr(obj, name))
        first = list(calls)
        calls.clear()
        default = read(lambda: getattr(obj, name, MISSING))
        second = list(calls)
        calls.clear()
        plain = read(lambda: getattr(obj, name))
        print(kind, name, has, first, default, second, plain, calls)
'''


# A name CPython has and the runtime lacks (conformance/names-baseline.txt) stops by name on the optional path as on the
# other, through each of its three lookups: an instance's (the header's missing-name hook; a class of the program's over
# one of CPython's that lacks a name, object lacking none since the runtime's own sizes, C-3-94), a class's and a C type's
# object's (refuse_absent_attribute)
STOPS = {"instance": ("Plain()", "__alloc__", "bytearray.__alloc__"),
         "class": ("Plain", "__alloc__", "bytearray.__alloc__"), "generator": ("(x for x in ())", "gi_frame", "generator.gi_frame")}
STOP_PROGRAM = '''\
import sys


class Plain(bytearray):
    pass


obj, name = {objects}[sys.argv[1]]
print("start")
print(getattr(obj, name, sys) is not sys, hasattr(obj, name))   # sys: a default no row reads
'''


def test_optional_reads_agree() -> None:
    same({"main.py": PROGRAM + """
g = (x for x in ())
print(hasattr(g, "gi_code"), getattr(g, "gi_code", None) is g.gi_code)
"""})


def test_a_name_the_runtime_lacks_stops_on_the_optional_path() -> None:
    if shutil.which("g++") is None:
        return
    objects = "{" + ", ".join(f"{kind!r}: ({obj}, {name!r})" for kind, (obj, name, _) in STOPS.items()) + "}"
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp, "main.py")
        main.write_text(STOP_PROGRAM.format(objects=objects), encoding="utf-8")
        binary = str(build(main, "main.py", notes=False))
        for kind, (_, _, words) in STOPS.items():
            ref = subprocess.run([sys.executable, str(main), kind], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            got = subprocess.run([binary, kind], capture_output=True, text=True, cwd=tmp, stdin=subprocess.DEVNULL)
            assert (ref.returncode, ref.stdout) == (0, "start\nTrue True\n"), (kind, ref)
            assert (got.returncode, got.stdout) == (70, "start\n"), (kind, got)
            assert got.stderr.strip().splitlines()[-1].startswith(f"bella: not implemented: {words} ("), (kind, got.stderr)


if __name__ == "__main__":
    test_optional_reads_agree()
    test_a_name_the_runtime_lacks_stops_on_the_optional_path()
    print("ok")
