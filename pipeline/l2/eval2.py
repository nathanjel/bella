"""eval2: the executable semantics of L2 (docs/l2.md section 5; decisions of 2026-11-02).

eval2 runs L2 on host objects by translating each code object into a host Python function and
running it. The translation is statement for statement, so what L2 says is what runs:

* Temporaries are host locals (`_l2_t<n>`): `Let` assigns one, `Release` deletes it, and the
  host's reference counting does the rest, so an object dies exactly at the `Release` that drops
  its last reference, and its finaliser and weak-reference callbacks run there.
* The exception edge is generated code: around every `Try` body and every function body, an
  `except BaseException` sets the temporaries that region assigns to None, newest first, and
  re-raises, so they die before any handler runs, while the frame's locals stay with the
  traceback (CPython's `exception_unwind`).
* `local`, `cell` and `free` names are the host function's own variables. The host compiler
  re-derives which name is which from the generated code, and eval2 checks that the code objects
  it gets have exactly L2's slot tables in L2's order: a second, independent check of
  resolve-names (`SlotMismatch`).
* `global`, `name` and `classdict` accesses, and every runtime operation, go through one helper
  object per module (`_Runtime`), reached as a closure variable: the generated functions' globals
  are the module's own namespace and contain nothing else, so C code that reads the calling
  frame's globals sees the program's module, as under CPython.

Names beginning `_l2_` are reserved for the translation.
"""
from __future__ import annotations

import builtins
from builtins import compile  # the host's own, whatever a program stores in builtins
import gc
import operator
import os
import string.templatelib as templatelib
import inspect
import sys
import types
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pipeline.host import BUILTINS, __builtins__ as __builtins__, annotate_rt, ast, contextlib, unparser
from pipeline.quiet import quiet_compile
from pipeline.l1 import code_objects, coroutines, eval1 as E1
from pipeline.l1.grammar import Refused, Unsupported
from pipeline.l1.staged import flags_of
from pipeline.l2 import grammar as G
from pipeline.l2.bound import bound
from pipeline.l2.views import views
from pipeline.l2.lower import to_l2
from pipeline.l2.lifetimes import lifetimes
from pipeline.l2.resolve import moved_on_use, synthetic_unwind
from pipeline.l2.wf import _operands, _statement_lists
from pipeline.typevocab import admits

unparser()  # Bind typevocab's helpers before a program can change builtins or sys.path.

# the oracle's types checked (phase 2's C1, the author's 4 A+C): with BELLA_CHECK_TYPES=1 every value a temporary with a type is
# given is held to it, which discharges attach-types' fact_sound obligation at rung 1 over what the runs reach; what fails is
# kept here, as a program may catch the refusal, and the runner (pipeline/l1/run.py) reports it
TYPE_VIOLATIONS: list[str] = []
TYPE_PLACES: list[str] = []          # the same, as the census keeps them: code, line, class and type (no temporary's number)
# read once, at the start: a program may change its environment (C-7-26 clears what it puts); "report" keeps every place and
# leaves the program to run
CHECK_TYPES = os.environ.get("BELLA_CHECK_TYPES", "")
TYPES_REPORT = os.environ.get("BELLA_TYPES_REPORT", "")   # the census's file, when a corpus run keeps one (tools/eval1_corpus.py)

RESERVED = "_l2_"
_iter_next = builtins.next          # ForNext is PyIter_Next even when builtins.next changes
END = E1._ABSENT                    # the end marker ForNext returns: any private sentinel
_INPLACE: dict[str, Callable[[Any, Any], Any]] = {"+": operator.iadd, "-": operator.isub, "*": operator.imul, "/": operator.itruediv,
            "//": operator.ifloordiv, "%": operator.imod, "**": operator.ipow, "<<": operator.ilshift,
            ">>": operator.irshift, "&": operator.iand, "|": operator.ior, "^": operator.ixor, "@": operator.imatmul}
_CMP = {"<": "<", "<=": "<=", "==": "==", "!=": "!=", ">": ">", ">=": ">=", "in": "in", "not-in": "not in",
        "is": "is", "is-not": "is not"}
# the builtins that read or run in the calling frame: recognised by identity at every call, however
# the program reached them (review 2026-11-02, A8-7); globals() needs nothing, the generated
# functions' globals being the module's own
_HOST_STATE = (builtins.locals, builtins.vars, builtins.dir, builtins.eval, builtins.exec, builtins.compile)
# Reserve a placeholder for the per-function public closure. Get the
# exception type from R on exceptional edges, freeing its old factory slot.
_FACTORY_PARAMS = ", ".join(RESERVED + n for n in ("R", "codes", "END", "locals_", "K", "closure",
                                                   *(f"h{i}" for i in range(len(_HOST_STATE)))))
_IMPLEMENTATION = frozenset({__file__, E1.__file__})


class NestingLimit(Unsupported):
    """The host cannot compile eval2's generated nesting."""


class SlotMismatch(AssertionError):
    """The host compiler's code object disagrees with L2's slot tables: resolve-names is wrong."""


_SHARED_BY_VALUE = (bool, int, float, complex, str, bytes, type(None), type(Ellipsis), type(NotImplemented))


class AuditError(AssertionError):
    """The checking mode found the translation holding an object after its Release."""


class BrokenBound(BaseException):
    """A load marked as definitely assigned reached an empty fast local slot."""


class BrokenView(BaseException):
    """A temporary marked a view (`Load.view`, the pass `views`) was used when its local no longer held the object the load
    saw: the mark is wrong, since a reference taken at the load would have kept that object. No Exception, so that no
    handler of the program's for Exception takes it for one of its own; a bare handler, one for BaseException or a context
    manager can, so the interpreter keeps the first (`Interpreter.broken`) and a module's run ends with it whatever the
    program did with it (review A77, RL-1276)."""


# ---- the runtime the generated code calls --------------------------------------------------------

class _Runtime:
    """One per module: its namespace (the globals of every function it defines) and the helpers."""

    refusal = Refused
    base_exception = E1.FIXED_EXCEPTIONS["BaseException"]

    @staticmethod
    def refusing() -> bool:
        return issubclass(type(sys.exception()), Refused)

    NULL = E1.NULL                               # LOAD_ATTR's method form: no object to give first
    load_method = staticmethod(E1.load_method)
    code_read = staticmethod(code_objects.read)
    code_store = staticmethod(code_objects.store)
    code_callee = staticmethod(code_objects.callee)
    async_turn = staticmethod(E1.async_turn)
    async_iter = staticmethod(E1.async_iter)
    make_cell = types.CellType

    @staticmethod
    def load_deref(cell: types.CellType, name: str) -> Any:
        try:
            return cell.cell_contents
        except ValueError:
            pass
        # Leave the descriptor's handler before chaining the actual error.
        raise UnboundLocalError(f"cannot access local variable '{name}' where it is not associated with a value")

    @staticmethod
    def capture(fn: Any, cells: dict[str, Any]) -> Any:
        """Replace lexical placeholders by the cells supplied to MAKE_FUNCTION."""
        co = fn.__code__
        # MAKE_FUNCTION supplies cells in the program's co_freevars order.
        # Keep that tuple with the function. A global cache would retain a
        # recursive closure through its own cell. Annotation functions already
        # have exactly their public cells for annotationlib to substitute.
        if RESERVED + "closure" in co.co_freevars:
            cells[RESERVED + "closure"] = types.CellType(tuple(cells.values()))
        closure = tuple(cells.get(name, cell) for name, cell in zip(co.co_freevars, fn.__closure__, strict=True))
        return types.FunctionType(co, fn.__globals__, fn.__name__, None, closure)
    callee = staticmethod(coroutines.callee)

    @staticmethod
    def check_type(value: object, t: str, where: str, place: str) -> None:
        """The checking mode's test of a temporary's value against its type (TYPE_VIOLATIONS, TYPE_PLACES)."""
        if not admits(t, value):
            TYPE_VIOLATIONS.append(f"{where}: a {type(value).__qualname__} where the oracle's type is {t}")
            TYPE_PLACES.append(f"{place}: a {type(value).__qualname__} where the oracle's type is {t}")
            if CHECK_TYPES != "report":          # "report": every one kept, the program left to run
                raise Refused(f"eval2's checking mode: {TYPE_VIOLATIONS[-1]}")

    @staticmethod
    def folded_set(items: tuple[object, ...]) -> set[object]:
        """BUILD_SET 0, a frozenset constant, SET_UPDATE: the display's table is not what inserting would leave."""
        built: set[object] = set()
        built.update(frozenset(items))
        return built

    def __init__(self, interp: Interpreter, g: dict[str, Any]) -> None:
        self.interp = interp
        self.G = g
        self.suspension_codes: dict[int, types.CodeType] = {}
        self.annotation_codes: dict[int, types.CodeType] = {}
        self.factory_args: tuple[Any, ...] = ()
        self.B = BUILTINS if dict.get(g, "__builtins__") is BUILTINS else interp.builtins
        self.frame_ns: Any = g                   # the module frame's mapping (run_code sets it): a text's locals, else the globals

    # names ------------------------------------------------------------------------------------

    def lg(self, name: str) -> Any:
        """LOAD_GLOBAL: the module's namespace, then builtins."""
        g = self.G
        if name in g:
            return E1._reify(g[name], name, g)
        if name in self.B:
            return E1._reify(self.B[name], name, self.B)
        raise NameError(f"name '{name}' is not defined", name=name)

    def sg(self, name: str, value: Any) -> None:
        if coroutines.enabled:
            coroutines.at_site(coroutines.store)(self.G, name, value)
        else:
            self.G[name] = value

    def dg(self, name: str) -> None:
        if name not in self.G:
            raise NameError(f"name '{name}' is not defined", name=name)
        if coroutines.enabled:
            coroutines.at_site(coroutines.delete)(self.G, name)
        else:
            del self.G[name]

    def ln(self, ns: Any, name: str) -> Any:
        """LOAD_NAME: the namespace mapping (a KeyError means absent), then globals, builtins."""
        if ns is not self.G:
            found = True
            try:
                value = ns[name]
            except KeyError:
                found = False
            if found:
                return E1._reify(value, name, ns)
        return self.lg(name)

    def sn(self, ns: Any, name: str, value: Any) -> None:
        if coroutines.enabled:
            coroutines.at_site(coroutines.store)(ns, name, value)
        else:
            ns[name] = value

    def dn(self, ns: Any, name: str) -> None:
        """DELETE_NAME: any failure is a NameError."""
        failed = False
        try:
            if coroutines.enabled:
                coroutines.at_site(coroutines.delete)(ns, name)
            else:
                del ns[name]
        except Exception:  # noqa: BLE001
            failed = True
        if failed:
            raise NameError(f"name '{name}' is not defined", name=name)

    def lcg(self, mapping: Any, name: str) -> Any:
        """LOAD_FROM_DICT_OR_GLOBALS."""
        found = True
        try:
            value = mapping[name]
        except KeyError:
            found = False
        if found:
            return E1._reify(value, name, mapping)
        return self.lg(name)

    def lfl(self, cell: Any, name: str) -> Any:
        """An inlined comprehension's read of its frame's own variable (_Translator._frame_owns): unbound, it is the frame's
        UnboundLocalError, raised outside the handler so that it has no context."""
        try:
            return cell()
        except NameError:
            pass
        raise UnboundLocalError(f"cannot access local variable '{name}' where it is not associated with a value")

    def lcf(self, mapping: Any, name: str, cell: Any) -> Any:
        """LOAD_FROM_DICT_OR_DEREF: the mapping, then the cell (NameError when it is empty)."""
        found = True
        try:
            value = mapping[name]
        except KeyError:
            found = False
        if found:
            return E1._reify(value, name, mapping)
        return cell()

    @staticmethod
    def cell(thunk: Any) -> Any:
        return thunk.__closure__[0]

    # operations -------------------------------------------------------------------------------

    def builtin(self, name: str) -> Any:
        return self.interp.intrinsic_value(name)

    iter = staticmethod(builtins.iter)
    tuple: Any = staticmethod(builtins.tuple)
    set: Any = staticmethod(builtins.set)

    @staticmethod
    def next(it: Any) -> Any:
        return coroutines.callee(_iter_next)(it, END) if coroutines.enabled else _iter_next(it, END)

    @staticmethod
    def inplace(op: str, a: Any, b: Any) -> Any:
        return _INPLACE[op](a, b)

    @staticmethod
    def unpack(value: Any, before: int, after: int) -> list[Any]:
        return E1.unpack_iterable(value, before, after)

    list_extend = staticmethod(E1._list_extend)
    dict_update = staticmethod(E1._dict_update)
    map_add = staticmethod(E1._map_add)

    @staticmethod
    def set_update(target: Any, value: Any) -> None:
        target.update(value)

    dict_merge = staticmethod(E1._dict_merge)

    def make(self, fn: Any, code: G.Code, defaults: Any, kwdefaults: Any, annotate: Any, flags: int = 0) -> Any:
        """MAKE_FUNCTION's attributes on the host function the nested def made."""
        if code.annotation:
            # One code object per definition in this module, as for suspensions.
            # Only the prologue emits a literal Ellipsis. Program ellipses
            # come from the factory's constants table (_Translator.atom).
            if id(code) not in self.annotation_codes:
                # The interpreter itself owns the prelude functions, so
                # their annotation constants must not own it in turn.
                helper = any(self.G is g for g in self.interp.helper_globals)
                interp = weakref.ref(self.interp) if helper else self.interp
                factory = _AnnotationFactory(interp, self.factory_args, id(self.G))
                consts = tuple(factory if c is Ellipsis else c for c in fn.__code__.co_consts)
                self.annotation_codes[id(code)] = fn.__code__.replace(co_consts=consts)
            fn.__code__ = self.annotation_codes[id(code)]
        if code.kind == "coroutine" and not fn.__code__.co_flags & inspect.CO_COROUTINE:
            if id(code) not in self.suspension_codes:
                params = tuple((p.name, p.kind) for p in code.params)
                names = dict(code.meta)["co_varnames"]
                assert isinstance(names, tuple)
                flags |= flags_of(self.interp.future.get(id(self.G), frozenset()))
                wrapper = E1.suspension_code(code.kind, code.name, code.qualname, code.first_line,
                                             params, names, fn.__code__.co_filename, flags, code.docstring,
                                             classcell="__class__" in code.freevars)
                self.suspension_codes[id(code)] = code_objects.Body(names, (), code.freevars).attach(wrapper)
            fn = E1.wrapper_function(self.suspension_codes[id(code)], fn.__globals__, fn, code.freevars,
                                     code_objects.read(fn, "__closure__") or ())
        elif code.kind in ("generator", "async generator"):
            # The translated def is always nested in the module factory.
            # Use the program's enclosing scopes, preserving code identity.
            if id(code) not in self.suspension_codes:
                flags |= flags_of(self.interp.future.get(id(self.G), frozenset()))
                if code.docstring is not None:
                    flags |= inspect.CO_HAS_DOCSTRING
                flags |= fn.__code__.co_flags & ~inspect.CO_NESTED
                first = code.first_line if code.kind == "generator" else fn.__code__.co_firstlineno
                self.suspension_codes[id(code)] = fn.__code__.replace(co_flags=flags, co_firstlineno=first)
                coroutines.register(self.suspension_codes[id(code)], False)
            fn.__code__ = self.suspension_codes[id(code)]
        fn.__name__ = code.name
        fn.__qualname__ = code.qualname
        fn.__defaults__ = defaults
        fn.__kwdefaults__ = kwdefaults
        if code.kind != "classbody":
            fn.__doc__ = code.docstring
        if annotate is not None:
            fn.__annotate__ = annotate
        return fn

    def match(self, exc: BaseException, spec: Any) -> bool:
        return E1._matches(exc, spec)

    @staticmethod
    def refused(what: str) -> Refused:
        return Refused(what)

    def run(self, name: str, ns: Any, *args: Any, **kwargs: Any) -> Any:
        """An L1 intrinsic called by name, with the running frame's namespace where it needs one."""
        return self.interp.call_intrinsic(self, name, ns, args, kwargs)

    def host_state(self, fn: Any, ns: Any, frame_locals: Any, hidden: frozenset[str], *args: Any, **kwargs: Any) -> Any:
        """locals(), vars(), dir() and globals() called by name with no arguments: the frame's
        own variables (PEP 667: a fresh dict in a function), never the translation's."""
        if fn is eval or fn is exec or fn is compile:
            return self.interp.staged_call(fn, args, kwargs, sys._getframe(1), ns, frame_locals, hidden)
        if args or kwargs:
            return fn(*args, **kwargs)          # vars(obj), dir(obj), locals(x): the builtin's own result or error
        if ns is not None:
            return sorted(ns.keys()) if fn is dir else ns
        snapshot = {k: v for k, v in frame_locals.items() if not k.startswith(RESERVED) and k not in hidden}
        return sorted(snapshot) if fn is dir else snapshot

    unbound = UnboundLocalError

    def broken_bound(self, name: str) -> None:
        broken = BrokenBound(f"a load marked bound found the local {name!r} unbound")
        self.interp.broken.append(broken)
        raise broken from None

    def broken_view(self, name: str) -> None:
        broken = BrokenView(f"a view of the local {name!r} is used after the local was given another object")
        self.interp.broken.append(broken)
        raise broken

    def audit(self, obj: Any) -> None:
        """The checking mode (docs/l2.md section 5): after a Release, an object that survives may be
        held by the program (another temporary, a variable, a container, the exception being
        handled), never by the translation's own locals. Running frames are walked (they have no
        frame object for gc.get_referrers to find); suspended generators are found by
        gc.get_referrers."""
        if type(obj) in _SHARED_BY_VALUE:
            return                      # identity shared by value (False, small ints, interned text), no finaliser
        caller = sys._getframe(1)
        frames: list[types.FrameType] = []
        f: types.FrameType | None = caller
        while f is not None:
            frames.append(f)
            f = f.f_back
        for holder in gc.get_referrers(obj):
            inner = getattr(holder, "gi_frame", None) or getattr(holder, "cr_frame", None) or getattr(holder, "ag_frame", None)
            if isinstance(inner, types.FrameType):
                frames.append(inner)
        for fr in frames:
            for name, value in fr.f_locals.items():
                if value is not obj or not name.startswith(RESERVED):
                    continue
                if name.startswith((f"{RESERVED}t", f"{RESERVED}x", f"{RESERVED}ns", f"{RESERVED}K")):
                    continue            # another temporary, the exception being handled, a namespace, a constant
                if name[len(RESERVED):len(RESERVED) + 1] == "h" and name[len(RESERVED) + 1:].isdigit():
                    continue            # the evaluator's own handle on locals, vars, dir, eval, exec or compile (_HOST_STATE),
                                        # which it tells a call by: a program that let go of the same builtin holds nothing here
                if name == f"{RESERVED}ch" and fr is caller:
                    continue            # the audit's own handle
                raise AuditError(f"{fr.f_code.co_qualname}: the translation's {name} still holds "
                                 f"{type(obj).__name__} after its release")

    @staticmethod
    def metadata(exc: BaseException) -> tuple[Any, Any]:
        return E1.exception_traceback(exc), E1.exception_context(exc)

    @staticmethod
    def restore(exc: BaseException, saved: tuple[Any, Any]) -> None:
        E1.set_traceback(exc, saved[0])
        E1.set_context(exc, saved[1])

    def strip(self, exc: BaseException) -> None:
        """CPython's instructions keep no frame: an operation that fails releases its operands
        before any handler runs. The helpers the translation calls do have frames, and a
        traceback would keep their arguments alive, so where generated code catches an exception
        their entries are unlinked from it, and from the exceptions it chains, and their frames
        cleared (review 2026-11-02, A8-2). An exception the except* desugaring raised gets back the context and traceback
        it had (eval1._restore)."""
        E1._restore(exc)
        seen: set[int] = set()
        todo: list[BaseException | None] = [exc]
        while todo:
            e = todo.pop()
            if e is None or id(e) in seen:
                continue
            seen.add(id(e))
            prev, tb = None, E1.exception_traceback(e)
            while tb is not None:
                nxt = tb.tb_next
                # MATCH_CLASS and LOAD_BUILD_CLASS use L2 preludes. Drop their private frames at the
                # boundary, retaining program frames (including the class body) even in files of the same name.
                namespace = tb.tb_frame.f_globals
                if (tb.tb_frame.f_code.co_filename in _IMPLEMENTATION or
                        (namespace is not self.G and any(namespace is g for g in self.interp.helper_globals))):
                    if prev is None:
                        E1.set_traceback(e, nxt)
                    else:
                        prev.tb_next = nxt
                    with contextlib.suppress(RuntimeError):     # a frame still running is not ours to clear
                        tb.tb_frame.clear()
                else:
                    prev = tb
                tb = nxt
            todo += [E1.exception_context(e), E1.exception_cause(e)]

def _pep695(kind: str, args: tuple[Any, ...], g: dict[str, Any]) -> Any:
    """Let CPython make the PEP 695 objects, as in eval1. For a lazy
    expression use the translated function's code and closure directly:
    annotationlib replays that code with other globals and cells. A call
    through a global thunk would stringify the call itself."""
    text, *thunks = args
    if not thunks:
        return E1._pep695(kind, list(args), g)
    alias = kind == "typealias"
    result = text.split()[1].split("[")[0] if alias else "__bella_tp__"

    # Have the host compiler emit MAKE_FUNCTION with exactly the closure
    # needed by each thunk. Distinct slots keep a type parameter from
    # shadowing an outer name. The factory gets the live cells, including
    # any still empty at the definition.
    cells: dict[str, types.CellType] = {}
    codes: dict[str, types.CodeType] = {}
    prefix = RESERVED + "lazy"
    while prefix in text:
        prefix += "_"
    for i, fn in enumerate(thunks, start=-1 if alias else 0):
        key = "v" if i == -1 else str(i)
        marker = f"{prefix}{key}"
        codes[marker] = fn.__code__
        slots = [f"{marker}_{n}" for n in fn.__code__.co_freevars]
        cells.update(zip(slots, fn.__closure__ or (), strict=True))
        text = text.replace(f"__bella_{key}__()", f"{marker}({', '.join(slots)})")
    source = f"def outer({', '.join(cells)}):\n def make():\n  {E1.generic_source(text)}\n  return {E1.host_name(result)}\n"
    with quiet_compile():
        module = compile(source, "<generic>", "exec", dont_inherit=True)
    outer, = (c for c in module.co_consts if isinstance(c, types.CodeType))
    factory, = (c for c in outer.co_consts if isinstance(c, types.CodeType))

    def install(code: types.CodeType) -> types.CodeType:
        if code.co_varnames[:1] == (".format",):
            marker, = code.co_names
            thunk = codes.pop(marker)
            if code.co_freevars != tuple(f"{marker}_{n}" for n in thunk.co_freevars):
                raise SlotMismatch(f"{thunk.co_qualname}: wrong closure for its evaluate function")
            return thunk
        return code.replace(co_consts=tuple(install(c) if isinstance(c, types.CodeType) else c for c in code.co_consts))

    factory = install(factory)
    assert not codes
    closure = tuple(cells[n] for n in factory.co_freevars)
    made = types.FunctionType(factory, g, closure=closure)()
    if kind == "generic_class":
        return made.__type_params__, made.__orig_bases__[0]
    return made if alias else made.__type_params__


# ---- the translation -----------------------------------------------------------------------------

@dataclass
class _Out:
    lines: list[str] = field(default_factory=list)
    linemap: list[int] = field(default_factory=list)    # generated line (1-based) -> source line

    def add(self, indent: int, text: str, line: int) -> None:
        self.lines.append("    " * indent + text)
        self.linemap.append(line)


@dataclass(eq=False)
class _AnnotationFactory:
    """Code constants are invisible to cyclic GC on the pinned host. Keeping
    the module runtime here would root its globals and its own code cache.
    Bind the globals of each call, including annotationlib's replacements.
    """
    interp: Interpreter | weakref.ReferenceType[Interpreter]
    args: tuple[Any, ...]
    globals_id: int

    def for_annotation(self, namespace: dict[str, Any]) -> tuple[Any, ...]:
        # The original function holds its globals throughout a replay.
        cls = _Runtime if id(namespace) == self.globals_id else _AnnotationRuntime
        interp = self.interp() if isinstance(self.interp, weakref.ReferenceType) else self.interp
        assert interp is not None  # prelude functions run under their owning interpreter
        runtime = cls(interp, namespace)
        runtime.factory_args = self.args
        return (runtime, *self.args)


class _AnnotationRuntime(_Runtime):
    """LOAD_GLOBAL on annotationlib's dict subclass must call __missing__."""

    def lg(self, name: str) -> Any:
        return annotate_rt.load_global(self.G, annotate_rt.builtins_of(self.G), name)


class _Translator:
    def __init__(self, refused: dict[str, str] | None = None, audit: bool = False) -> None:
        self.audit = audit                     # the checking mode: every release audited
        self.check_types = CHECK_TYPES in ("1", "report")   # and every typed temporary's value (C1)
        self.refused = refused or {}           # qualname -> why calling it stops the program (S-4)
        self.unchecked: set[str] = set()       # codes whose body the translation replaced
        self.out = _Out()
        self.codes: dict[str, G.Code] = {}     # reserved def name -> its L2 code
        self.nest: list[G.Code] = []           # the codes whose bodies are being emitted, outermost first
        self.consts: list[Any] = []            # constants with no literal spelling (inf, frozenset)
        self.hidden: frozenset[str] = frozenset()
        self.exit_lines: tuple[int, ...] = ()
        self.k = 0

    def fresh(self, prefix: str) -> str:
        self.k += 1
        return f"{RESERVED}{prefix}{self.k}"

    # atoms and names --------------------------------------------------------------------------

    def atom(self, a: G.Atom | None) -> str:
        if a is None:
            return "None"
        if isinstance(a, G.Temp):
            return f"{RESERVED}t{a.n}"
        v = a.value
        if v is None or isinstance(v, (bool, str, bytes)) or (type(v) is int):
            return f"({v!r})"
        self.consts.append(v)
        return f"{RESERVED}K[{len(self.consts) - 1}]"

    def _frame_owns(self, name: str) -> bool:
        """A free variable of an inlined comprehension (PEP 709) that is its frame's own local or cell: the frame is the
        first enclosing code that is not inlined, and CPython reads the variable there (LOAD_FAST_CHECK, LOAD_DEREF of a
        cell), so an unbound one is an UnboundLocalError, where the host's nested def would raise a free variable's NameError."""
        i = len(self.nest) - 1
        if i < 0 or not dict(self.nest[i].meta).get("inlined", False):
            return False
        while i > 0 and dict(self.nest[i].meta).get("inlined", False):
            i -= 1
        frame = self.nest[i]
        return frame.kind not in ("module", "classbody") and name not in frame.freevars and (
            name in frame.varnames or name in frame.cellvars)

    def load(self, r: G.NameRef) -> str:
        if r.kind == "free" and self._frame_owns(r.id):
            return f"{RESERVED}R.lfl(lambda: {E1.host_name(r.id)}, {r.id!r})"
        if r.kind in ("local", "cell", "free"):
            return E1.host_name(r.id)
        if r.kind == "global":
            return f"{RESERVED}R.lg({r.id!r})"
        if r.kind == "name" and r.mapping == "module":     # in a comprehension inlined into the module's code
            return f"{RESERVED}R.ln({RESERVED}R.frame_ns, {r.id!r})"
        if r.kind == "name":
            return f"{RESERVED}R.ln({RESERVED}ns, {r.id!r})"
        mapping = f"{RESERVED}ns" if r.mapping == "locals" else "__classdict__"
        if r.then == "global":
            return f"{RESERVED}R.lcg({mapping}, {r.id!r})"
        return f"{RESERVED}R.lcf({mapping}, {r.id!r}, lambda: {E1.host_name(r.id)})"

    def store(self, r: G.NameRef, value: str) -> str:
        if r.kind in ("local", "cell", "free"):
            return f"{E1.host_name(r.id)} = {value}"
        if r.kind == "global":
            return f"{RESERVED}R.sg({r.id!r}, {value})"
        if r.kind == "name":
            return f"{RESERVED}R.sn({RESERVED}ns, {r.id!r}, {value})"
        raise Unsupported(f"eval2: a store to {r.kind} {r.id}")

    def delete(self, r: G.NameRef) -> str:
        if r.kind in ("local", "cell", "free"):
            return f"del {E1.host_name(r.id)}"
        if r.kind == "global":
            return f"{RESERVED}R.dg({r.id!r})"
        if r.kind == "name":
            return f"{RESERVED}R.dn({RESERVED}ns, {r.id!r})"
        raise Unsupported(f"eval2: a delete of {r.kind} {r.id}")

    # operations -------------------------------------------------------------------------------

    def op(self, o: G.Op, code: G.Code, indent: int, line: int, sources: dict[int, G.Op]) -> str:
        a = self.atom
        R = f"{RESERVED}R"
        match o:
            case G.Load(r):
                return self.load(r)
            case G.Copy(x):
                return a(x)
            case G.Locals():
                return f"{RESERVED}ns"
            case G.CellOf(r):
                return f"{R}.cell(lambda: {E1.host_name(r.id)})"
            case G.Builtin(name):
                return f"{R}.builtin({name!r})"
            case G.Binary(op_, x, y):
                return f"{a(x)} {op_} {a(y)}"
            case G.InPlace(op_, x, y):
                return f"{R}.inplace({op_!r}, {a(x)}, {a(y)})"
            case G.Unary(op_, x):
                return f"{op_}{a(x)}"
            case G.Not(x):
                return f"not {a(x)}"
            case G.Truth(x):
                return f"(True if {a(x)} else False)"
            case G.Compare(op_, x, y):
                return f"{a(x)} {_CMP[op_]} {a(y)}"
            case G.GetAttr(obj, name, _) if name in code_objects.PUBLIC_FIELDS:
                return f"{R}.code_read({a(obj)}, {name!r})"
            case G.SetAttr(obj, "__code__", value):
                return f"{R}.code_store({a(obj)}, '__code__', {a(value)})"
            case G.GetAttr(obj, name, _):
                return f"{a(obj)}.{E1.host_name(name)}"
            case G.SetAttr(obj, name, value):
                return f"{a(obj)}.{E1.host_name(name)} = {a(value)}"
            case G.DelAttr(obj, name):
                return f"del {a(obj)}.{E1.host_name(name)}"
            case G.GetItem(obj, key):
                return f"{a(obj)}[{a(key)}]"
            case G.SetItem(obj, key, value):
                return f"{a(obj)}[{a(key)}] = {a(value)}"
            case G.DelItem(obj, key):
                return f"del {a(obj)}[{a(key)}]"
            case G.Iter(x):
                return f"{R}.iter({a(x)})"
            case G.ForNext(it):
                return f"{R}.next({a(it)})"
            case G.Call(f, args, kw, moved, method) if self.class_builder(f, sources):
                parts = [a(x) for x in args] + [f"{E1.host_name(k)}={a(v)}" for k, v in kw]
                return self.class_call(f, parts, [*args, *(v for _, v in kw)], moved)
            case G.CallEx(f, args, kwargs, moved) if self.class_builder(f, sources):
                parts = [f"*{a(args)}"] + ([] if kwargs is None else [f"**{a(kwargs)}"])
                return self.class_call(f, parts, [args] if kwargs is None else [args, kwargs], moved)
            case G.Call(f, args, kw, moved, method):
                # a moved argument is handed over: the local is emptied as the argument is taken, so the call's stack entry is
                # its only reference, which a Python function's frame takes (Question 30)
                def given(i: int, x: G.Atom) -> str:
                    return f"({a(x)}, {a(x)} := None)[0]" if i in moved else a(x)
                parts = [given(i, x) for i, x in enumerate(args)]
                parts += [f"{E1.host_name(k)}={given(len(args) + j, v)}" for j, (k, v) in enumerate(kw)]
                if method:                       # after a method load: its object first, unless the load emptied it
                    plain = self.call(a(f), parts[1:], code, callee=given(-1, f))
                    direct = f"{R}.code_callee({given(-1, f)})"
                    if coroutines.enabled:
                        direct = f"{R}.callee({direct})"
                    return f"({plain} if {a(args[0])} is {R}.NULL else {direct}({', '.join(parts)}))"
                return self.call(a(f), parts, code, callee=given(-1, f))
            case G.CallEx(f, args, kwargs, moved):
                # a moved tuple or dict is handed over: the host's CALL_FUNCTION_EX then holds its only reference
                def ex(i: int, x: G.Atom) -> str:
                    return f"({a(x)}, {a(x)} := None)[0]" if i in moved else a(x)
                parts = [f"*{ex(0, args)}"] + ([] if kwargs is None else [f"**{ex(1, kwargs)}"])
                return self.call(a(f), parts, code)
            case G.Runtime("make_cell", (), ()):
                return f"{R}.make_cell()"
            case G.Runtime("load_deref", (cell, G.Const(str(name))), ()):
                return f"{R}.load_deref({a(cell)}, {name!r})"
            case G.Runtime("async_iter", (x,), ()):
                # GET_AITER drops its source before checking the result.
                source = f"({a(x)}, ({a(x)} := None))[0]" if isinstance(x, G.Temp) else a(x)
                return f"{R}.async_iter({source})"
            case G.Runtime(name, args, kw):
                ns = f"{RESERVED}ns" if code.kind in ("module", "classbody") else "None"
                parts = [repr(name), ns, *map(a, args), *(f"{E1.host_name(k)}={a(v)}" for k, v in kw)]
                return f"{R}.run({', '.join(parts)})"
            case G.BuildList(items):
                return f"[{', '.join(map(a, items))}]"
            case G.BuildTuple(items):
                return f"({', '.join(map(a, items))}{',' if len(items) == 1 else ''})"
            case G.BuildSet(items, folded):
                if folded:
                    return f"{R}.folded_set(({', '.join(map(a, items))},))"
                return f"{{{', '.join(map(a, items))}}}" if items else f"{R}.set()"
            case G.BuildMap(keys, values):
                return "{" + ", ".join(f"{a(k)}: {a(v)}" for k, v in zip(keys, values, strict=True)) + "}"
            case G.ListExtend(t, v):
                return f"{R}.list_extend({a(t)}, {a(v)})"
            case G.ListAppend(t, v):
                return f"{a(t)}.append({a(v)})"
            case G.SetUpdate(t, v):
                return f"{R}.set_update({a(t)}, {a(v)})"
            case G.SetAdd(t, v):
                return f"{a(t)}.add({a(v)})"
            case G.DictUpdate(t, v):
                return f"{R}.dict_update({a(t)}, {a(v)})"
            case G.DictMerge(t, v, f):
                return f"{R}.dict_merge({a(t)}, {a(v)}, {a(f)})"
            case G.MapAdd(t, k, v):
                return f"{R}.map_add({a(t)}, {a(k)}, {a(v)})"
            case G.ListToTuple(x):
                return f"{R}.tuple({a(x)})"
            case G.Yield(x):
                return f"(yield {a(x)})"
            case G.Await(x, mode):
                # Empty the temporary before GET_AWAITABLE. The later L2 Release deletes
                # an empty slot. The iterator alone owns anything needed during SEND.
                operand = f"({a(x)}, ({a(x)} := None))[0]" if isinstance(x, G.Temp) else a(x)
                if mode == "anext":
                    return f"(await {R}.async_turn({operand}, {line}))"
                return f"(await {operand})"
            case G.YieldFrom(x):
                return f"(yield from {a(x)})"
        raise Unsupported(f"eval2: operation {type(o).__name__}")

    @staticmethod
    def class_builder(f: G.Atom, sources: dict[int, G.Op]) -> bool:
        op = sources.get(f.n) if isinstance(f, G.Temp) else None
        return isinstance(op, G.Runtime) and op.name == "load_build_class"

    def class_call(self, f: G.Atom, parts: list[str], operands: list[G.Atom], moved: tuple[int, ...]) -> str:
        """The C builder borrows the caller's stack entries. Keep them through the
        prelude, including the tuple and dict of CALL_FUNCTION_EX. Drop them in
        reverse order on success. On failure the region unwinds them as usual."""
        call = f"{self.atom(f)}({', '.join(parts)})"
        drops = [f"({self.atom(f if i == -1 else operands[i])} := None)" for i in sorted(moved, reverse=True)]
        return f"({call}, {', '.join(drops)})[0]" if drops else call

    def call(self, f: str, parts: list[str], code: G.Code, callee: str | None = None) -> str:
        """A call; locals(), vars(), dir() and the staged eval, exec and compile are recognised by
        identity, so that they see the frame's own variables, never the translation's. `callee`: what
        the call itself is made with, the callable handed over when the call takes it (a bound
        method's self then goes to the frame, Question 30), read once, in the call's own branch."""
        ns = f"{RESERVED}ns" if code.kind in ("module", "classbody") else "None"
        hidden = self.atom(G.Const(_hidden(code)))
        special = " or ".join(f"{f} is {RESERVED}h{i}" for i in range(len(_HOST_STATE)))
        meta = dict(code.meta)
        shadow = ""
        if "shadows" in meta:
            shadow = f"{meta['shadows']!r}, {meta['co_varnames']!r}, {meta['co_cellvars']!r}, {code.freevars!r}"
        state = f"{RESERVED}R.host_state({', '.join([f, ns, f'{RESERVED}locals_({shadow})', hidden, *parts])})"
        callee = f"{RESERVED}R.code_callee({callee or f})"
        if coroutines.enabled:
            callee = f"{RESERVED}R.callee({callee or f})"
        return f"({state} if ({special}) else {callee or f}({', '.join(parts)}))"

    # code objects ------------------------------------------------------------------------------

    def function(self, code: G.Code, indent: int, line: int) -> str:
        """Emits a nested def for `code`; returns its reserved name."""
        for n in (*code.varnames, *code.cellvars, *code.freevars):
            if n.startswith(RESERVED):
                raise Unsupported(f"eval2: the name {n!r} is reserved for the translation")
        name = self.fresh("c")
        self.codes[name] = code
        params = self.params(code)
        suspends = code.kind == "async generator" or code.kind == "coroutine" and any(
            isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Await)
            for block in _statement_lists(code.body) for s in block)
        if not suspends and code.kind == "coroutine":
            # The signature wrapper transfers the already bound slots in co_varnames order.
            params = ", ".join(map(E1.host_name, code.varnames[:len(code.params)]))
        # A suspending body needs its own host coroutine so cr_await is the program delegate.
        prefix = "async " if suspends else ""
        self.out.add(indent, f"{prefix}def {name}({params}):", code.first_line or line)
        body_indent = indent + 1
        first = code.first_line or line
        if code.annotation:
            # annotationlib substitutes every closure cell, so load the factory
            # arguments from a single constant installed by _Runtime.make.
            # A fresh lambda has this activation's (possibly fake) globals.
            self.out.add(body_indent, f"{_FACTORY_PARAMS} = (...).for_annotation((lambda: None).__globals__)", first)
        param_names = {p.name for p in code.params}
        hidden = _hidden(code)
        if code.name == "<genexpr>":
            # Reserve the load/store pair that genexpr_stack moves across generator creation.
            iterator = E1.host_name(code.params[1].name)
            self.out.add(body_indent, f"{iterator} = {iterator}", first)
        for n in sorted(hidden):
            self.out.add(body_indent, f"{RESERVED}live{n} = {n in param_names}", first)
        declared = [n for n in (*code.varnames, *code.cellvars) if n not in param_names]
        if declared:
            # dead assignments the symbol table sees: every local and cell of L2 is one for the
            # host, in L2's order (co_varnames follows first appearance, dead code included),
            # and a cell nothing assigns starts empty (a class's __class__, a walrus target)
            self.out.add(body_indent, f"if False: {' = '.join(map(E1.host_name, dict.fromkeys(declared)))} = None", first)
        if code.cellvars and "shadows" in dict(code.meta):
            # Inlining can remove the last host closure over a walrus target.
            self.out.add(body_indent, f"if False: lambda: ({', '.join(map(E1.host_name, code.cellvars))})", first)
        if code.kind in ("generator", "async generator"):
            self.out.add(body_indent, "if False: yield", first)        # a generator even without a yield
        if code.freevars:
            # every free variable L2 records is one for the host too, stored to (a comprehension's
            # walrus target) or not (`super` alone makes __class__ free, symtable.c)
            self.out.add(body_indent, f"nonlocal {', '.join(map(E1.host_name, code.freevars))}", first)
            if not code.annotation and not dict(code.meta).get("inlined"):
                self.out.add(body_indent, f"nonlocal {RESERVED}closure", first)
        if code.qualname in self.refused:
            # S-4: the call stops the program; the body (and what it would capture) is not run
            self.out.add(body_indent, f"raise {RESERVED}R.refused({self.refused[code.qualname]!r})", first)
            self.unchecked.add(name)
            return name
        temps = sorted(_assigned(code.body))
        self.out.add(body_indent, "try:", first)
        sources: dict[int, G.Op] = {}
        self.nest.append(code)
        outer, self.hidden = self.hidden, hidden
        outer_lines, self.exit_lines = self.exit_lines, ()
        self.block(code.body, code, body_indent + 1, first, sources)
        self.exit_lines = outer_lines
        self.hidden = outer
        self.nest.pop()
        if not code.body:
            self.out.add(body_indent + 1, "pass", first)
        self.catch(body_indent, first)
        self.unwind(temps, body_indent + 1, first)
        # a generator expression's iterable is a real frame's argument in CPython too, and its iterator, which comes in
        # as a second parameter, a stack value (RL-488, RL-875); the other helpers' iterators (PEP 709 inlines list, set
        # and dict comprehensions) are stack values
        arguments: set[str] = {p.name for p in code.params if not G.resumes(code.kind) or moved_on_use(p.name, hidden)}
        self.unwind_synthetic((_synthetic_stored(code.body, hidden) | arguments) & hidden, body_indent + 1, first)
        if dict(code.meta).get("inlined", False):
            # an inlined comprehension's variables are let go of before the exception leaves it (CPython restores what
            # they shadowed, then raises again; the C++ of its code unwinds its frame): the host's function would keep
            # them in the traceback until a handler has run (review A93, RL-1332). The last of the code's variables first
            own = [v for v in code.varnames if v not in hidden and v not in code.cellvars and v not in code.freevars
                   and v not in {p.name for p in code.params}]
            for v in reversed(own):
                self.out.add(body_indent + 1, f"{E1.host_name(v)} = None", first)
        self.propagate(body_indent + 1, first)
        return name

    def params(self, code: G.Code) -> str:
        if code.kind in ("module", "classbody"):
            return f"{RESERVED}ns"
        # a parameter is declared by its hidden name (an annotate function's `.format`, a symbol of its own in CPython, which
        # may share the name `format` with a free or cell variable of the same code); the name CPython reports is written
        # into co_varnames afterwards (_check_slots), so the host's own messages name it (G15 #18)
        pos = [E1.host_name(p.name) for p in code.params if p.kind == "positional-only"]
        normal = [E1.host_name(p.name) for p in code.params if p.kind == "positional-or-keyword"]
        star = next((E1.host_name(p.name) for p in code.params if p.kind == "*args"), None)
        kwonly = [E1.host_name(p.name) for p in code.params if p.kind == "keyword-only"]
        kwargs = next((E1.host_name(p.name) for p in code.params if p.kind == "**kwargs"), None)
        parts: list[str] = [*pos]
        if pos:
            parts.append("/")
        parts += normal
        if star is not None:
            parts.append(f"*{star}")
        elif kwonly:
            parts.append("*")
        parts += kwonly
        if kwargs is not None:
            parts.append(f"**{kwargs}")
        return ", ".join(parts)

    def catch(self, indent: int, line: int) -> None:
        """Leave the host handler before unwinding. This restores the previous handled
        exception, even for a generator resumed under a different caller's handler."""
        add = self.out.add
        add(indent, f"except {RESERVED}R.base_exception as {RESERVED}u:", line)
        add(indent + 1, f"{RESERVED}pending = {RESERVED}u", line)
        add(indent, "else:", line)
        add(indent + 1, f"{RESERVED}pending = None", line)
        add(indent, f"if {RESERVED}pending is not None:", line)
        add(indent + 1, f"{RESERVED}R.strip({RESERVED}pending)", line)

    def propagate(self, indent: int, line: int) -> None:
        """RERAISE outside the catch. Undo the host raise's traceback and context
        changes and leave no reference from the frame back to its exception."""
        add = self.out.add
        add(indent, f"{RESERVED}saved = {RESERVED}R.metadata({RESERVED}pending)", line)
        add(indent, "try:", line)
        add(indent + 1, f"raise {RESERVED}pending", line)
        add(indent, f"except {RESERVED}R.base_exception:", line)
        add(indent + 1, f"{RESERVED}R.restore({RESERVED}pending, {RESERVED}saved)", line)
        add(indent + 1, f"del {RESERVED}pending, {RESERVED}saved", line)
        add(indent + 1, "raise", line)

    def unwind(self, temps: list[int], indent: int, line: int) -> None:
        """The exception edge: the region's temporaries die newest first."""
        if temps:
            self.out.add(indent, " = ".join(f"{RESERVED}t{n}" for n in reversed(temps)) + " = None", line)

    def unwind_synthetic(self, names: set[str], indent: int, line: int) -> None:
        """Then the frontend's synthetic variables the region stored: values CPython keeps on its
        stack (a match subject and its pattern's intermediates, decorators, a `with` statement's
        manager, a chained assignment's value, an inlined comprehension's iterator and result),
        so they die during unwinding as well, newest first: a construct's names are numbered as
        they are made, after those of the constructs inside it (review 2026-11-02, RL-186)."""
        for n in synthetic_unwind(names):
            self.out.add(indent, f"{n} = None", line)
            self.out.add(indent, f"{RESERVED}live{n} = False", line)

    # statements --------------------------------------------------------------------------------

    def typed(self, t: G.Temp, code: G.Code, indent: int, line: int) -> None:
        """The checking mode's test of a temporary with a type, after its Let (TYPE_VIOLATIONS)."""
        if self.check_types and t.type != G.OBJECT:
            where = f"{code.qualname}, line {line}"
            self.out.add(indent, f"{RESERVED}R.check_type({self.atom(t)}, {t.type!r}, {f'{where}, t{t.n}'!r}, {where!r})", line)

    def block(self, body: tuple[G.Stmt, ...], code: G.Code, indent: int, line: int,
              sources: dict[int, G.Op], loop_flag: str | None = None) -> int:
        start = len(self.out.lines)
        # A host instruction can have only one source position. After the last
        # unconditional Line of a class, remember the Lines actually executed,
        # including those on break, exhaustion and through finally. Emit each
        # implicit namespace store at the selected position, still outside
        # the region that supplied it (its exceptions must escape that region).
        if code.kind == "classbody" and body is code.body:
            last = max((i for i, s in enumerate(body) if isinstance(s, G.Line)), default=-1)
        else:
            last = -1
        for i, s in enumerate(body):
            if i == last:
                lines = {x.n for block in _statement_lists(body[i:]) for x in block if isinstance(x, G.Line)}
                if len(lines) > 1:
                    self.exit_lines = tuple(sorted(lines))
            if self.exit_lines and body is code.body and isinstance(s, G.Store) and s.ref.kind == "name":
                for n in self.exit_lines:
                    self.out.add(indent, f"if {RESERVED}position == {n}:", n)
                    self.stmt(s, code, indent + 1, n, sources, loop_flag)
                continue
            line = self.stmt(s, code, indent, line, sources, loop_flag)
        if len(self.out.lines) == start:
            self.out.add(indent, "pass", line)
        return line

    def hold_views(self, o: G.Op, indent: int, line: int, sources: dict[int, G.Op]) -> None:
        """Before an operation that uses a view: the local still holds the object its load saw. Here the temporary holds
        a reference, as a load that counts does, so this is the test of the mark itself: with it true, the reference
        changes nothing. It passes a local given the same object again, and says nothing of a path not run; wf2's
        refusal by the statements is the rule, and this its check where a program runs (review A76)."""
        seen: set[int] = set()
        for x in _operands(o):
            if isinstance(x, G.Temp) and x.n not in seen:
                seen.add(x.n)
                source = sources.get(x.n)
                if isinstance(source, G.Load) and source.view:
                    name = source.ref.id
                    self.out.add(indent, f"if {E1.host_name(name)} is not {self.atom(x)}: {RESERVED}R.broken_view({name!r})", line)

    def stmt(self, s: G.Stmt, code: G.Code, indent: int, line: int, sources: dict[int, G.Op],
             loop_flag: str | None) -> int:
        a = self.atom
        add = self.out.add
        match s:
            case G.Let(_, G.Load(r, bound=marked)) | G.Do(G.Load(r, bound=marked)) if marked or moved_on_use(r.id, self.hidden):
                # Catch only the read itself. Keep the host variable a fast local (a lambda would make a cell).
                if isinstance(s, G.Let):
                    sources[s.t.n] = s.op
                read = (f"{a(s.t)} = " if isinstance(s, G.Let) else "") + self.load(r)
                if r.id in self.hidden:
                    # Cleanup writes None, which can also be the value of a live slot.
                    # Track occupancy without keeping any extra reference to the value.
                    if marked:
                        add(indent, f"if not {RESERVED}live{r.id}: {RESERVED}R.broken_bound({r.id!r})", line)
                    add(indent, read, line)
                    if moved_on_use(r.id, self.hidden):
                        add(indent, f"{RESERVED}live{r.id} = False", line)
                else:
                    add(indent, "try:", line)
                    add(indent + 1, read, line)
                    add(indent, f"except {RESERVED}R.unbound:", line)
                    add(indent + 1, f"{RESERVED}R.broken_bound({r.id!r})", line)
                if isinstance(s, G.Let):
                    self.typed(s.t, code, indent, line)
            case G.Line(n):
                if self.exit_lines:
                    add(indent, f"{RESERVED}position = {n}", n)
                return n
            case G.Let(t, G.Yield(G.Temp() as v)):
                # YIELD_VALUE consumes the value: nothing in the frame holds it while suspended
                add(indent, f"{RESERVED}box = [{a(v)}]", line)
                add(indent, f"del {a(v)}", line)
                add(indent, f"{a(t)} = (yield {RESERVED}box.pop())", line)
                self.typed(t, code, indent, line)
            case G.Let(_, G.CallInlined() as o) | G.Do(G.CallInlined() as o):
                # an inlined comprehension: the host has no call without a function, so it makes one and calls it at once,
                # handing the iterator over (what is seen is the same: the function is the translation's alone)
                fname = self.function(o.code, indent, line)
                made = f"{RESERVED}R.make({fname}, {RESERVED}codes[{fname!r}], None, None, None)"
                call = f"{made}(({a(o.it)}, {a(o.it)} := None)[0])"
                add(indent, f"{a(s.t)} = {call}" if isinstance(s, G.Let) else call, line)
                add(indent, f"del {fname}", line)
                if isinstance(s, G.Let):
                    self.typed(s.t, code, indent, line)
            case G.Let(t, G.GetAttr(G.Temp() as owner, name, _, True) as o):
                # LOAD_ATTR's method form (_PyObject_GetMethod on the host): the object's temporary kept for the call, or
                # emptied once the attribute is read, as LOAD_ATTR lets go of the owner
                sources[t.n] = o
                self.hold_views(o, indent, line, sources)
                add(indent, f"{a(t)}, {a(owner)} = {RESERVED}R.load_method({a(owner)}, {name!r})", line)
                self.typed(t, code, indent, line)
            case G.Let(t, o):
                if isinstance(o, G.MakeFunction):
                    # A target captured by a child has a fresh cell per execution.
                    # Declare its lexical name only around the child definition.
                    captured = {n: a(t) for n, t in zip(o.code.freevars, o.closure, strict=True)
                                if isinstance(t, G.Temp) and isinstance(sources.get(t.n), G.Load)}
                    if captured:
                        factory = f"{RESERVED}capture"
                        add(indent, f"def {factory}({', '.join(map(E1.host_name, captured))}):", line)
                        fname = self.function(o.code, indent + 1, line)
                        add(indent + 1, f"return {fname}", line)
                        args = ", ".join("None" for _ in captured)
                        add(indent, f"{fname} = {factory}({args})", line)
                        add(indent, f"del {factory}", line)
                    else:
                        fname = self.function(o.code, indent, line)
                    if captured or (o.closure and not o.code.annotation):
                        cells = ", ".join(f"{n!r}: {a(v)}" for n, v in zip(o.code.freevars, o.closure, strict=True))
                        add(indent, f"{fname} = {RESERVED}R.capture({fname}, {{{cells}}})", line)
                    extra = ""
                    if o.code.kind in ("generator", "coroutine", "async generator"):
                        flags = inspect.CO_METHOD if code.kind == "classbody" else 0
                        if any(p.kind not in ("module", "classbody") for p in self.nest):
                            flags |= inspect.CO_NESTED
                        extra = f", {flags}"
                    add(indent, f"{a(t)} = {RESERVED}R.make({fname}, {RESERVED}codes[{fname!r}], {a(o.defaults)}, "
                                f"{a(o.kwdefaults)}, {a(o.annotate)}{extra})", line)
                    add(indent, f"del {fname}", line)
                else:
                    sources[t.n] = o
                    self.hold_views(o, indent, line, sources)
                    add(indent, f"{a(t)} = {self.op(o, code, indent, line, sources)}", line)
                    self.typed(t, code, indent, line)
            case G.Do(G.Yield(G.Temp() as v)):
                add(indent, f"{RESERVED}box = [{a(v)}]", line)
                add(indent, f"del {a(v)}", line)
                add(indent, f"(yield {RESERVED}box.pop())", line)
            case G.Do(o):
                self.hold_views(o, indent, line, sources)
                add(indent, self.op(o, code, indent, line, sources), line)
            case G.Unpack(targets, value, star):
                before = len(targets) if star < 0 else star
                after = -1 if star < 0 else len(targets) - star - 1
                # no targets: the host's own empty target list, which takes the empty list `unpack` gives (RL-1425)
                names = (", ".join(a(t) for t in targets) + ("," if len(targets) == 1 else "")) or "()"
                add(indent, f"{names} = {RESERVED}R.unpack({a(value)}, {before}, {after})", line)
                if isinstance(value, G.Temp):
                    add(indent, f"del {a(value)}", line)
            case G.Store(r, v):
                add(indent, self.store(r, a(v)), line)
                if r.kind == "local" and r.id in self.hidden:
                    live = not (isinstance(v, G.Const) and v.value is None)
                    add(indent, f"{RESERVED}live{r.id} = {live}", line)
                if isinstance(v, G.Temp):
                    add(indent, f"del {a(v)}", line)
            case G.Delete(r):
                add(indent, self.delete(r), line)
                if r.kind == "local" and r.id in self.hidden:
                    add(indent, f"{RESERVED}live{r.id} = False", line)
            case G.Release(t):
                if self.audit:
                    add(indent, f"{RESERVED}ch = {a(t)}", line)
                    add(indent, f"del {a(t)}", line)
                    add(indent, f"{RESERVED}R.audit({RESERVED}ch)", line)
                    add(indent, f"del {RESERVED}ch", line)
                else:
                    add(indent, f"del {a(t)}", line)
            case G.If(t, body, orelse):
                add(indent, f"if {a(t)}:", line)
                add(indent + 1, f"del {a(t)}", line)
                # Both edges start at the test. Where their outgoing lines disagree
                # to-anf supplies a Line for the next operation with a position.
                taken = self.block(body, code, indent + 1, line, sources, loop_flag)
                add(indent, "else:", line)
                add(indent + 1, f"del {a(t)}", line)
                line = self.block(orelse, code, indent + 1, line, sources, loop_flag)
                if not G.falls_through(orelse):
                    line = taken
            case G.IfEnd(t, body, orelse):
                add(indent, f"if {a(t)} is {RESERVED}END:", line)
                add(indent + 1, f"del {a(t)}", line)
                self.block(body, code, indent + 1, line, sources, loop_flag)
                add(indent, "else:", line)
                line = self.block(orelse, code, indent + 1, line, sources, loop_flag)
            case G.Loop(body, holds, orelse):
                flag = self.fresh("e") if orelse else None
                if flag:
                    add(indent, f"{flag} = False", line)
                inner = indent
                left = self.fresh("left") if holds else ""
                if holds:
                    add(indent, f"{left} = True", line)
                    add(indent, "try:", line)
                    inner = indent + 1
                add(inner, "while True:", line)
                self.block(body, code, inner + 1, line, sources, flag or "")
                if holds:
                    # At a break or return, finally drops the iterator. On failure first
                    # unwind the body's stack values outside the host exception handler.
                    # The enclosing region owns all three if there are no synthetic stores.
                    synthetic = _synthetic_stored(body, self.hidden)
                    add(indent, f"except {RESERVED}R.base_exception as {RESERVED}u:", line)
                    add(indent + 1, f"{left} = False", line)
                    if synthetic:
                        add(indent + 1, f"{RESERVED}pending = {RESERVED}u", line)
                    else:
                        add(indent + 1, "raise", line)
                    clear = " = ".join(a(h) for h in holds) + " = None"
                    if "shadows" in dict(code.meta) and not _leaves(body, looped=True):
                        # Comprehension loops cannot return. All successful
                        # paths reach this edge, saving one host block per
                        # clause under CPython's static nesting limit.
                        add(indent, "else:", line)
                        add(indent + 1, clear, line)
                    else:
                        add(indent, "finally:", line)
                        add(indent + 1, f"if {left}:", line)
                        add(indent + 2, clear, line)
                    if synthetic:
                        add(indent, f"if not {left}:", line)
                        add(indent + 1, f"{RESERVED}R.strip({RESERVED}pending)", line)
                        self.unwind(sorted(_assigned(body)), indent + 1, line)
                        self.unwind_synthetic(synthetic, indent + 1, line)
                        add(indent + 1, clear, line)
                        self.propagate(indent + 1, line)
                if flag:
                    add(indent, f"if {flag}:", line)
                    line = self.block(orelse, code, indent + 1, line, sources, loop_flag)
            case G.Break():
                add(indent, "break", line)
            case G.Continue():
                add(indent, "continue", line)
            case G.EndLoop():
                if loop_flag:
                    add(indent, f"{loop_flag} = True", line)
                add(indent, "break", line)
            case G.Return(v):
                if code.kind == "async generator":
                    assert isinstance(v, G.Const) and v.value is None
                    add(indent, "return", line)
                elif isinstance(v, G.Temp):
                    # Return consumes its value: a `finally` that runs on the way out cannot use it. Nor does a variable
                    # of the frame keep it: the host holds the value it returns on its own stack while the `finally` blocks
                    # run, and lets go of it when one of them raises, before any handler (review A93, RL-1331's half that
                    # was the evaluator's: the traceback's frame kept it past the caller's handler)
                    add(indent, f"{RESERVED}ret = {a(v)}", line)
                    add(indent, f"del {a(v)}", line)
                    add(indent, f"return ({RESERVED}ret, ({RESERVED}ret := None))[0]", line)
                else:
                    add(indent, f"return {a(v)}", line)
            case G.Raise(exc, cause, has_cause):
                if exc is None:
                    add(indent, "raise", line)
                elif has_cause:
                    add(indent, f"raise {a(exc)} from {a(cause)}", line)
                else:
                    add(indent, f"raise {a(exc)}", line)
            case G.Try():
                line = self.try_(s, code, indent, line, sources, loop_flag)
            case _:
                raise Unsupported(f"eval2: statement {type(s).__name__}")
        return line

    def region(self, body: tuple[G.Stmt, ...], code: G.Code, indent: int, line: int, sources: dict[int, G.Op],
               loop_flag: str | None, *, binding: tuple[G.NameRef, str] | None = None,
               exits: frozenset[str] = frozenset()) -> int:
        """A block that is a region of its own (a `try` statement's body, a handler's test and its body, the `else` block,
        the `finally` block; docs/l2.md section 8): an exception that leaves it lets go of the temporaries it assigned,
        newest first, then of the synthetic variables it stored, before anything outside it runs: the `finally` block, a
        handler around (review A93, RL-1330: only the body was one, and what a handler or an `else` block had made lived
        through the `finally` block)."""
        add = self.out.add
        temps = sorted(_assigned(body))
        synthetic = _synthetic_stored(body, _hidden(code))
        synthetic.update(exits)
        if not temps and not synthetic and binding is None:
            return self.block(body, code, indent, line, sources, loop_flag)
        add(indent, "try:", line)
        line = self.block(body, code, indent + 1, line, sources, loop_flag)
        self.catch(indent, line)
        self.unwind(temps, indent + 1, line)
        self.unwind_synthetic(synthetic, indent + 1, line)
        if binding:
            # Handler failed: POP_EXCEPT follows the name cleanup on this path.
            name, marker = binding
            add(indent + 1, f"{marker} = None", line)
            add(indent + 1, self.store(name, "None"), line)
            add(indent + 1, self.delete(name), line)
        self.propagate(indent + 1, line)
        return line

    def try_(self, s: G.Try, code: G.Code, indent: int, line: int, sources: dict[int, G.Op],
             loop_flag: str | None) -> int:
        add = self.out.add
        names = [h.name for h in s.handlers if h.name is not None and h.name.id not in self.hidden]
        marker = self.fresh("binding") if names else ""
        # A handler that a Return, Break or Continue can leave needs the host's `finally` for its name. The others end
        # normally, after which the name is cleared in line behind the statement, or fail, which `region` sees to: the
        # host then has one block fewer around the body of every such `try`, and it allows twenty (RL-1429).
        jumps = any(_leaves(h.body) for h in s.handlers if h.name in names)
        if names:
            add(indent, f"{marker} = None", line)
            if s.finalbody:
                add(indent, "try:", line)
                indent += 1
        add(indent, "try:", line)
        # In the with expansion the exceptional arm of the final guard clears the
        # saved exit. Do that stack pop before the host installs the propagating
        # exception for finally. Nested managers have already cleared their exits.
        exits = frozenset(n for n in _synthetic_stored(s.finalbody, self.hidden)
                          if n.startswith("_exit") and n[5:].isdigit())
        self.region(s.body, code, indent + 1, line, sources, loop_flag, exits=exits)
        if s.handlers:
            exc = self.fresh("x")
            add(indent, f"except {RESERVED}R.refusal: raise", line)
            add(indent, f"except {RESERVED}R.base_exception as {exc}:", line)
            add(indent + 1, f"{RESERVED}R.strip({exc})", line)
            inner = indent + 1
            for h in s.handlers:
                # a clause's type is evaluated only when the clauses before it did not match
                if h.match:
                    self.region(h.match, code, inner, line, sources, loop_flag)
                test = "True"
                if h.type is not None:
                    # CHECK_EXC_MATCH itself can fail (an invalid type in the tuple).
                    # Release the operand under the original exception in that case too.
                    test = self.fresh("matched")
                    add(inner, "try:", line)
                    add(inner + 1, f"{test} = {RESERVED}R.match({exc}, {self.atom(h.type)})", line)
                    self.catch(inner, line)
                    add(inner + 1, f"del {self.atom(h.type)}", line)
                    self.propagate(inner + 1, line)
                    add(inner, f"del {self.atom(h.type)}", line)
                add(inner, f"if {test}:", line)
                body_indent = inner + 1
                if h.name is not None:
                    add(body_indent, self.store(h.name, exc), line)
                    if h.name.id in self.hidden:
                        add(body_indent, f"{RESERVED}live{h.name.id} = True", line)
                        add(body_indent, "try:", line)
                        self.region(h.body, code, body_indent + 1, line, sources, loop_flag)
                        add(body_indent, "finally:", line)
                        add(body_indent + 1, self.store(h.name, "None"), line)
                        add(body_indent + 1, self.delete(h.name), line)
                        add(body_indent + 1, f"{RESERVED}live{h.name.id} = False", line)
                    else:
                        add(body_indent, f"{marker} = {names.index(h.name)}", line)
                        self.region(h.body, code, body_indent, line, sources, loop_flag, binding=(h.name, marker))
                else:
                    self.region(h.body, code, body_indent, line, sources, loop_flag)
                add(inner, "else:", line)
                inner += 1
            add(inner, "raise", line)
        if s.orelse:
            if not s.handlers:
                raise Unsupported("eval2: try/else without handlers")
            add(indent, "else:", line)
            line = self.region(s.orelse, code, indent + 1, line, sources, loop_flag)
        if names:
            # Normal completion, return, break and continue all pop the exception
            # before clearing the name, and before the program's finally.
            inner = indent
            if jumps:
                add(indent, "finally:", line)
                inner += 1
            for i, name in enumerate(names):
                add(inner, f"if {marker} == {i}:", line)
                add(inner + 1, self.store(name, "None"), line)
                add(inner + 1, self.delete(name), line)
            if s.finalbody:
                indent -= 1
        if s.finalbody:
            add(indent, "finally:", line)
            add(indent + 1, f"if not {RESERVED}R.refusing():", line)
            line = self.region(s.finalbody, code, indent + 2, line, sources, loop_flag)
        if not s.handlers and not s.finalbody:
            add(indent, "finally:", line)
            add(indent + 1, "pass", line)
        return line


def _hidden(code: G.Code) -> frozenset[str]:
    """The frontend's synthetic locals of a code object: never in what locals() shows."""
    hidden = dict(code.meta).get("hidden", frozenset())
    return frozenset(n for n in hidden if isinstance(n, str)) if isinstance(hidden, frozenset) else frozenset()


def _synthetic_stored(body: tuple[G.Stmt, ...], hidden: frozenset[str]) -> set[str]:
    """The synthetic variables a region stores, nested regions included (not nested code objects)."""
    out: set[str] = set()
    for s in body:
        if isinstance(s, G.Store) and s.ref.id in hidden:
            out.add(s.ref.id)
        for name in ("body", "orelse", "finalbody"):
            out |= _synthetic_stored(getattr(s, name, ()), hidden)
        if isinstance(s, G.Try):
            for h in s.handlers:
                out |= _synthetic_stored(h.match, hidden) | _synthetic_stored(h.body, hidden)
    return out


def _leaves(body: tuple[G.Stmt, ...], looped: bool = False) -> bool:
    """Whether control can leave a region other than by its end or an exception: a Return, or a Break, Continue or
    EndLoop of a loop around the region (`looped`: inside a loop of the region's own). Not nested code objects."""
    for s in body:
        if isinstance(s, G.Return) or (not looped and isinstance(s, (G.Break, G.Continue, G.EndLoop))):
            return True
        if isinstance(s, G.Loop):                    # its `orelse` runs outside it
            if _leaves(s.body, True) or _leaves(s.orelse, looped):
                return True
            continue
        if any(_leaves(getattr(s, name, ()), looped) for name in ("body", "orelse", "finalbody")):
            return True
        if isinstance(s, G.Try) and any(_leaves(h.match, looped) or _leaves(h.body, looped) for h in s.handlers):
            return True
    return False


def _assigned(body: tuple[G.Stmt, ...]) -> set[int]:
    """Temporaries a region assigns, nested regions included (not nested code objects)."""
    out: set[int] = set()
    for s in body:
        if isinstance(s, G.Let):
            out.add(s.t.n)
        elif isinstance(s, G.Unpack):
            out.update(t.n for t in s.targets)
        for name in ("body", "orelse", "finalbody"):
            out |= _assigned(getattr(s, name, ()))
        if isinstance(s, G.Try):
            for h in s.handlers:
                out |= _assigned(h.match) | _assigned(h.body)
    return out


# ---- compiling and running ----------------------------------------------------------------------

@dataclass
class _Compiled:
    factory: types.CodeType
    codes: dict[str, G.Code]
    consts: list[Any]


def _fix_lines(tree: ast.AST, linemap: list[int]) -> None:
    for node in ast.walk(tree):
        if hasattr(node, "lineno"):
            n = node.lineno
            node.lineno = linemap[n - 1] if 0 < n <= len(linemap) else 1
            if getattr(node, "end_lineno", None) is not None:
                setattr(node, "end_lineno", node.lineno)  # noqa: B010


def _check_slots(code: types.CodeType, codes: dict[str, G.Code], unchecked: frozenset[str] = frozenset()) -> types.CodeType:
    """Checks every nested code object against its L2 code, and gives it CPython's names."""
    consts = tuple(_check_slots(c, codes, unchecked) if isinstance(c, types.CodeType) else c for c in code.co_consts)
    l2 = codes.get(code.co_name)
    if l2 is None:
        return code.replace(co_consts=consts)

    def visible(names: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(n for n in names if not n.startswith(RESERVED))
    host = (visible(code.co_varnames), visible(code.co_cellvars), visible(code.co_freevars))
    want = (l2.varnames, l2.cellvars, l2.freevars)
    if code.co_name not in unchecked and host != want:
        raise SlotMismatch(f"{l2.qualname}: the host compiled {host}, L2 says {want}")
    if l2.name == "<genexpr>":
        code = code_objects.genexpr_stack(code)
    # a parameter's public name (an annotate function's `format` for its `.format`) stands in co_varnames, as CPython's does,
    # unless a cell or free variable of the code has that name too: CPython keeps the two symbols apart, but a host code object
    # made through replace() would merge them into one cell, so the hidden name stays there (eval2 alone; the runtime has both)
    taken = {*code.co_cellvars, *code.co_freevars}
    public = {p.name: p.public for p in l2.params if p.public is not None and p.public != p.name and p.public not in taken}
    varnames = tuple(public.get(n, n) for n in code.co_varnames) if public else code.co_varnames
    meta = dict(l2.meta)
    names, cells = meta.get("co_varnames", l2.varnames), meta.get("co_cellvars", l2.cellvars)
    assert isinstance(names, tuple) and isinstance(cells, tuple)
    if l2.name == "<genexpr>" and l2.kind == "async generator":
        names = (".0", *names)
    layout = code_objects.Body(names, cells, l2.freevars)
    public_code = code.replace(co_consts=(*consts, layout), co_name=l2.name, co_qualname=l2.qualname, co_varnames=varnames)
    # An imported module may define the first coroutine after the caller was translated.
    coroutines.register(public_code, bool(dict(l2.meta).get("inlined")))
    return public_code


def compile_module(m: G.Module, refused: dict[str, str] | None = None, audit: bool = False) -> tuple[_Compiled, str]:
    tr = _Translator(refused, audit)
    fname = tr.function(m.code, 1, 1)
    tr.out.lines.insert(0, f"def {RESERVED}factory({_FACTORY_PARAMS}):")
    tr.out.linemap.insert(0, 1)
    tr.out.add(1, f"return {fname}", 1)
    source = "\n".join(tr.out.lines) + "\n"
    # the translation's own text: what its compiler would warn of is the translation's (a folded constant written as a
    # literal beside `is`), never the program's, whose warnings its own text gives (C-8-19)
    with quiet_compile():
        try:
            tree = ast.parse(source)
            _fix_lines(tree, tr.out.linemap)
            module_code = compile(tree, m.source, "exec", dont_inherit=True)
        except SyntaxError as exc:
            if exc.msg not in ("too many statically nested blocks", "too many levels of indentation", "too many nested parentheses"):
                raise
            raise NestingLimit("eval2 generated text is too deeply nested") from None
    factory = next(c for c in module_code.co_consts if isinstance(c, types.CodeType))
    factory = _check_slots(factory, tr.codes, frozenset(tr.unchecked))
    return _Compiled(factory, tr.codes, tr.consts), source


class Interpreter:
    """Runs L2 modules (as eval1's Interpreter runs L1 ones)."""

    def __init__(self, builtins_: dict[str, Any] | None = None, audit: bool = False) -> None:
        self.builtins = vars(builtins) if builtins_ is None else builtins_
        self.audit = audit
        self.prelude: dict[str, Any] | None = None
        self.helper_globals: list[dict[str, Any]] = []
        self.staged: Any = None          # pipeline.l1.staged.Staged, when the program has artefacts
        self.stage: Any = None           # what makes it at the first staged call, where the run has none at its start
                                         # (run.py's `--modules program`: the program's own dry run)
        self.future: dict[int, frozenset[str]] = {}    # id(a module's globals) -> its __future__ features
        self.l2: dict[int, tuple[Any, G.Module]] = {}  # id(L1 module) -> (it, its L2), lowered once
        self.compiled: dict[tuple[int, tuple[tuple[str, str], ...]], tuple[G.Module, _Compiled]] = {}
        self.broken: list[BrokenView | BrokenBound] = []  # a run ends with the first broken mark

    def run_module(self, m: G.Module, name: str = "__main__") -> dict[str, Any]:
        return self.run_in(m, {"__name__": name})

    def load_runtime(self) -> None:
        self.runtime("build_class")

    def run_in(self, m: G.Module | Any, namespace: dict[str, Any]) -> dict[str, Any]:
        """A module body with `namespace` as its globals; an L1 module is lowered to L2 first
        (the module system hands over L1)."""
        m = self.to_l2(m)
        namespace.setdefault("__builtins__", vars(builtins))
        self.future.setdefault(id(namespace), m.future)
        self.run_code(m, namespace, namespace, namespace.get("__name__"))
        return namespace

    def refused_in(self, module_name: Any) -> dict[str, str]:
        """The functions of a module that stop the program when called (decision S-4)."""
        refused: dict[str, str] = {}
        if self.staged is not None and isinstance(module_name, str):
            for site, why in self.staged.refused.items():
                mod, _, qual = site.partition(":")
                if mod == module_name:
                    refused[qual] = why
            for qual in self.staged.unsupported.get(module_name, ()):
                refused.setdefault(qual, f"[P2+] {module_name}:{qual} is not supported in phase 1 "
                                         "(closure.lock.json unsupported_functions)")
        return refused

    def prepare(self, m: Any, module_name: str) -> None:
        """Lower and compile a module before the program starts (P-1), while the host's own
        modules are still the ones in sys.modules."""
        l2 = self.to_l2(m)
        refused = self.refused_in(module_name)
        key = (id(l2), tuple(sorted(refused.items())))
        if key not in self.compiled:
            self.compiled[key] = (l2, compile_module(l2, refused, self.audit)[0])

    def to_l2(self, m: G.Module | Any) -> G.Module:
        if isinstance(m, G.Module):
            return m
        cached = self.l2.get(id(m))
        if cached is None or cached[0] is not m:      # the L1 module is kept, so its id is never reused
            cached = (m, bound(views(lifetimes(to_l2(m)))))
            self.l2[id(m)] = cached
        return cached[1]

    def run_code(self, m: G.Module, g: dict[str, Any], ns: Any, module_name: Any) -> Any:
        """The module code of `m` with `g` as its globals and `ns` as its namespace mapping."""
        refused = self.refused_in(module_name)
        key = (id(m), tuple(sorted(refused.items())))
        hit = self.compiled.get(key)
        if hit is None or hit[0] is not m:
            hit = (m, compile_module(m, refused, self.audit)[0])
            self.compiled[key] = hit
        compiled = hit[1]
        rt = _Runtime(self, g)
        rt.frame_ns = ns                         # the module frame's mapping: the locals a text was given, else its globals
        factory = types.FunctionType(compiled.factory, g, f"{RESERVED}factory")
        rt.factory_args = (compiled.codes, END, _caller_locals, compiled.consts, None, *_HOST_STATE)
        body = factory(rt, *rt.factory_args)
        try:
            return body(ns)
        finally:
            if self.broken:                      # whatever the module's code did with it, and however it ended
                raise self.broken[0]

    # staged texts (decision S-1..S-5, pipeline/l1/staged.py) ----------------------------------------

    def staged_call(self, fn: Any, args: tuple[Any, ...], kwargs: dict[str, Any], frame: Any, ns: Any,
                    frame_locals: Any, hidden: frozenset[str]) -> Any:
        """exec, eval and compile of a staged text, keyed by the calling code's site."""
        site = f"{frame.f_globals.get('__name__')}:{frame.f_code.co_qualname}"
        if self.staged is None and self.stage is not None:
            self.staged = self.stage()
        if self.staged is None:
            raise Refused(f"{fn.__name__}() of source text is excluded (E-01)")
        caller_flags = flags_of(self.future.get(id(frame.f_globals), frozenset()))
        if fn is compile:
            return self._staged_compile(site, caller_flags, *args, **kwargs)
        kind = fn.__name__
        source, *namespaces = args
        if len(namespaces) > 2 or (kwargs and set(kwargs) - {"globals", "locals", "closure"}):
            raise TypeError(f"{kind}() takes at most 3 arguments")
        g = namespaces[0] if namespaces else kwargs.get("globals")
        loc = namespaces[1] if len(namespaces) > 1 else kwargs.get("locals")
        if isinstance(source, types.CodeType):
            text = self.staged.code(source, kind, site)
        elif isinstance(source, (str, bytes)):
            text = self.staged.text(site, kind, source, caller_flags, frame.f_globals if g is None else g)
        else:
            raise Refused(f"E-01: {kind} of a {type(source).__name__} at {site}")
        if g is None:
            g = frame.f_globals
            if loc is None and ns is None:
                loc = {k: v for k, v in frame_locals.items() if not k.startswith(RESERVED) and k not in hidden}
            elif loc is None:
                loc = ns
        if not isinstance(g, dict):
            raise TypeError(f"globals must be a dict, not {E1._tp_name(type(g))}")
        g.setdefault("__builtins__", vars(builtins))
        self.future.setdefault(id(g), text.future)
        value = self.run_code(self.to_l2(text), g, g if loc is None else loc, g.get("__name__"))
        return value if kind == "eval" else None

    def _staged_compile(self, site: str, caller_flags: int, source: Any, filename: Any, mode: str, flags: int = 0,
                        dont_inherit: bool = False, optimize: int = -1, *, module: Any = None,
                        _feature_version: int = -1) -> Any:
        if site in self.staged.refused:
            raise Refused(self.staged.refused[site])
        inherited = 0 if dont_inherit else caller_flags
        outcome = self.staged.compile_outcome((site, "compile", source, str(filename), str(mode), flags | inherited, optimize,
                                            module, _feature_version))
        if outcome is None:
            raise Refused(self.staged.unstaged.get(site) or self.staged.not_staged(f"E-01: compile at {site} of a text the dry run did not stage"))
        if outcome[0] == "raises":
            cls = BUILTINS.get(outcome[1])
            if not (isinstance(cls, type) and issubclass(cls, BaseException)):
                raise Refused(f"E-01: compile at {site} raised {outcome[1]}, which is not a built-in exception")
            raise cls(*outcome[2])
        return outcome[1]

    # intrinsics ----------------------------------------------------------------------------------

    def intrinsic_value(self, name: str) -> Any:
        """What eval1's Intrinsic evaluates to, for the names that are values."""
        if name == "build_class":
            return self.runtime("build_class")
        if name == "refuse_async":
            return E1.refuse_async
        if name == "super":
            return E1.zero_arg_super
        if name == "missing":
            return E1._MISSING
        if name == "import_from":
            return E1.import_from
        if name == "exception_traceback":
            return E1.exception_traceback
        if name == "async_special":
            return E1.async_special
        if name == "special":
            return E1.special_lookup
        if name == "map_add":
            return E1._map_add
        if name == "genexpr":
            return E1._genexpr
        if name == "displayhook":
            return lambda value: sys.displayhook(value)
        if name == "set_add":
            return set.add
        if name == "list_append":
            return list.append
        if name in E1._STAR:
            return E1._STAR[name]
        if name == "set_type_params":
            return E1._set_type_params
        if name == "unpack":
            return E1.unpack_iterable
        if name == "template":
            return templatelib.Template
        if name == "interpolation":
            return templatelib.Interpolation
        if name in E1._MATCH_HELPERS:
            return self.runtime(name)
        if name in E1.FIXED_EXCEPTIONS:
            return E1.FIXED_EXCEPTIONS[name]
        return BUILTINS[name]

    def call_intrinsic(self, rt: _Runtime, name: str, ns: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        if name in ("type_params", "generic_class", "typealias"):
            return _pep695(name, args, rt.G)
        if name == "load_build_class":
            return E1.load_build_class(rt.G, self)
        if name == "class_module":               # a class body's LOAD_NAME __name__ (RL-1130)
            assert ns is not None, "the __module__ prologue runs in a class body"
            return rt.ln(ns, "__name__")
        if name == "setup_annotations":
            assert ns is not None, "SETUP_ANNOTATIONS runs in a module or class body"
            E1.setup_annotations(ns)
            return None
        if name == "import_star":
            assert ns is not None, "import * in a function is a SyntaxError"
            E1.import_star(args[0], ns)
            return None
        if name == "import_name":
            mod, fromlist, level, mode = args
            return E1.import_name(mod, fromlist, level, mode, rt.G, ns)
        if name == "call_args_tuple":
            return E1.call_args_tuple(args[0])
        fn = self.intrinsic_value(name)
        # no keyword items, no dict: a C type that refuses keywords tells CALL from CALL_FUNCTION_EX
        return fn(*args, **kwargs) if kwargs else fn(*args)

    def runtime(self, name: str) -> Any:
        """The Python half of the runtime (runtime/prelude), run by this interpreter."""
        if self.prelude is None:
            loaded: dict[str, Any] = {}
            for module in ("build_class", "match"):
                lowered = E1._lowered(E1._PRELUDE / f"{module}.py")
                namespace = {"__name__": f"bella.{module}", "__builtins__": BUILTINS, **E1._PRIMITIVES}
                self.helper_globals.append(namespace)
                self.run_in(bound(views(lifetimes(to_l2(lowered)))), namespace)
                loaded.update(namespace)
            self.prelude = loaded
        return self.prelude[name]


def _caller_locals(shadows: tuple[tuple[str, str, str, bool], ...] = (), names: tuple[str, ...] = (),
                   cells: tuple[str, ...] = (), free: tuple[str, ...] = ()) -> dict[str, Any]:
    values = dict(sys._getframe(1).f_locals)
    if not shadows:
        return values
    for alias, name, result, cell in shadows:
        if values.get(result) is not None:
            values.pop(name, None)
            if alias in values:
                try:
                    values[name] = values[alias].cell_contents if cell else values[alias]
                except ValueError:
                    pass  # cell is still empty
    return {n: values[n] for n in (*names, *cells, *free) if n in values}
