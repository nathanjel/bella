"""Program sites for the evaluators' native coroutine objects.

Run operations that can release a reference in a frame with the program's
globals and line. CPython's native finalizer then owns the entire protocol,
including helper lookup, fallback, weakref clearing and resurrection.
"""
from __future__ import annotations

import inspect
import sys
import types
import weakref
from collections.abc import Iterator
from typing import Any

from pipeline.host import __builtins__ as __builtins__
from pipeline.l1 import grammar as L

enabled = False


def needs_sites(node: Any) -> bool:
    if isinstance(node, L.GetAttr) and node.name in ("cr_origin", "set_coroutine_origin_tracking_depth"):
        return True
    if isinstance(node, L.FunctionDef) and node.kind in ("coroutine", "async generator"):
        return True
    if isinstance(node, tuple):
        return any(needs_sites(item) for item in node)
    return isinstance(node, (L.Node, L.Handler, L.Param)) and any(needs_sites(v) for v in vars(node).values())


Site = tuple[str, int, str]
# The translator emits several kinds of helper with the program's co_filename.
# Identify just its program frames, including the inlined ones.
_codes: weakref.WeakKeyDictionary[types.CodeType, bool] = weakref.WeakKeyDictionary()
# What `_codes` answers for a code object, kept by the object's identity: a walk asks about every host frame it
# passes, at every store, deletion and call of a program with a coroutine, and the weak table hashes the whole code
# object each time. An entry holds the object weakly and is good while it is that same object; the table's own
# changes (a registration, a registered object's death) empty the cache, so it never answers otherwise than the table.
_known: dict[int, tuple[weakref.ref[types.CodeType], bool | None]] = {}
_watch: dict[int, weakref.ref[types.CodeType]] = {}


def _forget(ref: weakref.ref[types.CodeType]) -> None:
    _known.clear()
    for key in [key for key, held in _watch.items() if held is ref]:
        del _watch[key]


def register(code: types.CodeType, inlined: bool) -> None:
    _codes[code] = inlined
    _known.clear()
    _watch[id(code)] = weakref.ref(code, _forget)


def _registered(code: types.CodeType) -> bool | None:
    """The value `register` gave this code object (or one equal to it), None for any other."""
    entry = _known.get(id(code))
    if entry is not None and entry[0]() is code:
        return entry[1]
    value = _codes.get(code)
    if len(_known) > 65536:
        _known.clear()
    _known[id(code)] = (weakref.ref(code), value)
    return value


_walkers: tuple[tuple[types.CodeType, ...], frozenset[int]] = ((), frozenset())


def _walker_ids() -> frozenset[int]:
    global _walkers
    if _walkers[0] is not walkers:
        _walkers = (walkers, frozenset(map(id, walkers)))  # the evaluator's own functions: they live as long as it
    return _walkers[1]


def sites() -> Iterator[tuple[Site, dict[str, Any]]]:
    f: types.FrameType | None = sys._getframe(1)
    previous = None
    line = 0
    walking = _walker_ids()
    while f is not None:
        code = f.f_code
        inlined = None if id(code) in walking else _registered(code)
        if inlined is not None:
            # A translated frame reports a missing location as None.
            # cr_origin and the frontend both use PyCode_Addr2Line's -1.
            lineno = f.f_lineno
            line = line or (-1 if lineno is None else lineno)
            if not inlined:
                yield (code.co_filename, line, code.co_name), f.f_globals
                line = 0
        elif id(code) in walking:
            attrs = f.f_locals
            scope = attrs["scope"]
            if scope is not previous:
                previous = scope
                node = scope.node
                line = line or (attrs["e"] if "e" in attrs else attrs["s"]).line
                if line and not getattr(node, "inlined", False):
                    module = scope.module or scope
                    name = getattr(node, "name", "<lambda>") if node else "<module>"
                    if scope.is_class:
                        name = attrs["self"].frames[-1][1].rsplit(".", 1)[-1]
                    yield (module.l1.source, line, name), module.vars
                    line = 0
        f = f.f_back


# The program's setting survives a host call, including any changes made
# by callbacks in it. Only the native origin walk is capped to the number
# of program frames supplied by the innermost invoke.
_get_depth = sys.get_coroutine_origin_tracking_depth
_set_depth = sys.set_coroutine_origin_tracking_depth
_depth = _get_depth()
_limit: int | None = None


def get_coroutine_origin_tracking_depth(module: types.ModuleType, /, *args: Any, **kw: Any) -> int:
    if args or kw:
        _get_depth(*args, **kw)  # native argument errors
    return _depth


def set_coroutine_origin_tracking_depth(module: types.ModuleType, /, *args: Any, **kw: Any) -> None:
    global _depth
    _set_depth(*args, **kw)  # including __index__, overflow and negative values
    _depth = _get_depth()
    if _limit is not None and _depth > _limit:
        _set_depth(_limit)


def install_depth_hooks() -> None:
    # Install before the first program import, even if only an imported
    # module needs sites. A saved alias or host callable such as partial
    # never goes through callee again. As with the originals, storing the
    # bound functions on a class must not bind an instance argument.
    for native, hook in ((_get_depth, get_coroutine_origin_tracking_depth),
                         (_set_depth, set_coroutine_origin_tracking_depth)):
        hook.__module__ = native.__module__
        hook.__doc__ = native.__doc__
        setattr(sys, native.__name__, types.MethodType(hook, sys))


# Each operation occupies its definition line so co_firstlineno alone maps it, even at line 1.
def _outer(chain: list[Any]) -> Any: return chain.pop()(chain)


def positional(chain: list[Any]) -> Any: return chain.pop()(*chain.pop())


def keywords(chain: list[Any]) -> Any: return chain.pop()(*chain.pop(), **chain.pop())


def _at_location(template: types.CodeType, site: Site) -> types.CodeType:
    filename, line, name = site
    if line == -1:
        # Desugared except* cleanup has no location (RL-1222). CPython's
        # PyCode_Addr2Line returns -1 there, but co_firstlineno cannot be
        # negative. One PY_CODE_LOCATION_INFO_NONE entry per code unit
        # (3.15.2, write_location_entry_start in pycore_code.h).
        table = b"\xf8" * (len(template.co_code) // 2)
        return template.replace(co_filename=filename, co_name=name, co_linetable=table)
    return template.replace(co_filename=filename, co_name=name, co_firstlineno=line)


def callee(fn: Any) -> Any:
    """Supply the native origin walk with the evaluator's call chain.
    At depth zero nothing is built. At positive depth use a frame per
    program site even if a C callable (map, partial) calls the coroutine.
    This leaves cr_origin itself correct after close or resurrection and
    for indirect reads such as operator.attrgetter.
    """
    if not _depth:
        return fn
    if type(fn) is types.FunctionType and not fn.__code__.co_flags & inspect.CO_COROUTINE:
        return fn

    def invoke(*args: Any, **kw: Any) -> Any:
        global _limit
        inner = keywords if kw else positional
        chain = [kw, args, fn] if kw else [args, fn]
        del args, kw
        count = 0
        for site, namespace in sites():
            template = _outer.__code__ if count else inner.__code__
            code = _at_location(template, site)
            chain.append(types.FunctionType(code, namespace))
            count += 1
            if count == _depth:
                break
        if not count:
            raise L.Refused("coroutine origin outside an evaluator frame")
        previous = _limit
        _limit = count
        _set_depth(count)
        try:
            return chain.pop()(chain)
        finally:
            _limit = previous
            _set_depth(_depth if previous is None else min(_depth, previous))

    return invoke


# Bound once by eval1. No imports during a program call or a late finalizer.
walkers: tuple[types.CodeType, ...] = ()


# An operation's code as it reads at a site: the same site asks again at every turn of a loop.
_placed: dict[tuple[types.CodeType, Site], types.CodeType] = {}


def at_site(operation: Any) -> Any:
    """One-line templates below, as for the origin walk. Without a program
    frame (e.g. teardown), leave the operation to the native host."""
    caller = next(sites(), None)
    if caller is None:
        return operation
    site, namespace = caller
    template = operation.__code__
    code = _placed.get((template, site))
    if code is None:
        if len(_placed) > 65536:
            _placed.clear()
        code = _placed[template, site] = _at_location(template, site)
    return types.FunctionType(code, namespace)


# Move value off the frame before STORE_SUBSCR can fail (RL-1929).
def store(mapping: Any, key: Any, value: Any) -> None: mapping[key] = (value, (value := None))[0]


def delete(mapping: Any, key: Any) -> None: del mapping[key]


def discard(stack: list[Any]) -> None: stack.pop()


def release(mapping: Any, key: Any) -> None: mapping.pop(key, None)
