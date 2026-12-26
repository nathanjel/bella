"""The evaluators' boundary for generator code copies (E-02, E-07).

An evaluator's native code has extra cells or fast locals. Keep the public
layout and the identity of the lowered body in one unused trailing constant.
CodeType.replace preserves it, including the copy made inside Lib/types.py.
No mapping keyed by code equality can distinguish two different bodies.
"""
from __future__ import annotations

import inspect
import types
from dataclasses import dataclass
from typing import Any

from pipeline.l1.grammar import Refused


@dataclass(frozen=True, eq=False)
class Body:
    varnames: tuple[str, ...]
    cellvars: tuple[str, ...]
    freevars: tuple[str, ...]

    def attach(self, code: types.CodeType) -> types.CodeType:
        return code.replace(co_consts=(*code.co_consts, self))


def _body(code: types.CodeType) -> Body | None:
    if code.co_consts and type(code.co_consts[-1]) is Body:
        return code.co_consts[-1]
    return None


def read(obj: Any, name: str, /, *default: Any) -> Any:
    if type(obj) is types.CodeType and type(name) is str and len(default) <= 1:
        body = _body(obj)
        if body is not None:
            if name == "co_varnames":
                return body.varnames
            if name == "co_nlocals":
                return len(body.varnames)
            if name == "co_cellvars":
                return body.cellvars
            if name == "co_freevars":
                return body.freevars
    # A descriptor may delete its receiver before raising. Its traceback
    # must not keep an extra reference in this helper (RL-1331).
    try:
        return getattr(obj, name, *default)
    finally:
        del default, name, obj


def store(fn: Any, name: str, value: Any, /) -> None:
    if type(fn) is types.FunctionType and type(value) is types.CodeType and isinstance(name, str) and str.__eq__(name, "__code__"):
        old = fn.__code__
        target, source = _body(old), _body(value)
        need = len(target.freevars if target else old.co_freevars)
        given = len(source.freevars if source else value.co_freevars)
        if need != given:
            raise ValueError(f"{fn.__name__}() requires a code object with {need} free vars, not {given}")
        if value is not old and (source is None or source is not target):
            raise Refused("function.__code__ assignment (E-07: a function from a code object)")
    try:
        setattr(fn, name, value)
    finally:
        del value, name, fn


def _replace(code: types.CodeType, /, *args: Any, **kw: Any) -> types.CodeType:
    if type(code) is not types.CodeType:
        raise TypeError("descriptor 'replace' requires a 'code' object")
    flags = code.co_flags
    new = kw.get("co_flags", flags)
    kinds = inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
    if (args or kw.keys() - {"co_flags"} or flags & kinds != inspect.CO_GENERATOR
            or type(new) is not int or new not in (flags, flags | inspect.CO_ITERABLE_COROUTINE)):
        raise Refused("code.replace (a code object's bytecode side: a compiled program has no bytecode, E-02)")
    return code.replace(co_flags=new)


def callee(fn: Any) -> Any:
    """Check bound and unbound calls alike, including saved aliases."""
    if fn is types.CodeType.replace:
        return _replace
    if type(fn) is types.BuiltinMethodType and type(fn.__self__) is types.CodeType and fn.__name__ == "replace":
        return types.MethodType(_replace, fn.__self__)
    if fn is setattr:
        return store
    if fn is getattr:
        return read
    return fn
