"""The key equal constants of one module share an object by (Python/compile.c, _PyCode_ConstantKey and the merge of constants
the compiler makes for a module): the type and the value, 0.0 apart from -0.0, a NaN (equal to nothing) its own unless it is
the same object, a tuple by its items' keys. The fold-constants pass gives each module's equal constants one object by it, and
the C++ emitter keys its module constants by it (Question 37, RL-978)."""
from __future__ import annotations

from pipeline.host import __builtins__ as __builtins__


def constant_key(value: object) -> tuple[object, ...]:
    if type(value) is float:
        return ("float", value.hex()) if value == value else ("float nan", id(value))
    if type(value) is complex:
        if value == value:
            return ("complex", value.real.hex(), value.imag.hex())
        return ("complex nan", id(value))
    if type(value) is tuple:
        return ("tuple", tuple(constant_key(v) for v in value))
    if type(value) is frozenset:
        return ("frozenset", frozenset(constant_key(v) for v in value))
    return (type(value).__name__, value)
