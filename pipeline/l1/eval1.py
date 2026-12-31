"""eval1: the executable semantics of L1.

A reference interpreter for PyCore that delegates every primitive operation to CPython itself
(the semantics of ``+`` on ints, of ``iter``/``next``, of ``isinstance`` are Python's, so the
reference may use them) while implementing the parts L1 makes explicit: scoping and binding,
control flow, the iteration protocol, exception handling, truthiness, function objects.

It is the oracle each later level is tested against: eval2(P(x)) must equal eval1(x).
"""
from __future__ import annotations

import builtins
import inspect
import keyword
import operator
import re
import string.templatelib as templatelib
import sys
import types
import weakref
from builtins import AssertionError, BaseException, compile, exec  # the host's own, whatever a program stores in builtins
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from importlib._bootstrap import _calc___package__, _resolve_name  # type: ignore[attr-defined]  # the import system's own
from opcode import opmap
from pathlib import Path
from typing import Any, TypeGuard, cast

from pipeline.host import BUILTINS, __builtins__ as __builtins__, annotate_rt, ast, dataclasses
from pipeline.quiet import quiet_compile
from pipeline.l1 import code_objects, coroutines, grammar as L
from pipeline.l1.frontend import _BINOPS, _CMPOPS, _UNOPS, lower
from pipeline.l1.staged import flags_of
from pipeline.l1.wf import _bound_in, _walrus, check
from pipeline.l1.captures import store_order
from pipeline.l2.resolve import co_cellvars, co_varnames, moved_on_use, resolve   # the names' kinds are level 2's (L.Assign.swapped)

_BIN: dict[str, Callable[[Any, Any], Any]] = {
    "+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv,
    "//": operator.floordiv, "%": operator.mod, "**": operator.pow, "<<": operator.lshift,
    ">>": operator.rshift, "&": operator.and_, "|": operator.or_, "^": operator.xor, "@": operator.matmul,
}
_IBIN: dict[str, Callable[[Any, Any], Any]] = {
    "+": operator.iadd, "-": operator.isub, "*": operator.imul, "/": operator.itruediv,
    "//": operator.ifloordiv, "%": operator.imod, "**": operator.ipow, "<<": operator.ilshift,
    ">>": operator.irshift, "&": operator.iand, "|": operator.ior, "^": operator.ixor, "@": operator.imatmul,
}
_UN: dict[str, Callable[[Any], Any]] = {"-": operator.neg, "+": operator.pos, "~": operator.invert}
_CMP: dict[str, Callable[[Any, Any], Any]] = {
    "<": operator.lt, "<=": operator.le, "==": operator.eq, "!=": operator.ne, ">": operator.gt,
    ">=": operator.ge, "in": lambda a, b: operator.contains(b, a),
    "not-in": lambda a, b: not operator.contains(b, a), "is": operator.is_, "is-not": operator.is_not,
}


class _Break(BaseException):
    pass


class _Continue(BaseException):
    pass


class _Return(BaseException):
    def __init__(self, value: Any) -> None:
        self.value = value


_SIGNALS = (_Break, _Continue, _Return)


@dataclass
class Scope:
    vars: Any                              # a dict; a class body's is the mapping __prepare__ made
    parent: Scope | None = None            # enclosing scope (closures), None for the module
    locals_: frozenset[str] = frozenset()  # names that are local throughout (Python's rule)
    globals_: frozenset[str] = frozenset()
    nonlocals_: frozenset[str] = frozenset()
    module: Scope | None = None
    # bindings of the frontend's synthetic names (comparison temporaries, comprehension helpers):
    # real bindings for the program's semantics, invisible to globals(), locals() and friends
    temps: dict[str, Any] = field(default_factory=dict)
    matches: list[tuple[BaseException, Any]] = field(default_factory=list)   # active except* matches of this frame
    synthetic: frozenset[str] = frozenset()   # on a module scope: the names its frontend generated
    is_class: bool = False                 # a class body: invisible to the scopes nested in it
    text: bool = False                     # the locals a text was run with (exec, eval): a class-like scope over its globals
    module_frame: bool = False             # a comprehension inlined into the module's code (PEP 709): it reads those locals
    cell: Any = None                       # a class body's __class__ cell, when it has one
    classdict: Any = None                  # a class body's __classdict__ cell, when it has one
    caller: Any = None                     # on a module scope: caller_for's function
    classdict_scope: Scope | None = None   # an annotate function's class: its namespace is read first
    l1: Any = None                         # on a module scope: the L1 module it runs (for the names' kinds, L.Assign.swapped)
    node: Any = None                       # on a function's scope: its L1 node

    cells: dict[str, types.CellType] | None = None  # bindings captured by nested functions
    annotation_cells: dict[str, Any] | None = None  # cells given to this __annotate__ call

    def is_module(self) -> bool:
        return self.module is None

    def local(self, name: str) -> Any:
        """A captured local lives only in its cell, which the program can empty."""
        if self.cells and name in self.cells:
            try:
                return self.cells[name].cell_contents
            except ValueError:
                return _MISSING
        return self.vars.get(name, _MISSING)


_MISSING = object()            # the `missing` intrinsic: what super() finds absent


# ---- LOAD_ATTR's method form on the host (phase 2's C4; refmodel Runtime.load_method, the runtime's load_method) ----------
class _Null:
    """What LOAD_ATTR's method form pushes where no object is to be given first (NULL)."""
    __slots__ = ()

    def __repr__(self) -> str:
        return "NULL"


NULL = _Null()
_NOT_FOUND = _Null()
_METHOD_DESCRIPTOR = 1 << 17                     # Py_TPFLAGS_METHOD_DESCRIPTOR
_MANAGED_DICT = 1 << 4                           # Py_TPFLAGS_MANAGED_DICT
_GENERIC_GETATTRIBUTE = object.__dict__["__getattribute__"]
_TYPE_DICT = type.__dict__["__dict__"]
_TYPE_MRO = type.__dict__["__mro__"]
_type_flags = type.__dict__["__flags__"].__get__
_type_module = type.__dict__["__module__"].__get__
_type_qualname = type.__dict__["__qualname__"].__get__


def _type_lookup(tp: type, name: str) -> Any:
    """_PyType_Lookup: the first class of the MRO whose own dict has the name, read as the type keeps them (no metaclass
    asked)."""
    for k in _TYPE_MRO.__get__(tp, type(tp)):
        d = _TYPE_DICT.__get__(k, type(k))
        if name in d:
            return d[name]
    return _NOT_FOUND


# 3.15.2's type_add_common_descriptor shares one __dict__ descriptor
# (owned by object) across heap types. Borrow it from our own class to
# read a managed dict even when the program masks the descriptor.
_instance_dict = Scope.__dict__["__dict__"].__get__


def load_method(obj: Any, name: str) -> tuple[Any, Any]:
    """_PyObject_GetMethod on the host's objects: (what `obj.name(...)` calls, the object to give it first, or NULL). A
    function the class has (its type a method descriptor), with nothing in the object's dict before it, comes with the object
    and no bound method is made; anything else is the attribute. A type whose tp_getattro is not PyObject_GenericGetAttr (its
    MRO's __getattribute__ is not object's, or a class has __getattr__) reads it as getattr does, which gives any
    AttributeError without them the name and the object; the generic way gives them only to "no attribute", and an error a
    descriptor raises is its own (C-3-102).

    The host has no read of an object's dict that makes none. A dict at tp_dictoffset (an exception's, BytesIO's, a
    function's) is read by the plain read, which makes none (BaseException.__reduce__ and BytesIO.__getstate__ tell): the plain
    read is the method form but for the bound method it makes when the class's function is what it finds, which is told by
    equality and dropped. The dict CPython keeps for the object is read through `__dict__`, which makes one where it has none
    and the plain read would make an ordinary one; the two differ only after `del obj.__dict__` (D-23's state), where CPython's
    method form makes none: eval1 then makes the dict sharing the class's keys that the next write would, so a plain read
    after the call, before any write, is not exact here."""
    tp = type(obj)
    if _type_lookup(tp, "__getattribute__") is not _GENERIC_GETATTRIBUTE or _type_lookup(tp, "__getattr__") is not _NOT_FOUND:
        return getattr(obj, name), NULL
    descr = _type_lookup(tp, name)
    get: Any = _NOT_FOUND
    method = False
    if descr is not _NOT_FOUND:
        kind = type(descr)
        get = _type_lookup(kind, "__get__")
        if _type_flags(kind) & _METHOD_DESCRIPTOR:
            method = True
        elif get is not _NOT_FOUND and (_type_lookup(kind, "__set__") is not _NOT_FOUND
                                        or _type_lookup(kind, "__delete__") is not _NOT_FOUND):
            return get(descr, obj, tp), NULL
    if not _type_flags(tp) & _MANAGED_DICT:
        found = getattr(obj, name)
        if method and get is not _NOT_FOUND:
            bound = get(descr, obj, tp)
            if type(found) is type(bound) and found == bound:
                return descr, obj
        return found, NULL
    found = dict.get(_instance_dict(obj, tp), name, _NOT_FOUND)
    if found is not _NOT_FOUND:
        return found, NULL
    if method:
        return descr, obj
    if get is not _NOT_FOUND:
        return get(descr, obj, tp), NULL
    if descr is not _NOT_FOUND:
        return descr, NULL
    return getattr(obj, name), NULL              # nothing has it: PyObject_GetAttr's error, with the name and the object


def method_form(e: L.Call) -> bool:
    """maybe_optimize_method_call: a call of an attribute with no starred argument, no `**` and fewer than 30 stack items is
    made as a method call; not one of an attribute of a name the module's scope imports (`plain`: is_import_originated,
    whatever the name holds where the call is; review A55, RL-1195)."""
    return isinstance(e.func, L.GetAttr) and not e.plain and not any(isinstance(a, L.Starred) for a in e.args) \
        and all(k is not None for k, _ in e.kwargs) and len(e.args) + len(e.kwargs) + (1 if e.kwargs else 0) < 30


def __bella_call__(fn: Any, args: Any, kwargs: Any) -> Any:
    # a call with no keyword items passes no dict (CALL); one with any, even an empty **{},
    # passes the dict (CALL_FUNCTION_EX): a C type that refuses keywords can tell the two apart
    try:
        return fn(*args) if kwargs is None else fn(*args, **kwargs)
    finally:
        # A thrown instance owns its traceback. Never retain the call arguments
        # on that traceback after the call has unwound.
        del kwargs, args, fn


def caller_for(module: Scope) -> Any:
    """The function eval1 makes its calls through, one per module, whose globals are that
    module's: C code that reads the calling frame's globals (type.__new__ filling a missing
    __module__) then sees the program's module, as under CPython, not eval1's. Code that walks
    further up the stack (sys._getframe, sys._getframemodulename) is not served by this."""
    if module.caller is None:
        module.caller = types.FunctionType(__bella_call__.__code__, module.vars, "__bella_call__")
    return module.caller


class ClassBodyFunction:
    """What a ClassBody evaluates to: build_class calls it with the namespace."""

    def __init__(self, interp: Interpreter, node: L.ClassBody, closure: Scope) -> None:
        self.interp, self.node, self.closure = interp, node, closure

    def __call__(self, ns: Any) -> Any:
        return self.interp.run_class_body(self.node, self.closure, ns)


def zero_arg_super(s: Any, cell: Any, first: Any) -> Any:
    """super() with no arguments in a function (super_init_without_args, Objects/typeobject.c):
    a `super` that is not the builtin is called with no arguments; the builtin reads the
    function's first argument and its __class__ cell, with CPython's errors in its order."""
    if s is not super:
        return s()
    if first is _MISSING:
        raise RuntimeError("super(): no arguments")
    if cell is _MISSING:
        raise RuntimeError("super(): __class__ cell not found")
    empty = False
    try:
        cls = cell.cell_contents
    except ValueError:
        empty = True
    if empty:
        raise RuntimeError("super(): empty __class__ cell")
    if not issubclass(type(cls), type):
        raise RuntimeError(f"super(): __class__ is not a type ({_tp_name(type(cls))})")
    return super(cls, first)


# ---- imports ---------------------------------------------------------------------------------
# The frontend lowers import statements to import_name, import_from and import_star (desugar-
# imports). eval1 runs the last two with CPython's own IMPORT_FROM and import-star code, on the
# object import_name returned: a module-level `from _ import NAME` whose __import__ hands that
# object over once, then behaves as the real one (a lazy attribute made by IMPORT_FROM keeps
# the builtins it was made with), so lazy objects, the sys.modules fallback and every error are
# CPython's.
_FROM_CODE: dict[str, types.CodeType] = {}
with quiet_compile():
    _STAR_CODE = compile("from _ import *", "<bella import *>", "exec", dont_inherit=True)


def _handing_over(value: Any) -> dict[str, Any]:
    # IMPORT_NAME has finished. The hook it called may have deleted
    # itself; IMPORT_FROM does not require the hook a second time.
    real = vars(builtins).get("__import__", _MISSING)
    handed = [False]

    def __import__(*args: Any, **kwargs: Any) -> Any:
        if not handed[0]:
            handed[0] = True
            return value
        if real is _MISSING:
            raise ImportError("__import__ not found")
        return real(*args, **kwargs)
    return {**vars(builtins), "__import__": __import__}


def host_name(name: str) -> str:
    """Spell an already normalised identifier in generated Python source.
    The parser recognises keyword tokens before NFKC. A fullwidth first
    letter selects NAME and normalises back to the exact same identifier."""
    if keyword.iskeyword(name):
        return chr(ord(name[0]) + 0xFEE0) + name[1:]
    return name


def import_from(module: Any, name: str) -> Any:
    """IMPORT_FROM (_PyEval_ImportFrom, _PyEval_LazyImportFrom on a lazy object)."""
    code = _FROM_CODE.get(name)
    if code is None:
        with quiet_compile():
            code = _FROM_CODE[name] = compile(f"from _ import {host_name(name)} as __bella_value__", "<bella import>", "exec",
                                              dont_inherit=True)
    ns: dict[str, Any] = {"__builtins__": _handing_over(module), "__name__": "<bella import>"}
    exec(code, ns)  # noqa: S102  # CPython's own IMPORT_FROM on the given object
    return ns["__bella_value__"]


def import_star(module: Any, namespace: Any) -> None:
    """INTRINSIC_IMPORT_STAR (import_all_from): __all__, else the public keys of __dict__,
    stored into the namespace (a dict directly, another mapping by __setitem__)."""
    exec(_STAR_CODE, {"__builtins__": _handing_over(module), "__name__": "<bella import *>"}, namespace)  # noqa: S102


with quiet_compile():  # the literal callee is a placeholder for the program's function
    _AT_MODULE_LEVEL = compile("'bella:f'('bella:0', 'bella:1', 'bella:2', 'bella:3', 'bella:4')",
                               "<bella import>", "eval", dont_inherit=True)


def _call_at_module_level(globals_: dict[str, Any], func: Any, *args: Any) -> Any:
    """func(*args) from a frame whose globals and locals are both `globals_`, as a module body's
    are: __lazy_import__ requires it of the frame that calls it (import.c, 3.15.2). The call is an
    expression whose constants are the function and its arguments, so the namespace is not
    touched (eval adds __builtins__ if missing, as exec does for any module)."""
    values = {"bella:f": func, **{f"bella:{i}": a for i, a in enumerate(args)}}
    consts = tuple(values[c] if isinstance(c, str) and c in values else c for c in _AT_MODULE_LEVEL.co_consts)
    assert len(args) == 5 and sum(isinstance(c, str) and c in values for c in _AT_MODULE_LEVEL.co_consts) == 6
    return eval(_AT_MODULE_LEVEL.replace(co_consts=consts), globals_, globals_)  # noqa: S307  # constants only


def _frame_builtins(globals_: dict[str, Any]) -> Any:
    """_PyEval_BuiltinsFromGlobals: globals['__builtins__'] (a module stands for its dict), else
    the interpreter's."""
    b = dict.get(globals_, "__builtins__", _MISSING)
    if b is _MISSING:
        return vars(builtins)
    return vars(b) if isinstance(b, types.ModuleType) else b


_BUILD_CLASS = builtins.__build_class__


def load_build_class(globals_: dict[str, Any], interp: Any) -> Any:
    """LOAD_BUILD_CLASS looks in the frame's builtins before evaluating bases.
    Only the original builder is implemented by the evaluator's prelude."""
    try:
        builder = _frame_builtins(globals_)["__build_class__"]
    except KeyError:
        pass
    else:
        return interp.runtime("build_class") if builder is _BUILD_CLASS else builder
    raise NameError("__build_class__ not found")


def import_name(name: str, fromlist: Any, level: int, mode: str, globals_: dict[str, Any], locals_: Any) -> Any:
    """IMPORT_NAME (_PyEval_LazyImportName, _PyEval_ImportName; Python/ceval.c, 3.15.2). A
    default-mode import (module scope, outside try/except/finally) is lazy when the lazy-imports
    mode is "all" or __lazy_modules__ names the module; a lazy one calls __lazy_import__."""
    b = _frame_builtins(globals_)
    lazy = mode == "lazy"
    if mode == "default":
        if sys.get_lazy_imports() == "all":
            lazy = True
        else:
            listed: Any = _MISSING
            try:
                listed = globals_["__lazy_modules__"]
            except KeyError:
                pass
            if listed is not _MISSING:
                absolute = name if level == 0 else _resolve_name(name, _calc___package__(globals_), level)
                lazy = absolute in listed
    key = "__lazy_import__" if lazy else "__import__"
    found = True
    try:
        func = b[key]
    except KeyError:
        found = False
    if not found:
        raise ImportError(f"{key} not found")
    if lazy:
        return _call_at_module_level(globals_, func, name, globals_, globals_ if locals_ is None else locals_, fromlist, level)
    return func(name, globals_, None if locals_ is None else locals_, fromlist, level)


def _reify(value: Any, name: str, namespace: Any) -> Any:
    """A lazy import loaded from a namespace (a global, a builtin, a class body's name) is
    resolved and the namespace, if it still holds it, gets the result (pipeline/staging/
    annotate_rt.py, read from CPython 3.15.2's bytecodes.c)."""
    return annotate_rt._reify(value, name, namespace)


_PRELUDE = Path(__file__).resolve().parents[2] / "runtime" / "prelude"
_LOWERED: dict[Path, L.Module] = {}


def _lowered(path: Path) -> L.Module:
    """A runtime module written in Python (runtime/prelude), lowered once per process."""
    if path not in _LOWERED:
        with quiet_compile():
            module = lower(path.read_text(encoding="utf-8"), path.name)
        check(module)
        _LOWERED[path] = module
    return _LOWERED[path]


class _FrameLocals(dict[str, Any]):
    """The host traceback owns this mapping on escape. Release as fast slots, not in dict order.

    No value may be finalised while `__del__` runs: CPython releases a frame's slots with the releasing code's
    frame current, and with none at exit, where a finaliser's warning names `<sys>:0`. So `__del__` only puts the
    entries into the order of release, the slots in reverse and then what else the mapping held, and the host
    lets them go in that order when it frees or clears the mapping, after `__del__` has returned. Nothing new
    holds a value then, so a mapping in cyclic garbage goes in the collection that found it."""
    order: tuple[str, ...] = ()

    def __del__(self) -> None:
        if not self:
            return
        order = self.order
        entries = [(name, self[name]) for name in reversed(order) if name in self]
        entries += [entry for entry in self.items() if entry[0] not in order]
        self.clear()
        self.update(entries)


def _entry_parameters(kinds: tuple[str, ...]) -> tuple[list[str], str]:
    """Declare in signature order and move to L1 in co_varnames order.
    Clear the wrapper's copy before the body can reassign or delete a parameter."""
    order = ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
    slots = sorted(kinds, key=order.index)
    args = [f"p{i}" for i in range(len(slots))]
    parts: list[str] = []
    for k in L.PARAM_KINDS:
        group = [arg for arg, tag in zip(args, slots, strict=True) if tag == k]
        if k == "keyword-only" and group and "*args" not in slots:
            parts.append("*")
        parts.extend({"*args": "*", "**kwargs": "**"}.get(k, "") + arg for arg in group)
        if k == "positional-only" and group:
            parts.append("/")
    transferred = ", ".join(f"({a}, ({a} := None))[0]" for a in args)
    return parts, transferred


@cache
def _plain_template(kinds: tuple[str, ...], nlocals: int, classcell: bool) -> types.CodeType:
    """One host template per slot layout. Only placeholders enter the parser."""
    parts, transferred = _entry_parameters(kinds)
    lines = ["def factory(run, cls):", f" def entry({', '.join(parts)}):"]
    if classcell:
        lines.append("  nonlocal cls")
    lines.extend(f"  if False: v{i} = None" for i in range(len(kinds), nlocals))
    values = f"({transferred},)" if kinds else "()"
    lines.append(f"  return run({values})")
    with quiet_compile():
        template = compile("\n".join(lines), "<function>", "exec", dont_inherit=True)
    factory, = (c for c in template.co_consts if isinstance(c, types.CodeType))
    entry, = (c for c in factory.co_consts if isinstance(c, types.CodeType))
    return entry


def suspension_code(kind: str, name: str, qualname: str, line: int, params: tuple[tuple[str, str], ...],
               names: tuple[str, ...], filename: str, flags: int, doc: str | None, *,
               body: list[ast.stmt] | None = None, classcell: bool = False) -> types.CodeType:
    """Lend the evaluators CPython's binding, code identity and coroutine protocol.
    A suspending L1 body supplies its control around calls to the evaluator.
    Use private placeholders, then give the slots their public names (also for binding).
    Move each binding off the wrapper frame at entry so a reassignment can release it."""
    parts, transferred = _entry_parameters(tuple(tag for _, tag in params))
    prefix = "" if kind == "generator" else "async "
    lines = ["def factory(run, cls):", f" {prefix}def entry({', '.join(parts)}):"]
    if classcell:
        lines.append("  nonlocal cls")
    lines.extend(f"  if False: v{i} = None" for i in range(len(params), len(names)))
    if kind in ("generator", "async generator"):
        lines.append("  if False: yield")
    if body is not None:
        # Keep the interpreter frame in a cell, out of the public parameter/local names.
        lines.extend(["  if False: lambda: frame", f"  frame = run({transferred})"])
    else:
        lines.append(f"  return run({transferred})")
    lines.append(" return entry")
    source = "\n".join(lines)
    template: str | ast.Module = source
    if body is not None:
        with quiet_compile():
            tree = ast.parse(source)
        factory = tree.body[0]
        assert isinstance(factory, ast.FunctionDef)
        entry = factory.body[0]
        assert isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef))
        # Keep the statement lines below absolute when co_firstlineno is replaced.
        entry.lineno = entry.end_lineno = line
        # A close that suspends again can resurrect the generator. Detach
        # only when control actually leaves the native suspension body.
        entry.body.append(ast.Try(body, [], [], [ast.Expr(_frame_call("finish"))]))
        template = ast.fix_missing_locations(tree)
    space: dict[str, Any] = {}
    with quiet_compile():
        module_code = compile(template, filename, "exec", dont_inherit=True)
    exec(module_code, space)  # noqa: S102  # fixed template and L1 callbacks
    code: types.CodeType = space["factory"](None, None).__code__
    flags |= code.co_flags & ~inspect.CO_NESTED
    if doc is not None:
        flags |= inspect.CO_HAS_DOCSTRING
    # Keep private cell names disjoint from user locals. replace() merges
    # a cell with a fast slot of the same name (e.g. a parameter "frame").
    # Inlined clauses may also give the frame cell a fast slot.
    private = tuple("." + n for n in code.co_varnames[len(names):])
    return code.replace(co_name=name, co_qualname=qualname, co_varnames=names + private, co_firstlineno=line, co_flags=flags,
                        co_cellvars=tuple("." + n for n in code.co_cellvars), co_freevars=("__class__", ".run") if classcell else (".run",))


def refuse_async(message: str) -> None:
    raise L.Refused(message)


@dataclass(eq=False)
class _Annotation:
    """annotationlib can run __annotate__.__code__ with new globals and
    cells. Carry the L1 definition as a code constant, never a program
    namespace or closure. The lambda captures the cells of *this* call,
    including an empty cell which must not be read until its name is used.
    """
    interpreter: weakref.ReferenceType[Interpreter]
    source: L.Module
    node: L.FunctionDef
    free: tuple[str, ...]

    def run(self, capture: types.FunctionType, fmt: Any) -> Any:
        interp = self.interpreter()
        if interp is None:
            # run_source's returned functions may outlive the interpreter.
            interp = Interpreter()
        module = Scope(capture.__globals__, synthetic=self.source.synthetic, l1=self.source)
        cells = dict(zip(self.free, capture.__closure__ or (), strict=True))
        scope = Scope({}, module, _local_names(self.node), module=module, node=self.node,
                      temps={self.node.params[0].name: fmt}, annotation_cells=cells)
        if interp.staged is not None:
            interp._check_entry(module, self.node.qualname)
        return interp.execute_body(self.node, scope)


def _closure_cell(scope: Scope, name: str) -> types.CellType:
    """Share a live cell with every function capturing this binding."""
    while not scope.is_module():
        if scope.is_class:
            if name == "__classdict__" and scope.classdict is not None:
                return cast(types.CellType, scope.classdict)
            if name == "__class__" and scope.cell is not None:
                return cast(types.CellType, scope.cell)
        if scope.annotation_cells is not None and name in scope.annotation_cells:
            return cast(types.CellType, scope.annotation_cells[name])
        if name in scope.temps or (not scope.is_class and name in scope.locals_):
            if scope.cells is None:
                scope.cells = {}
            if name not in scope.cells:
                if name in scope.temps:
                    scope.cells[name] = types.CellType(scope.temps[name])
                else:
                    scope.cells[name] = types.CellType(scope.vars.pop(name)) if name in scope.vars else types.CellType()
            return scope.cells[name]
        assert scope.parent is not None
        scope = scope.parent
    raise L.Unsupported(f"missing closure cell {name!r}")


@cache
def _annotation_template(count: int) -> types.CodeType:
    # Sort the placeholders like the resolved free names. No implementation
    # cell may appear here: annotationlib substitutes every one of them.
    slots = ", ".join(f"v{i:08}" for i in range(count))
    text = (f"def outer({slots}):\n"
            " def entry(format, /):\n"
            f"  return (...).run(lambda: ({slots}), format)\n")
    with quiet_compile():
        template = compile(text, "<annotation>", "exec", dont_inherit=True)
    outer, = (c for c in template.co_consts if isinstance(c, types.CodeType))
    entry, = (c for c in outer.co_consts if isinstance(c, types.CodeType))
    return entry


def _annotation_function(interp: Interpreter, node: L.FunctionDef, module: Scope, closure: Scope,
                         free: tuple[str, ...]) -> types.FunctionType:
    if id(node) not in interp.plain_codes:
        entry = _annotation_template(len(free))
        plan = _Annotation(weakref.ref(interp), module.l1, node, free)
        consts = tuple(plan if c is Ellipsis else c for c in entry.co_consts)
        interp.plain_codes[id(node)] = entry.replace(co_consts=consts, co_freevars=free, co_name=node.name,
                                                     co_filename=module.l1.source, co_qualname=node.qualname,
                                                     co_firstlineno=node.first_line or node.line)
    cells = tuple(_closure_cell(closure, name) for name in free)
    return types.FunctionType(interp.plain_codes[id(node)], module.vars, node.name, None, cells or None)


def wrapper_function(code: types.CodeType, namespace: Any, callback: Any, free: tuple[str, ...],
                     cells: tuple[types.CellType, ...]) -> types.FunctionType:
    # Keep the public tuple on the private callback, per function, never
    # on the shared code or in the dictionary copied by functools.wraps.
    # Host dataclasses also reads __class__ directly, outside the evaluator.
    native: tuple[types.CellType, ...] = (types.CellType(callback),)
    if cells:
        callback.public_closure = cells
        if "__class__" in free:
            native = (cells[free.index("__class__")], *native)
    return types.FunctionType(code, namespace, code.co_name, None, native)


def make_function(interp: Interpreter, node: L.FunctionDef | L.Lambda, closure: Scope) -> types.FunctionType:
    """A real CPython function object for an L1 function, so that binding as a method,
    ``staticmethod``, ``functools.wraps`` and ``type.__new__``'s checks see CPython's function
    type. The host binds the arguments from the very slots and live defaults that
    ``inspect.signature`` reads."""
    module = closure if closure.is_module() else closure.module
    assert module is not None
    name = node.name if isinstance(node, L.FunctionDef) else "<lambda>"

    source = module.l1
    if id(source) not in _RESOLVED:
        _RESOLVED[id(source)] = (source, resolve(source))
    resolved = _RESOLVED[id(source)][1].of(node)

    if isinstance(node, L.FunctionDef) and node.annotation and node.name == "__annotate__":
        return _annotation_function(interp, node, module, closure, resolved.freevars)

    classcell = "__class__" in resolved.freevars
    cells = tuple(_closure_cell(closure, n) for n in resolved.freevars)

    # A generator function must itself own the native suspension code. The
    # genexpr helper still takes a separate, eagerly acquired iterator.
    if node.kind in ("generator", "coroutine", "async generator") and name != "<genexpr>":
        suspends = node.kind in ("generator", "async generator") or (
            isinstance(node, L.FunctionDef) and any(_has_yield(s) for s in node.body))
        if id(node) not in interp.suspension_codes:
            flags = interp.suspension_flags(resolved.parent)
            params = tuple((p.name, p.kind) for p in node.params)
            plan = _Suspensions(coroutine=node.kind != "generator")
            body: list[ast.stmt] | None
            if isinstance(node, L.Lambda):
                body = [*plan.block(node.prelude), ast.Return(plan.expr(node.body))]
                first, doc = node.line, None
            else:
                body = plan.block(node.body) if suspends else None
                first, doc = node.first_line or node.line, node.docstring
            layout = code_objects.Body(co_varnames(resolved), co_cellvars(resolved), resolved.freevars)
            code = layout.attach(suspension_code(node.kind, name, node.qualname or name, first, params, layout.varnames,
                                            module.vars.get("__file__") or "<async>", flags, doc, body=body, classcell=classcell))
            interp.suspension_codes[id(node)] = code, plan.nodes
        code, nodes = interp.suspension_codes[id(node)]
        names = code.co_varnames

        def resume(*values: Any) -> Any:
            bindings = _FrameLocals(zip(names[:len(node.params)], values, strict=True))
            bindings.order = names
            scope = Scope(bindings, closure, _local_names(node),
                          node.globals if isinstance(node, L.FunctionDef) else frozenset(),
                          node.nonlocals if isinstance(node, L.FunctionDef) else frozenset(), module=module, node=node)
            del values
            if interp.staged is not None:
                interp._check_entry(module, node.qualname)
            if suspends:
                return _Frame(interp, scope, nodes)
            try:
                return interp.execute_body(node, scope)
            finally:
                if resolved.children:
                    scope.vars = {}

        return wrapper_function(code, module.vars, resume, resolved.freevars, cells)

    # The resolver includes private parameters (e.g. a comprehension's iterator)
    # in params, but leaves them out of the program's co_varnames.
    slots = tuple(resolved.params)
    hidden = tuple(n for n in slots if n in module.synthetic)
    if id(node) not in interp.plain_codes:
        layout = code_objects.Body(co_varnames(resolved), co_cellvars(resolved), resolved.freevars)
        public = {p.name: p.public or p.name for p in node.params}
        names = tuple(public[n] for n in slots) + layout.varnames[len(slots) - len(hidden):]
        entry = _plain_template(tuple(p.kind for p in node.params), len(names), classcell)
        flags = interp.suspension_flags(resolved.parent) | (entry.co_flags & ~inspect.CO_NESTED)
        first = node.line
        if isinstance(node, L.FunctionDef):
            first = node.first_line or first
            if node.docstring is not None:
                flags |= inspect.CO_HAS_DOCSTRING
        code = entry.replace(co_name=name, co_qualname=node.qualname or name, co_varnames=names,
                             co_filename=source.source, co_firstlineno=first, co_flags=flags,
                             co_freevars=("__class__", ".run") if classcell else (".run",))
        interp.plain_codes[id(node)] = layout.attach(code)

    def run(values: tuple[Any, ...]) -> Any:
        bindings = _FrameLocals(zip(slots, values, strict=True))
        del values
        scope = Scope(bindings, closure, _local_names(node),
                      node.globals if isinstance(node, L.FunctionDef) else frozenset(),
                      node.nonlocals if isinstance(node, L.FunctionDef) else frozenset(), module=module,
                      module_frame=isinstance(node, L.FunctionDef) and node.module_frame,
                      classdict_scope=_nearest_class(closure) if isinstance(node, L.FunctionDef) and node.classdict else None, node=node)
        for key in hidden:
            scope.temps[key] = bindings.pop(key)
        if interp.staged is not None:
            interp._check_entry(module, node.qualname)
        if name == "<genexpr>":
            assert isinstance(node, L.FunctionDef)
            bindings.order = co_varnames(resolved)
            if node.kind == "async generator" and not resolved.freevars:
                # An uncaptured enclosing frame can itself hold the result.
                scope.parent = module
            return interp.run_genexpr(node, scope)
        bindings.order = _fast_slots(scope)
        try:
            result = interp.execute_body(node, scope)
        finally:
            # Nested definitions keep their cells. Only this frame, including
            # when retained by a traceback, should keep its fast slots.
            if resolved.children:
                scope.vars = {}
        if coroutines.enabled:
            # A nested definition may keep the lexical Scope alive. Only cells
            # survive normal return. A warning here belongs to the caller.
            for local in reversed(bindings.order):
                coroutines.at_site(coroutines.release)(bindings, local)
        # A traceback that is the result reaches this frame through f_back: this frame must not keep it.
        try:
            return result
        finally:
            del result

    return wrapper_function(interp.plain_codes[id(node)], module.vars, run, resolved.freevars, cells)


_NEW_HEAD, _NEW_TAIL = "NoneType.__new__(", " is not a subtype of NoneType"
_NONE_NEW: Any = type(None).__new__


def _tp_name(t: type) -> str:
    """A type's tp_name, which no attribute of the class tells: a C type made from a spec keeps the spec's whole name
    (re.Pattern, itertools.count), a class statement's is its __name__. tp_new_wrapper (Objects/typeobject.c) writes it twice
    in the message it raises for a class that is no subtype of the one whose __new__ it is, and no class but NoneType is a
    subtype of NoneType; the message, whose two halves are known, gives it back whole."""
    if t is type(None):
        return "NoneType"
    try:
        _NONE_NEW(t)
    except TypeError as exc:
        text = str(exc.args[0])
    else:                                       # pragma: no cover  # NoneType's __new__ makes no other class's instance
        raise AssertionError(t)
    size = (len(text) - len(_NEW_HEAD) - len("): ") - len(_NEW_TAIL)) // 2
    name = text[len(_NEW_HEAD):len(_NEW_HEAD) + size]
    assert text == f"{_NEW_HEAD}{name}): {name}{_NEW_TAIL}", text
    return name


def _fully_qualified(t: type) -> str:
    """%T (_PyType_GetFullyQualifiedName): module.qualname, with no module for builtins and
    __main__."""
    if not _type_flags(t) & (1 << 9):  # Py_TPFLAGS_HEAPTYPE
        return _tp_name(t)
    qualname = str.__str__(_type_qualname(t))
    module = _type_module(t)
    if issubclass(type(module), str) and str.__str__(module) not in ("builtins", "__main__"):
        return f"{str.__str__(module)}.{qualname}"
    return qualname


# LOAD_COMMON_CONSTANT and the implicit handler of a with statement use
# interpreter objects, even while the program changes the builtins module.
FIXED_EXCEPTIONS = {cls.__name__: cls for cls in (AssertionError, BaseException, NotImplementedError, StopAsyncIteration)}

# Read the fields used by the interpreter itself, even on an exception
# whose class replaces the public attribute with a descriptor.
_TRACEBACK = BaseException.__dict__["__traceback__"]
_CONTEXT = BaseException.__dict__["__context__"]
_CAUSE = BaseException.__dict__["__cause__"]
exception_traceback = _TRACEBACK.__get__
exception_context = _CONTEXT.__get__
exception_cause = _CAUSE.__get__
set_traceback = _TRACEBACK.__set__
set_context = _CONTEXT.__set__


def async_special(obj: Any, name: str) -> Any:
    """Bind on the type alone, including descriptors in a base class."""
    try:
        cls = type(obj)
        member = _type_lookup(cls, name)
        if member is _NOT_FOUND:
            if name in ("__aenter__", "__aexit__"):
                message = f"'{_fully_qualified(cls)}' object does not support the asynchronous context manager protocol (missed {name} method)"
                if all(_type_lookup(type(_type_lookup(cls, key)), "__get__") is not _NOT_FOUND for key in ("__enter__", "__exit__")):
                    message += " but it supports the context manager protocol. Did you mean to use 'with'?"
                raise TypeError(message)
            raise TypeError(f"missing {name} on {_tp_name(cls)}")
        if name in ("__aenter__", "__aexit__"):
            return _with_method(member, obj)
        get = _type_lookup(type(member), "__get__")
        return member if get is _NOT_FOUND else get(member, obj, cls)
    finally:
        del obj


def async_iter(source: Any) -> Any:
    try:
        it = async_special(source, "__aiter__")()
    finally:
        del source
    if _type_lookup(type(it), "__anext__") is _NOT_FOUND:
        name = _tp_name(type(it))
        del it
        raise TypeError(f"'async for' received an object from __aiter__ that does not implement __anext__: {name}")
    return it


class _Ready:
    """Pass an already converted iterator to host await without calling its own __await__."""
    def __init__(self, it: Any, token: Any) -> None:
        # The host checks the iterator returned by __await__ before it drops
        # this wrapper. Only then may the token's finalizer change its slots.
        self.it, self.token = it, token

    def __await__(self) -> Any:
        return self.it


def async_turn(it: Any, line: int) -> Any:
    """GET_ANEXT wraps conversion errors only, never slot or SEND errors."""
    try:
        value = async_special(it, "__anext__")()
    finally:
        del it
    try:
        if type(value) is types.GeneratorType and value.gi_code.co_flags & inspect.CO_ITERABLE_COROUTINE:
            return value
        if type(value) is types.CoroutineType:
            # GET_ANEXT skips the GET_AWAITABLE check for an existing delegate.
            return _Ready(value.__await__(), value) if value.cr_await is not None else value
        iterator = async_special(value, "__await__")()
        if (type(iterator) is types.CoroutineType or _type_lookup(type(iterator), "__next__") is _NOT_FOUND
                or type(iterator) is types.GeneratorType and iterator.gi_code.co_flags & inspect.CO_ITERABLE_COROUTINE):
            del iterator
            raise TypeError("__await__ must return an iterator")
        return _Ready(iterator, value)
    except L.Refused:
        raise
    except BaseException as exc:  # noqa: BLE001  # _PyErr_FormatFromCause
        raise TypeError(f"'async for' received an invalid object from __anext__: {_tp_name(type(value))}") from exc
    finally:
        del value


_METHOD_TYPE = types.MethodType   # the host's own: a program may store another object in types.MethodType


def _with_method(member: Any, obj: Any) -> Any:
    """LOAD_SPECIAL keeps a method descriptor and its receiver until CALL.
    MethodType stores that pair without invoking the descriptor's __get__.
    In particular a C descriptor checks its receiver only on the call.
    """
    try:
        if _type_flags(type(member)) & _METHOD_DESCRIPTOR:
            return _METHOD_TYPE(member, obj)
        get = _type_lookup(type(member), "__get__")
        return member if get is _NOT_FOUND else get(member, obj, type(obj))
    finally:
        del obj


def special_lookup(obj: Any, name: str) -> Any:
    """The with statement's special lookup on the type alone."""
    try:
        t = type(obj)
        member = _type_lookup(t, name)
        if member is _NOT_FOUND:
            raise TypeError(f"'{_fully_qualified(t)}' object does not support the context manager protocol")
        return _with_method(member, obj)
    finally:
        del obj  # LOAD_SPECIAL leaves only the stack's manager on failure


_RESOLVED: dict[int, tuple[L.Module, Any]] = {}   # a module's scopes as level 2 resolves them, kept with the module
_SLOTS: dict[int, tuple[Any, tuple[str, ...]]] = {}  # a function's fast names, kept with its node: asked at every return


def _fast_slots(scope: Scope) -> tuple[str, ...]:
    """The names CPython stores with STORE_FAST in this scope: the variables of a function's code that are no cells
    there. The scopes are level 2's to resolve (pipeline/l2/resolve.py), and this level asks it, so that the two
    evaluators and the compiled program store in one order. (The resolver is imported with this module: an import made
    here would run under the evaluator's own importer, in the middle of what it evaluates.)"""
    if scope.node is None or scope.module is None or scope.module.l1 is None:
        return ()
    held = _SLOTS.get(id(scope.node))
    if held is not None and held[0] is scope.node:
        return held[1]
    module = scope.module.l1
    if id(module) not in _RESOLVED:
        _RESOLVED[id(module)] = (module, resolve(module))
    resolved = _RESOLVED[id(module)][1].of(scope.node)
    slots: tuple[str, ...] = ()
    if resolved.function_like:
        cells = frozenset(co_cellvars(resolved))
        slots = tuple(name for name in co_varnames(resolved) if name not in cells)
    _SLOTS[id(scope.node)] = (scope.node, slots)
    return slots


def _fast_names(scope: Scope) -> frozenset[str]:
    return frozenset(_fast_slots(scope))


def _store_order(s: L.Assign, scope: Scope) -> tuple[int, ...] | None:
    """The order of a tuple target's stores where it is not the written one: L.Assign.swapped (last name first where
    every name is a fast local) and L.Assign.captures (a pattern's captures, pipeline/l1/captures.py)."""
    t = s.target
    if not isinstance(t, L.TupleTarget) or (s.captures is None and not s.swapped):
        return None
    fast = _fast_names(scope)
    are_fast = [isinstance(x, L.NameTarget) and x.id in fast for x in t.elts]
    if s.captures is not None:
        return store_order(s.captures, are_fast)
    return tuple(reversed(range(len(are_fast)))) if all(are_fast) else None


_LOCAL_NAMES: dict[int, tuple[Any, frozenset[str]]] = {}


def _local_names(f: L.FunctionDef | L.Lambda) -> frozenset[str]:
    held = _LOCAL_NAMES.get(id(f))
    if held is None or held[0] is not f:
        _LOCAL_NAMES[id(f)] = held = f, _find_local_names(f)
    return held[1]


def _find_local_names(f: L.FunctionDef | L.Lambda) -> frozenset[str]:
    out: set[str] = {p.name for p in f.params}
    if isinstance(f, L.Lambda):
        _walrus(f.body, out)
        _bound_in(f.prelude, out)          # its comprehensions' helpers and their walrus targets (G6 2.4.1)
        return frozenset(out)
    _bound_in(f.body, out)
    return frozenset(out - set(f.globals) - set(f.nonlocals))


# Host builtins whose result depends on the *interpreter's* own frames rather than on the program:
# called naively they would hand eval1's state to the program (found 2026-11-01 while reproducing
# gemini 2.2.1). They are intrinsics here, or refused.
_HOST_STATE = (builtins.globals, builtins.locals, builtins.vars, builtins.dir,
               builtins.eval, builtins.exec, builtins.compile)


class _Iterator:
    """Give FOR_ITER the iterator already acquired by a generator expression."""

    def __init__(self, it: Any) -> None:
        self.it = it

    def __iter__(self) -> Any:
        return self.it


class _AsyncIterator:
    """Supply the acquired iterator's turns to the suspension frame.
    The host keeps the loop owner and handles exhaustion around SEND only.
    No extra delegating frame participates in throw or close.
    """

    def __init__(self, it: Any, line: int) -> None:
        self.it, self.line = it, line

    def __aiter__(self) -> _AsyncIterator:
        return self

    def __anext__(self) -> Any:
        try:
            return async_turn(self.it, self.line)
        finally:
            del self  # a failed call's traceback must not keep the loop owner


class _Frame:
    """L1 operations called from a suspension frame. The evaluator's site stack
    is live only inside callbacks, never while a delegate or the driver runs."""

    refused = L.Refused
    async_iterator = _AsyncIterator
    async_iter = staticmethod(async_iter)
    truth = staticmethod(bool)

    def __init__(self, interp: Interpreter, scope: Scope, nodes: list[L.Node]) -> None:
        self.interp, self.scope, self.nodes = interp, scope, nodes
        self.bindings = scope.vars
        self.site = (_module_of(scope), scope.node.qualname)
        self.matches: list[bool] = []

    def finish(self) -> None:
        # Keep the mapping in self.bindings until the host frees this frame.
        self.scope.vars = {}

    def expr(self, index: int) -> Any:
        self.interp.frames.append(self.site)
        try:
            return self.interp.expr(cast(L.Expr, self.nodes[index]), self.scope)
        finally:
            self.interp.frames.pop()

    def stmt(self, index: int) -> None:
        self.interp.frames.append(self.site)
        try:
            self.interp.stmt(cast(L.Stmt, self.nodes[index]), self.scope)
        finally:
            self.interp.frames.pop()

    def comprehension(self, index: int, iterator: Any) -> _Frame:
        node = cast(L.FunctionDef, self.nodes[index])
        bindings = _FrameLocals()
        bindings.order = co_varnames(_RESOLVED[id(_module_of(self.scope).l1)][1].of(node))
        scope = Scope(bindings, self.scope, _local_names(node), node.globals, node.nonlocals,
                      module=_module_of(self.scope), node=node, temps={node.params[0].name: iterator})
        return _ComprehensionFrame(self.interp, scope, self.nodes)

    def declare(self, index: int) -> bool:
        self.stmt(index)
        return True

    def iterator(self, index: int, value: Any) -> _Iterator:
        _take_iterator(cast(L.Expr, self.nodes[index]), self.scope)
        return _Iterator(value)

    def __getitem__(self, index: int) -> Any:
        target = cast(L.NameTarget, self.nodes[index])
        return self.interp.load(target.id, self.scope, target.line)

    def __setitem__(self, index: int, value: Any) -> None:
        dest = self.nodes[index]
        if isinstance(dest, L.Assign):
            self.interp.assign(dest.target, value.pop(), self.scope, _store_order(dest, self.scope))
        else:
            try:
                self.interp.assign(cast(L.Target, dest), value, self.scope)
            finally:
                del value

    def __delitem__(self, index: int) -> None:
        self.interp.delete(cast(L.NameTarget, self.nodes[index]).id, self.scope)

    def bind(self, name: str, value: Any) -> Any:
        self.interp.store(name, value, self.scope)
        return value

    def function(self, index: int, defaults: tuple[Any, ...], kwdefaults: dict[str, Any]) -> Any:
        node = cast(L.FunctionDef | L.Lambda, self.nodes[index])
        self.interp.frames.append(self.site)
        try:
            return self.interp.make_with_defaults(node, self.scope, defaults, kwdefaults)
        finally:
            self.interp.frames.pop()

    code_read = staticmethod(code_objects.read)

    def callee(self, index: int, fn: Any) -> Any:
        if not any(fn is h for h in _HOST_STATE):
            return code_objects.callee(fn)

        def call(*args: Any, **kw: Any) -> Any:
            e = cast(L.Call, self.nodes[index])
            evaluated = dataclasses.replace(e, args=tuple(L.Const(e.line, v) for v in args),
                                            kwargs=tuple((k, L.Const(e.line, v)) for k, v in kw.items()))
            self.interp.frames.append(self.site)
            try:
                return self.interp._host_state(fn, evaluated, self.scope)
            finally:
                self.interp.frames.pop()
        return call

    def enter(self, name: str | None) -> None:
        exc = sys.exception()
        assert exc is not None
        match = _restore(exc)
        self.matches.append(match)
        if match:
            self.scope.matches.append((exc, exception_traceback(exc)))
        if name:
            self.interp.store(name, exc, self.scope)

    def leave(self, name: str | None) -> None:
        if name:
            self.interp.store(name, None, self.scope)
            self.interp.delete(name, self.scope)
        if self.matches.pop():
            self.scope.matches.pop()

    @staticmethod
    def comparison_result(value: Any) -> Any:
        return value

    @staticmethod
    def run_finally() -> bool:
        return not issubclass(type(sys.exception()), L.Refused)


class _ComprehensionFrame(_Frame):
    # Comprehensions have no suspension_code wrapper.
    def __del__(self) -> None:
        node = self.scope.node
        if node.name == "<genexpr>":
            self.bindings[".0"] = self.scope.temps.pop(node.params[0].name)
        self.finish()


_BINARY = {op: cls for cls, op in _BINOPS.items()}
_UNARY = {op: cls for cls, op in _UNOPS.items()}
_COMPARE = {op: cls for cls, op in _CMPOPS.items()}


def _frame_call(method: str, *args: ast.expr) -> ast.Call:
    return ast.Call(ast.Attribute(ast.Name("frame", ast.Load()), method, ast.Load()), list(args), [])


class _Suspensions:
    """The control around L1 suspension points, as one native host frame.

    An interpreter helper delegated to with yield-from is itself a protocol
    participant. In particular close() closes that helper and discards its
    return, and a failed lookup of throw must restore the *original* frame.
    Instead let CPython put SEND, CLEANUP_THROW, exception handlers and the
    operands pending across a suspension on the caller-visible frame itself.
    No source is run. Subtrees without suspension still go through eval1,
    by index into this definition's L1 nodes. Bindings stay in Scope.
    """

    def __init__(self, *, coroutine: bool, genexpr: bool = False) -> None:
        self.coroutine = coroutine
        self.genexpr = genexpr
        self.nodes: list[L.Node] = []
        self.inlined: dict[str, L.FunctionDef] = {}
        self.inside = 0

    def index(self, node: L.Node) -> ast.Constant:
        self.nodes.append(node)
        return ast.Constant(len(self.nodes) - 1)

    def function(self, node: L.FunctionDef | L.Lambda) -> ast.expr:
        defaults = [self.expr(p.default) for p in node.params if p.default is not None and p.kind != "keyword-only"]
        keys: list[ast.expr | None] = []
        values: list[ast.expr] = []
        for p in node.params:
            if p.default is not None and p.kind == "keyword-only":
                keys.append(ast.Constant(p.name))
                values.append(self.expr(p.default))
        fn: ast.expr = _frame_call("function", self.index(node), ast.Tuple(defaults, ast.Load()), ast.Dict(keys, values))
        if isinstance(node, L.FunctionDef):
            for d in reversed(node.decorators):
                fn = ast.Call(self.expr(d), [fn], [])
        return fn

    def comprehension(self, call: L.Call) -> ast.expr:
        """Recover the clauses from the helper's structured L1. A singleton
        first clause installs a private Scope after acquisition. Host PEP 709
        restores frame on every exit and owns the partial container itself.
        """
        assert isinstance(call.func, L.Name)
        node = self.inlined[call.func.id]
        make = _frame_call("comprehension", self.index(node), self.expr(call.args[0]))
        clauses = [ast.comprehension(ast.Name("frame", ast.Store()), ast.Tuple([make], ast.Load()), [], 0)]
        work = list(node.body[:-1])
        while work:
            s = work.pop(0)
            if isinstance(s, L.Pass):
                continue
            if isinstance(s, L.FunctionDef):
                if s.inlined:
                    self.inlined[s.store or s.name] = s
                    if s.kind == "coroutine":
                        continue
                clauses[-1].ifs.append(_frame_call("declare", self.index(s)))
            elif isinstance(s, L.For):
                it = self.expr(s.iterable)
                target = s.target
                work = list(s.body)
                if s.asynchronous:
                    bind = work.pop(0)
                    assert isinstance(bind, L.Assign)
                    target = bind.target
                    it = _frame_call("async_iterator", it, ast.Constant(s.line))
                elif s.iterator:
                    it = _frame_call("iterator", self.index(s.iterable), it)
                clauses.append(ast.comprehension(self.target(target, ast.Store()), it, [], int(s.asynchronous)))
            elif isinstance(s, L.If):
                clauses[-1].ifs.append(self.expr(s.test))
                work = list(s.body)
            elif isinstance(s, L.Assign):
                # Container initialization is implicit. A later assignment
                # is the frontend's optimized singleton inner clause.
                if len(clauses) > 1:
                    items = ast.Tuple([self.expr(s.value)], ast.Load())
                    clauses.append(ast.comprehension(self.target(s.target, ast.Store()), items, [], 0))
            elif isinstance(s, L.ExprStmt) and isinstance(s.value, L.Call):
                add = s.value
                assert isinstance(add.func, L.Intrinsic)
                item = self.expr(add.args[1])
                if add.func.name == "map_add":
                    return ast.DictComp(item, self.expr(add.args[2]), clauses)
                if add.func.name == "list_append":
                    return ast.ListComp(item, clauses)
                assert add.func.name == "set_add"
                return ast.SetComp(item, clauses)
            else:
                raise L.Unsupported(f"asynchronous comprehension step {type(s).__name__}")
        raise L.Unsupported("asynchronous comprehension without an add")

    def expr(self, e: L.Expr) -> ast.expr:
        made = self.expression(e)
        if self.inside and e.line:
            made.lineno = made.end_lineno = e.line
        return made

    def expression(self, e: L.Expr) -> ast.expr:
        x = self.expr
        if isinstance(e, L.Starred):
            return ast.Starred(x(e.value), ast.Load())
        if isinstance(e, L.BoolOp):
            # Keep even a non-suspending left and/or in the same jump chain.
            # A desugared comparison chain produces a value
            # whose truth an enclosing and/or must ask again (C-2-06).
            left = x(e.left)
            if isinstance(e.left, L.BoolOp) and e.left.chain:
                left = _frame_call("comparison_result", left)
            return ast.BoolOp(ast.And() if e.op == "and" else ast.Or(), [left, x(e.right)])
        if isinstance(e, L.Call) and isinstance(e.func, L.Intrinsic) and e.func.name == "async_iter":
            # Hand over the source directly, without the walker's argument list.
            return _frame_call("async_iter", x(e.args[0]))
        if isinstance(e, L.Call) and (e.suspending or (
                self.inside and isinstance(e.func, L.Name) and e.func.id in self.inlined)):
            self.inside += 1
            try:
                return self.comprehension(e)
            finally:
                self.inside -= 1
        # An element failure belongs to the operation in the enclosing frame.
        direct = self.inside and isinstance(e, (L.BinOp, L.UnaryOp, L.Compare, L.GetAttr, L.GetItem, L.Call))
        if not direct and not _has_yield(e):
            return _frame_call("expr", self.index(e))
        if isinstance(e, L.Yield):
            return ast.Yield(x(e.value) if e.value is not None else None)
        if isinstance(e, L.YieldFrom):
            return ast.YieldFrom(x(e.value))
        if isinstance(e, L.Await):
            return ast.Await(x(e.value))
        if isinstance(e, L.Truth):
            return _frame_call("truth", x(e.operand))
        if isinstance(e, L.Not):
            return ast.UnaryOp(ast.Not(), x(e.operand))
        if isinstance(e, L.UnaryOp):
            return ast.UnaryOp(_UNARY[e.op](), x(e.operand))
        if isinstance(e, L.BinOp):
            return ast.BinOp(x(e.left), _BINARY[e.op](), x(e.right))
        if isinstance(e, L.Compare):
            return ast.Compare(x(e.left), [_COMPARE[e.op]()], [x(e.right)])
        if isinstance(e, L.IfExp):
            return ast.IfExp(x(e.test), x(e.body), x(e.orelse))
        if isinstance(e, L.GetAttr):
            if e.name in code_objects.PUBLIC_FIELDS:
                return _frame_call("code_read", x(e.obj), ast.Constant(e.name))
            return ast.Attribute(x(e.obj), e.name, ast.Load())
        if isinstance(e, L.GetItem):
            return ast.Subscript(x(e.obj), x(e.key), ast.Load())
        if isinstance(e, L.Call):
            if isinstance(e.func, L.Name) and e.func.id == "__bind__":
                return _frame_call("bind", x(e.args[0]), x(e.args[1]))
            fn: ast.expr
            if method_form(e) and isinstance(e.func, L.GetAttr) and e.func.name not in ("replace", "getclosurevars"):
                fn = ast.Attribute(x(e.func.obj), e.func.name, ast.Load())
            else:
                fn = _frame_call("callee", self.index(e), x(e.func))
            return ast.Call(fn, [x(a) for a in e.args], [ast.keyword(k, x(v)) for k, v in e.kwargs])
        if isinstance(e, L.Lambda):
            return self.function(e)
        if isinstance(e, L.ListLit):
            return ast.List([x(a) for a in e.items], ast.Load())
        if isinstance(e, L.TupleLit):
            return ast.Tuple([x(a) for a in e.items], ast.Load())
        if isinstance(e, L.SetLit):
            return ast.Set([x(a) for a in e.items])
        if isinstance(e, L.DictLit):
            return ast.Dict([x(k) if k is not None else None for k in e.keys], [x(v) for v in e.values])
        raise L.Unsupported(f"suspension inside {type(e).__name__} (line {e.line})")

    def slot(self, node: L.Node, ctx: ast.expr_context) -> ast.Subscript:
        return ast.Subscript(ast.Name("frame", ast.Load()), self.index(node), ctx)

    def target(self, t: L.Target, ctx: ast.expr_context) -> ast.expr:
        if isinstance(t, L.NameTarget):
            return self.slot(t, ctx)
        if isinstance(t, L.AttrTarget):
            return ast.Attribute(self.expr(t.obj), t.name, ctx)
        if isinstance(t, L.ItemTarget):
            return ast.Subscript(self.expr(t.obj), self.expr(t.key), ctx)
        if isinstance(t, L.StarTarget):
            return ast.Starred(self.target(t.target, ctx), ctx)
        if isinstance(t, L.TupleTarget):
            return ast.Tuple([self.target(item, ctx) for item in t.elts], ctx)
        raise L.Unsupported(f"suspension inside {type(t).__name__} (line {t.line})")

    def block(self, body: tuple[L.Stmt, ...]) -> list[ast.stmt]:
        out = []
        for s in body:
            if isinstance(s, L.FunctionDef) and s.inlined:
                self.inlined[s.store or s.name] = s
                if s.kind == "coroutine":
                    continue
            statement = self.stmt(s)
            if self.coroutine and s.line:
                statement.lineno = statement.end_lineno = s.line
            out.append(statement)
        return out

    def handler(self, h: L.Handler) -> ast.ExceptHandler:
        name = ast.Constant(h.name)
        enter = ast.Expr(_frame_call("enter", name))
        leave = ast.Expr(_frame_call("leave", name))
        return ast.ExceptHandler(self.expr(h.type) if h.type is not None else None, None,
                                 [enter, ast.Try(self.block(h.body), [], [], [leave])])

    def stmt(self, s: L.Stmt) -> ast.stmt:
        # Keep all branches and transfers in this frame, including a return
        # without an operand that has to cross a suspending finally.
        x, block = self.expr, self.block
        if isinstance(s, L.Return):
            return ast.Return(x(s.value) if s.value is not None else None)
        if isinstance(s, L.Break):
            return ast.Break()
        if isinstance(s, L.Continue):
            return ast.Continue()
        if isinstance(s, L.If):
            return ast.If(x(s.test), block(s.body), block(s.orelse))
        if isinstance(s, L.While):
            return ast.While(x(s.test), block(s.body), block(s.orelse))
        if isinstance(s, L.For):
            if not self.coroutine and _has_yield(s.target):
                # RL-158 explicitly requires the ordinary generator's execution-time refusal.
                message = f"a yield inside a for target is not lowered (line {s.target.line})"
                return ast.Raise(_frame_call("refused", ast.Constant(message)))
            it = x(s.iterable)
            if s.asynchronous:
                turns = _frame_call("async_iterator", it, ast.Constant(s.line))
                if self.genexpr and s.iterable.line:
                    turns.lineno = turns.end_lineno = s.iterable.line
                return ast.AsyncFor(self.target(s.target, ast.Store()), turns, block(s.body), block(s.orelse))
            if s.iterator:
                it = _frame_call("iterator", self.index(s.iterable), it)
            return ast.For(self.target(s.target, ast.Store()), it, block(s.body), block(s.orelse))
        if isinstance(s, L.Try):
            handlers: list[ast.ExceptHandler] = []
            if s.handlers:
                refused = ast.Attribute(ast.Name("frame", ast.Load()), "refused", ast.Load())
                handlers.append(ast.ExceptHandler(refused, None, [ast.Raise()]))
                handlers.extend(self.handler(h) for h in s.handlers)
            final = block(s.finalbody)
            if final:
                final = [ast.If(_frame_call("run_finally"), final, [])]
            return ast.Try(block(s.body), handlers, block(s.orelse), final)
        if isinstance(s, L.Raise):
            return ast.Raise(x(s.exc) if s.exc is not None else None, x(s.cause) if s.cause is not None else None)
        if not _has_yield(s):
            return ast.Expr(_frame_call("stmt", self.index(s)))
        if isinstance(s, L.ExprStmt):
            return ast.Expr(x(s.value))
        if isinstance(s, L.Assign):
            if _has_yield(s.target):
                return ast.Assign([self.target(s.target, ast.Store())], x(s.value))
            # STORE_SUBSCR keeps its argument until __setitem__ returns.
            # Pass a stack the frame can pop before unpacking or raising.
            return ast.Assign([self.slot(s, ast.Store())], ast.List([x(s.value)], ast.Load()))
        if isinstance(s, L.AugAssign):
            dest = self.target(s.target, ast.Store())
            assert isinstance(dest, (ast.Attribute, ast.Subscript))
            return ast.AugAssign(dest, _BINARY[s.op](), x(s.value))
        if isinstance(s, L.Delete):
            return ast.Delete([self.target(t, ast.Del()) for t in s.targets])
        if isinstance(s, L.FunctionDef):
            return ast.Expr(_frame_call("bind", ast.Constant(s.store or s.name), self.function(s)))
        if isinstance(s, L.Assert):
            return ast.Assert(x(s.test), x(s.msg) if s.msg is not None else None)
        raise L.Unsupported(f"suspension inside {type(s).__name__} (line {s.line})")


class Interpreter:
    def __init__(self, builtins_: dict[str, Any] | None = None) -> None:
        self.builtins = vars(builtins) if builtins_ is None else builtins_
        self.plain_codes: dict[int, types.CodeType] = {}
        self.suspension_codes: dict[int, tuple[types.CodeType, list[L.Node]]] = {}
        self.genexpr_codes: dict[int, tuple[types.CodeType, list[L.Node]]] = {}
        self.prelude: dict[str, Any] | None = None
        # the running code, innermost last: (its module scope, co_qualname), as CPython's frames
        # name a staged text's site (module:qualname)
        self.frames: list[tuple[Scope, str]] = []
        self.staged: Any = None          # pipeline.l1.staged.Staged, when the program has artefacts
        self.stage: Any = None           # what makes it at the first staged call, where the run has none at its start
                                         # (run.py's `--modules program`: the program's own dry run)
        self.future: dict[int, frozenset[str]] = {}    # id(module scope's dict) -> its __future__ features

    # ---- entry ---------------------------------------------------------------------------
    def run_module(self, m: L.Module, name: str = "__main__") -> Scope:
        return self.run_in(m, {"__name__": name})

    def run_in(self, m: L.Module, namespace: dict[str, Any]) -> Scope:
        """A module body with `namespace` as its globals (a module's own __dict__, when the
        module system runs it)."""
        namespace.setdefault("__builtins__", vars(builtins))   # what exec() adds to a module's globals
        module = Scope(vars=namespace, synthetic=m.synthetic, l1=m)
        self.future[id(namespace)] = m.future
        self.frames.append((module, "<module>"))
        try:
            self.block(m.body, module)
        finally:
            self.frames.pop()
        return module

    def site(self) -> str:
        module, qualname = self.frames[-1] if self.frames else (None, "<module>")
        name = module.vars.get("__name__") if module is not None else None
        return f"{name}:{qualname}"

    def suspension_flags(self, parent: Any) -> int:
        flags = self.caller_flags()
        if parent.kind == "class":
            flags |= inspect.CO_METHOD
        while parent is not None:
            if parent.function_like:
                flags |= inspect.CO_NESTED
            parent = parent.parent
        return flags

    def caller_flags(self) -> int:
        module = self.frames[-1][0] if self.frames else None
        return flags_of(self.future.get(id(module.vars), frozenset())) if module is not None else 0

    def run_text(self, m: L.Module, g: Any, loc: Any) -> Any:
        """A staged text, as exec and eval run code: with `g` as globals (exec adds
        __builtins__ to it) and `loc`, when it is another mapping, as the locals (names stored
        there, read from there, then globals, then builtins); eval's value is the expression's."""
        if not isinstance(g, dict):
            raise TypeError(f"globals must be a dict, not {_tp_name(type(g))}")
        g.setdefault("__builtins__", vars(builtins))
        module = Scope(vars=g, synthetic=m.synthetic, l1=m)
        self.future.setdefault(id(g), m.future)
        if loc is None or loc is g:
            scope = module
        else:
            bound: set[str] = set()
            _bound_in(m.body, bound)
            scope = Scope(vars=loc, parent=module, locals_=frozenset(bound), globals_=m.globals, module=module, is_class=True, text=True)
        self.frames.append((module, "<module>"))
        try:
            if m.mode == "eval":
                *helpers, last = m.body
                self.block(tuple(helpers), scope)
                assert isinstance(last, L.ExprStmt)
                return self.expr(last.value, scope)
            self.block(m.body, scope)
            return None
        finally:
            self.frames.pop()

    def load_runtime(self) -> None:
        """The Python half of the runtime (runtime/prelude), lowered and run by this interpreter
        like any compiled module; the module system loads it before the program starts, so that
        no lowering happens while program code runs."""
        if self.prelude is None:
            loaded: dict[str, Any] = {}
            for module in ("build_class", "match"):    # match.py is given the runtime's primitive, as the compiled one is
                namespace = {"__name__": f"bella.{module}", "__builtins__": BUILTINS, **_PRIMITIVES}
                loaded.update(self.run_in(_lowered(_PRELUDE / f"{module}.py"), namespace).vars)
            self.prelude = loaded

    def runtime(self, name: str) -> Any:
        self.load_runtime()
        assert self.prelude is not None
        return self.prelude[name]

    def _syn(self, scope: Scope) -> frozenset[str]:
        return (scope if scope.is_module() else scope.module or scope).synthetic

    def _host_state(self, fn: Any, e: L.Call, scope: Scope) -> Any:
        return _host_state_impl(self, fn, e, scope)

    # ---- names -----------------------------------------------------------------------------
    def _load_synthetic(self, name: str, scope: Scope) -> Any:
        s: Scope | None = scope
        while s is not None:
            if name in s.temps:
                return s.temps[name]
            s = s.parent
        if scope.module is not None and name in scope.module.temps:
            return scope.module.temps[name]
        raise NameError(f"synthetic name '{name}' is unbound", name=name)

    def load(self, name: str, scope: Scope, line: int) -> Any:
        if name in self._syn(scope):
            if name.startswith("_compit") and getattr(scope.node, "kind", "") == "coroutine":
                return scope.temps.pop(name)
            if name.startswith(("_aitem", "_aenter", "_aval", "_loopit")):
                return scope.temps.pop(name)
            if type(code := scope.temps.get(name)) is L.FunctionDef:  # isinstance can read a decorator's __class__
                return self.function(code, scope)
            return self._load_synthetic(name, scope)
        if scope.annotation_cells is not None and name not in scope.locals_:
            assert scope.module is not None
            g, cells = scope.module.vars, scope.annotation_cells
            scopes = _RESOLVED[id(scope.module.l1)][1]
            ref = scopes.ref(scopes.of(scope.node), name)
            if ref.kind == "classdict":
                mapping = cells["__classdict__"].cell_contents
                if ref.then == "free":
                    return annotate_rt.load_dict_or_deref(mapping, cells, name)
                return annotate_rt.load_dict_or_global(mapping, g, annotate_rt.builtins_of(g), name)
            if ref.kind == "free":
                return annotate_rt.load_deref(cells, name)
            return annotate_rt.load_global(g, annotate_rt.builtins_of(g), name)
        if name == "__conditional_annotations__" and not scope.is_module():
            walk: Scope | None = scope   # a class's cell (above), read by the class body and its __annotate__ (RL-1142)
            while walk is not None and not walk.is_module():
                if name in walk.temps:
                    return walk.temps[name]
                walk = walk.parent
        if scope.is_module():
            if type(scope.vars) is not dict:
                # A nested helper shares the annotation's substitute globals.
                return annotate_rt.load_global(scope.vars, annotate_rt.builtins_of(scope.vars), name)
            if name in scope.vars:
                return _reify(scope.vars[name], name, scope.vars)
            fallback = BUILTINS if dict.get(scope.vars, "__builtins__") is BUILTINS else self.builtins
            if name in fallback:
                return _reify(fallback[name], name, fallback)   # fall-through to builtins (C-8-02)
            raise NameError(f"name '{name}' is not defined", name=name)
        module = scope.module or scope
        if name in scope.globals_:
            return self.load(name, module, line)
        if scope.is_class:
            # codegen_nameop: even a nonlocal read uses LOAD_FROM_DICT_OR_DEREF in a
            # class body. Only stores and deletes go straight to the enclosing cell.
            found = True
            try:
                value = scope.vars[name]
            except KeyError:
                found = False
            if found:
                return _reify(value, name, scope.vars)
            if name in scope.locals_:
                return self.load(name, module, line)   # bound in the body: globals, builtins
        elif name in scope.locals_:
            if (value := scope.local(name)) is not _MISSING:
                return value
            # CPython 3.15 leaves UnboundLocalError.name as None (measured; NameError carries it)
            raise UnboundLocalError(f"cannot access local variable '{name}' where it is not associated with a value")
        elif scope.classdict_scope is not None and scope.classdict_scope.classdict is not None:
            # symtable.c analyze_name and codegen_nameop: an annotation sees the
            # class namespace before a free or implicit global, never before an
            # explicit global. A class binding rules out the enclosing function
            # even if the namespace no longer holds the name.
            cls = scope.classdict_scope
            if name in cls.globals_:
                return self.load(name, module, line)
            mapping = cls.classdict.cell_contents
            found = True
            try:
                value = mapping[name]
            except KeyError:
                found = False
            if found:
                return _reify(value, name, mapping)
            if name in cls.locals_:
                return self.load(name, module, line)
        # PEP 709: an inlined comprehension runs in the frame of its first enclosing scope that is not one, where the
        # frame's own variable is read as a local (LOAD_FAST_CHECK, or LOAD_DEREF of a cell): unbound, UnboundLocalError
        frame = scope
        while frame.node is not None and getattr(frame.node, "inlined", False) and frame.parent is not None:
            frame = frame.parent
            if name in frame.locals_:
                # An outer inlined target is also local to this frame.
                break
        s: Scope | None = scope.parent
        while s is not None and not s.is_module():
            if s.is_class and s.text and scope.module_frame:
                # LOAD_NAME from a comprehension inlined into the text's code: the locals it was run with, then the globals
                found = True
                try:
                    value = s.vars[name]
                except KeyError:
                    found = False
                if found:
                    return _reify(value, name, s.vars)
            if s.is_class:
                # A function skips class bindings but can capture the nearest
                # class's implicit cells. type.__new__ updates the dictionary cell.
                if name == "__classdict__" and s.classdict is not None and not scope.is_class:
                    return s.classdict.cell_contents
                if name == "__class__" and s.cell is not None and not scope.is_class:
                    empty = False
                    try:
                        return s.cell.cell_contents
                    except ValueError:
                        empty = True
                    if empty:
                        raise NameError("cannot access free variable '__class__' where it is not associated with a "
                                        "value in enclosing scope", name="__class__")
                s = s.parent
                continue
            if name in s.globals_:
                # a function that declares the name global hides the bindings of the functions around it from what
                # is nested in it (symtable.c, analyze_name: the declaration takes the name out of the bound set);
                # a class body's declaration does not, and is passed above (C-3-137)
                return self.load(name, module, line)
            if s.annotation_cells is not None and name in s.annotation_cells:
                # A comprehension or lambda in the annotation closes over
                # the same cell that annotationlib gave its enclosing frame.
                return annotate_rt.load_deref(s.annotation_cells, name)
            if (value := s.local(name)) is not _MISSING:
                return value
            if name in s.locals_ and s is frame and frame is not scope:
                raise UnboundLocalError(f"cannot access local variable '{name}' where it is not associated with a value")
            if name in s.locals_:
                # a free variable whose binding in the enclosing function does not exist (yet):
                # NameError, never the global of the same name (review 2026-11-01, gemini 2.2.5.3)
                raise NameError(f"cannot access free variable '{name}' where it is not associated with a value "
                                "in enclosing scope", name=name)
            s = s.parent
        return self.load(name, module, line)

    def _enclosing_binding(self, name: str, scope: Scope) -> Scope:
        """The function scope a nonlocal name belongs to (class bodies skipped)."""
        s: Scope | None = scope.parent
        while s is not None and not s.is_module():
            if not s.is_class and (name in s.locals_ or name in s.vars):
                return s
            s = s.parent
        raise SyntaxError(f"no binding for nonlocal '{name}' found")

    def store(self, name: str, value: Any, scope: Scope) -> None:
        if name in self._syn(scope) or (name == "__conditional_annotations__" and scope.is_class):
            dest = scope.temps             # a class's set of the annotations that ran is a cell of its body (RL-1142)
        elif name in scope.globals_:
            assert scope.module is not None
            dest = scope.module.vars
        elif name in scope.nonlocals_:
            scope = self._enclosing_binding(name, scope)
            dest = scope.vars
        else:
            dest = scope.vars              # a class body stores through its mapping
        if scope.cells and name in scope.cells:
            scope.cells[name].cell_contents = value
            if dest is scope.vars and not scope.is_class:
                return
        if coroutines.enabled:
            coroutines.at_site(coroutines.store)(dest, name, value)
        else:
            dest[name] = value

    def delete(self, name: str, scope: Scope) -> None:
        """Python's del of a name (review 2026-11-01, gemini 2.2.5.4): an unbound local raises
        UnboundLocalError, a nonlocal deletes the enclosing binding, a global the module's, and
        a class body deletes through its mapping (any failure is NameError, DELETE_NAME)."""
        if name in self._syn(scope):
            scope.temps.pop(name, None)
            return
        if scope.is_module() or name in scope.globals_:
            module = scope if scope.is_module() else scope.module
            assert module is not None
            if name not in module.vars:
                raise NameError(f"name '{name}' is not defined", name=name)
            dest = module.vars
        elif name in scope.nonlocals_:
            scope = self._enclosing_binding(name, scope)
            dest = scope.vars
            if scope.local(name) is _MISSING:
                raise NameError(f"cannot access free variable '{name}' where it is not associated with a value "
                                "in enclosing scope", name=name)
        elif scope.is_class:
            try:
                if coroutines.enabled:
                    coroutines.at_site(coroutines.delete)(scope.vars, name)
                else:
                    del scope.vars[name]
                return
            except Exception:  # noqa: BLE001  # DELETE_NAME replaces any failure with NameError
                pass
            raise NameError(f"name '{name}' is not defined", name=name)
        else:
            dest = scope.vars
            if scope.local(name) is _MISSING:
                raise UnboundLocalError(f"cannot access local variable '{name}' where it is not associated with a value")
        if scope.cells and name in scope.cells and dest is scope.vars:
            del scope.cells[name].cell_contents
        elif coroutines.enabled:
            coroutines.at_site(coroutines.delete)(dest, name)
        else:
            del dest[name]

    # ---- statements ------------------------------------------------------------------------
    def block(self, stmts: tuple[L.Stmt, ...], scope: Scope) -> None:
        for s in stmts:
            self.stmt(s, scope)

    def assign(self, t: L.Target, value: Any, scope: Scope, order: tuple[int, ...] | None = None) -> None:
        if isinstance(t, L.NameTarget):
            self.store(t.id, value, scope)
        elif isinstance(t, L.AttrTarget):
            setter = code_objects.store if t.name == "__code__" else setattr
            if coroutines.enabled:
                coroutines.at_site(coroutines.positional)([(self.expr(t.obj, scope), t.name, value), setter])
            else:
                setter(self.expr(t.obj, scope), t.name, value)
        elif isinstance(t, L.ItemTarget):
            # STORE_SUBSCR consumes its value even when the target fails.
            # The handler (including __exit__) can keep the traceback alive.
            try:
                if coroutines.enabled:
                    coroutines.at_site(coroutines.store)(self.expr(t.obj, scope), self.expr(t.key, scope), value)
                else:
                    self.expr(t.obj, scope)[self.expr(t.key, scope)] = value
            finally:
                del value
        elif isinstance(t, L.TupleTarget):
            star = next((i for i, x in enumerate(t.elts) if isinstance(x, L.StarTarget)), None)
            before = len(t.elts) if star is None else star
            after = -1 if star is None else len(t.elts) - star - 1
            values = unpack_iterable(value, before, after)
            del value
            # UNPACK has consumed the RHS. On a failed store unwind the
            # remaining stack in store order, including a pattern's swaps.
            indices = range(len(t.elts)) if order is None else order
            if order is not None:
                values = [values[i] for i in order]
            values.reverse()
            try:
                for i in indices:
                    sub = t.elts[i]
                    self.assign(sub.target if isinstance(sub, L.StarTarget) else sub, values.pop(), scope)
            finally:
                values.clear()  # list.clear releases from the end
        else:
            raise TypeError(f"unknown target {t}")

    def stmt(self, s: L.Stmt, scope: Scope) -> None:
        if isinstance(s, L.ExprStmt):
            if coroutines.enabled:
                coroutines.at_site(coroutines.discard)([self.expr(s.value, scope)])
            else:
                self.expr(s.value, scope)
        elif isinstance(s, L.Assign):
            self.assign(s.target, self.expr(s.value, scope), scope, _store_order(s, scope))
        elif isinstance(s, L.AugAssign):
            if isinstance(s.target, L.NameTarget):
                cur = self.load(s.target.id, scope, s.line)
                self.store(s.target.id, _IBIN[s.op](cur, self.expr(s.value, scope)), scope)
            elif isinstance(s.target, L.AttrTarget):
                obj = self.expr(s.target.obj, scope)
                setattr(obj, s.target.name, _IBIN[s.op](getattr(obj, s.target.name), self.expr(s.value, scope)))
            elif isinstance(s.target, L.ItemTarget):
                obj, key = self.expr(s.target.obj, scope), self.expr(s.target.key, scope)
                obj[key] = _IBIN[s.op](obj[key], self.expr(s.value, scope))
            else:
                raise TypeError("illegal augmented assignment target")
        elif isinstance(s, L.Return):
            raise _Return(self.expr(s.value, scope) if s.value is not None else None)
        elif isinstance(s, L.If):
            self.block(s.body if self.expr(s.test, scope) else s.orelse, scope)
        elif isinstance(s, L.While):
            broke = False
            while self.expr(s.test, scope):
                try:
                    self.block(s.body, scope)
                except _Break:
                    broke = True
                    break
                except _Continue:
                    continue
            if not broke:
                self.block(s.orelse, scope)
        elif isinstance(s, L.For):
            if s.iterator:
                it = self.expr(s.iterable, scope)
                _take_iterator(s.iterable, scope)
            else:
                # A failed GET_ITER drops its source before entering the handler.
                it = iter(self.expr(s.iterable, scope))
            broke = False
            try:
                while True:
                    try:
                        v = coroutines.callee(_unpack_next)(it) if coroutines.enabled else next(it)
                    except StopIteration:
                        break
                    # FOR_ITER hands the item to the target, even an unpack.
                    self.assign(s.target, (v, (v := None))[0], scope)
                    try:
                        self.block(s.body, scope)
                    except _Break:
                        broke = True
                        break
                    except _Continue:
                        continue
            finally:
                del it  # POP_ITER precedes the else suite
            if not broke:
                self.block(s.orelse, scope)
        elif isinstance(s, L.Break):
            raise _Break()
        elif isinstance(s, L.Continue):
            raise _Continue()
        elif isinstance(s, (L.Pass, L.Declare)):
            pass
        elif isinstance(s, L.FunctionDef) and s.name == "<genexpr>":
            scope.temps[s.store] = s  # code only, made afresh at each evaluation (RL-1433)
        elif isinstance(s, L.FunctionDef):
            fn: Any = self.function(s, scope)
            for d in reversed(s.decorators):          # evaluated before the defaults, applied now
                fn = caller_for(_module_of(scope))(self.expr(d, scope), (fn,), None)
            self.store(s.store or s.name, fn, scope)
        elif isinstance(s, L.Raise):
            # RAISE_VARARGS: both expressions are evaluated, then do_raise instantiates them
            exc = self.expr(s.exc, scope) if s.exc is not None else None
            cause = self.expr(s.cause, scope) if s.cause is not None else None
            try:
                self._raise(exc, cause, s.cause is not None)
            finally:
                del exc, cause
        elif isinstance(s, L.Try):
            self.try_stmt(s, scope)
        elif isinstance(s, L.Delete):
            for t in s.targets:
                if isinstance(t, L.NameTarget):
                    self.delete(t.id, scope)
                elif isinstance(t, L.AttrTarget):
                    if coroutines.enabled:
                        coroutines.at_site(coroutines.positional)([(self.expr(t.obj, scope), t.name), delattr])
                    else:
                        delattr(self.expr(t.obj, scope), t.name)
                elif isinstance(t, L.ItemTarget):
                    if coroutines.enabled:
                        coroutines.at_site(coroutines.delete)(self.expr(t.obj, scope), self.expr(t.key, scope))
                    else:
                        del self.expr(t.obj, scope)[self.expr(t.key, scope)]
                else:
                    raise TypeError("illegal delete target")
        elif isinstance(s, L.Assert):
            if not self.expr(s.test, scope):
                raise AssertionError(self.expr(s.msg, scope)) if s.msg is not None else AssertionError()
        else:
            raise TypeError(f"unknown statement {type(s).__name__}")

    def try_stmt(self, s: L.Try, scope: Scope) -> None:
        """try/except/else/finally. A refusal passes through untouched (no handler, no finally);
        return, break and continue run the finally block outside any handler, as CPython does;
        an except clause's name is set to None and deleted afterwards (codegen's cleanup)."""
        pending: BaseException | None = None
        try:
            handled = False
            try:
                self.block(s.body, scope)
            except (*_SIGNALS, L.Refused):
                raise
            except BaseException as exc:  # noqa: BLE001  # the program's handlers decide
                inner, match = exc, _restore(exc)
                try:
                    handler = self._handler(s, inner, scope)
                    if handler is None:
                        raise
                    handled = True
                    if match:
                        scope.matches.append((inner, exception_traceback(inner)))
                    try:
                        self._run_handler(handler, inner, scope)
                    finally:
                        if match:
                            scope.matches.pop()
                finally:
                    del inner
            if not handled:
                self.block(s.orelse, scope)
        except L.Refused:
            raise
        except _SIGNALS as signal:
            pending = signal
        except BaseException:  # noqa: BLE001  # finally runs while the exception propagates
            self.block(s.finalbody, scope)
            raise
        else:
            self.block(s.finalbody, scope)
            return
        self.block(s.finalbody, scope)
        try:
            raise pending
        finally:
            pending = None  # its traceback holds this frame: no cycle, or what a handler held waits for the host's collector

    def _handler(self, s: L.Try, exc: BaseException, scope: Scope) -> L.Handler | None:
        for h in s.handlers:
            if h.type is None or _matches(exc, self.expr(h.type, scope)):
                return h
        return None

    def _run_handler(self, h: L.Handler, exc: BaseException, scope: Scope) -> None:
        if h.name:
            self.store(h.name, exc, scope)
        del exc  # a bare reraise must not link the handler frame back to its exception
        try:
            self.block(h.body, scope)
        finally:
            if h.name:
                self.store(h.name, None, scope)
                self.delete(h.name, scope)

    def run_genexpr(self, node: L.FunctionDef, scope: Scope) -> Any:
        if id(node) not in self.genexpr_codes:
            asynchronous = node.kind == "async generator"
            plan = _Suspensions(coroutine=asynchronous, genexpr=True)
            with quiet_compile():
                if asynchronous:
                    # The host stack owns the iterator until entry, including
                    # close or throw before the first turn. Only .0 is a local.
                    tree = ast.parse(f"""async def entry(frame, iterator):
    iterator = iterator
    frame.bind({node.params[1].name!r}, iterator)
    del iterator
    if False: yield
""")
                else:
                    tree = ast.parse("def entry(frame):\n if False: yield")
            entry = tree.body[0]
            assert isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef))
            if asynchronous:
                # As in suspension_code, the body's lines are already absolute.
                entry.lineno = entry.end_lineno = node.first_line or node.line
            entry.body.extend(plan.block(node.body))
            space: dict[str, Any] = {}
            with quiet_compile():
                module_code = compile(ast.fix_missing_locations(tree), "<generator>", "exec", dont_inherit=True)
            exec(module_code, space)  # noqa: S102
            code = space["entry"].__code__.replace(co_name=node.name, co_qualname=node.qualname or node.name)
            if asynchronous:
                resolved = _RESOLVED[id(_module_of(scope).l1)][1].of(node)
                layout = code_objects.Body((".0", *co_varnames(resolved)), co_cellvars(resolved), resolved.freevars)
                flags = code.co_flags | self.suspension_flags(resolved.parent)
                code = code.replace(co_firstlineno=node.first_line or node.line, co_flags=flags)
                code = layout.attach(code_objects.genexpr_stack(code))
            self.genexpr_codes[id(node)] = code, plan.nodes
        code, nodes = self.genexpr_codes[id(node)]
        entry_fn = types.FunctionType(code, _module_of(scope).vars)
        frame = _ComprehensionFrame(self, scope, nodes)
        if node.kind == "async generator":
            return entry_fn(frame, scope.temps.pop(node.params[1].name))
        return entry_fn(frame)

    def _raise(self, exc: Any, cause: Any, has_cause: bool) -> None:
        if exc is None:
            raise  # noqa: PLE0704  # re-raise the exception being handled (Python's own machinery)
        if issubclass(type(exc), type) and issubclass(exc, BaseException):
            exc = exc()
        if has_cause:
            if issubclass(type(cause), type) and issubclass(cause, BaseException):
                cause = cause()
            try:
                raise exc from cause
            finally:
                del exc, cause
        try:
            raise exc
        finally:
            del exc

    # ---- functions and calls -----------------------------------------------------------------
    def function(self, node: L.FunctionDef | L.Lambda, scope: Scope) -> types.FunctionType:
        """MAKE_FUNCTION: defaults in parameter order (positional ones, then keyword-only), the
        docstring, and the annotate function, made in the same scope."""
        defaults = tuple(self.expr(p.default, scope) for p in node.params
                         if p.default is not None and p.kind in ("positional-only", "positional-or-keyword"))
        kwdefaults = {p.name: self.expr(p.default, scope) for p in node.params
                      if p.default is not None and p.kind == "keyword-only"}
        return self.make_with_defaults(node, scope, defaults, kwdefaults)

    def make_with_defaults(self, node: L.FunctionDef | L.Lambda, scope: Scope, defaults: tuple[Any, ...],
                           kwdefaults: dict[str, Any]) -> types.FunctionType:
        fn = make_function(self, node, scope)
        fn.__defaults__ = defaults or None
        fn.__kwdefaults__ = kwdefaults or None
        if isinstance(node, L.FunctionDef):
            fn.__doc__ = node.docstring
            if node.annotate is not None:
                fn.__annotate__ = self.function(node.annotate, scope)
        return fn

    def execute_body(self, node: L.FunctionDef | L.Lambda, scope: Scope) -> Any:
        module = scope.module
        assert module is not None
        self.frames.append((module, node.qualname))
        try:
            if isinstance(node, L.Lambda):
                self.block(node.prelude, scope)
                return self.expr(node.body, scope)
            assert isinstance(node, L.FunctionDef)
            try:
                self.block(node.body, scope)
            except _Return as r:
                return r.value
            return None
        finally:
            self.frames.pop()

    def _check_entry(self, module: Scope | None, qualname: str) -> None:
        """Check [entry_stops], [refused] and the lock after argument binding."""
        name = module.vars.get("__name__") if module is not None else None
        site = f"{name}:{qualname}"
        if site in self.staged.refused:
            raise L.Refused(self.staged.refused[site])
        if qualname in self.staged.unsupported.get(name, ()):
            raise L.Refused(f"[P2+] {site} is not supported in phase 1 (closure.lock.json unsupported_functions)")

    def staged_call(self, fn: Any, e: L.Call, scope: Scope) -> Any:
        """exec, eval and compile of a staged text (pipeline/l1/staged.py)."""
        args, kwargs = self.arguments(e, fn, scope)
        site = self.site()
        if self.staged is None and self.stage is not None:
            self.staged = self.stage()
        if self.staged is None:
            raise L.Refused(f"{fn.__name__}() of source text is excluded (E-01) (line {e.line})")
        if fn is compile:
            return self._staged_compile(site, *args, **kwargs)
        kind = fn.__name__
        source, *namespaces = args
        if len(namespaces) > 2 or (kwargs and set(kwargs) - {"globals", "locals", "closure"}):
            raise TypeError(f"{kind}() takes at most 3 arguments")
        g = namespaces[0] if namespaces else kwargs.get("globals")
        loc = namespaces[1] if len(namespaces) > 1 else kwargs.get("locals")
        if isinstance(source, types.CodeType):
            text = self.staged.code(source, kind, site)
        elif isinstance(source, (str, bytes)):
            text = self.staged.text(site, kind, source, self.caller_flags(), _module_of(scope).vars if g is None else g)
        else:
            raise L.Refused(f"E-01: {kind} of a {type(source).__name__} at {site}")
        if g is None:
            g = _module_of(scope).vars
            if loc is None and not scope.is_module():
                loc = scope.vars if scope.is_class else _snapshot(scope)
        value = self.run_text(text, g, loc)
        return value if kind == "eval" else None

    def _staged_compile(self, site: str, source: Any, filename: Any, mode: str, flags: int = 0,
                        dont_inherit: bool = False, optimize: int = -1, *, module: Any = None,
                        _feature_version: int = -1) -> Any:
        if site in self.staged.refused:
            raise L.Refused(self.staged.refused[site])
        inherited = 0 if dont_inherit else self.caller_flags()
        outcome = self.staged.compile_outcome((site, "compile", source, str(filename), str(mode), flags | inherited, optimize,
                                            module, _feature_version))
        if outcome is None:
            raise L.Refused(self.staged.unstaged.get(site) or self.staged.not_staged(f"E-01: compile at {site} of a text the dry run did not stage"))
        if outcome[0] == "raises":
            cls = BUILTINS.get(outcome[1])
            if not (isinstance(cls, type) and issubclass(cls, BaseException)):
                raise L.Refused(f"E-01: compile at {site} raised {outcome[1]}, which is not a built-in exception")
            raise cls(*outcome[2])
        return outcome[1]

    def display(self, e: L.ListLit | L.TupleLit | L.SetLit, scope: Scope) -> Any:
        """starunpack_helper (Python/codegen.c): with no starred item and at most 30 items, every
        item is evaluated before the container is built; otherwise it is built at the first
        starred item (or empty, when big) and each later item added as it is evaluated
        (LIST_APPEND/SET_ADD, LIST_EXTEND/SET_UPDATE); a tuple is made from the list."""
        is_set = isinstance(e, L.SetLit)
        big = len(e.items) > _STACK_USE_GUIDELINE
        if not big and not any(isinstance(x, L.Starred) for x in e.items):
            values = [self.expr(x, scope) for x in e.items]
            if isinstance(e, L.SetLit) and e.folded:   # BUILD_SET 0, a frozenset constant, SET_UPDATE
                folded: set[Any] = set()
                folded.update(frozenset(values))
                return folded
            return set(values) if is_set else tuple(values) if isinstance(e, L.TupleLit) else values
        pending: list[Any] = []
        built: Any = (set() if is_set else []) if big else None
        for x in e.items:
            if isinstance(x, L.Starred):
                if built is None:
                    if isinstance(e, L.SetLit) and e.folded:
                        built = set()
                        built.update(frozenset(pending))
                    else:
                        built = set(pending) if is_set else list(pending)
                value = self.expr(x.value, scope)
                if is_set:
                    built.update(value)                 # _PySet_Update: its own errors
                else:
                    _list_extend(built, value)
            else:
                value = self.expr(x, scope)
                if built is None:
                    pending.append(value)
                elif is_set:
                    built.add(value)
                else:
                    built.append(value)
        return tuple(built) if isinstance(e, L.TupleLit) else built

    def dict_display(self, e: L.DictLit, scope: Scope) -> dict[Any, Any]:
        """codegen_dict: runs of pairs become sub-dicts (evaluated, then built), a run longer than
        15 pairs is built pair by pair (MAP_ADD); `**m` is merged with DICT_UPDATE."""
        result: dict[Any, Any] | None = None
        run: list[tuple[L.Expr, L.Expr]] = []

        def flush() -> None:
            nonlocal result
            if not run:
                return
            sub: dict[Any, Any] = {}
            if len(run) * 2 > _STACK_USE_GUIDELINE:
                for k, v in run:
                    key = self.expr(k, scope)
                    sub[key] = self.expr(v, scope)
            else:
                sub = _display([(self.expr(k, scope), self.expr(v, scope)) for k, v in run])
            if result is None:
                result = sub
            else:
                result.update(sub)
            run.clear()

        for k, v in zip(e.keys, e.values, strict=True):
            if k is None:
                flush()
                if result is None:
                    result = {}
                _dict_update(result, self.expr(v, scope))
            else:
                if len(run) * 2 > _STACK_USE_GUIDELINE:
                    run.append((k, v))
                    flush()
                else:
                    run.append((k, v))
        flush()
        return {} if result is None else result

    def run_class_body(self, node: L.ClassBody, closure: Scope, ns: Any) -> Any:
        """The class body with ns as its locals; returns the __class__ cell, or None."""
        bound: set[str] = set()
        _bound_in(node.body, bound)
        module = closure if closure.is_module() else closure.module
        scope = Scope(vars=ns, parent=closure, locals_=frozenset(bound - node.globals - node.nonlocals),
                      globals_=node.globals, nonlocals_=node.nonlocals, module=module, is_class=True,
                      cell=types.CellType() if node.classcell else None,
                      classdict=types.CellType(ns) if node.classdict else None)   # LOAD_LOCALS; STORE_DEREF
        assert module is not None
        self.frames.append((module, node.qualname))
        try:
            self.block(node.body, scope)
        except _Return as r:
            return r.value
        finally:
            self.frames.pop()
        return None

    def class_cell(self, scope: Scope) -> Any:
        s: Scope | None = scope
        while s is not None:
            if s.is_class and s.cell is not None:
                return s.cell
            s = s.parent
        raise AssertionError("the classcell intrinsic outside a class that has one")

    def arguments(self, e: L.Call, fn: Any, scope: Scope) -> tuple[list[Any], dict[str, Any]]:
        """The arguments as codegen_call_helper_impl builds them (Python/codegen.c, CPython 3.15.2).
        Positional: a lone ``*x`` is only evaluated, and made a tuple when the call is made
        (CALL_FUNCTION_EX's _MAKE_CALLARGS_A_TUPLE), after the keyword arguments; otherwise a list
        grows in order (LIST_EXTEND for ``*x``). Keywords: each run of ``k=v`` is evaluated whole
        into a dict (codegen_subkwargs) before it is merged, and each ``**m`` is merged as it
        comes (DICT_MERGE), with CPython's errors (review 2026-11-02, A7-1, G6 2.7.1). Without
        ``*`` or ``**`` the faster call sequence evaluates in the same order."""
        lone = len(e.args) == 1 and isinstance(e.args[0], L.Starred)
        args: list[Any] = []
        callargs: Any = None
        if lone:
            starred = e.args[0]
            assert isinstance(starred, L.Starred)
            callargs = self.expr(starred.value, scope)
        else:
            for a in e.args:
                if isinstance(a, L.Starred):
                    _list_extend(args, self.expr(a.value, scope))
                else:
                    args.append(self.expr(a, scope))
        kwargs: dict[str, Any] = {}
        run: list[tuple[str, L.Expr]] = []

        def flush() -> None:
            if run:
                sub = {name: self.expr(v, scope) for name, v in run}    # BUILD_MAP: every value first
                run.clear()
                _dict_merge(kwargs, sub, fn)       # into an empty dict, the first run is the dict itself
        for name, v in e.kwargs:
            if name is not None:
                run.append((name, v))
                continue
            flush()
            _dict_merge(kwargs, self.expr(v, scope), fn)
        flush()
        if lone:
            args = list(call_args_tuple(callargs))
        return args, kwargs

    # ---- expressions -----------------------------------------------------------------------
    def decided(self, e: L.Expr, scope: Scope) -> tuple[Any, bool]:
        """An `and`'s or `or`'s left operand and its truth, each operand asked once: where the operand is itself an `and` or
        `or` (no chained comparison's), the one of its operands that decided it has been asked, and its last one is asked here
        (L.BoolOp; C-2-06)."""
        if isinstance(e, L.BoolOp) and not e.chain:
            left, yes = self.decided(e.left, scope)
            if yes == (e.op == "and"):
                return self.decided(e.right, scope)
            return left, yes
        value = self.expr(e, scope)
        return value, bool(value)

    def expr(self, e: L.Expr, scope: Scope) -> Any:
        if isinstance(e, L.Const):
            return e.value
        if isinstance(e, L.Name):
            return self.load(e.id, scope, e.line)
        if isinstance(e, L.BinOp):
            return _BIN[e.op](self.expr(e.left, scope), self.expr(e.right, scope))
        if isinstance(e, L.UnaryOp):
            return _UN[e.op](self.expr(e.operand, scope))
        if isinstance(e, L.Truth):
            return bool(self.expr(e.operand, scope))
        if isinstance(e, L.Not):
            return not self.expr(e.operand, scope)
        if isinstance(e, L.Compare):
            return _CMP[e.op](self.expr(e.left, scope), self.expr(e.right, scope))
        if isinstance(e, L.BoolOp):
            left, yes = self.decided(e.left, scope)
            if e.op == "and":
                return self.expr(e.right, scope) if yes else left
            return left if yes else self.expr(e.right, scope)
        if isinstance(e, L.IfExp):
            return self.expr(e.body, scope) if self.expr(e.test, scope) else self.expr(e.orelse, scope)
        if isinstance(e, L.Call):
            if isinstance(e.func, L.Intrinsic) and e.func.name in ("type_params", "generic_class", "typealias"):
                args, _ = self.arguments(e, e.func, scope)
                return _pep695(e.func.name, args, _module_of(scope).vars)
            if isinstance(e.func, L.Intrinsic) and e.func.name == "class_module":
                # a class body's LOAD_NAME __name__: its namespace, then the globals and the builtins (RL-1130)
                assert scope.is_class, "the __module__ prologue runs in a class body"
                try:
                    return scope.vars["__name__"]
                except KeyError:
                    return self.load("__name__", scope.module or scope, getattr(e, "line", 0))
            if isinstance(e.func, L.Intrinsic) and e.func.name == "setup_annotations":
                assert scope.is_module() or scope.is_class, "SETUP_ANNOTATIONS runs in a module or class body"
                setup_annotations(scope.vars)
                return None
            if isinstance(e.func, L.Intrinsic) and e.func.name in ("import_name", "import_star"):
                args, _ = self.arguments(e, e.func, scope)
                module = _module_of(scope)
                namespace = scope.vars if scope.is_module() or scope.is_class else None
                if e.func.name == "import_star":
                    assert namespace is not None, "import * in a function is a SyntaxError"
                    import_star(args[0], namespace)
                    return None
                name, fromlist, level, mode = args
                return import_name(name, fromlist, level, mode, module.vars, namespace)
            if isinstance(e.func, L.Name) and e.func.id == "__bind__":
                name = e.args[0]
                assert isinstance(name, L.Const) and isinstance(name.value, str)
                value = self.expr(e.args[1], scope)
                self.store(name.value, value, scope)
                return value
            owner: Any = NULL
            if method_form(e):
                assert isinstance(e.func, L.GetAttr)
                fn, owner = load_method(self.expr(e.func.obj, scope), e.func.name)
            else:
                fn = self.expr(e.func, scope)
            if owner is NULL and any(fn is h for h in _HOST_STATE):
                return self._host_state(fn, e, scope)
            args, kwargs = self.arguments(e, fn, scope)
            if owner is not NULL:
                args = [owner, *args]
            fn = code_objects.callee(fn)
            if coroutines.enabled:
                # Transfer the operands too. Their last release after CALL
                # (or on its failure) belongs to this same program line.
                target = coroutines.callee(fn)
                stack = [kwargs, args, target] if e.kwargs else [args, target]
                del target, kwargs, args, owner, fn
                return coroutines.at_site(coroutines.keywords if e.kwargs else coroutines.positional)(stack)
            try:
                return caller_for(_module_of(scope))(fn, args, kwargs if e.kwargs else None)
            finally:
                del kwargs, args, owner, fn
        if isinstance(e, L.Lambda):
            return self.function(e, scope)
        if isinstance(e, L.Intrinsic):
            if e.name == "build_class":
                return self.runtime("build_class")
            if e.name == "refuse_async":
                return refuse_async
            if e.name == "load_build_class":
                return lambda: load_build_class(_module_of(scope).vars, self)
            if e.name == "classcell":
                return self.class_cell(scope)
            if e.name == "classdictcell":
                assert scope.is_class and scope.classdict is not None
                return cast(types.CellType, scope.classdict)
            if e.name == "super":
                return zero_arg_super
            if e.name == "missing":
                return _MISSING
            if e.name == "import_from":
                return import_from
            if e.name == "async_special":
                return async_special
            if e.name == "exception_traceback":
                return exception_traceback
            if e.name == "special":
                return special_lookup
            if e.name == "map_add":
                return _map_add
            if e.name == "genexpr":
                return _genexpr
            if e.name == "async_genexpr":
                return _async_genexpr
            if e.name == "displayhook":
                return lambda value: sys.displayhook(value)
            if e.name == "set_add":
                return set.add
            if e.name == "list_append":
                return list.append
            if e.name == "exception":
                return lambda: _star_exception(scope)
            if e.name in _STAR:
                return _STAR[e.name]
            if e.name == "set_type_params":
                return _set_type_params
            if e.name == "unpack":
                return unpack_iterable
            if e.name == "template":
                return templatelib.Template
            if e.name == "interpolation":
                return templatelib.Interpolation
            if e.name in _MATCH_HELPERS:
                return self.runtime(e.name)
            if e.name in FIXED_EXCEPTIONS:
                return FIXED_EXCEPTIONS[e.name]
            return BUILTINS[e.name]
        if isinstance(e, L.ClassBody):
            return ClassBodyFunction(self, e, scope)
        if isinstance(e, L.GetAttr):
            return code_objects.read(self.expr(e.obj, scope), e.name)
        if isinstance(e, L.GetItem):
            return self.expr(e.obj, scope)[self.expr(e.key, scope)]
        if isinstance(e, (L.ListLit, L.TupleLit, L.SetLit)):
            return self.display(e, scope)
        if isinstance(e, L.DictLit):
            return self.dict_display(e, scope)
        raise TypeError(f"unknown expression {type(e).__name__}")


coroutines.walkers = (Interpreter.expr.__code__, Interpreter.stmt.__code__)


def _positional(*args: Any) -> tuple[Any, ...]:
    return args


def call_args_tuple(value: Any) -> tuple[Any, ...]:
    """A lone star uses CALL_FUNCTION_EX's own slot check and tuple conversion."""
    return value if type(value) is tuple else _positional(*value)


def _list_extend(target: list[Any], value: Any) -> None:
    _ = [*value]


def _dict_merge(target: dict[str, Any], value: Any, fn: Any) -> None:
    _ = fn, None, None, {**value}


def _use_accumulator(helper: Callable[..., None], build: str, update: str, operation: str) -> None:
    """Run one host LIST_EXTEND or DICT_MERGE on the existing accumulator.

    Looking up a slot by name or iterating twice can run user code.
    The two displays above supply the pinned instructions and stack layout.
    Replace just the empty container with argument zero, and for call keywords
    select DICT_MERGE. It expects the callable below two unused stack entries
    and formats any error itself, without ever making the call.
    """
    code = helper.__code__
    old = bytes((opmap[build], 0, opmap["LOAD_FAST_BORROW"], 1, opmap[update], 1))
    new = bytes((opmap["LOAD_FAST"], 0, opmap["LOAD_FAST_BORROW"], 1, opmap[operation], 1))
    if operation == "DICT_MERGE":
        # Check the operands beneath the mapping before DICT_MERGE reads them.
        prefix = bytes((opmap["LOAD_FAST_BORROW"], 2, opmap["LOAD_COMMON_CONSTANT"], 7,
                        opmap["LOAD_COMMON_CONSTANT"], 7))  # fn, None, None
        old, new = prefix + old, prefix + new
    if code.co_code.count(old) != 1 or code.co_code.index(old) % 2:
        raise L.Unsupported(f"unexpected {operation} helper bytecode")
    helper.__code__ = code.replace(co_code=code.co_code.replace(old, new))


_use_accumulator(_list_extend, "BUILD_LIST", "LIST_EXTEND", "LIST_EXTEND")
_use_accumulator(_dict_merge, "BUILD_MAP", "DICT_UPDATE", "DICT_MERGE")


_ABSENT = object()


_STACK_USE_GUIDELINE = 30          # _PY_STACK_USE_GUIDELINE (Include/internal/pycore_compile.h)
_DISPLAYS: dict[int, Callable[..., dict[Any, Any]]] = {}


def _display(pairs: list[tuple[Any, Any]]) -> dict[Any, Any]:
    """The dict a display of these pairs makes, made by CPython's own BUILD_MAP: `_PyDict_FromItems` presizes it for the
    number of pairs (more than five) and the kind of its keys, so a display that names a key more than once has CPython's
    table, and a later colliding key's `__eq__` runs in CPython's order (C-6-33; review A59, RL-1214). A function of 2n
    parameters whose body is the display, compiled once for each n."""
    build = _DISPLAYS.get(len(pairs))
    if build is None:
        names = range(len(pairs))
        text = f"lambda {', '.join(f'k{i}, v{i}' for i in names)}: {{{', '.join(f'k{i}: v{i}' for i in names)}}}"
        with quiet_compile():
            code = compile(text, "<bella display>", "eval", dont_inherit=True)
        build = _DISPLAYS[len(pairs)] = eval(code)  # noqa: S307  # names only
    return build(*(x for pair in pairs for x in pair))


_MATCH_HELPERS = frozenset({"match_is_sequence", "match_is_mapping", "match_keys", "mapping_rest", "match_class"})   # match.py's
_PRIMITIVES = {"_bella_tp_name_of": _tp_name}    # the runtime's that the prelude's match.py takes


# ---- except* (the frontend's desugar-try-star): CPython 3.15.2's CHECK_EG_MATCH and _PyExc_PrepReraiseStar, ported ----
# The desugaring raises a match to install it as handled, or raises the statement's result.
# Carry its prior metadata on that raise's own traceback. No evaluator table should keep an
# exception (and thus the whole frame) alive past a handler, even in a suspended generator.
def _raise_keeping(exc: BaseException, match: bool = False) -> None:
    saved = exception_traceback(exc), exception_context(exc), match  # noqa: F841  # read by _restore
    raise exc


def _restore(exc: BaseException) -> bool:
    tb = exception_traceback(exc)
    while tb is not None:
        if tb.tb_frame.f_code is _raise_keeping.__code__:
            original, context, match = tb.tb_frame.f_locals["saved"]
            set_traceback(exc, original)
            set_context(exc, context)
            return bool(match)
        tb = tb.tb_next
    return False


def _star_exception(scope: Scope) -> BaseException | None:
    """Eval1 adds its own frames even for a bare raise. Recover the match's traceback.
    Eval2 emits a host bare raise directly and needs no such bookkeeping."""
    exc = sys.exception()
    for handled, original in reversed(scope.matches):
        if exc is handled:
            tb = exception_traceback(exc)
            while tb is not None and tb is not original:
                tb = tb.tb_next
            if tb is original:
                set_traceback(exc, original)
            break
    return exc


_real_subclass = builtins.issubclass   # the host's own: a handler's check runs none of the program's code


def _except_classes(right: Any) -> tuple[Any, ...]:
    """_PyEval_CheckExceptTypeValid. A real tuple or class, regardless of __class__."""
    classes = tuple(tuple.__iter__(right)) if _real_subclass(type(right), tuple) else (right,)
    for c in classes:
        if not (_real_subclass(type(c), type) and _real_subclass(c, BaseException)):
            raise TypeError("catching classes that do not inherit from BaseException is not allowed")
    return classes


def _exception_matches(exc: BaseException, classes: tuple[Any, ...]) -> bool:
    # PyErr_GivenExceptionMatches compares type pointers, never __eq__ or __subclasscheck__.
    mro = _TYPE_MRO.__get__(type(exc))
    return any(c is base for c in classes for base in mro)


def _check_except_star_type(right: Any) -> tuple[Any, ...]:
    """_PyEval_CheckExceptStarTypeValid also excludes BaseExceptionGroup."""
    classes = _except_classes(right)
    if any(issubclass(c, BaseExceptionGroup) for c in classes):
        raise TypeError("catching ExceptionGroup with except* is not allowed. Use except instead.")
    return classes


def _is_group(exc: object) -> TypeGuard[BaseExceptionGroup[BaseException]]:
    return issubclass(type(exc), BaseExceptionGroup)


def eg_match(exc: Any, match_type: Any) -> tuple[Any, Any]:
    """CHECK_EG_MATCH (_PyEval_ExceptionGroupMatch): (rest, match). The match's traceback, for a bare exception wrapped,
    would be this frame's (_PyTraceBack_FromFrame); an evaluator's frame is none of the program's, so it has none."""
    classes = _check_except_star_type(match_type)
    if exc is None:
        return None, None
    if _exception_matches(exc, classes):
        if _is_group(exc):
            return None, exc
        return None, BaseExceptionGroup("", (exc,))
    if _is_group(exc):
        pair = exc.split(match_type)                           # PyObject_CallMethod: the method the instance has
        if type(pair) is not tuple:                            # %.200s of the two tp_names
            raise TypeError(f"{type(exc).__name__}.split must return a tuple, not {type(pair).__name__}")
        if len(pair) < 2:
            raise TypeError(f"{type(exc).__name__}.split must return a 2-tuple, got tuple of size {len(pair)}")
        return pair[1], pair[0]
    return exc, None


def _leaf_ids(exc: BaseException | None, ids: set[int]) -> None:   # collect_exception_group_leaf_ids
    if exc is None:
        return
    if not _is_group(exc):
        ids.add(id(exc))
        return
    for e in exc.exceptions:
        _leaf_ids(e, ids)


def prep_reraise_star(orig: BaseException, excs: list[Any]) -> Any:
    """_PyExc_PrepReraiseStar: what the statement re-raises. Those whose traceback, cause and context are orig's were
    re-raised and keep orig's nesting (exception_group_projection: orig's subgroup of their leaves, through derive); the
    rest were raised in the clauses and join them in a new group. The notes field the C compares is never set (3.15
    keeps __notes__ in the instance's dict), so it is equal for all."""
    if not excs:
        return None
    if not _is_group(orig):
        return excs[0]                                         # a bare exception, wrapped: one clause ran at most
    raised: list[BaseException] = []
    reraised: list[BaseException] = []
    for e in excs:
        if e is None:
            continue
        same = (exception_traceback(e) is exception_traceback(orig) and exception_cause(e) is exception_cause(orig)
                and exception_context(e) is exception_context(orig))
        (reraised if same else raised).append(e)
    ids: set[int] = set()
    for e in reraised:
        _leaf_ids(e, ids)
    reraised_eg = BaseExceptionGroup.subgroup(orig, lambda leaf: not _is_group(leaf) and id(leaf) in ids)
    if not raised:
        return reraised_eg
    if reraised_eg is not None:
        raised.append(reraised_eg)
    return BaseExceptionGroup("", raised) if len(raised) > 1 else raised[0]


def _call_sites() -> list[tuple[str, int, str]]:
    """The call sites of the program's frames (runtime/replaced): an evaluator's frames are its own, none of the program's."""
    return []


def _traceback_frame(tb: object) -> object:
    """The frame a traceback's entry stands for (runtime/replaced/traceback.py): an evaluator's entries are the host's, whose
    frames are the evaluator's own; the host's frame, so that the walk runs as compiled code's does."""
    return tb.tb_frame if isinstance(tb, types.TracebackType) else None


def _frame_code(frame: object, capture_locals: object) -> object:
    """The code of such a frame (runtime/replaced/traceback.py): the host's frame's; None for what is no frame."""
    if not isinstance(frame, types.FrameType):
        return None
    if capture_locals:
        raise L.Refused("traceback's capture_locals (the locals of a frame, E-02)")
    return frame.f_code


def _stack(frame: object = None) -> list[tuple[object, int]] | None:
    """The running stack as traceback.walk_stack gives it (runtime/replaced/traceback.py): an evaluator's frames are its own,
    none of the program's. A frame given is the host's, for CPython's walk to read (None)."""
    return [] if frame is None else None


def _traceback_globals(tb: object) -> object:
    """The globals of the frame a traceback's entry stands for (runtime/replaced/unittest.result.py): the host's frame's."""
    return tb.tb_frame.f_globals if isinstance(tb, types.TracebackType) else None


def _traceback_names(tb: object) -> tuple[object, object, object] | None:
    """The names the frame a traceback's entry stands for can see (runtime/replaced/traceback.py): the host's frame's."""
    if not isinstance(tb, types.TracebackType):
        return None
    return (tb.tb_frame.f_locals, tb.tb_frame.f_globals, tb.tb_frame.f_builtins)


def _traceback_clear(tb: object) -> bool:
    """frame.clear() of the frame a traceback's entry stands for (runtime/replaced/traceback.py): the host's frame's, whose
    refusal of a running frame clear_frames ignores."""
    if not isinstance(tb, types.TracebackType):
        return False
    try:
        tb.tb_frame.clear()
    except RuntimeError:
        pass
    return True


_STAR: dict[str, Callable[..., Any]] = {"exception": sys.exception, "eg_match": eg_match, "raise_handled": lambda exc: _raise_keeping(exc, True),
                                        "prep_reraise_star": prep_reraise_star, "reraise_star": _raise_keeping,
                                        "call_sites": _call_sites, "traceback_frame": _traceback_frame, "frame_code": _frame_code,
                                        "stack": _stack, "traceback_globals": _traceback_globals, "traceback_clear": _traceback_clear,
                                        "traceback_names": _traceback_names, "set_tp_name": lambda cls, name: None,
                                        "tp_name_of": lambda obj: type(obj).__name__}


def _matches(exc: BaseException, spec: Any) -> bool:
    """An except clause: _PyEval_CheckExceptTypeValid, then PyErr_GivenExceptionMatches (by the
    MRO, not __subclasscheck__)."""
    return _exception_matches(exc, _except_classes(spec))


_IDENTIFIER = re.compile(r"[^][ ():*,=]+")


def generic_source(text: str) -> str:
    """Quote names only in the frontend's PEP 695 skeleton. Between the
    leading keyword and the closing bracket (or end of a plain alias)
    there are just names, fixed punctuation and calls to named thunks.
    Split on that punctuation so combining marks stay part of a name."""
    kind, _, declaration = text.partition(" ")
    header, bracket, tail = declaration.partition("]")
    header = _IDENTIFIER.sub(lambda m: host_name(m[0]), header)
    return f"{kind} {header}{bracket}{tail}"


def _pep695(kind: str, args: list[Any], g: dict[str, Any]) -> Any:
    """PEP 695's objects, made by CPython (the oracle lends them; the compiled runtime has its
    own): the text is a generic function, class or alias whose lazy expressions call the
    thunks, so TypeVar bounds, constraints and defaults and an alias's value stay lazy and are
    eval1's to compute; __module__ is the program's."""
    text, *rest = args
    module_name = g.get("__name__", "__main__")
    # PyImport_Import reads __import__ as an attribute for a module,
    # as a key for a dict. Preserve the program frame's representation.
    ns: dict[str, Any] = {"__name__": module_name, "__builtins__": dict.get(g, "__builtins__", vars(builtins))}
    if kind == "typealias":
        ns["__bella_v__"], *thunks = rest
    else:
        thunks = rest
    for i, thunk in enumerate(thunks):
        ns[f"__bella_{i}__"] = thunk
    with quiet_compile():
        code = compile(generic_source(text), f"<{module_name}>", "exec", dont_inherit=True)
    if kind == "typealias":
        # the alias's __qualname__ is its value function's (co_qualname): the thunk's, which the
        # frontend named after the alias where it stands (a class, a function)
        code = _requalify(code, text.split()[1].split("[")[0], ns["__bella_v__"].__qualname__)
    # a parameter's lazy bound, constraints or default is a function named after the parameter, with the qualname of the
    # place it stands (outer.<locals>.T): the frontend's thunk has it; the oracle's text, compiled at top level, does not
    for thunk in thunks:
        code = _requalify(code, thunk.__name__, thunk.__qualname__)
    exec(code, ns)  # noqa: S102  # CPython makes the objects
    made = ns["__bella_tp__"] if kind != "typealias" else ns[text.split()[1].split("[")[0]]
    if kind == "type_params":
        return made.__type_params__
    if kind == "generic_class":
        return made.__type_params__, made.__orig_bases__[0]
    return made


def _requalify(code: types.CodeType, name: str, qualname: str) -> types.CodeType:
    """The code with the code objects named `name` given `qualname`, at any depth."""
    consts = tuple(_requalify(k, name, qualname) if isinstance(k, types.CodeType) else k for k in code.co_consts)
    code = code.replace(co_consts=consts)
    return code.replace(co_qualname=qualname) if code.co_name == name else code


def _set_type_params(fn: Any, params: tuple[Any, ...]) -> Any:
    """INTRINSIC_SET_FUNCTION_TYPE_PARAMS."""
    fn.__type_params__ = params
    return fn


def _nearest_class(scope: Scope) -> Scope | None:
    s: Scope | None = scope
    while s is not None:
        if s.is_class:
            return s
        s = s.parent
    return None


def _async_genexpr(helper: Any, iterable: Any) -> Any:
    try:
        return helper(iterable, async_iter(iterable))
    finally:
        del helper, iterable


def _genexpr(helper: Any, iterable: Any) -> Any:
    """A generator expression's object: the helper, a generator function, is given the iterable (its `.0`) and the iterator
    that GET_ITER makes of it before the generator exists (CPython 3.15's genexpr code; RL-488)."""
    return helper(iterable, iter(iterable))


def _take_iterator(iterable: L.Expr, scope: Scope) -> None:
    """A loop over an iterator made elsewhere owns it where the level below moves it out of its variable
    (resolve.moved_on_use: a generator expression's): the variable is no more."""
    if isinstance(iterable, L.Name) and iterable.id in scope.temps and moved_on_use(iterable.id, frozenset((iterable.id,))):
        del scope.temps[iterable.id]


def _map_add(target: dict[Any, Any], key: Any, value: Any) -> None:
    """MAP_ADD: a dict comprehension's item, the key evaluated before the value."""
    dict.__setitem__(target, key, value)


_YIELDS: dict[int, tuple[L.Node, bool]] = {}


def _has_yield(node: L.Node) -> bool:
    """The node's own code yields: a Yield, YieldFrom or Await in it, not in a function or lambda
    nested in it (a nested def's decorators and defaults count; its body does not). Cached by
    identity, the node kept with its answer so that its id cannot be reused by another."""
    entry = _YIELDS.get(id(node))
    if entry is None or entry[0] is not node:
        entry = _YIELDS[id(node)] = (node, _scan_yield(node))
    return entry[1]


def _scan_yield(node: Any) -> bool:
    if isinstance(node, L.Call) and node.suspending:
        return True
    if isinstance(node, L.For) and node.asynchronous:
        return True
    if isinstance(node, (L.Yield, L.YieldFrom, L.Await)):
        return True
    if isinstance(node, (L.Lambda, L.ClassBody)):
        return any(_scan_yield(p.default) for p in getattr(node, "params", ()) if p.default is not None)
    if isinstance(node, L.FunctionDef):
        return any(_scan_yield(d) for d in node.decorators) or \
            any(_scan_yield(p.default) for p in node.params if p.default is not None)
    for v in vars(node).values():
        items = v if isinstance(v, tuple) else (v,)
        for x in items:
            if isinstance(x, L.Node) and _scan_yield(x):
                return True
            if isinstance(x, L.Handler) and (x.type is not None and _scan_yield(x.type) or any(_scan_yield(b) for b in x.body)):
                return True
            if isinstance(x, tuple) and len(x) == 2 and isinstance(x[1], L.Node) and _scan_yield(x[1]):
                return True
    return False


def setup_annotations(namespace: Any) -> None:
    """SETUP_ANNOTATIONS (Python/bytecodes.c, PyMapping_GetOptionalItem, CPython 3.15.2): an exact
    dict is asked without running code; any other mapping through __getitem__, a KeyError meaning
    absent; then a new dict is stored, unless one was found."""
    if type(namespace) is dict or type(namespace) is frozendict:  # a builtin since 3.15
        if "__annotations__" in namespace:
            return
    else:
        try:
            namespace["__annotations__"]
            return
        except KeyError:
            pass
    namespace["__annotations__"] = {}


def _dict_update(target: dict[Any, Any], m: Any) -> None:
    """DICT_UPDATE (PyDict_Update, later keys win), done by the host's own DICT_UPDATE on a copy
    of the target: the same dict_merge, so a dict's keys keep their stored hashes and no
    __hash__ runs (review 2026-11-02, A7-5), every lookup compares with the same keys in the
    same order, and an object without keys() is "not a mapping" in CPython's words. The copy
    then replaces the target's contents, which runs no code (an empty dict takes a dict whole)."""
    merged = {**target, **m}
    target.clear()
    target.update(merged)


_unpack_next = builtins.next
_unpack_range = builtins.range  # the host's own: the factory runs before the value is looked at
_UNPACKERS: dict[tuple[int, int], Callable[[Any], list[Any]]] = {}


def unpack_iterable(value: Any, before: int, after: int) -> list[Any]:
    """Use the host UNPACK_SEQUENCE or UNPACK_EX, including its slot checks
    and errors. As for _display, compile only once per shape, with no user text.
    """
    unpack = _UNPACKERS.get((before, after))
    if unpack is None:
        names = [f"x{i}" for i in _unpack_range(before + 1 + after)]
        targets = names.copy()
        if after >= 0:
            targets[before] = "*" + targets[before]
        text = f"def unpack(value):\n    [{', '.join(targets)}] = value\n    return [{', '.join(names)}]"
        namespace: dict[str, Any] = {}
        with quiet_compile():
            exec(compile(text, __file__, "exec", dont_inherit=True), namespace)  # noqa: S102  # names only
        unpack = _UNPACKERS[before, after] = namespace["unpack"]
    return unpack(value)


def _module_of(scope: Scope) -> Scope:
    return scope if scope.is_module() else (scope.module or scope)


def _snapshot(scope: Scope) -> dict[str, Any]:
    """PEP 667, in code order. An active inner binding masks its outer
    name even before STORE. Omit empty cells, including free variables."""
    frame = scope
    while getattr(frame.node, "inlined", False) and frame.parent is not None:
        frame = frame.parent
    resolved = _RESOLVED[id(_module_of(frame).l1)][1].of(frame.node)
    snapshot = {}
    for name in (*co_varnames(resolved), *co_cellvars(resolved), *resolved.freevars):
        local: Scope | None = scope
        while local is not None and not local.is_module():
            if not local.is_class and name in local.locals_:
                if (value := local.local(name)) is not _MISSING:
                    snapshot[name] = value
                break
            local = local.parent
    return snapshot


def _host_state_impl(interp: Interpreter, fn: Any, e: L.Call, scope: Scope) -> Any:
    if fn is eval or fn is exec or fn is compile:
        return interp.staged_call(fn, e, scope)
    if e.args or e.kwargs:
        if fn is globals or fn is locals:
            raise TypeError(f"{fn.__name__}() takes no arguments")
        args, kwargs = interp.arguments(e, fn, scope)
        return fn(*args, **kwargs)
    if fn is globals:
        return _module_of(scope).vars
    if scope.is_class:
        if fn is dir:
            return sorted(scope.vars.keys())
        return scope.vars                                  # locals() and vars() in a class body: the namespace
    if not scope.is_module():
        frame = scope
        while getattr(frame.node, "inlined", False) and frame.parent is not None:
            frame = frame.parent
        if (getattr(frame.node, "kind", "") in ("coroutine", "async generator")
                and _RESOLVED[id(_module_of(frame).l1)][1].of(frame.node).inlined_at):
            snapshot = _snapshot(scope)
            return sorted(snapshot) if fn is dir else snapshot
        raise L.Refused(f"{fn.__name__}() inside a function is not modelled by eval1 yet (line {e.line})")
    if fn is dir:
        return sorted(scope.vars)
    return scope.vars                                      # locals() and vars() at module level



def run_source(source: str, filename: str = "<module>") -> Scope:
    module = lower(source, filename)
    check(module)
    return Interpreter().run_module(module)
