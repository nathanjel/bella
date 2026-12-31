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
from opcode import opmap
from typing import Any

from pipeline.host import __builtins__ as __builtins__
from pipeline.l1.grammar import Refused, Unsupported


PUBLIC_FIELDS = frozenset(("co_varnames", "co_freevars", "co_cellvars", "co_nlocals", "co_argcount", "__closure__"))
_GETCLOSUREVARS = inspect.getclosurevars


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


def _closure(fn: Any) -> Any:
    """The tuple belongs to the function, even when its code is shared."""
    cells = fn.__closure__
    if cells is None:
        return None
    code = fn.__code__
    body = _body(code)
    if body is None:
        return cells
    if not body.freevars:
        return None
    if code.co_freevars[-1] == ".run":
        return cells[-1].cell_contents.public_closure
    if code.co_freevars == body.freevars:
        return cells
    return cells[code.co_freevars.index("_l2_closure")].cell_contents


def _getclosurevars(func: Any) -> inspect.ClosureVars:
    """Host inspect reads the native layout without going through read()."""
    fn = func.__func__ if type(func) is types.MethodType else func
    if type(fn) is not types.FunctionType or (body := _body(fn.__code__)) is None:
        return _GETCLOSUREVARS(func)
    nonlocals = {name: cell.cell_contents for name, cell in zip(body.freevars, _closure(fn) or (), strict=True)}
    return _GETCLOSUREVARS(fn)._replace(nonlocals=nonlocals)


def read(obj: Any, name: str, /, *default: Any) -> Any:
    if type(obj) is types.CodeType and type(name) is str and len(default) <= 1:
        body = _body(obj)
        if body is not None:
            if name == "co_argcount" and obj.co_name == "<genexpr>":
                return 1  # the helper's second argument is a private stack value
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
        value = getattr(obj, name, *default)
        # Let the host do the lookup first. Even a str subclass used with
        # getattr may define its own hash and comparison.
        if type(value) is tuple and (type(obj) is types.FunctionType or type(obj) is types.MethodType):
            fn = obj.__func__ if type(obj) is types.MethodType else obj
            if type(fn) is types.FunctionType and value is fn.__closure__:
                return _closure(fn)
        return value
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
    if type(fn) is types.FunctionType:
        return _getclosurevars if fn is _GETCLOSUREVARS else fn
    if fn is types.CodeType.replace:
        return _replace
    if type(fn) is types.BuiltinMethodType and type(fn.__self__) is types.CodeType and fn.__name__ == "replace":
        return types.MethodType(_replace, fn.__self__)
    if fn is setattr:
        return store
    if fn is getattr:
        return read
    return fn


def genexpr_stack(code: types.CodeType) -> types.CodeType:
    """Keep the iterator on the host stack until first resume (RL-1423).

    An unstarted throw skips even the outermost handler. The host unwinds the
    stack but keeps the arguments in the traceback, including the iterable .0.
    Move just the iterator's load before RETURN_GENERATOR, emptying its slot.
    The store puts it back on normal entry. Instruction offsets outside this
    prologue stay fixed, including cell setup and all the body's exception edges.
    """
    raw = code.co_code
    start = bytes((opmap["RETURN_GENERATOR"], 0, opmap["POP_TOP"], 0, opmap["RESUME"], 0, opmap["CACHE"], 0))
    load = bytes((opmap["LOAD_FAST"], 1))
    store = bytes((opmap["STORE_FAST"], 1))
    at = raw.find(start + load + store)
    if at < 0 or at % 2:
        raise Unsupported("unexpected generator expression prologue")
    moved = bytes((opmap["LOAD_FAST_AND_CLEAR"], 1)) + start
    return code.replace(co_code=raw[:at] + moved + raw[at + len(moved):], co_stacksize=max(code.co_stacksize, 2))
