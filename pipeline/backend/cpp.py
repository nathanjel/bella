"""The C++ emitter: one L2 module into one C++26 translation unit against bella/runtime.hpp.

Readable output is a design goal (CLAUDE.md): a Python function becomes a C++ function of its
name, its locals keep their Python names, and `frame.line = n` marks the source lines.
The rules (docs/emitter.md):

* The L4 layout supplies boxed locations, declarations and cleanup lists. A region's
  Refs unwind in reverse declaration order. A store moves its value in and releases
  the old one after the new one is stored.
* A frame is a record and a guard (decision 5): `FrameGuard frame(code_f, M, a, b)` after the locals.
* A finally has a shared normal copy with completion dispatch and a separate exception
  copy. A loop's iterator is released after the finally blocks nested in the loop.
* Where CPython's eval loop looks for signals, the text says `BELLA_LOOK()` (runtime.hpp, an expression;
  nothing in a lean build): when a frame starts, its arguments bound (RESUME: a function, a lambda, a
  class or module body, a generator's first resume and each resume after a plain `yield`), and at a
  JUMP_BACKWARD: where a loop turns back (the loop's `for (;; BELLA_LOOK())`, which C++ runs after the
  body and at `continue`, never before the first turn or on the way out), and after a loop that a
  `break` CPython compiles backward has left (L2's `Break.looks`). Not where CPython has no look: an
  inlined comprehension's entry, a generator's making, a resume into `yield from`, by `throw()` or by
  `close()`; nor in the prelude (design item 2), which stands for CPython's C and for its importlib,
  whose looks a compiled program does not repeat, nor in a library module that stands for a C
  accelerator (pipeline/build.py, STAND_FOR_C).
"""
from __future__ import annotations

import math
import os
import struct
import re
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from pipeline.backend.sequence_end import sequence_end
from pipeline.l1.grammar import Unsupported
from pipeline.l2 import grammar as G
from pipeline.l1.constants import constant_key
from pipeline.l4 import control as C
from pipeline.l4.control import (
    _branch_on_order as _branch_on_order, _counted_range as _counted_range,
    _range_loads as _range_loads, is_in_on as is_in_on,
)
from pipeline.l4 import joins as J
from pipeline.l4 import operations as O
from pipeline.l4.operations import Arg, H
from pipeline.l4.joins import check_layout_on as check_layout_on, seq_end_on as seq_end_on
from pipeline.l4 import grammar as _C
from pipeline.l4 import layout as L
from pipeline.l4.layout import _truths as _truths, truths_on as truths_on
from pipeline.l4 import printer as _printer

# The last three are macros in a unit. BELLA_LEAN is the command line's, and only a lean build's units have it
# (pipeline/build.py, LEAN_DEFINE): header_macros() asks the compiler with no define and never lists it, so without its
# entry here a local of that name would be the program's in an exact build and the preprocessor's in a lean one, unless
# the header undefines it first, which the emitter does not count on. BELLA_LOOK and BELLA_IS_LEAN are the header's, and
# header_macros() lists them wherever a compiler is found; they are here so that the text is the same where none is.
_KEYWORDS = frozenset("""alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t char16_t
char32_t class compl concept const consteval constexpr constinit const_cast continue co_await co_return co_yield
decltype default delete do double dynamic_cast else enum explicit export extern false float for friend goto if inline
int long mutable namespace new noexcept not not_eq nullptr operator or or_eq private protected public register
reinterpret_cast requires return short signed sizeof static static_assert static_cast struct switch template this
thread_local throw true try typedef typeid typename union unsigned using virtual void volatile wchar_t while xor xor_eq
final override import module contract_assert main std rt Obj Ref Args fn args frame stack_values ns M ret init_constants module_body
GLOBALS again handed made keep recorded step constants_made
BELLA_LEAN BELLA_LOOK BELLA_IS_LEAN
""".split())
# Every name the emitter makes matches this (review 2026-11-03, A9-20); a Python name that matches
# it, or that C++ reserves, is escaped.
# The typed bodies' (pipeline/l4/lower.py): tvN, tvbN, tvaN, ctr_* and the guards' site_, fn_, held_, init_ and list_ (a region's
# CALL_LIST_APPEND; review A60). A counted loop's (Emitter.counted_range): rngN_on, rngN_at, rngN_step, rngN_left. A truth
# held as a machine bool (Emitter.cn): truthN (review A80: a program's own local may well be called c2).
_COMPILER_NAME = re.compile(r"^(t\d+|e\d+|h\d+|u\d+|gen1|cur1|fin\d+|ended\d+|raised\d+|after\d+|broke\d+|taken\d+|K_\d+|S_\w*|code_\w*|f_\w*|py\w*"
                            r"|tv\d+|tvb\d+|tva\d+|tvp\d+|ctr_\w*|(?:site|fn|held|init|list)_tvb?\d+|hold_tvb?\d+_(?:f|\d+)|closure\d+"
                            r"|rng\d+_(?:on|at|step|left)|truth\d+)$")


def typed_paths() -> bool:
    """Whether a build writes typed paths (typed bodies, the direct calls between them, loop regions). `BELLA_TYPED=off`
    builds a program boxed, as at phase 1's close: the gate's clause (iii) times the rows that way, and a typed path's
    difference is told from an older one by building both (review A59, RL-1211). Internal, with no command-line option; a
    value that is neither stops, as a fidelity that is neither does."""
    value = os.environ.get("BELLA_TYPED") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_TYPED is {value!r}: it is on or off")
    return value == "on"


def views_on() -> bool:
    """Whether a build marks the loads that take no reference (the pass `views`). `BELLA_VIEWS=off` builds every load
    counted, as before the pass: a program built both ways prints the same, which is one of the pass's checks, and a
    difference a view makes is found by building both. Internal, as BELLA_TYPED is."""
    value = os.environ.get("BELLA_VIEWS") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_VIEWS is {value!r}: it is on or off")
    return value == "on"


def bound_on() -> bool:
    """BELLA_BOUND=off keeps the bound test at every general body's fast local load."""
    value = os.environ.get("BELLA_BOUND") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_BOUND is {value!r}: it is on or off")
    return value == "on"


def counted_on() -> bool:
    """Whether a build counts a `for` over `range(...)` where it stands (Emitter.counted_range). `BELLA_COUNTED=off` writes
    every such loop as the call and the iterator alone, as before: a program built both ways prints the same, and a
    difference the counter makes is found by building both. Internal, as BELLA_VIEWS is."""
    value = os.environ.get("BELLA_COUNTED") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_COUNTED is {value!r}: it is on or off")
    return value == "on"


def entries_on() -> bool:
    """Whether a build writes a function's entry for the plain call: the binding in place where a call gives exactly the
    positional parameters of a function that has no other kind (`rt::bind_here`), and the frame whose returns are marked
    for a function with no try statement (`rt::MarkedFrameGuard`). `BELLA_ENTRIES=off` writes `rt::bind` and
    `rt::FrameGuard` there, as before: a program built both ways prints the same. Internal, as BELLA_VIEWS is."""
    value = os.environ.get("BELLA_ENTRIES") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_ENTRIES is {value!r}: it is on or off")
    return value == "on"


@cache
def header_macros() -> frozenset[str]:
    """The macros bella/runtime.hpp defines, its system headers' included (`ENOENT`, `errno`,
    `S_IFMT`): a Python name spelled like one would be replaced by the preprocessor, so the
    compiler says which they are. Without a compiler nothing will read the output."""
    include = Path(__file__).resolve().parents[2] / "runtime" / "include"
    cxx = os.environ.get("CXX", "g++")
    if shutil.which(cxx) is None:
        return frozenset()
    proc = subprocess.run([cxx, f"-std={os.environ.get('CXXSTD', 'c++26')}", f"-I{include}", "-dM", "-E", "-x", "c++", "-"],
                          input='#include "bella/runtime.hpp"\n', capture_output=True, text=True, check=True)
    return frozenset(line.split()[1].partition("(")[0] for line in proc.stdout.splitlines() if line.startswith("#define "))


def cpp_name(name: str) -> str:
    """A Python identifier as a C++ one: kept as written unless C++ reserves it (a keyword, a macro
    of the headers, a name with `__` or starting `_` and a capital) or it matches a name the
    emitter makes; then `py` followed by the name with `_` written `_1` and a non-ASCII character
    `_2` and six hex digits. The escape is injective and never makes `__`, and a kept name never
    starts with `py`."""
    if (name.isascii() and name not in _KEYWORDS and "__" not in name and not re.match(r"^_[A-Z]", name)
            and not _COMPILER_NAME.match(name) and name not in header_macros()):
        return name
    return "py" + "".join("_1" if c == "_" else c if c.isascii() else f"_2{ord(c):06x}" for c in name)


def c_bytes(b: bytes) -> str:
    """A C++ string literal holding these octets: three octal digits, so what follows cannot join them."""
    return '"' + "".join(chr(c) if 32 <= c < 127 and chr(c) not in '\\"?' else f"\\{c:03o}" for c in b) + '"'


def c_string(s: str) -> str:
    """A C++ string literal holding s as UTF-8."""
    out = []
    for b in s.encode("utf-8", "surrogatepass"):
        c = chr(b)
        if c == "\\":
            out.append("\\\\")
        elif c == '"':
            out.append('\\"')
        elif 32 <= b < 127 and c != "?":
            out.append(c)
        else:
            out.append(f"\\{b:03o}")
    return '"' + "".join(out) + '"'


@dataclass
class _LoopNames:
    ended: str | None
    broke: str = ""


@dataclass
class _Function:
    code: G.Code
    cname: str
    entry: str
    lines: list[str] = field(default_factory=list)
    first: C.Incoming | None = None             # checked counter ABI from the enclosing call


class Emitter:
    def __init__(self, module: G.Module, namespace: str, filename: str, prelude: bool = False, looks: bool = True,
                 state: frozenset[str] = frozenset(), unseen: bool = False, refuse: tuple[tuple[str, str], ...] = ()) -> None:
        self.module = module
        # the functions the closure's lock lists as unsupported (`unsupported_functions`): called, each stops by name with its
        # words (decision S-4; the eval legs' _check_entry), by qualname
        self.refuse = dict(refuse)
        self.namespace = namespace
        self.filename = filename
        self.prelude = prelude                   # the prelude: C functions in CPython, no frames
        # a module of the standard library compiled from CPython's Python version where CPython runs a C module (decimal,
        # datetime): no frames either, and a warning its own text raises counts its frames as levels (rt::Code::quiet)
        self.unseen = unseen
        # A module's unit keeps its globals in cells (phase 2's B2, docs/l2.md decision 6): each name its code reads, binds or
        # deletes as a global has a slot in the unit's layout, GLOBALS, in the order the emitter first names it. A staged
        # text's unit runs against whatever dict it is given, and reads it as a dict.
        self.cells = not namespace.startswith("bella::staged")
        self.globals: dict[str, int] = {}
        # The prelude's units only: the names its classes declare as slots. A built-in type's C function reads a field of
        # its struct, which has no name (RL-507): an attribute of one of these names is that field where the object's type
        # keeps one, with no lookup and no hook of any class, and the attribute it ever was on any other object
        # (rt::state_get, state_set, state_del).
        self.state = state
        self.looks = looks and not prelude       # BELLA_LOOK where CPython's eval loop looks; not in what stands for its C
        self.consts: dict[tuple[object, ...], str] = {}
        self.const_init: list[str] = []
        self.names: dict[str, str] = {}
        self.functions: list[_Function] = []
        self.parent_kind: dict[int, str] = {}       # a code's enclosing code's kind (CO_METHOD: defined in a class body)
        self.parent_code: dict[int, G.Code] = {}    # and the enclosing code itself
        self.nested: dict[int, bool] = {}           # CO_NESTED: an enclosing code is a function's (a generic's parameter scope too)
        self.by_code: dict[int, _Function] = {}
        self.used: set[str] = set()
        self.plan: L.Layout
        self.frames: dict[int, tuple[str, ...]] = {}
        self.joins: J.Joins
        self.layouts: dict[int, L.Layout]
        self.control: C.Plan
        self.counters: dict[L.Path, int] = {}

    # ---- names and constants --------------------------------------------------------------

    def unique(self, base: str) -> str:
        name, i = base, 1
        while name in self.used or name in header_macros():   # S_IFMT is a macro of <sys/stat.h>
            i += 1
            name = f"{base}_{i}"
        self.used.add(name)
        return name

    def name(self, text: str) -> str:
        """An interned name (S_x), for attribute and global access."""
        if text not in self.names:
            dunder = len(text) > 4 and text.startswith("__") and text.endswith("__")
            self.names[text] = self.unique("S_" + ("dunder_" if dunder else "") + _ident(text))
        return self.names[text]

    def cell(self, text: str) -> str:
        """A global's place in the unit's layout, and its name: the arguments of the runtime's ways through its cell."""
        if text not in self.globals:
            self.globals[text] = len(self.globals)
        return f"GLOBALS, {self.globals[text]}, {self.name(text)}"

    def const(self, value: object) -> str:
        """A constant as a C++ expression of type Obj."""
        if value is None:
            return "rt::None()"
        if value is True or value is False:
            return f"rt::boolean({'true' if value else 'false'})"
        if value is Ellipsis:
            return "Obj::of(rt::ELLIPSIS)"
        if type(value) is int:
            if -(1 << 62) <= value < (1 << 62):
                return f"Obj::small({value}{'LL' if abs(value) > 2**31 else ''})"
            # a literal CPython reads is within 4300 decimal digits; a hex one need not be
            text = str(value) if value.bit_length() < 14000 else hex(value)
            return self.lazy(("int", value), f'rt::big_int_constant("{text}")')
        if type(value) is str:
            # a NUL inside: the literal's length given, or the string would end there
            text = (f"std::string_view({c_string(value)}, {len(value.encode('utf-8', 'surrogatepass'))})" if "\0" in value
                    else c_string(value))
            return self.lazy(("str", value), f"Obj::of(rt::intern({text}))" if value.isascii() or
                             not any(0xD800 <= ord(c) <= 0xDFFF for c in value)
                             else f"rt::str_constant_cps({{{', '.join(f'char32_t{{{ord(c):#x}}}' for c in value)}}})")
        if type(value) is bytes:
            return self.lazy(("bytes", value), f"rt::bytes_constant({c_bytes(value)}, {len(value)})")
        if type(value) is float:
            # a hexadecimal literal is the value's exact bits; an infinity or a NaN (a folded one: its sign is the
            # compiler's) is written as its bits. The key tells 0.0 from -0.0 and keeps each NaN its own
            return self.lazy(constant_key(value), f"rt::float_constant({_double(value)})")
        if type(value) is complex:
            parts = ", ".join(_double(part) for part in (value.real, value.imag))
            return self.lazy(constant_key(value), f"rt::complex_constant({parts})")
        if type(value) is tuple and all(C.supported_constant(v) for v in value):
            # a tuple of constants (a folded one): equal tuples of one module are one object, keyed as CPython keys them
            items = ", ".join(self.const(v) for v in value)
            return self.lazy(constant_key(value), f"rt::tuple_new({{{items}}}).release()")
        # refused where it is used, never when the module starts (P-1)
        kind = type(value).__name__
        return f"rt::unsupported_constant({c_string(f'a {kind} constant: {value!r}')})"

    def lazy(self, key: tuple[object, ...], init: str) -> str:
        """A constant made when the module first runs, never at static initialisation."""
        if key not in self.consts:
            name = f"K_{len(self.consts) + 1}"
            self.consts[key] = name
            self.const_init.append(f"    {name} = {init};")
        return self.consts[key]

    def tn(self, n: int) -> str:
        """A temporary's C++ variable: its L4 slot, its own number in a generator."""
        assert n not in self.plan.views, f"a view's temporary t{n} asked for as a variable in {self.code.qualname}"
        assert n not in self.plan.truths, f"a truth's temporary t{n} asked for as an object in {self.code.qualname}"
        return f"t{self.plan.slots[n]}"

    def cn(self, n: int) -> str:
        """A truth's C++ variable (`_truths`): a bool named by the temporary's slot, a name of the emitter's own."""
        assert n in self.plan.truths
        name = f"truth{self.plan.slots[n]}"
        assert _COMPILER_NAME.match(name), name
        return name

    def atom(self, a: G.Atom | None) -> str:
        if a is None:
            return "Obj{}"
        if isinstance(a, G.Temp):
            if a.n in self.plan.views:                # a view: the local itself, which holds the object for the whole span
                return f"{self.vars[self.plan.views[a.n]]}.get()"
            return f"{self.tn(a.n)}.get()"
        return self.const(a.value)

    # ---- code objects --------------------------------------------------------------------------

    def collect(self, code: G.Code, parent: G.Code | None = None) -> None:
        cname = self.unique("code_" + _ident(code.qualname))
        entry = self.unique("f_" + _ident(code.qualname)) if code.kind != "module" else "module_body"
        fn = _Function(code, cname, entry)
        self.functions.append(fn)
        self.by_code[id(code)] = fn
        self.parent_kind[id(code)] = parent.kind if parent is not None else ""
        if parent is not None:
            self.parent_code[id(code)] = parent
        self.nested[id(code)] = parent is not None and (self.nested.get(id(parent), False) or parent.kind not in ("module", "classbody"))
        for c in _nested_codes(code.body):
            self.collect(c, code)

    def prepare(self) -> J.Inputs:
        self.collect(self.module.code)
        symbols = {k: J.Symbol(fn.code, fn.cname, fn.entry) for k, fn in self.by_code.items()}
        enabled = seq_end_on() and not self.unseen
        eligible = frozenset(k for k, fn in self.by_code.items() if enabled and self._shown(fn.code))
        return J.prepare(self.module, symbols, self.namespace, not (self.prelude or self.unseen) and typed_paths(),
                         frozenset(self.refuse), self.looks, views_on(), entries_on(), cpp_name,
                         lambda q: self.unique("f_" + _ident(q) + "_body"), eligible, sequence_end,
                         lambda q: self.unique("f_seq_end_" + _ident(q)))

    def emit(self) -> str:
        inputs = self.prepare()
        self.layouts = inputs.layouts
        self.eligible = inputs.eligible
        self.certificates = {k: cert for k, (_, cert) in inputs.ends.items()}
        self.joins = J.joins(inputs)
        if check_layout_on():
            from validation.joins import InvalidJoin, check
            try:
                check(inputs, self.joins)
            except InvalidJoin:
                raise
            except Exception as exc:
                raise RuntimeError(f"L4 joins checker failed for {self.filename}") from exc
        bodies = [self.function(fn) for fn in self.functions]
        out = [f"// {self.filename}, compiled by Bella (L2 -> C++26). Generated: do not edit.",
               '#include "bella/runtime.hpp"', "", f"namespace {self.namespace} {{",
               "namespace rt = ::bella;", "using rt::Obj;", "using rt::Ref;", "",
               "static bool constants_made = false;      // made once, by the module's first run"]
        named = sorted(self.names.items(), key=lambda kv: kv[1])
        for _, ident in named:                # made by the module's first run, before its constants (D1)
            out.append(f"static const rt::Str* {ident} = nullptr;")
        if self.consts:
            out.append("static Obj " + ", ".join(sorted(self.consts.values(), key=lambda k: int(k[2:]))) + ";")
        if self.cells:
            out.append("static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)")
        out.append("")
        for fn in self.functions:
            entry = self.joins.entries.get(id(fn.code))
            if entry and entry.end:
                out.append(f"static Ref {entry.end.name}(rt::PyFunction*, rt::Args, rt::SeqEnd*);")
            out.append(self.code_record(fn))
        out.append("")
        for fn in self.functions:
            if _direct(fn.code):
                out.append(f"static Ref {fn.entry}({_direct_parameters(fn)});")
            elif fn.code.kind != "module":
                out.append(f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args);")
            entry = self.joins.entries.get(id(fn.code))
            if entry and (direct := entry.body):
                params = "".join(f", Obj tva{k}" for k in range(len(entry.params)))
                out.append(f"static rt::Owned {direct}(rt::PyFunction* fn{params});")
        out.append("")
        out.append("static void init_constants() {")
        out.append("    if (constants_made) return;")
        out.append("    constants_made = true;")
        out += [f"    {ident} = rt::intern({c_string(text)});" for text, ident in named]
        out += self.const_init
        if self.cells:
            out.append("    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{" + ", ".join(self.name(t) for t in self.globals) + "});")
        out.append("}")
        out.append("")
        for body in bodies:
            out += body
            out.append("")
        out.append(f"}}  // namespace {self.namespace}")
        return "\n".join(out) + "\n"

    def code_record(self, fn: _Function) -> str:
        """The code object's names and counts (dialect specification E-02 as narrowed in v0.14): co_varnames in CPython's order
        (the parameters, then the other locals as they are first bound; the compiler's own temporaries left out), co_cellvars,
        co_freevars, and co_flags from the kind of code."""
        c = fn.code
        positional = [p for p in c.params if p.kind in ("positional-only", "positional-or-keyword")]
        posonly = sum(1 for p in c.params if p.kind == "positional-only")
        kwonly = [p for p in c.params if p.kind == "keyword-only"]
        varargs = any(p.kind == "*args" for p in c.params)
        varkw = any(p.kind == "**kwargs" for p in c.params)
        params = self.param_order(c)
        public = {p.name: p.public or p.name for p in params}
        meta = dict(c.meta)
        hidden = meta.get("hidden")
        hidden_names: frozenset[str] = hidden if isinstance(hidden, frozenset) else frozenset()
        co_varnames = meta.get("co_varnames")
        locals_: tuple[str, ...] = co_varnames if isinstance(co_varnames, tuple) else c.varnames
        names = [public[p.name] for p in params] + [n for n in locals_ if n not in public and n not in hidden_names]
        co_cellvars = meta.get("co_cellvars")
        cellvars = [n for n in (co_cellvars if isinstance(co_cellvars, tuple) else c.cellvars) if n not in hidden_names]
        freevars = [n for n in c.freevars if n not in hidden_names]
        doc = "nullptr" if c.docstring is None else c_string(c.docstring)
        flags = 0
        if c.kind not in ("module", "classbody"):
            flags |= 0x1 | 0x2                                         # CO_OPTIMIZED, CO_NEWLOCALS
        flags |= (0x4 if varargs else 0) | (0x8 if varkw else 0)      # CO_VARARGS, CO_VARKEYWORDS
        if self.nested.get(id(c), False):
            flags |= 0x10                                              # CO_NESTED: some enclosing code is a function's
        # compute_code_flags: ff_features & PyCF_MASK, of which future.c sets two (the other features are mandatory now)
        if "annotations" in self.module.future:
            flags |= 0x1000000                                         # CO_FUTURE_ANNOTATIONS
        if "barry_as_FLUFL" in self.module.future:
            flags |= 0x400000                                          # CO_FUTURE_BARRY_AS_BDFL (G16 #1)
        flags |= {"generator": 0x20, "coroutine": 0x80, "async generator": 0x200}.get(c.kind, 0)
        if c.docstring is not None:
            flags |= 0x4000000                                         # CO_HAS_DOCSTRING
        if self.parent_kind.get(id(c)) == "classbody" and c.kind not in ("module", "classbody"):
            flags |= 0x8000000                                         # CO_METHOD
        # a frame CPython does not have (the prelude's C functions, an inlined comprehension)
        # never enters a traceback (RL-223, RL-224); a function of CPython's import system in the bootstrap preludes has
        # CPython's frame, its file CPython's (Question 43, C-8-22)
        frame_file = str(dict(c.meta).get("frame_file", "") or "")
        shown = "true" if self._shown(c) else "false"
        inlined = "true" if dict(c.meta).get("inlined", False) and not (self.prelude or self.unseen) else "false"   # the prelude stands for C, which has none
        quiet = ", true" if self.unseen else ""
        entry = self.joins.entries.get(id(c))
        if entry and entry.end:
            quiet = f", false, {entry.end.name}"
        def strings(ns: list[str]) -> str:
            return "{" + ", ".join(c_string(n) for n in ns) + "}"
        # where the frame keeps each of those names (what locals() reads): twice its place among the variables the frame guard
        # is given, which are the code's own in this order (see function()), and one more when the variable is a cell there;
        # -1 for a name with no variable (never bound). A cell of the frame need not be one of co_cellvars: a variable that
        # only an inlined comprehension reads or assigns is a cell here (the comprehension is a function of its own) and a
        # fast local in CPython (PEP 709).
        frame_locals = self.frames[id(c)]
        frame_cells = {*c.cellvars, *c.freevars}
        internal = {public[p.name]: p.name for p in params}
        named = [*names, *(n for n in cellvars if n not in names), *freevars]
        slots = [2 * frame_locals.index(m) + (m in frame_cells) if (m := internal.get(n, n)) in frame_locals else -1 for n in named]
        return (f"static const rt::Code {fn.cname}{{{c_string(c.name)}, {c_string(c.qualname)}, {c_string(frame_file or self.filename)}, "
                f"{c.first_line}, {len(positional)}, {posonly}, {len(kwonly)}, {str(varargs).lower()}, "
                f"{str(varkw).lower()}, {strings(names)}, {doc}, {shown}, {strings(cellvars)}, {strings(freevars)}, {flags}, {inlined}, "
                f"{{{', '.join(map(str, slots))}}}{quiet}}};")

    @staticmethod
    def param_order(c: G.Code) -> list[G.Param]:
        """co_varnames' order: positional, keyword-only, *args, **kwargs."""
        order = ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
        return sorted(c.params, key=lambda p: order.index(p.kind))

    def _shown(self, c: G.Code) -> bool:
        """A frame CPython has: not the prelude's C functions nor an inlined comprehension, which never enter a traceback
        (RL-223, RL-224), but a function of CPython's import system in the bootstrap preludes, whose frame and file are
        CPython's (Question 43, C-8-22)."""
        if str(dict(c.meta).get("frame_file", "") or ""):
            return True
        return not (self.prelude or self.unseen or dict(c.meta).get("inlined", False))

    def binding(self, c: G.Code) -> str:
        """The runtime's function that binds a call's arguments at the entry of `c`: `rt::bind_here` (the plain call's
        binding in place, `rt::bind` for any other call) for a function or lambda CPython runs in a frame of its own whose
        parameters are all positional (positional-only or positional-or-keyword), else `rt::bind`."""
        plain = (entries_on() and c.kind in ("function", "lambda") and self._shown(c) and len(c.params) <= 64
                 and all(p.kind in ("positional-only", "positional-or-keyword") for p in c.params))
        return "rt::bind_here" if plain else "rt::bind"

    def _segment(self, call: str) -> str:
        """A Python frame's first statement: below its stack's segment mark it runs again on a new segment (segmented stacks,
        Question 70: A; runtime.hpp's stack_short). A prelude's frame stands for C and is bounded by the native stack."""
        return f"    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment({call});"

    def function(self, fn: _Function) -> list[str]:
        c = fn.code
        self.code = c
        self.out: list[str] = []
        self.counter = 0
        self.brokes = 0                          # the flags of a break that looks: their own numbers, the others keep theirs
        # PEP 709: an inlined comprehension runs in its enclosing frame, so its lines are that frame's (a warning's stacklevel, a
        # traceback through the enclosing call); its own record is not on the frame chain (review G15 #2)
        self.inlined = bool(dict(c.meta).get("inlined", False)) and not (self.prelude or self.unseen)
        fragments = self.joins.fragments.get(id(c), ())
        entry = self.joins.entries.get(id(c))
        params = list(entry.params) if entry else [p.name for p in self.param_order(c)]
        self.plan = self.layouts[id(c)]
        # A free name in a comprehension can be local to its enclosing frame.
        frame = c
        while dict(frame.meta).get("inlined", False) and id(frame) in self.parent_code:
            frame = self.parent_code[id(frame)]
        self.context = O.Context(c, self.plan, frame, self.cells, self.inlined, is_in_on(), self.state, entry)
        self.operations = O.operations(self.context)
        if check_layout_on():
            from validation.operations import InvalidOperation, check
            try:
                check(self.context, self.operations)
            except InvalidOperation:
                raise
            except Exception as exc:
                raise RuntimeError(f"L4 operations checker failed for {c.qualname}") from exc
        inputs = C.Inputs(self.context, self.operations, fragments, self.looks, counted_on(), entry, self._shown(c),
                          entries_on(), fn.first, id(c) in self.eligible, self.certificates.get(id(c)))
        self.control = C.control(inputs)
        if check_layout_on():
            from validation import control as validator
            try:
                validator.check(inputs, self.control)
            except validator.InvalidControl:
                raise
            except Exception as exc:
                raise RuntimeError(f"L4 control checker failed for {c.qualname}") from exc
        self.native = self.control.native
        self.machine = self.control.machine
        self.copies: tuple[bool, ...] = ()
        self.flags: dict[L.Path, str] = {}
        self.caught: dict[L.Path, str] = {}
        self.loop_names: dict[L.Path, _LoopNames] = {}
        self.counters = {fn.first.words.producer: 0} if fn.first else {}
        frame_locals = self.frames[id(c)] = self.plan.frame
        self.vars = fragments[0].locals if fragments else {n: cpp_name(n) for n in frame_locals}
        if c.kind == "module":
            head = f"rt::Ref {fn.entry}(rt::Module* m) {{"
            # a module whose body failed runs again in a new module object (spec section 8): the
            # module pointer is the body's argument, and each function's is the one it was made in
            self.out += [f"// the module body of {self.filename}", head, "    rt::Module* M = m;", "    init_constants();",
                         "    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)",
                         *(["    rt::module_cells(m, GLOBALS);"] if self.cells else []),
                         "    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);"]
        elif c.kind == "classbody":
            # __build_class__ calls the body with the class namespace (runtime/prelude/build_class.py)
            self.out += [f"// the body of class {c.qualname}  ({self.filename}:{c.first_line})",
                         f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{",
                         *([self._segment(f"{fn.entry}, fn, args")] if self._shown(c) else []),
                         "    [[maybe_unused]] rt::Module* M = fn->module;", "    Obj ns = args.pos(0);"]
        elif self.machine:
            return self.generator(fn, self.machine)
        elif _direct(c):
            # PEP 709: an inlined comprehension runs where it stands, so its code is called directly (CallInlined): the module
            # it runs in, the iterator handed over and the cells of its closure; no function object (D12's B)
            self.out += [f"// {c.kind} {c.qualname}  ({self.filename}:{c.first_line}): an inlined comprehension, called directly",
                         f"static Ref {fn.entry}({_direct_parameters(fn)}) {{",
                         *([f"    throw rt::NotImplemented({c_string(self.refuse[c.qualname])});"] if c.qualname in self.refuse else [])]
        elif entry and entry.body:
            # a function a typed body's call may enter directly (phase 2, docs/typed-slice.md): its entry binds the arguments
            # as every call's does, then its body runs, which the direct call enters with the arguments as its parameters
            body = entry.body
            handed = "".join(f", {self.vars[n]}.release()" for n in params)
            self.out += [f"// {c.kind} {c.qualname}  ({self.filename}:{c.first_line})",
                         f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{",
                         *([self._segment(f"{fn.entry}, fn, args")] if self._shown(c) else []),
                         *(f"    Ref {self.vars[n]};" for n in params),
                         f"    {entry.binding}(fn, args, {{{', '.join('&' + self.vars[n] for n in params)}}});",
                         f"    return Ref::steal({body}(fn{handed}).release());", "}",
                         f"// the body of {c.qualname}: from its entry, or entered directly by a typed body's call; its parameters'",
                         "// references are handed to it, and it lets them go as the function's frame does",
                         f"static rt::Owned {body}(rt::PyFunction* fn{''.join(f', Obj tva{k}' for k in range(len(params)))}) {{",
                         *(f"    rt::Param tvp{k}{{tva{k}}}; Ref& {self.vars[n]} = tvp{k}.ref();" for k, n in enumerate(params)),
                         *([f"    if (rt::stack_short()) [[unlikely]] {{ auto again = [&] {{ return {body}(fn{handed}); }}; "
                            f"return rt::on_new_segment_with(again); }}"] if self._shown(c) else []),
                         "    [[maybe_unused]] rt::Module* M = fn->module;"]
        else:
            # One body, two ways in. At a stack switch enter again by the ordinary entry, leaving
            # the output on the caller's segment untouched. A direct subscript never has an output.
            self.out += [f"// {c.kind} {c.qualname}  ({self.filename}:{c.first_line})",
                         f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{"]
            if entry and entry.end:
                self.out += [f"    return {entry.end.name}(fn, args, nullptr);", "}",
                             f"static Ref {entry.end.name}(rt::PyFunction* fn, rt::Args args, rt::SeqEnd* pyEnd) {{"]
            self.out += [*([self._segment(f"{fn.entry}, fn, args")] if self._shown(c) else []),
                         *([f"    throw rt::NotImplemented({c_string(self.refuse[c.qualname])});"] if c.qualname in self.refuse else []),
                         "    [[maybe_unused]] rt::Module* M = fn->module;"]
        split = entry and entry.body
        for n in frame_locals:
            if not (split and n in params):      # the body's parameters
                self.out.append(f"    Ref {self.vars[n]};")
        if _direct(c):
            self.out.append(f"    {self.vars[params[0]]} = std::move(handed);     // its one parameter, as a call's binding takes it")
        elif split:
            pass                                 # bound by the entry, or given by a direct call
        elif c.kind not in ("classbody", "module"):
            # initialize_locals, before the frame runs: an argument list that does not fit is the caller's TypeError, with
            # no entry for this function in its traceback and nothing of the call kept by one (RL-482)
            self.out.append(f"    {entry.binding if entry else self.binding(c)}(fn, args, {{{', '.join('&' + self.vars[n] for n in params)}}});")
        guard = ", ".join(["", *(self.vars[n] for n in frame_locals)])
        stack = self.plan.stack
        # a function with no try or with statement (one with a typed body has none): the emitter writes its every normal exit
        # and marks it (MarkedFrameGuard, runtime.hpp: no std::uncaught_exceptions at entry and exit); the frontend's stack
        # values have a guard of their own that asks, so a function with any keeps FrameGuard
        assert self.native
        self.out.append(f"    rt::{'MarkedFrameGuard' if self.native.marked else 'FrameGuard'} frame({fn.cname}, M{guard});")
        if c.kind == "classbody":
            self.out.append("    frame.ns = ns;                             // what locals() is in a class body")
        # the frontend's variables for what CPython keeps on its stack, and a list, set or dict
        # comprehension helper's iterator (PEP 709 inlines those; a generator's is a real frame's
        # argument): dropped newest first when an exception leaves, before the frame is recorded,
        # as eval2's unwind_synthetic does (review log RL-186)
        if stack:
            self.out.append(f"    rt::StackValues stack_values({', '.join(self.vars[n] for n in stack)});")
        if c.kind == "classbody":
            for n in c.cellvars:
                self.out.append(f"    {self.vars[n]} = rt::make_cell();")
            for i, n in enumerate(c.freevars):
                self.out.append(f"    {self.vars[n]} = fn->closure[{i}];")
        elif c.kind != "module":
            for i, n in enumerate(c.freevars):
                self.out.append(f"    {self.vars[n]} = Ref::share(closure{i});" if _direct(c) else f"    {self.vars[n]} = fn->closure[{i}];")
            for n in c.cellvars:
                if n in params:
                    self.out.append(f"    {self.vars[n]} = rt::make_cell({self.vars[n]}.get());")
                else:
                    self.out.append(f"    {self.vars[n]} = rt::make_cell();")
            if c.kind in ("coroutine", "async generator"):
                self.out.append(f"    throw rt::NotImplemented({c_string(f'running the {c.kind} {c.qualname} (step 3b: generators)')});")
                self.out.append("}")
                return self.out
        if self.native.pending:
            self.out.append("    Ref ret;                                   // a return's value while finally blocks run")
        if self.control.entry_look:
            self.add(1, "BELLA_LOOK();")
        if self.control.splices and self.control.splices[0].after is None:
            self.typed_region(c.body, fragments[0])
        else:
            self.region(c.body, 1, fragments)
        self.events(self.native.fall, 1)
        self.out.append("}")
        return self.out

    # ---- generators: the state machine (design section 10.3; docs/emitter.md) --------------------------

    def generator(self, fn: _Function, m: C.Machine) -> list[str]:
        c = fn.code
        self.integer_names: dict[tuple[str, C.Site], str] = {}
        self.region(c.body, 4)
        self.events(self.native.fall, 4)
        body, self.out = self.out, []
        slots = {key: i for i, key in enumerate(m.fields)}
        guard = ", ".join(["", *(self.vars[n] for n in self.plan.frame)])
        self.add(0, f"// generator {c.qualname}  ({self.filename}:{c.first_line}): one resume")
        self.add(0, f"static Ref {fn.entry}_resume(rt::Generator* gen1) {{")
        if m.resume[0].kind == "segment":
            self.out.append(self._segment(f"{fn.entry}_resume, gen1"))
        self.add(1, "[[maybe_unused]] rt::Module* M = gen1->module;")
        for key, i in slots.items():
            self.add(1, f"Ref& {self.place(key)} = gen1->slots[{i}];")
        for i, flag in enumerate(m.integers):
            self.add(1, f"int& {self.integer_names[flag]} = gen1->ints[{i}];")
        self.add(1, "[[maybe_unused]] int& cur1 = gen1->handler;")
        self.add(1, f"rt::FrameGuard frame({fn.cname}, M{guard});")
        self.events(m.resume, 1)
        self.events(m.start.send, 3)
        self.out.extend(body)
        self.add(3, "}")
        self.add(3, "__builtin_unreachable();")
        self.add(2, "} catch (rt::PyError& e1) {")
        self.events(m.arrived, 3)
        if len(m.rows) > 1:
            self.add(3, "switch (cur1) {")
            for k, row in enumerate(m.rows[1:], 1):
                self.add(3, f"case {k}:")
                self.redispatch(row, 4)
            self.add(3, "default:")
            self.add(4, "break;")
            self.add(3, "}")
        self.redispatch(m.rows[0], 3)
        self.out.extend(["        }", "    }", "}",
                         f"// the generator function {c.qualname}: its call makes the generator",
                         f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{",
                         "    [[maybe_unused]] rt::Module* M = fn->module;"])
        for event in m.factory:
            match event.kind:
                case "make":
                    self.add(1, f"Ref made = rt::make_generator(fn, {fn.cname}, {fn.entry}_resume, {len(slots)}, {len(m.integers)}, {len(m.rows)});")
                    self.add(1, "auto* gen1 = static_cast<rt::Generator*>(made.get().object());")
                case "aliases":
                    for name in event.drops:
                        self.add(1, f"Ref& {self.place(name)} = gen1->slots[{slots[name]}];")
                case "arguments":
                    params = ", ".join("&" + self.place(n) for n in event.drops)
                    self.add(1, f"rt::bind(fn, args, {{{params}}});   // before the frame, as for a function (RL-482)")
                case "frame":
                    self.add(1, f"rt::FrameGuard frame({fn.cname}, M);")
                case "closure":
                    self.add(1, f"{self.place(event.path[0])} = fn->closure[{event.reason}];")
                case "wrap" | "cell":
                    var = self.place(event.path[0])
                    value = f"{var}.get()" if event.kind == "wrap" else ""
                    self.add(1, f"{var} = rt::make_cell({value});")
                case "made":
                    self.add(1, "return made;")
                case _:
                    raise AssertionError(event.kind)
        self.add(0, "}")
        return self.out

    def place(self, key: str | int | None) -> str:
        if key is None:
            return "ret"
        return f"t{key}" if isinstance(key, int) else self.vars[key]

    def clear_slots(self, names: L.Drops, indent: int) -> list[str]:
        return ["    " * indent + self.place(key) + (" = rt::none_ref();" if isinstance(key, str) else " = Ref{};")
                for key in names]

    def redispatch(self, row: C.Row, indent: int) -> None:
        self.out.extend(self.clear_slots(row.finals, indent))
        if row.flags:
            returning = " || ".join(f"{self.integer_names['fin', site]} == {C.RETURN}" for site in row.flags)
            self.add(indent, f"if ({returning}) ret = Ref{{}};")
        self.out.extend(self.clear_slots((*row.loops, *row.clears), indent))
        self.events(row.transfer, indent)

    def suspend(self, r: C.Point, s: G.Let | G.Do, indent: int) -> None:
        if r.delegate:
            self.events(r.delegate.install, indent, source=s)
        self.events(r.suspend, indent, source=s)
        self.add(indent, f"case {r.label.pc}:;")
        self.events(r.send, indent)

    def flat_try(self, t: C.Protected, flat: C.Flat, s: G.Try, p: L.Path, indent: int) -> None:
        site = p, self.copies
        if t.normal:
            flag = self.flags[p] = self.integer_names["fin", site] = self.aux("fin")
            end = self.aux("after")
            self.add(indent, f"{flag} = 0;")
        if t.catch:
            after = self.aux("after")
        self.events(flat.begin, indent)
        self.add(indent, "{")
        self.region(s.body, indent + 1)
        self.add(indent, "}")
        self.events(flat.success, indent)
        if t.otherwise == "success":
            self.add(indent, "{")
            self.region(s.orelse, indent + 1)
            self.add(indent, "}")
        if t.catch:
            self.add(indent, f"goto {after};")
            self.events(t.catch, indent)
            self.caught[p] = f"(*gen1->errors[{t.catch[0].reason}])"
            self.flat_chain(t, s, 0, indent)
            self.events(flat.handled, indent)
            self.add(indent, f"goto {after};")
            self.events(flat.failed, indent)
            self.add(indent, f"{after}:;")
        if t.normal:
            assert t.exceptional
            self.add(indent, f"{flag}_end:;")
            self.events(flat.normal, indent)
            self.add(indent, "{")
            self.copies = t.normal[1]
            self.region(s.finalbody, indent + 1)
            self.add(indent, "}")
            for reason, route in t.dispatch:
                self.add(indent, f"if ({flag} == {reason}) {{")
                self.events(route, indent + 1)
                self.add(indent, "}")
            self.add(indent, f"goto {end};")
            self.events(t.final, indent)
            self.add(indent, "{")
            self.copies = t.exceptional[1]
            self.region(s.finalbody, indent + 1)
            self.copies = site[1]
            self.add(indent, "}")
            self.events(t.rethrow, indent)
            self.events(flat.failed_final, indent)
            self.add(indent, f"{end}:;")

    def flat_chain(self, t: C.Protected, s: G.Try, i: int, indent: int) -> None:
        if i == len(t.handlers):
            self.events(t.unmatched, indent)
            return
        h = t.handlers[i]
        clause = s.handlers[int(h.path[-1])]
        self.add(indent, "{")
        self.block(clause.match, indent + 1)
        exc = f"gen1->errors[{t.catch[0].reason}]->exc"
        match = h.match[0]
        test = "true" if match.kind == "bare" else f"rt::exception_matches({exc}.get(), t{match.drops[0]}.get())"
        self.add(indent + 1, f"if ({test}) {{")
        self.events(h.match[1:], indent + 2)
        self.events(h.bind, indent + 2)
        self.add(indent + 2, "{")
        self.region(clause.body, indent + 3)
        self.add(indent + 2, "}")
        if h.failure:
            done = self.aux("after")
            self.events(h.normal, indent + 2, done=done)
            self.events(h.failure, indent + 2)
            self.add(indent + 2, f"{done}:;")
        self.add(indent + 1, "} else {")
        self.events(h.match[1:], indent + 2)
        self.flat_chain(t, s, i + 1, indent + 2)
        self.add(indent + 1, "}")
        self.add(indent, "}")

    # ---- statements ------------------------------------------------------------------------------

    def add(self, indent: int, text: str) -> None:
        self.out.append("    " * indent + text)

    def region(self, body: L.Body, indent: int, fragments: tuple[J.Fragment, ...] = ()) -> None:
        if body and self.control.blocks[self.plan.index[id(body)]].owns:
            scope = self.plan.scope(body)
            self.bools(body, indent)
            if scope.refs and not scope.persistent:
                self.add(indent, "Ref " + ", ".join(f"t{s}" for s in scope.refs) + ";")
        self.block(body, indent, fragments)

    # ---- typed bodies (phase 2, the integer-loop slice; docs/typed-slice.md) ----

    def fragment(self, f: J.Fragment) -> list[str]:
        names: dict[str, _C.CExpr] = {}
        for kind, text in f.pool:
            if kind == "@g":
                names[kind + text] = _C.CInt(self.globals.setdefault(text, len(self.globals)))
            else:
                names[kind + text] = _C.CName(self.const(text) if kind == "@k" else self.name(text))
        return _printer.stmts(J.resolve(f.tree, names), 1)

    def bools(self, body: tuple[G.Stmt, ...], indent: int) -> None:
        """A region's truths (`_truths`), declared where its temporaries are: machine bools, each assigned before it is read."""
        names = self.plan.scope(body).bools
        if names:
            self.add(indent, "bool " + ", ".join(f"truth{s}" for s in names) + ";")

    def typed_region(self, body: tuple[G.Stmt, ...], fragment: J.Fragment) -> None:
        """The function's body with a typed body: the typed body (which returns), then the boxed body, labelled where a guard of
        the typed body resumes it. A goto may cross no declaration, so the boxed body's temporaries are declared before the
        typed body where a guard resumes inside the boxed body (a loop's), and after the entry's label where none does: then a
        typed return lets go of no empty temporary (each `Ref`'s destructor is a call in the boxed code)."""
        refs = self.plan.scope(body).refs
        self.bools(body, 1)                      # no initialiser: a goto may cross them
        declare = "Ref " + ", ".join(f"t{s}" for s in refs) + ";" if refs else None
        entry_only = self.plan.entry_only
        if declare and not entry_only:
            self.add(1, declare)
        self.out.extend(self.fragment(fragment))
        self.add(1, "// the boxed body: what runs when a guard of the typed body does not hold")
        self.block(body, 1, (fragment,), declare if declare and entry_only else "")

    def block(self, body: L.Body, indent: int, fragments: tuple[J.Fragment, ...] = (), declare: str = "") -> None:
        if not body:
            return
        path = self.plan.index[id(body)]
        block = self.control.blocks[path]
        starts: dict[int, list[str]] = {}
        ends: dict[int, str] = {}
        misses: dict[int, str] = {}
        if fragments:
            for splice, fragment in zip(self.control.splices, fragments, strict=True):
                if splice.after is not None:
                    starts[splice.at] = self.fragment(fragment)
                    ends[splice.after[0]] = splice.after[1]
                misses.update(splice.miss)
        for node in block.nodes:
            k = node if isinstance(node, int) else node.at
            if k in ends:
                self.add(0, f"{ends[k]}:;")
            if k in starts:
                self.out.extend(starts[k])
            if k in misses:
                self.add(0, f"{misses[k]}:;")
            if k == 0 and declare:
                self.add(indent, declare)
            s = body[k]
            site = (*path, k), self.copies
            if isinstance(s, G.Try):
                t = self.native.tries[site]
                if self.machine and site in self.machine.flat:
                    self.flat_try(t, self.machine.flat[site], s, site[0], indent)
                elif self.machine:
                    self.add(indent, "{")
                    self.protected(t, s, site[0], indent + 1)
                    self.add(indent, "}")
                else:
                    self.protected(t, s, site[0], indent)
            elif isinstance(s, (G.Return, G.Raise, G.Break, G.Continue, G.EndLoop)):
                self.events(self.native.jumps[site], indent, source=s)
            elif self.machine and site in self.machine.points:
                assert isinstance(s, (G.Let, G.Do))
                self.suspend(self.machine.points[site], s, indent)
            elif isinstance(node, int):
                self.stmt(s, indent, occurrence=(*path, k))
            elif isinstance(node, C.SlotExit):
                self.add(indent, self.boxed(self.operations.rows[*path, k]))
                self.add(indent, "if (pyEnd && pyEnd->error) [[unlikely]] {")
                if node.early.stack:
                    self.add(indent + 1, "stack_values.failing();")
                if node.early.fail_frame:
                    self.add(indent + 1, "frame.failing();")
                self.add(indent + 1, "return Ref{};")
                self.add(indent, "}")
            elif isinstance(node, C.Region):
                for i in node.ordinary:
                    self.stmt(body[i], indent, occurrence=(*path, i))
            elif isinstance(node, C.Test):
                assert isinstance(s, (G.If, G.IfEnd))
                if node.kind == "bool":
                    test = self.cn(node.value)
                else:
                    helper = "is_end" if node.kind == "end" else "test"
                    test = f"rt::{helper}({self.tn(node.value)})"
                self.branch(test, s.body, s.orelse, indent)
            elif isinstance(node, C.Fusion):
                self.branch_on_order(body, node, indent)
            elif isinstance(node, C.Count):
                self.counted_range(body, node, indent)
            elif isinstance(node, C.Receive):
                assert self.control.incoming
                self.add(indent, f"if (!{self.words(self.control.incoming.words)[0]}) {{")
                for i in node.miss:
                    self.stmt(body[i], indent + 1)
                self.add(indent, "}")
            elif isinstance(node, C.Use):
                self.stmt(s, indent, self.words(node.words) if node.words else ())
            elif isinstance(node, C.Loop):
                assert isinstance(s, G.Loop)
                self.loop(node, s, indent)
            else:
                raise AssertionError(node)
        if len(body) in ends:
            self.add(0, f"{ends[len(body)]}:;")

    def words(self, words: C.Words) -> tuple[str, ...]:
        return tuple(f"rng{self.counters[words.producer]}_{part}" for part in words.fields)

    def counted_range(self, body: L.Body, count: C.Count, indent: int) -> None:
        call = body[count.at]
        assert isinstance(call, G.Let) and isinstance(call.op, G.Call)
        self.counters[count.words.producer] = self.fresh()
        counted, at, step, left = self.words(count.words)
        self.add(indent, f"bool {counted};")
        self.add(indent, f"std::int64_t {at}, {step}, {left};")
        given = ", ".join(self.atom(x) for x in call.op.args)
        self.add(indent, f"{counted} = rt::range_here({self.atom(call.op.func)}, {{{given}}}, {at}, {step}, {left});")
        self.add(indent, f"if ({counted}) {{")
        for n in count.drops:
            self.add(indent + 1, f"{self.tn(n)} = Ref{{}};")
        self.add(indent, "} else {")
        for i in count.miss:
            self.stmt(body[i], indent + 1)
        if count.child:
            last = body[count.use]
            assert isinstance(last, G.Let) and isinstance(last.op, G.CallInlined)
            self.add(indent + 1, f"{at} = {step} = {left} = 0;")
            self.by_code[id(last.op.code)].first = count.child
        self.add(indent, "}")

    def branch_on_order(self, body: L.Body, f: C.Fusion, indent: int) -> None:
        row = self.operations.rows[(*self.plan.index[id(body)], f.at)]
        a, b = row.args
        assert isinstance(a, Arg) and isinstance(b, Arg)
        args = f"{self.argument(a, '')}, {self.argument(b, '')}"
        assert f.hit.writes is not None
        taken = self.cn(f.hit.writes) if f.hit.writes else self.aux("taken")
        if f.branch:
            self.add(indent, f"bool {taken};")
        if f.kind == "identity":
            self.add(indent, f"{taken} = {'!' if f.op == 'is-not' else ''}rt::is_here({args});")
            for i in f.hit.run:
                self.stmt(body[i], indent)
        else:
            helper = (f"rt::in_here<{'true' if f.op == 'not-in' else 'false'}>" if f.kind == "membership"
                      else f"rt::order_here<rt::CmpOp::{row.operator}>")
            self.add(indent, f"if ({'!' if f.inverted else ''}{helper}({args}, {taken})) {{")
            if not f.inverted:
                for i in f.hit.run:
                    self.stmt(body[i], indent + 1)
                self.add(indent, "} else {")
            for i in f.miss.run:
                self.stmt(body[i], indent + 1)
            if f.branch:
                self.add(indent + 1, f"{taken} = rt::test({self.tn(f.branch.value)});")
            self.add(indent, "}")
        if f.branch:
            test = body[f.branch.at]
            assert isinstance(test, G.If)
            self.branch(taken, test.body, test.orelse, indent)

    def branch(self, test: str, body: tuple[G.Stmt, ...], orelse: tuple[G.Stmt, ...], indent: int) -> None:
        self.add(indent, f"if ({test}) {{")
        self.block(body, indent + 1)
        if orelse:
            self.add(indent, "} else {")
            self.block(orelse, indent + 1)
        self.add(indent, "}")

    def loop(self, node: C.Loop, s: G.Loop, indent: int) -> None:
        path = self.plan.index[id(s)]
        site = path, self.copies
        native = self.native.loops[site]
        unwind, looking = native.cleanup, native.looking
        ended = self.aux("ended") if node.otherwise else None
        if ended and self.machine:
            self.integer_names["ended", site] = ended
            self.add(indent, f"{ended} = 0;")
        elif ended:
            self.add(indent, f"bool {ended} = false;")
        turns = node.turn == "increment"
        loop = _LoopNames(ended)
        # a break CPython compiles backward looks after the unwinding, at the jump; here that is after the loop,
        # outside the handler's catch, before the else test and what follows (the flag says which break left).
        # A loop in a finally block has two copies here as in CPython; in the exception's, its breaks jump forward
        self.loop_names[path] = loop
        if looking:
            self.brokes += 1
            loop.broke = f"broke{self.brokes}"
            if self.machine:
                self.integer_names["broke", site] = loop.broke
                self.add(indent, f"{loop.broke} = 0;")
            else:
                self.add(indent, f"bool {loop.broke} = false;")
        inner = indent
        if unwind:
            self.add(indent, "try {")
            inner += 1
        self.add(inner, "for (;; BELLA_LOOK()) {" if turns else "for (;;) {")
        self.block(s.body, inner + 1)
        self.add(inner, "}")
        if unwind:
            self.add(indent, "} catch (...) {")
            self.out.extend(self.clear_slots(unwind, indent + 1))
            self.add(indent + 1, "throw;")
            self.add(indent, "}")
        if loop.broke:
            self.add(indent, f"if ({loop.broke}) BELLA_LOOK();")
        if ended:
            self.add(indent, f"if ({ended}) {{")
            self.block(s.orelse, indent + 1)
            self.add(indent, "}")

    def events(self, route: C.Route, indent: int, *, source: G.Stmt | None = None,
               exc: str = "", raised: str = "", matched: str = "", done: str = "") -> None:
        assert self.native
        for e in route:
            p = e.path
            match e.kind:
                case "destroy" | "pop" | "escape" | "loop" | "handlers" | "finally":
                    continue                     # implicit on the C++ transfer
                case "skip-failure":
                    self.add(indent, f"goto {done};")
                case "arrive-resume":
                    self.add(indent, "frame.arrived(e1);")
                case "segment" | "restore-handled" | "save-handled" | "pop-delegate" | "reject-non-none":
                    continue                     # prologue or runtime helper
                case "line":
                    self.add(indent, "frame.line = gen1->line;")
                case "resume":
                    self.add(indent, "frame.resume(gen1->resumed, gen1->pc);")
                    self.add(indent, "for (;;) {")
                    self.add(indent + 1, "try {")
                    indent += 2
                case "pending":
                    self.add(indent, "rt::gen_raise_pending(gen1);")
                case "switch":
                    self.add(indent, "switch (gen1->pc) {")
                case "case":
                    self.add(indent, f"case {e.reason}:;")
                    indent += 1
                case "poll":
                    self.add(indent, "BELLA_LOOK();")
                case "save-pc":
                    self.add(indent, f"gen1->pc = {e.reason};")
                case "save-line":
                    self.out[-1] += " gen1->line = frame.line;"
                case "yield":
                    assert isinstance(source, (G.Let, G.Do)) and isinstance(source.op, G.Yield)
                    self.add(indent, f"return {self.take(source.op.value)};")
                case "install":
                    assert isinstance(source, (G.Let, G.Do)) and isinstance(source.op, G.YieldFrom)
                    self.add(indent, f"rt::gen_delegate_to(gen1, {self.atom(source.op.it)});")
                case "step":
                    self.add(indent, "{")
                    self.add(indent + 1, "Ref step = rt::gen_delegate_step(gen1);")
                    self.add(indent + 1, "if (!rt::is_end(step)) return step;")
                    self.add(indent, "}")
                case "sent":
                    self.add(indent, f"t{e.drops[0]} = std::move(gen1->sent);" if e.drops else "gen1->sent = Ref{};")
                case "caught":
                    self.add(indent, f"rt::gen_caught(gen1, {e.reason}, e1);")
                case "pc":
                    self.add(indent, f"gen1->pc = {e.reason};")
                case "again":
                    self.add(indent, "continue;")
                case "empty":
                    for dropped in e.drops:
                        self.add(indent, f"{self.place(dropped)} = Ref{{}};")
                case "finish":
                    self.add(indent, "gen1->pc = rt::GEN_RETURNED;")
                case "uncaught":
                    self.add(indent, "rt::gen_uncaught(gen1, e1);")
                case "enter" | "restore":
                    self.add(indent, f"cur1 = {e.reason};")
                case "case-row":
                    assert self.machine
                    self.add(indent, f"case {self.machine.rows[e.reason].label.pc}:;")
                case "push":
                    self.add(indent, f"rt::gen_handling_push(gen1, {e.reason});")
                case "pop-row":
                    self.add(indent, f"rt::gen_handling_pop(gen1, {e.reason});")
                case "retry":
                    self.add(indent, f"rt::gen_rethrow(gen1, {e.reason});")
                case "original":
                    self.add(indent, f"throw rt::PyError(gen1->errors[{e.reason}]->exc, gen1->errors[{e.reason}]->recorded);")
                case "keep-pop-throw":
                    k = e.reason
                    self.add(indent, f"{{ rt::Ref keep = gen1->errors[{k}]->exc; std::uint64_t recorded = gen1->errors[{k}]->recorded; rt::gen_handling_pop(gen1, {k}); throw rt::PyError(std::move(keep), recorded); }}")
                case "arrive":
                    self.add(indent, f"frame.arrived({exc});                     // recorded where it arrived (RL-221)")
                case "clear":
                    self.out.extend(self.clear_slots(e.drops, indent))
                case "handling":
                    self.add(indent, f"rt::Handling {self.aux('h')}({exc}.exc);")
                case "raised":
                    self.add(indent, f"{raised} = true;")
                case "matches":
                    self.add(indent, f"bool {matched} = rt::exception_matches({exc}.exc.get(), t{e.drops[0]}.get());")
                case "bare":
                    self.add(indent, f"bool {matched} = true;")
                case "bind" | "unbind":
                    value = f"Ref::share({exc}.exc.get())" if e.kind == "bind" else "Ref::share(rt::None())"
                    if e.reason:
                        value = f"Ref::share(gen1->errors[{e.reason}]->exc.get())"
                    self.add(indent, self.boxed(self.native.targets[p].store, value))
                case "delete":
                    self.add(indent, self.boxed(self.native.targets[p].delete))
                case "throw":
                    self.add(indent, "throw;")
                case "rethrow":
                    self.add(indent, f"rt::rethrow({exc});")
                case "cancel":
                    self.add(indent, f"if ({self.flags[p]} == {e.reason}) ret = Ref{{}};")
                case "goto":
                    flag = self.flags[p]
                    self.add(indent, f"{flag} = {e.reason}; goto {flag}_end;")
                case "exhausted" | "look":
                    loop = self.loop_names[p]
                    name = loop.ended if e.kind == "exhausted" else loop.broke
                    self.add(indent, f"{name} = true;")
                case "break" | "continue":
                    self.add(indent, e.kind + ";")
                case "mark":
                    self.add(indent, "frame.returning();")
                case "save" | "return":
                    assert isinstance(source, G.Return)
                    self.add(indent, ("ret = " if e.kind == "save" else "return ") + self.take(source.value) + ";")
                case "take":
                    self.add(indent, "return ret;")
                case "move-ret":
                    self.add(indent, "return std::move(ret);")
                case "none":
                    self.add(indent, "return rt::none_ref();")
                case "reraise":
                    self.add(indent, "rt::reraise();")
                    return                      # the suffix describes the implicit unwind
                case "cause" | "raise":
                    assert isinstance(source, G.Raise)
                    cause = "true" if e.kind == "cause" else "false"
                    self.add(indent, f"rt::raise_type({self.atom(source.exc)}, {self.atom(source.cause)}, {cause});")
                    return
                case _:
                    raise AssertionError(e.kind)

    def protected(self, t: C.Protected, s: G.Try, p: L.Path, indent: int) -> None:
        level = indent
        if t.normal:
            flag = self.flags[p] = self.aux("fin")
            self.add(indent, "{")
            self.add(indent + 1, f"int {flag} = 0;                            // how the try was left")
            self.add(indent + 1, "try {")
            level += 2
        if t.catch:
            raised, exc = self.aux("raised"), self.aux("e")
            if t.otherwise == "success":
                self.add(level, f"bool {raised} = false;")
            self.add(level, "try {")
            self.region(s.body, level + 1)
            self.add(level, f"}} catch (rt::PyError& {exc}) {{")
            self.events(t.catch, level + 1, exc=exc, raised=raised)
            self.caught[p] = exc
            self.chain(t, s, 0, exc, level + 1)
            self.add(level, "}")
            if t.otherwise == "success":
                self.add(level, f"if (!{raised}) {{")
                self.region(s.orelse, level + 1)
                self.add(level, "}")
        else:
            self.add(level, "{")
            self.region(s.body, level + 1)
            self.add(level, "}")
        if t.normal:
            assert t.exceptional
            exc = self.aux("e")
            self.add(indent + 1, f"}} catch (rt::PyError& {exc}) {{")
            self.events(t.final, level, exc=exc)
            self.add(level, "{")
            previous = self.copies
            self.copies = t.exceptional[1]
            self.region(s.finalbody, level + 1)
            self.add(level, "}")
            self.events(t.rethrow, level, exc=exc)
            self.add(indent + 1, "}")
            self.add(indent + 1, f"{flag}_end:")
            self.add(indent + 1, "try {" if t.cancel else "{")
            self.copies = t.normal[1]
            self.region(s.finalbody, level)
            self.copies = previous
            if t.cancel:
                self.add(indent + 1, "} catch (...) {")
                self.events(t.cancel, level)
            self.add(indent + 1, "}")
            for reason, route in t.dispatch:
                self.add(indent + 1, f"if ({flag} == {reason}) {{")
                self.events(route, level)
                self.add(indent + 1, "}")
            self.add(indent, "}")

    def chain(self, t: C.Protected, s: G.Try, i: int, exc: str, indent: int) -> None:
        if i == len(t.handlers):
            self.events(t.unmatched, indent, exc=exc)
            return
        h = t.handlers[i]
        clause = s.handlers[int(h.path[-1])]
        self.add(indent, "{")
        self.region(clause.match, indent + 1)
        matched = self.aux("h")
        self.events(h.match, indent + 1, exc=exc, matched=matched)
        self.add(indent + 1, f"if ({matched}) {{")
        self.events(h.bind, indent + 2, exc=exc)
        if h.failure:
            self.add(indent + 2, "try {")
            self.region(clause.body, indent + 3)
            self.add(indent + 2, "} catch (...) {")
            self.events(h.failure, indent + 3)
            self.add(indent + 2, "}")
        else:
            self.region(clause.body, indent + 2)
        self.events(h.normal, indent + 2)
        self.add(indent + 1, "} else {")
        self.chain(t, s, i + 1, exc, indent + 2)
        self.add(indent + 1, "}")
        self.add(indent, "}")

    def stmt(self, s: G.Stmt, indent: int, words: tuple[str, ...] = (),
             occurrence: L.Path | None = None) -> None:
        # A protected subscript cannot inherit a different occurrence's output,
        # even on malformed input that bypassed wf2 and shared the Let.
        path = self.operations.index.get(id(s))
        if path is not None:
            row = self.operations.rows[occurrence or path]
            if row.helper is H.UNPACK:
                source, star, targets = row.args
                assert isinstance(source, Arg) and isinstance(star, Arg) and not isinstance(targets, Arg)
                arr = self.aux("u")
                obj = self.argument(source, "")
                self.add(indent, f"{{ Ref {arr}[{len(targets)}]; rt::unpack({obj}, {arr}, {star.key});")
                if source.mode == "unpack":
                    self.add(indent + 1, f"t{source.key} = Ref{{}};")
                for i, t in enumerate(targets):
                    self.add(indent + 1, f"{self.argument(t, '')} = std::move({arr}[{i}]);")
                self.add(indent, "}")
            elif row.helper is not H.OMIT:
                if row.helper is H.STAR:
                    self.add(indent, self.boxed(row, self.caught[self.native.stars[path, self.copies]]))
                else:
                    self.add(indent, self.boxed(row, words=words))
            return
        match s:
            case G.Let(t, op):
                self.add(indent, f"{self.tn(t.n)} = {self.op(op)};")
            case G.Do(op):
                self.add(indent, f"{self.op(op)};")
            case _:
                raise Unsupported(f"the C++ emitter: statement {type(s).__name__}")

    def fresh(self) -> int:
        self.counter += 1
        return self.counter

    def aux(self, base: str) -> str:
        """A name of the emitter's own, which no escaped Python name can be."""
        name = f"{base}{self.fresh()}"
        assert _COMPILER_NAME.match(name), name
        return name

    # ---- names -------------------------------------------------------------------------------

    def take(self, a: G.Atom) -> str:
        """A consumed operand as a Ref: a temporary moved, a constant shared."""
        if isinstance(a, G.Temp):
            return f"std::move({self.tn(a.n)})"
        return f"Ref::share({self.const(a.value)})"

    def argument(self, arg: Arg, caught: str) -> str:
        key = arg.key
        match arg.mode:
            case "slot":
                return f"t{key}"
            case "bool":
                return f"truth{key}"
            case "read" | "unpack":
                return f"t{key}.get()"
            case "hand":
                return f"t{key}.release()"
            case "move":
                return f"std::move(t{key})"
            case "share" | "constant":
                assert isinstance(key, G.Const)
                value = self.const(key.value)
                return f"Ref::share({value})" if arg.mode == "share" else value
            case "entry":
                assert isinstance(key, int)
                return self.by_code[key].entry
            case "function":
                assert isinstance(key, int)
                fn = self.by_code[key]
                return f"{fn.cname}, {fn.entry}"
            case "handler":
                return caught
            case "caught":
                return caught
            case "output":
                return "pyEnd"
            case "module":
                return "M"
            case "namespace":
                return "ns"
            case "unset":
                return "Obj{}"
            case "true" | "false":
                return arg.mode
        assert isinstance(key, str)
        match arg.mode:
            case "text":
                return c_string(key)
            case "local":
                return self.vars[key]
            case "view" | "get":
                return f"{self.vars[key]}.get()"
            case "contents":
                return f"rt::cell_contents({self.vars[key]})"
            case "cell":
                return self.cell(key)
            case "intern":
                return self.name(key)
        raise AssertionError(arg)

    def boxed(self, row: O.Row, caught: str = "", words: tuple[str, ...] = ()) -> str:
        """Print the chosen ABI. Number pool entries in the original discovery order."""
        h = row.helper
        if h in (H.LINE, H.ENCLOSING):
            return f"frame.line = {row.line};" + (" rt::detail::enclosing_line(frame, frame.line);" if h is H.ENCLOSING else "")

        def render(part: Arg | tuple[Arg, ...]) -> str:
            if isinstance(part, Arg):
                return self.argument(part, caught)
            return "{" + ", ".join(self.argument(x, caught) for x in part) + "}"

        if row.order:
            args = [""] * len(row.args)
            for i in row.order:
                args[i] = render(row.args[i])
        else:
            args = list(map(render, row.args))
        if h is H.STORE:
            return f"{args[0]} = {args[1]};"
        if h is H.RESET:
            return f"{args[0]} = Ref{{}};"
        if row.site is not None:
            if h is H.INTRINSIC:
                args.insert(0, "BELLA_INTRINSIC()")
            elif h is H.MAP_AT:
                args.insert(0, "BELLA_DICT_SHAPE()")
            else:
                args.append("BELLA_SITE()")
        if h in (H.MOVING, H.KW_MOVING, H.METHOD_CALL, H.KW_METHOD) or (h is H.EX and row.mask):
            assert row.mask is not None
            args.append(f"{row.mask:#x}")
            if row.callable:
                args.append("true")
        text = ", ".join(args)
        fn = h.value.name
        match h:
            case H.INLINED:
                expr = f"{args[0]}({', '.join([*args[1:], *words])})"
            case H.NEXT:
                expr = f"rt::{fn}({text})"
                if words:
                    counted, at, step, left = words
                    expr = f"({counted} ? rt::range_step({at}, {step}, {left}) : {expr})"
            case H.SHARE:
                expr = f"Ref::share({text})"
            case H.ARITH | H.IARITH:
                inplace = ", true" if h is H.IARITH else ""
                expr = f"rt::arith<rt::BinOp::{row.operator}{inplace}>({text})"
            case H.BINARY | H.INPLACE:
                expr = f"rt::{fn}(rt::BinOp::{row.operator}, {text})"
            case H.ORDER:
                expr = f"rt::order<rt::CmpOp::{row.operator}>({text})"
            case H.COMPARE:
                expr = f"rt::compare(rt::CmpOp::{row.operator}, {text})"
            case H.IS | H.IS_NOT | H.BOX | H.BOX_NOT | H.BOX_NOT_OBJ | H.BOOL | H.NOT | H.NOT_OBJ:
                if h in (H.IS, H.IS_NOT):
                    text = f"rt::is_here({text})"
                if h in (H.NOT_OBJ, H.BOX_NOT_OBJ):
                    text = f"rt::is_true_obj({text})"
                if h in (H.IS_NOT, H.BOX_NOT, H.BOX_NOT_OBJ, H.NOT, H.NOT_OBJ):
                    text = "!" + text
                expr = text if h.value.result == "bool" else f"Ref::steal(rt::boolean({text}))"
            case _:
                expr = f"rt::{fn}({text})"
        return (self.argument(row.dest, caught) + " = " if row.dest else "") + expr + ";"

    def op(self, o: G.Op) -> str:
        if isinstance(o, (G.Yield, G.YieldFrom)):
            raise Unsupported(f"yield outside a generator in {self.code.qualname}")
        return f"(throw rt::NotImplemented({c_string(f'the operation {type(o).__name__} in compiled code')}), Ref{{}})"


def _double(value: float) -> str:
    """A double as C++: the hexadecimal literal of a finite one, the bits of an infinity or a NaN."""
    if math.isfinite(value):
        return value.hex()
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    return f"std::bit_cast<double>({bits:#x}ULL)"


def _ident(qualname: str) -> str:
    """A qualified name as the readable part of a code record's or function's C++ name: the same on
    every run (a non-ASCII character is its code point), and never with `__`, which C++ reserves
    (review 2026-11-03, A9-20). Names this maps alike are told apart by `unique`."""
    text = qualname.replace("<locals>", "locals").replace("<lambda>", "lambda").replace("<module>", "module")
    text = "".join(c if c.isascii() and (c.isalnum() or c == "_") else "_" if c.isascii() else f"_u{ord(c):x}_"
                   for c in text)
    return re.sub(r"_+", "_", text).strip("_") or "anonymous"


def _direct(c: G.Code) -> bool:
    """An inlined comprehension's code (PEP 709), which its CallInlined calls directly."""
    return c.kind == "function" and bool(dict(c.meta).get("inlined", False))


def _direct_parameters(fn: _Function) -> str:
    """The module, the iterator, the cells of the closure and, for a counted first clause, the guard and counter."""
    params = ["[[maybe_unused]] rt::Module* M", "Ref&& handed", *(f"Obj closure{i}" for i in range(len(fn.code.freevars)))]
    if fn.first is not None:
        params.extend(f"{'bool' if i == 0 else 'std::int64_t'} rng0_{field}"
                      for i, field in enumerate(fn.first.words.fields))
    return ", ".join(params)


def _nested_codes(body: tuple[G.Stmt, ...]) -> Iterator[G.Code]:
    for s in body:
        op = getattr(s, "op", None)
        if isinstance(op, (G.MakeFunction, G.CallInlined)):
            yield op.code
        for name in ("body", "orelse", "finalbody"):
            yield from _nested_codes(getattr(s, name, ()))
        if isinstance(s, G.Try):
            for h in s.handlers:
                yield from _nested_codes(h.match)
                yield from _nested_codes(h.body)


def emit_module(module: G.Module, namespace: str, filename: str, prelude: bool = False, looks: bool = True,
                state: frozenset[str] = frozenset(), unseen: bool = False, refuse: tuple[tuple[str, str], ...] = ()) -> str:
    return Emitter(module, namespace, filename, prelude, looks, state, unseen, refuse).emit()
