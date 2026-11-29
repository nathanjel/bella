# clause: C-6-26
# spec: section 4 (E-06), section 6 (Builtins)
# status: P1
# source: the author's decision of 2026-11-29 (Question 74): a write to the builtins module is seen as CPython sees it; RL-1106
"""A write to an attribute of the builtins module is seen where CPython's code looks the name up in the builtins: by the
program's own code and by the library's Python text, as the builtins stand then; and not by what CPython writes in C, which
calls its C functions: the containers' reprs, a text stream's write, struct, a struct sequence, SimpleNamespace, a copy's
reduce. A name deleted from the builtins is a NameError where the program reads it. Compiled only: eval1 and eval2 run in
the host interpreter, whose own code a write to its builtins reaches."""
import builtins
import copy
import io
import json
import re
import struct
import time
import types
from collections.abc import Callable

_repr = repr
_type = type
_setattr = setattr
_getattr = getattr
_Base = BaseException


class Replaced(Exception):
    pass


class Replacement:
    """What stands in the builtin's place: called, it raises; its repr has no address."""

    def __call__(self, *args: object, **kwargs: object) -> object:
        raise Replaced()

    def __repr__(self) -> str:
        return "<replacement>"


class Plain:
    def __init__(self) -> None:
        self.a = 1


def reprs() -> object:
    buf = io.StringIO()
    print([1, "a"], (2,), {3: 4}, {5}, frozenset(), file=buf)
    return buf.getvalue()


def stream() -> object:
    raw = io.BytesIO()
    text = io.TextIOWrapper(raw, encoding="utf-8")
    text.write("x\ny")
    text.flush()
    value = raw.getvalue()
    text.close()
    return value


def copied() -> object:
    twin = copy.copy(Plain())
    return twin.a, _type(twin).__name__


CHECKS: dict[str, Callable[[], object]] = {
    "reprs": reprs,
    "stream": stream,
    "struct": lambda: struct.unpack("<hh", struct.pack("<hh", 1, 2)),
    "structseq": lambda: _repr(time.gmtime(0)),
    "namespace": lambda: _repr(types.SimpleNamespace(a=1, b="x")),
    "copy": copied,
    "json": lambda: json.dumps({"k": [1, 2.5, None]}),
    "re": lambda: re.findall(r"\d+", "a1b22"),
    "own": lambda: (len([1, 2]), isinstance(1, int)),
}
NAMES = ["len", "list", "str", "type", "isinstance", "iter", "tuple", "dict", "int", "getattr", "hasattr", "sorted", "zip",
         "min", "max", "any", "map", "enumerate", "repr", "NotImplemented"]

for name in NAMES:
    saved = _getattr(builtins, name)
    _setattr(builtins, name, Replacement())
    results: list[str] = []
    for key, check in CHECKS.items():
        try:
            results.append(key + "=" + _repr(check()))
        except _Base as error:
            results.append(key + " raised " + _type(error).__name__)
    _setattr(builtins, name, saved)
    print(name)
    for line in results:
        print("   ", line)

saved_len = builtins.len
_setattr(builtins, "len", lambda x: 17)
print("own after a write", len([]), _repr([1, 2]))
delattr(builtins, "len")
try:
    print(len([]))
except NameError as error:
    print("own after a deletion", error.name, _repr((1, 2)))
_setattr(builtins, "len", saved_len)
print("restored", len([1, 2]))
