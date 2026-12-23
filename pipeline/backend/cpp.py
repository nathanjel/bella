"""The C++ emitter: one L2 module into one C++26 translation unit against bella/runtime.hpp.

Readable output is a design goal (CLAUDE.md): a Python function becomes a C++ function of its
name, its locals keep their Python names, each L2 statement becomes one C++ statement in the same
order, and `frame.line = n` marks the source lines. The rules (docs/emitter.md):

* Temporaries are `Ref`s declared at the top of their region (a function, a `try` body, a
  handler), in their number order, so C++ unwinding destroys them newest first: L2's exception
  edge (docs/l2.md section 8, decision 1). `release t` is `t = Ref{}`; a store moves its value in
  and releases the old one after the new one is stored.
* A frame is a record and a guard (decision 5): `FrameGuard frame(code_f, M, a, b)` after the locals.
* C++ has no `finally`: the block is written out on every way out of the `try`, as CPython's
  compiler does: the normal end, the exception edge (`catch (...)`, then rethrow), and before each
  `return`, `break` or `continue` that leaves it, innermost first, with a loop's held iterator
  released where L2 says (after the `finally` blocks nested in the loop).
* What L2 has that the runtime lacks yet compiles to a refusal where it would run (P-1):
  generators and class bodies until steps 3b and 3a.2.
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

import dataclasses
import math
import os
import struct
import re
import shutil
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from pipeline.l1.grammar import Unsupported
from pipeline.l2 import grammar as G
from pipeline.l1.constants import constant_key
from pipeline.l2 import wf as _wf2
from pipeline.l2.resolve import moved_on_use
from pipeline.l2.views import fast_locals, lists as _view_lists
from pipeline.l3 import grammar as L3
from pipeline.l3.grammar import TypedBody
from pipeline.l3.lower import loop_regions, typed_body
from pipeline.l4 import grammar as _C
from pipeline.l4 import printer as _printer
from pipeline.l4 import wf as _wf4
from pipeline.l4.lower import Unit, region_cpp, typed_cpp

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

_BINARY = {"+": "Add", "-": "Sub", "*": "Mul", "/": "TrueDiv", "//": "FloorDiv", "%": "Mod", "**": "Pow",
           "<<": "LShift", ">>": "RShift", "&": "And", "|": "Or", "^": "Xor", "@": "MatMul"}
_HERE = frozenset({"Add", "Sub", "Mul", "TrueDiv", "FloorDiv", "Mod", "Pow"})   # the operations rt::arith makes in place for two plain numbers
_ORDERINGS = frozenset({"<", "<=", "==", "!=", ">", ">="})
_IDENTITY = {"is": "", "is-not": "!"}            # IS_OP: the two words, and nothing asked of either object
_MEMBERSHIP = {"in": "false", "not-in": "true"}  # CONTAINS_OP: two exact strs first (rt::in_here), else the protocol


def _branch_on_order(body: tuple[G.Stmt, ...], k: int, truths: frozenset[int] = frozenset()) -> int:
    """How many statements from `body[k]` are a comparison whose answer only decides a branch, 0 where they are not that: an
    ordering (or, with `is_in_on`, an identity or a membership test) made into a temporary, the releases of its operands, the temporary's truth, its release, and the `If` on that
    truth (what a condition's comparison lowers to: COMPARE_OP, TO_BOOL, POP_JUMP_IF). Where the truth is one of `truths`
    (a machine bool, `_truths`) the window ends with the release: what tests the bool comes after it, an `If` or the next
    operand of an `and` or `or`."""
    first = body[k]
    if not (isinstance(first, G.Let) and isinstance(first.op, G.Compare)
            and (first.op.op in _ORDERINGS or (is_in_on() and (first.op.op in _IDENTITY or first.op.op in _MEMBERSHIP)))):
        return 0
    j = k + 1
    while j < len(body) and isinstance(r := body[j], G.Release) and r.t != first.t:
        j += 1
    if j + 1 >= len(body):
        return 0
    truth, release = body[j], body[j + 1]
    if not (isinstance(truth, G.Let) and truth.op == G.Truth(first.t) and release == G.Release(first.t)):
        return 0
    if truth.t.n in truths:
        return j + 2 - k
    if j + 2 < len(body) and isinstance(test := body[j + 2], G.If) and test.test == truth.t:
        return j + 3 - k
    return 0

def _mentions(x: object, n: int | str) -> int:
    """How often a temporary number or name `n` stands in `x`: a statement, an operation or a tuple of them (code objects are not entered:
    a temporary is its code's own)."""
    if isinstance(x, G.Temp):
        return int(x.n == n)
    if isinstance(x, G.NameRef):
        return int(x.id == n)
    if isinstance(x, tuple):
        return sum(_mentions(y, n) for y in x)
    if dataclasses.is_dataclass(x) and not isinstance(x, (type, G.Code)):
        return sum(_mentions(getattr(x, f.name), n) for f in dataclasses.fields(x))
    return 0


def _range_loads(code: G.Code) -> frozenset[int]:
    """The temporaries of `code` that hold what the global name `range` gave: assigned once in the code, by that load."""
    assigned: dict[int, int] = {}
    loads: set[int] = set()
    for body in _view_lists(code.body):
        for s in body:
            if isinstance(s, G.Let):
                assigned[s.t.n] = assigned.get(s.t.n, 0) + 1
                if isinstance(s.op, G.Load) and s.op.ref.kind == "global" and s.op.ref.id == "range":
                    loads.add(s.t.n)
            elif isinstance(s, G.Unpack):
                for target in s.targets:
                    assigned[target.n] = assigned.get(target.n, 0) + 1
    return frozenset(n for n in loads if assigned[n] == 1)


def _steps_once(loop: G.Loop, it: G.Temp) -> bool:
    """The loop holds the iterator, and only its one ForNext reads it."""
    steps = [s for s in loop.body if isinstance(s, G.Let) and s.op == G.ForNext(it)]
    return loop.holds == (it,) and len(steps) == 1 and _mentions(loop, it.n) == 2


def _first_iterator(code: G.Code) -> G.Temp | None:
    """An inlined comprehension's one hidden parameter, loaded and deleted to start its outer loop.
    Neither that name nor the temporary it gives may be observed in any other way."""
    if not _direct(code) or len(code.params) != 1:
        return None
    name = code.params[0].name
    if not moved_on_use(name, _hidden(code)) or name in code.cellvars:
        return None
    for i, loop in enumerate(code.body):
        if isinstance(loop, G.Loop) and i >= 2:
            load, delete = code.body[i - 2:i]
            if (isinstance(load, G.Let) and isinstance(load.op, G.Load) and not load.op.view
                    and load.op.ref.kind == "local" and load.op.ref.id == name and delete == G.Delete(load.op.ref)
                    and _steps_once(loop, load.t) and _mentions(code.body, name) == 2 and _mentions(code.body, load.t.n) == 3):
                return load.t
            break
    return None


def _counted_range(body: tuple[G.Stmt, ...], k: int, loads: frozenset[int]) -> int:
    """Number of statements from `k` for a loop over range, or zero. The same guard for an ordinary loop and
    a comprehension: one global load earlier in this list, one to three positional arguments, the callable and
    all argument temporaries handed over, iteration of the result and its release. The iterator goes straight
    to the loop or through CallInlined, with only line changes and the closure's cells between."""
    if not loads or k + 3 >= len(body):
        return 0
    call, it, release, loop = body[k:k + 4]
    if not (isinstance(call, G.Let) and isinstance(call.op, G.Call) and isinstance(call.op.func, G.Temp)
            and call.op.func.n in loads and not call.op.kw and not call.op.method and 1 <= len(call.op.args) <= 3
            and -1 in call.op.moved and all(i in call.op.moved for i, x in enumerate(call.op.args) if isinstance(x, G.Temp))
            and isinstance(it, G.Let) and release == G.Release(call.t)):
        return 0
    func = call.op.func
    if not any(isinstance(s, G.Let) and s.t == func and isinstance(s.op, G.Load) for s in body[:k]):
        return 0
    if isinstance(loop, G.Loop):
        return 4 if it.op == G.Iter(call.t) and _steps_once(loop, it.t) else 0
    if it.op != G.Runtime("iter", (call.t,)):
        return 0
    cells: list[G.Temp] = []
    for j in range(k + 3, len(body)):
        s = body[j]
        if isinstance(s, G.Line):
            continue
        if isinstance(s, G.Let) and isinstance(s.op, G.CellOf):
            cells.append(s.t)
            continue
        if (isinstance(s, G.Let) and isinstance(s.op, G.CallInlined) and s.op.it == it.t
                and s.op.closure == tuple(cells) and _first_iterator(s.op.code) is not None):
            return j + 1 - k
        break
    return 0


_COMPARE = {"<": "Lt", "<=": "Le", "==": "Eq", "!=": "Ne", ">": "Gt", ">=": "Ge", "in": "In", "not in": "NotIn",
            "is": "Is", "is not": "IsNot", "not-in": "NotIn", "is-not": "IsNot"}
_UNARY = {"-": "unary_neg", "+": "unary_pos", "~": "unary_invert"}
# the intrinsics rt::runtime_call answers itself, with the namespace and the module (an import, a class body's __name__,
# SETUP_ANNOTATIONS); every other one is a callable found by its name, once for its site (rt::intrinsic_call, D8)
_RUNTIME_WITH_NAMESPACE = frozenset({"import_name", "import_from", "class_module", "import_star", "setup_annotations"})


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


def truths_on() -> bool:
    """Whether a build holds a truth that only decides branches in a machine bool (`_truths`). `BELLA_TRUTHS=off` writes
    every truth as the bool object, as before: a program built both ways prints the same. Internal, as BELLA_VIEWS is."""
    value = os.environ.get("BELLA_TRUTHS") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_TRUTHS is {value!r}: it is on or off")
    return value == "on"


def is_in_on() -> bool:
    """Whether a build answers `is` and `is not` where they stand (the two words compared, `rt::is_here`) and asks two
    exact strs' `in` and `not in` before the protocol (`rt::in_here`). `BELLA_IS_IN=off` writes `rt::compare` for all four,
    as before: a program built both ways prints the same, but where the call's look at the native stack raised
    RecursionError at an identity or at two strs' membership, which CPython's IS_OP and CONTAINS_OP do not (the depth a
    compiled program reaches is D-17's; review A84). Internal, as BELLA_VIEWS is."""
    value = os.environ.get("BELLA_IS_IN") or "on"
    if value not in ("on", "off"):
        raise ValueError(f"BELLA_IS_IN is {value!r}: it is on or off")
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


_RETURN, _BREAK, _CONTINUE, _ENDLOOP, _LOOKBREAK = 1, 2, 3, 4, 5      # how a try with a finally was left (5: a break that looks)


@dataclass
class _Exit:
    """An enclosing construct a `return`, `break` or `continue` passes through on its way out."""
    kind: str                                    # "finally", "cleanup" (except-as's e = None; del e) or "loop"
    body: tuple[G.Stmt, ...] = ()                # the finally block, or the cleanup
    holds: tuple[G.Temp, ...] = ()               # a loop's held temporaries
    ended: str | None = None                     # a loop's flag for running its else block
    broke: str = ""                              # a loop's flag for the look after it, when a break that looks may leave it
    flag: str = ""                               # a finally's completion variable
    completions: set[int] = field(default_factory=set)   # the completions that reached a finally
    restore: int = 0                             # a generator's: the handler row outside this construct
    row: int = 0                                 # a generator's: the row whose exception is being handled


@dataclass
class _Drops:
    """Cleanup-only rows folded into the generator handler they precede (0 for escape from the frame).
    Generator slots are never reused, so inactive siblings have nothing to drop. No change of cur1 on entry or exit."""
    finals: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    loops: list[str] = field(default_factory=list)


@dataclass
class _Row:
    """A generator's handler table: where an exception arriving under this row goes on, and what it drops first."""
    pc: int
    parent: int
    clears: tuple[str, ...] = ()


@dataclass
class _Function:
    code: G.Code
    cname: str
    entry: str
    lines: list[str] = field(default_factory=list)
    first: G.Temp | None = None                 # a direct call hands a counter to this loop (_first_iterator)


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
        self.live_at: dict[int, dict[int, frozenset[int]]] = {}   # what is live where each temporary is assigned (emit)
        self.tnames: dict[int, int] = {}            # the function's temporaries' slots (_temp_slots)
        self.views: dict[int, str] = {}             # the function's views, each temporary's local (_views)
        self.truths: frozenset[int] = frozenset()   # the function's temporaries held as machine bools (_truths)
        self.range_loads: frozenset[int] = frozenset()   # the function's temporaries that hold the global `range` (_range_loads)
        self.counted: dict[int, tuple[str, str, str, str]] = {}   # a counted loop's iterator: its flag and its counter (counted_range)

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
        if type(value) is tuple and all(_supported_constant(v) for v in value):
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
        """A temporary's C++ variable: its slot's (_temp_slots), or its own number in a generator."""
        assert n not in self.views, f"a view's temporary t{n} asked for as a variable in {self.code.qualname}"
        assert n not in self.truths, f"a truth's temporary t{n} asked for as an object in {self.code.qualname}"
        return f"t{self.tnames.get(n, n)}"

    def cn(self, n: int) -> str:
        """A truth's C++ variable (`_truths`): a bool named by the temporary's slot, a name of the emitter's own."""
        assert n in self.truths
        name = f"truth{self.tnames.get(n, n)}"
        assert _COMPILER_NAME.match(name), name
        return name

    def truth(self, o: G.Op) -> str:
        """The machine bool an operation gives a truth's temporary: a truth asked (rt::truth_here: TO_BOOL, a bool its own),
        a `not` of a bool, or the copy of another truth."""
        match o:
            case G.Truth(G.Temp(n)) | G.Copy(G.Temp(n)) if n in self.truths:
                return self.cn(n)
            case G.Truth(G.Const(value)) if isinstance(value, bool):
                return "true" if value else "false"
            case G.Truth(x):
                return f"rt::truth_here({self.atom(x)})"
            case G.Not(G.Temp(n)) if n in self.truths:
                return f"!{self.cn(n)}"
            case G.Not(x):
                return f"!rt::is_true_obj({self.atom(x)})"
        raise AssertionError(f"no truth: {o}")

    def atom(self, a: G.Atom | None) -> str:
        if a is None:
            return "Obj{}"
        if isinstance(a, G.Temp):
            if a.n in self.views:                # a view: the local itself, which holds the object for the whole span
                return f"{self.vars[self.views[a.n]]}.get()"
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

    def emit(self) -> str:
        self.collect(self.module.code)
        self.plan_direct()
        walk = _LiveAtDefs()
        walk.code(self.module.code)
        self.live_at = {} if walk.errors else walk.at  # a code wf2 refuses keeps a slot per temporary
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
            out.append(self.code_record(fn))
        out.append("")
        for fn in self.functions:
            if _direct(fn.code):
                out.append(f"static Ref {fn.entry}({_direct_parameters(fn)});")
            elif fn.code.kind != "module":
                out.append(f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args);")
            if id(fn.code) in self.direct_bodies:
                params = "".join(f", Obj tva{k}" for k in range(len(fn.code.params)))
                out.append(f"static rt::Owned {self.direct_bodies[id(fn.code)]}(rt::PyFunction* fn{params});")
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
        def strings(ns: list[str]) -> str:
            return "{" + ", ".join(c_string(n) for n in ns) + "}"
        # where the frame keeps each of those names (what locals() reads): twice its place among the variables the frame guard
        # is given, which are the code's own in this order (see function()), and one more when the variable is a cell there;
        # -1 for a name with no variable (never bound). A cell of the frame need not be one of co_cellvars: a variable that
        # only an inlined comprehension reads or assigns is a cell here (the comprehension is a function of its own) and a
        # fast local in CPython (PEP 709).
        frame_locals = _frame_locals(c)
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
        self.exits: list[_Exit] = []
        # the exception each enclosing handler holds, innermost last: a catch's PyError, or a generator's row; None for a
        # finally's exception edge. PREP_RERAISE_STAR lets go of its handler's (RL-1225)
        self.handling: list[str | None] = []
        self.hidden = _hidden(c)
        self.counter = 0
        self.brokes = 0                          # the flags of a break that looks: their own numbers, the others keep theirs
        self.exception_copy = 0                  # inside a finally block's copy for the exception (exception_copy_of)
        self.flat = False
        self.marked = False                      # the frame is a MarkedFrameGuard: each return is marked (typed bodies)
        self.tnames = {} if c.kind == "generator" else _temp_slots(c, self.live_at.get(id(c), {}))
        self.views = {}
        self.truths = frozenset()
        self.range_loads = frozenset()
        # PEP 709: an inlined comprehension runs in its enclosing frame, so its lines are that frame's (a warning's stacklevel, a
        # traceback through the enclosing call); its own record is not on the frame chain (review G15 #2)
        self.inlined = bool(dict(c.meta).get("inlined", False)) and not (self.prelude or self.unseen)
        params = [p.name for p in self.param_order(c)]
        frame_locals = _frame_locals(c)
        self.vars = {n: cpp_name(n) for n in frame_locals}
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
        elif c.kind == "generator":
            return self.generator(fn, frame_locals, params)
        elif _direct(c):
            # PEP 709: an inlined comprehension runs where it stands, so its code is called directly (CallInlined): the module
            # it runs in, the iterator handed over and the cells of its closure; no function object (D12's B)
            self.out += [f"// {c.kind} {c.qualname}  ({self.filename}:{c.first_line}): an inlined comprehension, called directly",
                         f"static Ref {fn.entry}({_direct_parameters(fn)}) {{",
                         *([f"    throw rt::NotImplemented({c_string(self.refuse[c.qualname])});"] if c.qualname in self.refuse else [])]
        elif id(c) in self.direct_bodies:
            # a function a typed body's call may enter directly (phase 2, docs/typed-slice.md): its entry binds the arguments
            # as every call's does, then its body runs, which the direct call enters with the arguments as its parameters
            body = self.direct_bodies[id(c)]
            handed = "".join(f", {self.vars[n]}.release()" for n in params)
            self.out += [f"// {c.kind} {c.qualname}  ({self.filename}:{c.first_line})",
                         f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{",
                         *([self._segment(f"{fn.entry}, fn, args")] if self._shown(c) else []),
                         *(f"    Ref {self.vars[n]};" for n in params),
                         f"    {self.binding(c)}(fn, args, {{{', '.join('&' + self.vars[n] for n in params)}}});",
                         f"    return Ref::steal({body}(fn{handed}).release());", "}",
                         f"// the body of {c.qualname}: from its entry, or entered directly by a typed body's call; its parameters'",
                         "// references are handed to it, and it lets them go as the function's frame does",
                         f"static rt::Owned {body}(rt::PyFunction* fn{''.join(f', Obj tva{k}' for k in range(len(params)))}) {{",
                         *(f"    rt::Param tvp{k}{{tva{k}}}; Ref& {self.vars[n]} = tvp{k}.ref();" for k, n in enumerate(params)),
                         *([f"    if (rt::stack_short()) [[unlikely]] {{ auto again = [&] {{ return {body}(fn{handed}); }}; "
                            f"return rt::on_new_segment_with(again); }}"] if self._shown(c) else []),
                         "    [[maybe_unused]] rt::Module* M = fn->module;"]
        else:
            self.out += [f"// {c.kind} {c.qualname}  ({self.filename}:{c.first_line})",
                         f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{",
                         *([self._segment(f"{fn.entry}, fn, args")] if self._shown(c) else []),
                         *([f"    throw rt::NotImplemented({c_string(self.refuse[c.qualname])});"] if c.qualname in self.refuse else []),
                         "    [[maybe_unused]] rt::Module* M = fn->module;"]
        split = id(c) in self.direct_bodies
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
            self.out.append(f"    {self.binding(c)}(fn, args, {{{', '.join('&' + self.vars[n] for n in params)}}});")
        guard = ", ".join(["", *(self.vars[n] for n in frame_locals)])
        arguments = set() if c.kind == "generator" else {p.name for p in c.params}
        stack = sorted((_synthetic_stored(c.body, self.hidden) | arguments) & self.hidden, key=_creation, reverse=True)
        # a function with no try or with statement (one with a typed body has none): the emitter writes its every normal exit
        # and marks it (MarkedFrameGuard, runtime.hpp: no std::uncaught_exceptions at entry and exit); the frontend's stack
        # values have a guard of their own that asks, so a function with any keeps FrameGuard
        typed = self.typed(c, marked=not stack)
        self.marked = not stack and (typed is not None or (entries_on() and c.kind in ("function", "lambda") and self._shown(c)
                                                           and not _has_try(c.body)))
        self.out.append(f"    rt::{'MarkedFrameGuard' if self.marked else 'FrameGuard'} frame({fn.cname}, M{guard});")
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
        if _returns_through_finally(c.body):
            self.out.append("    Ref ret;                                   // a return's value while finally blocks run")
        if not self.inlined:                     # PEP 709: an inlined comprehension has no RESUME
            self.look(1)                         # RESUME: the frame is entered and its arguments are bound
        if typed is None:
            loops = self.loops(c)
            self.views = _views(c, {p for start, (_, end) in loops.items() for p in (start, start + 1, end + 1)})
            self.truths = _truths(c, {p for start, (_, end) in loops.items() for p in (start, start + 1, end + 1)})
            if c.kind in ("function", "lambda") and counted_on():   # a generator's counter would live in the generator: later
                self.range_loads = _range_loads(c)
            if fn.first is not None:             # fresh() starts at 1, so inner clauses have their own counters
                self.counted[fn.first.n] = ("rng0_on", "rng0_at", "rng0_step", "rng0_left")
            self.region(c.body, 1, loops)
            if fn.first is not None:
                del self.counted[fn.first.n]
        else:
            self.views = _views(c, set(typed[1]))
            self.truths = _truths(c, set(typed[1]))
            self.typed_region(c.body, *typed)
        if G.falls_through(c.body):
            if self.marked:
                self.out.append("    frame.returning();")
            self.out.append("    return rt::none_ref();")
        self.out.append("}")
        return self.out

    # ---- generators: the state machine (design section 10.3; docs/emitter.md) --------------------------

    def generator(self, fn: _Function, frame_locals: list[str], params: list[str]) -> list[str]:
        """Two functions. The one the program calls binds the arguments into a new generator, as RETURN_GENERATOR leaves
        them. The other is one resume: a `switch` on where the last one stopped, with `case` labels at the yields. A case
        label may sit inside an `if` or a loop, and nothing a yield crosses lives on the C++ stack, but C++ cannot jump
        into a try block or back into a handler: so a try whose code yields has no C++ try of its own. A single try
        around the switch catches everything, and `cur1`, the row of the table for where execution is, says where each
        exception goes on, as CPython's exception table does. A try that does not yield is emitted as in any function."""
        c = fn.code
        self.flat = True
        self.slots: dict[str, int] = {}
        self.int_slots: list[str] = []
        self.rows: dict[int, _Row] = {}
        self.drops: dict[int, _Drops] = {}
        self.synthetic_names: set[str] = set()
        self.next_pc = 0
        self.cur = 0
        for n in frame_locals:
            self.slot(self.vars[n])
        if _returns_through_finally(c.body):
            self.slot("ret")
        self.region(c.body, 4)
        if G.falls_through(c.body):
            self.add(4, "gen1->pc = rt::GEN_RETURNED;")
            self.add(4, "return rt::none_ref();")
        body = self.out
        # a generator expression's iterator comes in as a parameter and is a value of CPython's stack: an exception that
        # leaves the frame before the loop has taken it (one thrown into a generator not yet started) drops it with the
        # other stack values, before the frame's variables are kept for the traceback (review A39, RL-875)
        moved = {p.name for p in c.params if moved_on_use(p.name, self.hidden)}
        stack = sorted((_synthetic_stored(c.body, self.hidden) | moved) & self.hidden, key=_creation, reverse=True)
        temps = sorted((n for n in self.slots if _TEMP.match(n)), key=lambda n: int(n[1:]), reverse=True)
        self.order_slots(frame_locals, temps)
        guard = ", ".join(["", *(self.vars[n] for n in frame_locals)])
        out = [f"// generator {c.qualname}  ({self.filename}:{c.first_line}): one resume",
               f"static Ref {fn.entry}_resume(rt::Generator* gen1) {{",
               *([self._segment(f"{fn.entry}_resume, gen1")] if self._shown(c) else []),
               "    [[maybe_unused]] rt::Module* M = gen1->module;"]
        out += [f"    Ref& {name} = gen1->slots[{i}];" for name, i in self.slots.items()]
        out += [f"    int& {name} = gen1->ints[{i}];" for i, name in enumerate(self.int_slots)]
        out += ["    [[maybe_unused]] int& cur1 = gen1->handler;",
                f"    rt::FrameGuard frame({fn.cname}, M{guard});",
                "    frame.line = gen1->line;",
                "    frame.resume(gen1->resumed, gen1->pc);",   # the one frame of the generator, across its resumes (RL-222)
                "    for (;;) {",
                "        try {",
                "            rt::gen_raise_pending(gen1);",
                "            switch (gen1->pc) {",
                "            case 0:;"]
        if self.looks:                           # RESUME: the first resume, never the generator's making
            out.append("                BELLA_LOOK();")
        out += body
        out += ["            }",
                "            __builtin_unreachable();",
                "        } catch (rt::PyError& e1) {",
                "            frame.arrived(e1);"]
        if self.rows:
            out.append("            switch (cur1) {")
            for k, row in sorted(self.rows.items()):
                out.append(f"            case {k}:")
                out += self.row_drops(k, 4)
                out += self.clear_slots(row.clears, 4)
                out += [f"                rt::gen_caught(gen1, {k}, e1);",
                        f"                gen1->pc = {row.pc};",
                        f"                cur1 = {row.parent};",
                        "                continue;"]
            out += ["            default:", "                break;", "            }"]
        out += self.row_drops(0, 3)
        out += [f"            {name} = Ref{{}};" for name in temps]
        out += [f"            {self.vars[name]} = Ref{{}};" for name in stack]
        out += ["            gen1->pc = rt::GEN_RETURNED;",
                "            rt::gen_uncaught(gen1, e1);",
                "        }",
                "    }",
                "}",
                f"// the generator function {c.qualname}: its call makes the generator",
                f"static Ref {fn.entry}(rt::PyFunction* fn, rt::Args args) {{",
                "    [[maybe_unused]] rt::Module* M = fn->module;",
                f"    Ref made = rt::make_generator(fn, {fn.cname}, {fn.entry}_resume, {len(self.slots)}, {len(self.int_slots)}, {len(self.rows) + 1});",
                "    auto* gen1 = static_cast<rt::Generator*>(made.get().object());"]
        out += [f"    Ref& {self.vars[n]} = gen1->slots[{self.slots[self.vars[n]]}];" for n in frame_locals]
        out.append(f"    rt::bind(fn, args, {{{', '.join('&' + self.vars[n] for n in params)}}});   // before the frame, as for a function (RL-482)")
        out.append(f"    rt::FrameGuard frame({fn.cname}, M);")
        out += [f"    {self.vars[n]} = fn->closure[{i}];" for i, n in enumerate(c.freevars)]
        for n in c.cellvars:
            out.append(f"    {self.vars[n]} = rt::make_cell({self.vars[n]}.get());" if n in params else f"    {self.vars[n]} = rt::make_cell();")
        out += ["    return made;", "}"]
        return out

    def order_slots(self, frame_locals: list[str], temps: list[str]) -> None:
        """clear_frame walks backwards. A statement can suspend with the enclosing loops' holds and synthetic
        variables below its expression temporaries. Enter those holds in nesting order, each synthetic at its
        first store (later stores include its cleanup). Siblings never have live holds together. D-10 forbids a
        return inside a finally, so no loop in a finally can enclose a new pending return: all such blocks fit
        above the one ret slot. The two copies of a finally use the same slots."""
        stack: dict[str, bool] = {}

        def walk(body: tuple[G.Stmt, ...], final: bool) -> None:
            for s in body:
                if isinstance(s, G.Store) and s.ref.id in self.hidden:
                    stack.setdefault(self.vars[s.ref.id], final)
                elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
                    if isinstance(s, G.Loop):
                        for h in s.holds:
                            if self.tn(h.n) in self.slots:
                                stack[self.tn(h.n)] = final
                    walk(s.body, final)
                    walk(s.orelse, final)
                elif isinstance(s, G.Try):
                    walk(s.body, final)
                    for handler in s.handlers:
                        walk(handler.match, final)
                        walk(handler.body, final)
                    walk(s.orelse, final)
                    walk(s.finalbody, True)

        walk(self.code.body, False)
        order = [self.vars[n] for n in frame_locals if self.vars[n] not in stack]
        order.extend(name for name, final in stack.items() if not final)
        if "ret" in self.slots:
            order.append("ret")
        order.extend(name for name, final in stack.items() if final)
        order.extend(name for name in reversed(temps) if name not in stack)
        assert len(order) == len(self.slots) and set(order) == self.slots.keys()
        self.slots = {name: i for i, name in enumerate(order)}

    def slot(self, name: str) -> str:
        self.slots.setdefault(name, len(self.slots))
        return name

    def new_pc(self) -> int:
        self.next_pc += 1
        return self.next_pc

    def new_row(self, parent: int, clears: tuple[str, ...]) -> int:
        k = len(self.rows) + 1
        self.rows[k] = _Row(self.new_pc(), parent, clears)
        return k

    def clear_slots(self, names: Iterable[str], indent: int) -> list[str]:
        return ["    " * indent + name + (" = rt::none_ref();" if name in self.synthetic_names else " = Ref{};")
                for name in names]

    def row_drops(self, row: int, indent: int) -> list[str]:
        drops = self.drops.get(row)
        if drops is None:
            return []
        # A returning finally cannot enclose another (D-10). Clear all such blocks of this row before the one
        # possible pending return, then the loops around them. A handler inside a block has a different row.
        out = self.clear_slots(drops.finals, indent)
        if drops.flags:
            returning = " || ".join(f"{flag} == {_RETURN}" for flag in drops.flags)
            out.append("    " * indent + f"if ({returning}) ret = Ref{{}};")
        return out + self.clear_slots(drops.loops, indent)

    def clears_of(self, body: tuple[G.Stmt, ...]) -> tuple[str, ...]:
        """What an exception leaving these statements drops, as unwinding would: the temporaries newest first, then the
        frontend's variables for what CPython keeps on its stack (review log RL-186)."""
        for n in _all_assigned(body):
            self.slot(f"t{n}")
        temps = [f"t{n}" for n in sorted(_all_assigned(body), reverse=True)]
        synthetic = [self.vars[n] for n in sorted(_synthetic_stored(body, self.hidden), key=_creation, reverse=True)]
        self.synthetic_names |= set(synthetic)
        return (*temps, *synthetic)

    def yield_(self, value: G.Atom, after: str, indent: int) -> None:
        pc = self.new_pc()
        self.add(indent, f"gen1->pc = {pc}; gen1->line = frame.line;")
        self.add(indent, f"return {self.take(value)};")
        self.add(indent, f"case {pc}:;")
        self.add(indent, after)
        self.look(indent)                        # RESUME after a yield; `yield from` has none, nor throw() and close(),
        #                                          which raise in gen_raise_pending before the switch

    def yield_from(self, value: G.Atom, after: str, indent: int) -> None:
        pc = self.new_pc()
        self.add(indent, f"rt::gen_delegate_to(gen1, {self.atom(value)});")
        if isinstance(value, G.Temp):            # GET_YIELD_FROM_ITER consumes it: the iterator is what the frame holds
            self.add(indent, f"{self.tn(value.n)} = Ref{{}};")
        self.add(indent, f"gen1->pc = {pc}; gen1->line = frame.line;")
        self.add(indent, f"case {pc}:;")
        self.add(indent, "{")
        self.add(indent + 1, "Ref step = rt::gen_delegate_step(gen1);")
        self.add(indent + 1, "if (!rt::is_end(step)) return step;")
        self.add(indent, "}")
        self.add(indent, after)

    def gen_return(self, value: str, indent: int) -> None:
        self.add(indent, "gen1->pc = rt::GEN_RETURNED;")
        self.add(indent, f"return {value};")

    def enter_row(self, row: int, indent: int) -> None:
        self.cur = row
        self.add(indent, f"cur1 = {row};")

    def flat_try(self, s: G.Try, indent: int) -> None:
        if s.finalbody:
            self.flat_finally(s, indent)
        else:
            self.flat_handlers(s, indent)

    def flat_finally(self, s: G.Try, indent: int) -> None:
        """As `try_`: the normal end and every jump out reach the label with the completion noted, the block runs there
        once, and the exception edge has its own copy, run with the exception as the one being handled."""
        parent = self.cur
        flag = self.aux("fin")
        self.int_slots.append(flag)
        after = self.aux("after")
        row = self.new_row(parent, self.clears_of(s.body + tuple(st for h in s.handlers for st in (*h.match, *h.body)) + s.orelse))
        ex = _Exit("finally", body=s.finalbody, flag=flag, restore=parent)
        self.add(indent, f"{flag} = 0;")
        self.enter_row(row, indent)
        self.exits.append(ex)
        self.flat_handlers(G.Try(s.body, s.handlers, s.orelse), indent)
        self.exits.pop()
        self.add(indent, f"{flag}_end:;")
        self.cur = parent
        self.add(indent, f"cur1 = {parent};")
        drops = self.drops.setdefault(parent, _Drops()) if _RETURN in ex.completions else None
        start = len(drops.loops) if drops else 0
        self.add(indent, "{")
        self.region(s.finalbody, indent + 1)
        self.add(indent, "}")
        if drops:
            drops.finals.extend(drops.loops[start:])
            del drops.loops[start:]
            drops.finals.extend(self.clears_of(s.finalbody))
            drops.flags.append(flag)
        for kind in sorted(ex.completions):
            self.add(indent, f"if ({flag} == {kind}) {{")
            self.leave(kind, len(self.exits) - 1, indent + 1)
            self.add(indent, "}")
        self.add(indent, f"goto {after};")
        # the exception edge
        self.add(indent, f"case {self.rows[row].pc}:;")
        inner = self.new_row(parent, self.clears_of(s.finalbody))
        self.add(indent, f"rt::gen_handling_push(gen1, {row});")
        self.enter_row(inner, indent)
        self.exits.append(_Exit("handling", row=row, restore=parent))
        self.handling.append(None)
        self.add(indent, "{")
        self.exception_copy_of(s.finalbody, indent + 1)
        self.add(indent, "}")
        self.handling.pop()
        self.exits.pop()
        self.cur = parent
        self.add(indent, f"cur1 = {parent};")
        self.add(indent, f"{{ rt::Ref keep = gen1->errors[{row}]->exc; std::uint64_t recorded = gen1->errors[{row}]->recorded; rt::gen_handling_pop(gen1, {row}); throw rt::PyError(std::move(keep), recorded); }}")
        self.add(indent, f"case {self.rows[inner].pc}:;")
        self.add(indent, f"rt::gen_handling_pop(gen1, {row});")
        self.add(indent, f"rt::gen_rethrow(gen1, {inner});")
        self.add(indent, f"{after}:;")

    def flat_handlers(self, s: G.Try, indent: int) -> None:
        if not s.handlers:
            self.add(indent, "{")
            self.region(s.body, indent + 1)
            self.add(indent, "}")
            return
        parent = self.cur
        after = self.aux("after")
        row = self.new_row(parent, self.clears_of(s.body))
        self.enter_row(row, indent)
        self.exits.append(_Exit("flat", restore=parent))
        self.add(indent, "{")
        self.region(s.body, indent + 1)
        self.add(indent, "}")
        self.exits.pop()
        self.cur = parent
        self.add(indent, f"cur1 = {parent};")
        if s.orelse:
            self.add(indent, "{")
            self.region(s.orelse, indent + 1)
            self.add(indent, "}")
        self.add(indent, f"goto {after};")
        # an exception arrived: the handlers run with it as the one being handled
        self.add(indent, f"case {self.rows[row].pc}:;")
        matching = tuple(f"t{n}" for n in sorted({n for h in s.handlers for n in _assigned(h.match)}, reverse=True))
        inner = self.new_row(parent, (*matching, *self.clears_of(tuple(st for h in s.handlers for st in h.body))))
        self.add(indent, f"rt::gen_handling_push(gen1, {row});")
        self.enter_row(inner, indent)
        self.exits.append(_Exit("handling", row=row, restore=parent))
        self.handling.append(f"(*gen1->errors[{row}])")
        self.flat_chain(s.handlers, 0, row, indent)
        self.handling.pop()
        self.exits.pop()
        self.cur = parent
        self.add(indent, f"rt::gen_handling_pop(gen1, {row});")
        self.add(indent, f"cur1 = {parent};")
        self.add(indent, f"goto {after};")
        self.add(indent, f"case {self.rows[inner].pc}:;")
        self.add(indent, f"rt::gen_handling_pop(gen1, {row});")
        self.add(indent, f"rt::gen_rethrow(gen1, {inner});")
        self.add(indent, f"{after}:;")

    def flat_chain(self, handlers: tuple[G.Handler, ...], i: int, row: int, indent: int) -> None:
        """`handlers`, where the exception is gen1's for the row. None matching: it goes on, as the handlers' own would."""
        exc = f"gen1->errors[{row}]->exc"
        if i == len(handlers):
            self.add(indent, f"throw rt::PyError(gen1->errors[{row}]->exc, gen1->errors[{row}]->recorded);")
            return
        h = handlers[i]
        self.add(indent, "{")
        for n in _assigned(h.match):             # a case label may follow in this block: nothing on the C++ stack
            self.slot(f"t{n}")
        self.block(h.match, indent + 1)
        if h.type is not None:
            self.add(indent + 1, f"if (rt::exception_matches({exc}.get(), {self.tn(h.type.n)}.get())) {{")
            self.add(indent + 2, f"{self.tn(h.type.n)} = Ref{{}};")
        else:
            self.add(indent + 1, "if (true) {")
        if h.name is not None:
            cleanup = (G.Store(h.name, G.Const(None)), G.Delete(h.name))
            self.add(indent + 2, self.store(h.name, f"Ref::share({exc}.get())"))
            parent = self.cur
            named = self.new_row(parent, self.clears_of(h.body))
            self.enter_row(named, indent + 2)
            self.exits.append(_Exit("flat", restore=parent))
            self.exits.append(_Exit("cleanup", body=cleanup))
            self.add(indent + 2, "{")
            self.region(h.body, indent + 3)
            self.add(indent + 2, "}")
            self.exits.pop()
            self.exits.pop()
            self.cur = parent
            self.add(indent + 2, f"cur1 = {parent};")
            done = self.aux("after")
            if G.falls_through(h.body):
                for st in cleanup:
                    self.stmt(st, indent + 2)
                self.add(indent + 2, f"goto {done};")
            self.add(indent + 2, f"case {self.rows[named].pc}:;")
            for st in cleanup:
                self.stmt(st, indent + 2)
            self.add(indent + 2, f"rt::gen_rethrow(gen1, {named});")
            self.add(indent + 2, f"{done}:;")
        else:
            self.add(indent + 2, "{")
            self.region(h.body, indent + 3)
            self.add(indent + 2, "}")
        self.add(indent + 1, "} else {")
        if h.type is not None:
            self.add(indent + 2, f"{self.tn(h.type.n)} = Ref{{}};")
        self.flat_chain(handlers, i + 1, row, indent + 2)
        self.add(indent + 1, "}")
        self.add(indent, "}")

    # ---- statements ------------------------------------------------------------------------------

    def add(self, indent: int, text: str) -> None:
        self.out.append("    " * indent + text)

    def look(self, indent: int) -> None:
        """Where CPython's eval loop looks for signals at a frame's start (RESUME). None in a prelude unit (design item
        2): the prelude stands for CPython's C, and for its importlib, whose looks a compiled program does not repeat;
        nor in a library module that stands for a C accelerator (pipeline/build.py, STAND_FOR_C)."""
        if self.looks:
            self.add(indent, "BELLA_LOOK();")

    def region(self, body: tuple[G.Stmt, ...], indent: int, loops: dict[int, tuple[list[str], int]] | None = None) -> None:
        """A block that owns its temporaries: declared here, so unwinding destroys them. `loops`: a function body's loop
        regions, by the statement each begins at (`loops`): the region's C++ there, which jumps past the boxed loop it stands
        for to `after_<start>`, and the boxed loop labelled after its range load, where the region's guard resumes it; no
        goto crosses a declaration, the temporaries being declared first."""
        temps = sorted(n for n in _assigned(body) if n not in self.views and n not in self.truths)
        self.bools(body, indent)
        if temps and self.flat and _yields(body):
            for n in temps:
                self.slot(f"t{n}")
        elif temps:
            self.add(indent, "Ref " + ", ".join(f"t{s}" for s in sorted({self.tnames.get(n, n) for n in temps})) + ";")
        if not loops:
            self.block(body, indent)
            return
        ends = {end: start for start, (_, end) in loops.items()}
        k = 0
        while k < len(body):
            if k in loops:
                self.out.extend(loops[k][0])
            if k - 1 in loops:
                self.add(0, f"boxed_{k}:;")
            # a counted loop here too, where no label of the boxed body stands inside its statements and no region stands
            # for it (a jump to such a label would pass the counter's making)
            n = _counted_range(body, k, self.range_loads)
            if (n and not any(j in loops or j - 1 in loops for j in range(k + 1, k + n))
                    and not any(j in ends for j in range(k, k + n))):
                self.counted_range(body[k:k + n], indent)
                k += n
                continue
            # an identity or a membership test here too, where no label of the boxed body stands inside its statements (a
            # truth whose span a label stands in is no machine bool, `_truths`' barriers; a `bool taken` has no
            # initialiser, so a jump to a later label may pass its declaration, as it passes a counter's)
            n = _branch_on_order(body, k, self.truths)
            first = body[k]
            if (n and isinstance(first, G.Let) and isinstance(first.op, G.Compare) and first.op.op not in _ORDERINGS
                    and not any(j in loops or j - 1 in loops for j in range(k + 1, k + n)) and not any(j in ends for j in range(k, k + n))):
                self.branch_on_order(body[k:k + n], indent)
                k += n
                continue
            self.stmt(body[k], indent)
            if k in ends:
                self.add(0, f"after_{ends[k]}:;")
            k += 1

    # ---- typed bodies (phase 2, the integer-loop slice; docs/typed-slice.md) ----

    def typed(self, c: G.Code, marked: bool = False) -> tuple[list[str], frozenset[int]] | None:
        """A function's typed body as C++ lines (pipeline/l3, pipeline/l4; wf4 checked), and the boxed body's statements its
        guards resume at; None where it has none (most code: the slice types integer loops)."""
        if (self.prelude or self.unseen or self.inlined or c.kind != "function" or _direct(c) or c.qualname in self.refuse
                or not typed_paths()):
            return None
        tb = typed_body(c, self.direct_arity, self.method_arity, self.init_arity, entry=id(c) in self.entered)
        if tb is None:
            return None
        tree = typed_cpp(tb, self.unit(c, marked))
        _wf4.check(tree, self.typed_known(tb.handed_temps), {f"boxed_{k}" for k in tb.resumes}, self.typed_bodies(), marked=marked)
        return _printer.stmts(tree, 1), tb.resumes

    def loops(self, c: G.Code) -> dict[int, tuple[list[str], int]]:
        """A function with no typed body: its loop regions (pipeline/l3, the pass loop-regions; C3, Question 89's 1 B) as C++
        lines (wf4 checked), by the statement each begins at, with the statement of the loop each stands for."""
        if (self.prelude or self.unseen or self.inlined or c.kind != "function" or _direct(c) or c.qualname in self.refuse
                or not typed_paths()):
            return {}
        out: dict[int, tuple[list[str], int]] = {}
        for r in loop_regions(c, self.direct_arity, self.method_arity, self.init_arity):
            tree = region_cpp(r, self.unit(c, self.marked), c.qualname)
            _wf4.check(tree, self.typed_known(r.handed_temps), {f"boxed_{r.start + 1}", f"after_{r.start}"}, self.typed_bodies(),
                       marked=self.marked)
            out[r.start] = (_printer.stmts(tree, 1), r.end)
        return out

    def unit(self, c: G.Code, marked: bool) -> Unit:
        """What the typed lowering's C++ knows of this unit and function: its names, globals, labels and direct entries."""
        def global_args(name: str) -> tuple[_C.CExpr, ...]:
            if not self.cells:
                return (_C.CName(self.name(name)),)
            layout, index, interned = self.cell(name).split(", ")
            return _C.CName(layout), _C.CInt(int(index)), _C.CName(interned)
        return Unit(local=lambda n: self.vars[n], global_args=global_args, label=lambda k: f"boxed_{k}", looks=self.looks,
                    direct=self.direct_names.get, global_load="rt::load_global_cell" if self.cells else "rt::load_global",
                    returns="rt::Owned" if id(c) in self.direct_bodies else "Ref", marked=marked, boxed_temp=self.tn,
                    attr=self.name, method=self.direct_methods.get, init=self.direct_inits.get, constant=self.const,
                    receiver_locals=fast_locals(c) if views_on() else frozenset())

    def typed_known(self, handed: frozenset[int]) -> set[str]:
        """The names a typed body or region uses without declaring them (wf4)."""
        return {*self.vars.values(), "frame", "M", "GLOBALS", *self.names.values(), *self.consts.values(),
                *(f.cname for f in self.functions), *(self.tn(n) for n in handed), *self.direct_bodies.values()}

    def typed_bodies(self) -> dict[str, int]:
        """The unit's direct entries a typed call may name, each with its number of arguments: the function, then each one."""
        return {body: 1 + len(self.by_code[code].code.params) for code, body in self.direct_bodies.items()}

    def plan_direct(self) -> None:
        """The unit's functions a typed body's call may enter directly: a module-level `def` whose name the module's own code
        stores once, by it, with positional parameters only and no cells, that has a typed body of its own (which may itself
        call such functions: settled by dropping, until none drops, those whose typed body the plan does not give). The guard
        at each call keeps it exact whatever the program does to the name."""
        self.direct_bodies: dict[int, str] = {}                  # id(code) -> its body's C++ name
        self.direct_names: dict[str, tuple[str, str]] = {}      # global name -> (its code's record, its body's C++ name)
        self.direct_arity: dict[str, int] = {}
        # the methods row (Question 87): a method of the unit's classes by the receiver's type and its name, and a class's
        # __init__ by the class's global name, each (its code's record, its body's C++ name); a code entered directly
        self.direct_methods: dict[tuple[str, str], tuple[str, str]] = {}
        self.direct_inits: dict[str, tuple[str, str]] = {}
        self.method_arity: dict[tuple[str, str], int] = {}
        self.init_arity: dict[str, int] = {}
        self.entered: set[int] = set()
        if self.prelude or self.unseen or not typed_paths():
            return
        made: dict[int, G.Code] = {}
        stores: dict[str, list[G.Code | None]] = {}
        for st in self.module.code.body:
            if isinstance(st, G.Let) and isinstance(st.op, G.MakeFunction):
                made[st.t.n] = st.op.code
            elif isinstance(st, G.Store) and st.ref.kind in ("name", "global"):
                stores.setdefault(st.ref.id, []).append(made.get(st.value.n) if isinstance(st.value, G.Temp) else None)
        candidates: dict[str, G.Code] = {}
        for name, codes in stores.items():
            code = codes[0] if len(codes) == 1 else None
            if (code is not None and code.kind == "function" and not code.cellvars and not code.freevars and id(code) in self.by_code
                    and all(p.kind in ("positional-only", "positional-or-keyword") for p in code.params)
                    and not dict(code.meta).get("inlined", False) and code.qualname not in self.refuse):
                candidates[name] = code
        arity = {name: len(code.params) for name, code in candidates.items()}
        methods, inits = self.class_methods(made, stores)
        method_arity = {key: len(code.params) for key, code in methods.items()}
        init_arity = {name: len(code.params) for name, code in inits.items()}
        # a method or __init__ is entered directly only where a typed body's call does (so its own typed body needs no loop or
        # call of its own): settled with the rest, by dropping what has no typed body and keeping what some typed body targets
        used_m: set[tuple[str, str]] = set()
        used_i: set[str] = set()
        while True:
            bodies = {name: typed_body(candidates[name], arity, method_arity, init_arity) for name in arity}
            mbodies = {key: typed_body(methods[key], arity, method_arity, init_arity, entry=key in used_m) for key in method_arity}
            ibodies = {name: typed_body(inits[name], arity, method_arity, init_arity, entry=name in used_i) for name in init_arity}
            now_m, now_i = _targets(b for b in (*bodies.values(), *mbodies.values(), *ibodies.values()) if b is not None)
            keep = {name: n for name, n in arity.items() if bodies[name] is not None}
            keep_m = {key: n for key, n in method_arity.items() if mbodies[key] is not None or key in now_m}
            keep_i = {name: n for name, n in init_arity.items() if ibodies[name] is not None or name in now_i}
            if (keep, keep_m, keep_i, now_m, now_i) == (arity, method_arity, init_arity, used_m, used_i):
                break
            arity, method_arity, init_arity, used_m, used_i = keep, keep_m, keep_i, now_m & set(keep_m), now_i & set(keep_i)
        # a target must have a body of its own to enter: what no typed body has goes
        method_arity = {key: n for key, n in method_arity.items() if mbodies[key] is not None}
        init_arity = {name: n for name, n in init_arity.items() if ibodies[name] is not None}
        self.direct_arity, self.method_arity, self.init_arity = arity, method_arity, init_arity
        self.entered = {id(methods[k]) for k in used_m if k in method_arity} | {id(inits[k]) for k in used_i if k in init_arity}

        def body_of(code: G.Code) -> tuple[str, str]:
            if id(code) not in self.direct_bodies:
                self.direct_bodies[id(code)] = self.unique("f_" + _ident(code.qualname) + "_body")
            return self.by_code[id(code)].cname, self.direct_bodies[id(code)]
        for name in arity:
            self.direct_names[name] = body_of(candidates[name])
        for key in method_arity:
            self.direct_methods[key] = body_of(methods[key])
        for name in init_arity:
            self.direct_inits[name] = body_of(inits[name])

    def class_methods(self, made: dict[int, G.Code], stores: dict[str, list[G.Code | None]]) -> tuple[
            dict[tuple[str, str], G.Code], dict[str, G.Code]]:
        """The methods a typed body's call may enter directly (the methods row, Question 87): of a class the main module's own
        code makes once at its top level (`class X:` with no keywords, its name stored once, by it), each function its body
        stores once under a name, by its `def`, with positional parameters only and no cells, keyed by the oracle's type of
        the class (`__main__.X`) and the name; and the classes whose `__init__` is one of them, by their global name. The guard
        at each call (the site's entry, the class's own) keeps it exact whatever the program does to the class."""
        methods: dict[tuple[str, str], G.Code] = {}
        inits: dict[str, G.Code] = {}
        if self.namespace != "bella::m_main":     # the vocabulary's types name the main program's classes `__main__.X`
            return methods, inits
        built: dict[int, G.Code] = {}            # the temporary a class statement's call made: its body's code
        loads: dict[int, str] = {}               # a temporary that holds a global's value: the name
        classes: set[str] = set()                # the classes so far whose bases are such classes alone (the vocabulary's)
        for st in self.module.code.body:
            if isinstance(st, G.Let) and isinstance(st.op, G.Load) and st.op.ref.kind in ("name", "global"):
                loads[st.t.n] = st.op.ref.id
            if (isinstance(st, G.Let) and isinstance(st.op, G.Call) and not st.op.kw and len(st.op.args) >= 2
                    and isinstance(st.op.args[0], G.Temp) and st.op.args[0].n in made and made[st.op.args[0].n].kind == "classbody"
                    and all(isinstance(b, G.Temp) and loads.get(b.n) in classes for b in st.op.args[2:])):
                built[st.t.n] = made[st.op.args[0].n]
            if isinstance(st, G.Store) and isinstance(st.value, G.Temp) and st.value.n in built:
                classes.add(st.ref.id)
        for st in self.module.code.body:
            if not (isinstance(st, G.Store) and st.ref.kind in ("name", "global") and isinstance(st.value, G.Temp)
                    and st.value.n in built and len(stores.get(st.ref.id, [])) == 1):
                continue
            body = built[st.value.n]
            if body.qualname != st.ref.id:
                continue
            defs: dict[int, G.Code] = {}
            named: dict[str, list[G.Code | None]] = {}
            for s in body.body:
                if isinstance(s, G.Let) and isinstance(s.op, G.MakeFunction):
                    defs[s.t.n] = s.op.code
                elif isinstance(s, (G.Store, G.Delete)) and s.ref.kind == "name":
                    value = s.value if isinstance(s, G.Store) else None
                    named.setdefault(s.ref.id, []).append(defs.get(value.n) if isinstance(value, G.Temp) else None)
            for m, codes in named.items():
                code = codes[0] if len(codes) == 1 else None
                if (code is not None and code.kind == "function" and not code.cellvars and not code.freevars
                        and id(code) in self.by_code and code.params
                        and all(p.kind in ("positional-only", "positional-or-keyword") for p in code.params)
                        and not dict(code.meta).get("inlined", False) and code.qualname not in self.refuse):
                    methods[(f"__main__.{st.ref.id}", m)] = code
                    if m == "__init__":
                        inits[st.ref.id] = code
        return methods, inits

    def bools(self, body: tuple[G.Stmt, ...], indent: int) -> None:
        """A region's truths (`_truths`), declared where its temporaries are: machine bools, each assigned before it is read."""
        names = sorted({self.tnames.get(n, n) for n in _assigned(body) if n in self.truths})
        if names:
            self.add(indent, "bool " + ", ".join(f"truth{s}" for s in names) + ";")

    def typed_region(self, body: tuple[G.Stmt, ...], typed: list[str], resumes: frozenset[int]) -> None:
        """The function's body with a typed body: the typed body (which returns), then the boxed body, labelled where a guard of
        the typed body resumes it. A goto may cross no declaration, so the boxed body's temporaries are declared before the
        typed body where a guard resumes inside the boxed body (a loop's), and after the entry's label where none does: then a
        typed return lets go of no empty temporary (each `Ref`'s destructor is a call in the boxed code)."""
        temps = sorted(n for n in _assigned(body) if n not in self.views and n not in self.truths)
        self.bools(body, 1)                      # no initialiser: a goto may cross them
        declare = "Ref " + ", ".join(f"t{s}" for s in sorted({self.tnames.get(n, n) for n in temps})) + ";" if temps else None
        entry_only = resumes <= {0}
        if declare and not entry_only:
            self.add(1, declare)
        self.out.extend(typed)
        self.add(1, "// the boxed body: what runs when a guard of the typed body does not hold")
        for k, st in enumerate(body):
            if k in resumes:
                self.add(0, f"boxed_{k}:;")
            if k == 0 and declare and entry_only:
                self.add(1, declare)
            self.stmt(st, 1)

    def exception_copy_of(self, body: tuple[G.Stmt, ...], indent: int) -> None:
        """A finally block's copy for the exception. CPython has one too, laid out with the code only an exception
        reaches (push_cold_blocks_to_end), and ending in RERAISE: a loop in it leaves to that code, forward, so its
        breaks never look (a break in a finally block that leaves it is refused, D-10, so a break here is such a
        loop's). Every other copy is the one break CPython has, and L2's Break.looks is the answer for it."""
        self.exception_copy += 1
        self.region(body, indent)
        self.exception_copy -= 1

    def block(self, body: tuple[G.Stmt, ...], indent: int) -> None:
        k = 0
        while k < len(body):
            n = _branch_on_order(body, k, self.truths)
            if n:
                self.branch_on_order(body[k:k + n], indent)
            elif n := _counted_range(body, k, self.range_loads):
                self.counted_range(body[k:k + n], indent)
            elif isinstance(s := body[k], G.Let) and isinstance(s.op, G.Load) and s.t.n in self.counted:
                # The hidden iterator is empty when counted. Only the ordinary path loads and deletes it.
                assert body[k + 1] == G.Delete(s.op.ref)
                self.add(indent, f"if (!{self.counted[s.t.n][0]}) {{")
                self.stmt(s, indent + 1)
                self.stmt(body[k + 1], indent + 1)
                self.add(indent, "}")
                n = 2
            else:
                self.stmt(body[k], indent)
            k += n or 1

    def counted_range(self, window: tuple[G.Stmt, ...], indent: int) -> None:
        """A `for` over a call of `range` written in the statement (`_counted_range`): where the object the name gave is the
        built-in type and each argument an immediate int, the loop runs on a counter (rt::range_here, rt::range_step) and
        neither the range nor its iterator is made. On a miss emit the call, iteration and release as written.
        For a comprehension the direct call takes the flag and counter alongside the iterator (empty on a hit). The loop itself is written once, as it is: only its `ForNext` asks which (`op`), so its exits, its `else`,
        its looks and the release of the iterator's temporary, empty when counted, are the ones every loop has. What the
        call would have taken is let go of where it would have been taken, in the hand-over's order: the arguments'
        temporaries last to first, then the callable (rt::Handed). The counter's variables have no initialiser, so a jump
        may pass their declaration (a `finally` block's, a loop region's)."""
        call, it, release = window[:3]
        last = window[-1]
        assert isinstance(call, G.Let) and isinstance(call.op, G.Call) and isinstance(call.op.func, G.Temp)
        assert isinstance(it, G.Let)
        number = self.fresh()
        counted, at, step, left = (f"rng{number}_{part}" for part in ("on", "at", "step", "left"))
        assert all(_COMPILER_NAME.match(name) for name in (counted, at, step, left))
        self.add(indent, f"bool {counted};")
        self.add(indent, f"std::int64_t {at}, {step}, {left};")
        given = ", ".join(self.atom(x) for x in call.op.args)
        self.add(indent, f"{counted} = rt::range_here({self.atom(call.op.func)}, {{{given}}}, {at}, {step}, {left});")
        self.add(indent, f"if ({counted}) {{")
        for i in sorted((i for i in call.op.moved if i >= 0), reverse=True):
            x = call.op.args[i]
            if isinstance(x, G.Temp):
                self.add(indent + 1, f"{self.tn(x.n)} = Ref{{}};")
        self.add(indent + 1, f"{self.tn(call.op.func.n)} = Ref{{}};")
        self.add(indent, "} else {")
        for s in (call, it, release):
            self.stmt(s, indent + 1)
        if isinstance(last, G.Let):
            # A comprehension takes the three words by value even on a miss. range_here left them unset there.
            assert isinstance(last.op, G.CallInlined)
            self.add(indent + 1, f"{at} = {step} = {left} = 0;")
            # collect places the enclosing code before its helpers, and emit writes declarations after the bodies.
            self.by_code[id(last.op.code)].first = _first_iterator(last.op.code)
        self.add(indent, "}")
        self.counted[it.t.n] = (counted, at, step, left)
        for s in window[3:]:
            self.stmt(s, indent)
        del self.counted[it.t.n]

    def branch_on_order(self, window: tuple[G.Stmt, ...], indent: int) -> None:
        """A comparison whose answer only decides a branch (`_branch_on_order`): two plain numbers' order is the branch
        (rt::order_here: two immediate ints or two floats in the word, whose answer would be True or False itself, with no
        truth to ask and nothing to let go of); for any other operands the statements as they are, from the start. The
        operands' releases are written in both arms, where they are, so a temporary is the same after either."""
        first = window[0]
        assert isinstance(first, G.Let) and isinstance(first.op, G.Compare)
        if first.op.op in _IDENTITY:             # IS_OP: the answer is the two words compared, and the operands' releases
            same = f"{_IDENTITY[first.op.op]}rt::is_here({self.atom(first.op.a)}, {self.atom(first.op.b)})"
            if not isinstance(window[-1], G.If):
                truth = window[-2]
                assert isinstance(truth, G.Let)
                self.add(indent, f"{self.cn(truth.t.n)} = {same};")
                for r in window[1:-2]:
                    self.stmt(r, indent)
                return
            test = window[-1]
            taken = self.aux("taken")
            self.add(indent, f"bool {taken};")   # no initialiser, as an ordering's: a goto to a label below may cross it
            self.add(indent, f"{taken} = {same};")
            for r in window[1:-3]:
                self.stmt(r, indent)
            self.branch(taken, test.body, test.orelse, indent)
            return
        asked = (f"rt::in_here<{_MEMBERSHIP[first.op.op]}>" if first.op.op in _MEMBERSHIP
                 else f"rt::order_here<rt::CmpOp::{_COMPARE[first.op.op]}>")
        if not isinstance(window[-1], G.If):     # the truth is a machine bool, which the comparison answers itself
            compare, releases, truth = window[0], window[1:-2], window[-2]
            assert isinstance(compare, G.Let) and isinstance(compare.op, G.Compare) and isinstance(truth, G.Let)
            here = f"{asked}({self.atom(compare.op.a)}, {self.atom(compare.op.b)}, {self.cn(truth.t.n)})"
            if any(not (isinstance(r, G.Release) and r.t.n in self.views) for r in releases):
                self.add(indent, f"if ({here}) {{")
                for r in releases:
                    self.stmt(r, indent + 1)
                self.add(indent, "} else {")
            else:                                # nothing to let go of where the comparison answered
                self.add(indent, f"if (!{here}) {{")
            for st in window:
                self.stmt(st, indent + 1)
            self.add(indent, "}")
            return
        compare, releases, test = window[0], window[1:-3], window[-1]
        assert isinstance(compare, G.Let) and isinstance(compare.op, G.Compare) and isinstance(test, G.If)
        taken = self.aux("taken")
        self.add(indent, f"bool {taken};")
        self.add(indent, f"if ({asked}({self.atom(compare.op.a)}, {self.atom(compare.op.b)}, {taken})) {{")
        for r in releases:
            self.stmt(r, indent + 1)
        self.add(indent, "} else {")
        for st in window[:-1]:
            self.stmt(st, indent + 1)
        self.add(indent + 1, f"{taken} = rt::test({self.tn(test.test.n)});")
        self.add(indent, "}")
        self.branch(taken, test.body, test.orelse, indent)

    def branch(self, test: str, body: tuple[G.Stmt, ...], orelse: tuple[G.Stmt, ...], indent: int) -> None:
        self.add(indent, f"if ({test}) {{")
        self.block(body, indent + 1)
        if orelse:
            self.add(indent, "} else {")
            self.block(orelse, indent + 1)
        self.add(indent, "}")

    def stmt(self, s: G.Stmt, indent: int) -> None:
        a = self.atom
        match s:
            case G.Line(n):
                self.add(indent, f"frame.line = {n};" + (" rt::detail::enclosing_line(frame, frame.line);" if self.inlined else ""))
            case G.Let(t, G.Yield(value)) if self.flat:
                self.yield_(value, f"{self.tn(t.n)} = std::move(gen1->sent);", indent)
            case G.Do(G.Yield(value)) if self.flat:
                self.yield_(value, "gen1->sent = Ref{};", indent)
            case G.Let(t, G.YieldFrom(value)) if self.flat:
                self.yield_from(value, f"{self.tn(t.n)} = std::move(gen1->sent);", indent)
            case G.Do(G.YieldFrom(value)) if self.flat:
                self.yield_from(value, "gen1->sent = Ref{};", indent)
            case G.Let(t, G.Load(ref, bound=bound)) if t.n in self.views:
                if not bound:                    # the test stays at the load, before any effects in the span
                    self.add(indent, f"rt::bound({self.vars[ref.id]}, {c_string(ref.id)});")
            case G.Let(t, op) if t.n in self.truths:
                self.add(indent, f"{self.cn(t.n)} = {self.truth(op)};")
            case G.Let(t, op):
                self.add(indent, f"{self.tn(t.n)} = {self.op(op)};")
            case G.Do(op):
                self.add(indent, f"{self.op(op)};")
            case G.Release(t, _) if t.n in self.views or t.n in self.truths:
                pass                             # a view took nothing, and a truth holds nothing
            case G.Release(t, held):
                self.add(indent, f"rt::release_held({self.tn(t.n)});" if held else f"{self.tn(t.n)} = Ref{{}};")
            case G.Store(ref, value):
                self.add(indent, self.store(ref, self.take(value)))
            case G.Delete(ref):
                self.add(indent, self.delete(ref))
            case G.Unpack(targets, value, star):
                # UNPACK_SEQUENCE pops its source: it dies after the unpack, before the targets
                # are used (review 2026-11-03, A9-7)
                arr = self.aux("u")
                self.add(indent, f"{{ Ref {arr}[{len(targets)}]; rt::unpack({self.atom(value)}, {arr}, {star});")
                if isinstance(value, G.Temp):
                    self.add(indent + 1, f"{self.tn(value.n)} = Ref{{}};")
                for i, t in enumerate(targets):
                    self.add(indent + 1, f"{self.tn(t.n)} = std::move({arr}[{i}]);")
                self.add(indent, "}")
            case G.If(test, body, orelse) if test.n in self.truths:
                self.branch(self.cn(test.n), body, orelse, indent)
            case G.If(test, body, orelse):
                self.branch(f"rt::test({self.tn(test.n)})", body, orelse, indent)
            case G.IfEnd(t, body, orelse):
                self.add(indent, f"if (rt::is_end({self.tn(t.n)})) {{")
                self.block(body, indent + 1)
                if orelse:
                    self.add(indent, "} else {")
                    self.block(orelse, indent + 1)
                self.add(indent, "}")
            case G.Loop(body, holds, orelse):
                ended = self.aux("ended") if orelse else None
                if ended and self.flat:
                    self.int_slots.append(ended)
                    self.add(indent, f"{ended} = 0;")
                elif ended:
                    self.add(indent, f"bool {ended} = false;")
                # JUMP_BACKWARD looks: after the body and at `continue`, never before the first turn or on the way
                # out, and outside every try of the body: a for statement's third expression, exactly. A body that
                # always returns, raises or breaks has no jump back
                turns = self.looks and (G.falls_through(body) or G.leaves_by(body, G.Continue))
                loop = _Exit("loop", holds=holds, ended=ended)
                # a break CPython compiles backward looks after the unwinding, at the jump; here that is after the loop,
                # outside the handler's catch, before the else test and what follows (the flag says which break left).
                # A loop in a finally block has two copies here as in CPython; in the exception's, its breaks jump forward
                if self.looks and not self.exception_copy and _looking_break(body):
                    self.brokes += 1
                    loop.broke = f"broke{self.brokes}"
                    if self.flat:
                        self.int_slots.append(loop.broke)
                        self.add(indent, f"{loop.broke} = 0;")
                    else:
                        self.add(indent, f"bool {loop.broke} = false;")
                synthetic = _synthetic_stored(body, self.hidden) if holds and self.hidden else set()
                flat_loop = self.flat and bool(synthetic) and _yields(body)
                inner = indent
                if synthetic and not flat_loop:
                    self.add(indent, "try {")
                    inner += 1
                self.add(inner, "for (;; BELLA_LOOK()) {" if turns else "for (;;) {")
                self.exits.append(loop)
                self.block(body, inner + 1)
                self.exits.pop()
                self.add(inner, "}")
                if flat_loop:
                    # Append after the inner loops, before the enclosing row drops its own values.
                    drops = self.drops.setdefault(self.cur, _Drops())
                    drops.loops.extend(self.clears_of(body))
                    drops.loops.extend(self.tn(h.n) for h in holds)
                elif synthetic:
                    self.add(indent, "} catch (...) {")
                    # The enclosing region still owns these slots. As in region(), omit views and bools, and
                    # use the actual declaration order, since several temporaries may share one slot.
                    slots = {self.tnames.get(n, n) for n in _assigned(body) if n not in self.views and n not in self.truths}
                    for slot in sorted(slots, reverse=True):
                        self.add(indent + 1, f"t{slot} = Ref{{}};")
                    for name in sorted(synthetic, key=_creation, reverse=True):
                        self.add(indent + 1, f"{self.vars[name]} = rt::none_ref();")
                    for h in holds:
                        self.add(indent + 1, f"{self.tn(h.n)} = Ref{{}};")
                    self.add(indent + 1, "throw;")
                    self.add(indent, "}")
                if loop.broke:
                    self.add(indent, f"if ({loop.broke}) BELLA_LOOK();")
                if ended:
                    self.add(indent, f"if ({ended}) {{")
                    self.block(orelse, indent + 1)
                    self.add(indent, "}")
            case G.EndLoop():
                self.leave(_ENDLOOP, len(self.exits) - 1, indent)
            case G.Break(looks):
                loop = next(ex for ex in reversed(self.exits) if ex.kind == "loop")
                self.leave(_LOOKBREAK if looks and loop.broke else _BREAK, len(self.exits) - 1, indent)
            case G.Continue():
                self.leave(_CONTINUE, len(self.exits) - 1, indent)
            case G.Return(value):
                if any(ex.kind == "finally" for ex in self.exits):
                    self.add(indent, f"ret = {self.take(value)};")
                    self.leave(_RETURN, len(self.exits) - 1, indent)
                else:
                    for ex in reversed(self.exits):
                        if ex.kind == "loop":
                            for h in ex.holds:
                                self.add(indent, f"{self.tn(h.n)} = Ref{{}};")
                        else:
                            self.cleanup_inline(ex, indent)
                    if self.flat:
                        self.gen_return(self.take(value), indent)
                    else:
                        taken = self.take(value)
                        # the value an atom's, made without raising after the mark: a temporary moved, a constant shared. A
                        # constant no build can make stops there by name, which is no return: no mark (review A79)
                        if self.marked and "rt::unsupported_constant(" not in taken:
                            self.add(indent, "frame.returning();")
                        self.add(indent, f"return {taken};")
            case G.Raise(exc, cause, has_cause):
                if exc is None:
                    self.add(indent, "rt::reraise();")
                else:
                    self.add(indent, f"rt::raise_type({a(exc)}, {a(cause)}, {str(has_cause).lower()});")
            case G.Try():
                self.try_(s, indent)
            case _:
                raise Unsupported(f"the C++ emitter: statement {type(s).__name__}")

    def leave(self, kind: int, start: int, indent: int) -> None:
        """A return, break, continue or loop end on its way out, from exit `start` outward: a
        handler's `e = None; del e` inline (it cannot raise), a loop's held temporaries released
        where L2 says, and at the first `finally` a jump past its try with the completion noted,
        so that the block runs once, outside the try's own catch (review 2026-11-03, A9-5)."""
        for i in range(start, -1, -1):
            ex = self.exits[i]
            if ex.kind in ("cleanup", "flat", "handling"):
                self.cleanup_inline(ex, indent)
                continue
            if ex.kind == "finally":
                ex.completions.add(kind)
                self.add(indent, f"{ex.flag} = {kind}; goto {ex.flag}_end;")
                return
            # a loop
            if kind == _RETURN:
                for h in ex.holds:
                    self.add(indent, f"{self.tn(h.n)} = Ref{{}};")
                continue
            if kind in (_BREAK, _LOOKBREAK, _ENDLOOP):
                for h in ex.holds:
                    self.add(indent, f"{self.tn(h.n)} = Ref{{}};")
            if kind == _ENDLOOP and ex.ended:
                self.add(indent, f"{ex.ended} = true;")
            if kind == _LOOKBREAK:
                assert ex.broke, "a break that looks the loop did not expect"
                self.add(indent, f"{ex.broke} = true;")
            self.add(indent, "continue;" if kind == _CONTINUE else "break;")
            return
        assert kind == _RETURN, "a break or continue outside a loop"
        if self.flat:
            self.gen_return("std::move(ret)", indent)
        else:
            self.add(indent, "return ret;")

    def cleanup_inline(self, ex: _Exit, indent: int) -> None:
        if ex.kind == "cleanup":
            for st in ex.body:
                self.stmt(st, indent)
        elif ex.kind == "flat":                  # a generator's try, left by a jump: its row no longer applies
            self.add(indent, f"cur1 = {ex.restore};")
        elif ex.kind == "handling":              # and a handler's: the exception is no longer being handled
            self.add(indent, f"rt::gen_handling_pop(gen1, {ex.row});")
            self.add(indent, f"cur1 = {ex.restore};")

    def try_(self, s: G.Try, indent: int) -> None:
        if self.flat and _yields((s,)):
            self.flat_try(s, indent)
            return
        if self.flat:                            # a case label may follow: what it declares stays in a block of its own
            self.add(indent, "{")
            self.plain_try(s, indent + 1)
            self.add(indent, "}")
            return
        self.plain_try(s, indent)

    def plain_try(self, s: G.Try, indent: int) -> None:
        if not s.finalbody:
            self.try_handlers(s, indent)
            return
        # try/finally. The normal end, and every return, break or continue leaving the try, reach
        # the label after it with the completion noted; the block runs there once, outside the
        # catch, and the completion goes on outward. On the exception edge the block runs with
        # the exception as the one being handled (a bare raise re-raises it, a new exception
        # takes it as __context__), then it propagates (A9-5, A9-6).
        flag = self.aux("fin")
        ex = _Exit("finally", body=s.finalbody, flag=flag)
        self.add(indent, "{")
        self.add(indent + 1, f"int {flag} = 0;                            // how the try was left")
        self.add(indent + 1, "try {")
        self.exits.append(ex)
        self.try_handlers(G.Try(s.body, s.handlers, s.orelse), indent + 2)
        self.exits.pop()
        e = self.aux("e")
        self.add(indent + 1, f"}} catch (rt::PyError& {e}) {{")
        self.add(indent + 2, f"frame.arrived({e});                     // recorded where it arrived (RL-221)")
        for name in sorted(_synthetic_stored(s.body, self.hidden), key=_creation, reverse=True):
            self.add(indent + 2, f"{self.vars[name]} = rt::none_ref();")   # stack values (RL-186)
        self.add(indent + 2, f"rt::Handling {self.aux('h')}({e}.exc);")
        self.handling.append(None)
        self.add(indent + 2, "{")
        self.exception_copy_of(s.finalbody, indent + 3)
        self.add(indent + 2, "}")
        self.handling.pop()
        self.add(indent + 2, f"rt::rethrow({e});")
        self.add(indent + 1, "}")
        self.add(indent + 1, f"{flag}_end:")
        returning = _RETURN in ex.completions
        self.add(indent + 1, "try {" if returning else "{")
        self.region(s.finalbody, indent + 2)
        if returning:
            # Only an exception leaving the block cancels the return. The block's Refs have unwound already.
            self.add(indent + 1, "} catch (...) {")
            for name in sorted(_synthetic_stored(s.finalbody, self.hidden), key=_creation, reverse=True):
                self.add(indent + 2, f"{self.vars[name]} = rt::none_ref();")
            self.add(indent + 2, f"if ({flag} == {_RETURN}) ret = Ref{{}};")
            self.add(indent + 2, "throw;")
        self.add(indent + 1, "}")
        for kind in sorted(ex.completions):
            self.add(indent + 1, f"if ({flag} == {kind}) {{")
            self.leave(kind, len(self.exits) - 1, indent + 2)
            self.add(indent + 1, "}")
        self.add(indent, "}")

    def try_handlers(self, s: G.Try, indent: int) -> None:
        if not s.handlers:
            self.add(indent, "{")
            self.region(s.body, indent + 1)
            self.add(indent, "}")
            return
        raised = self.aux("raised")
        e = self.aux("e")
        if s.orelse:
            self.add(indent, f"bool {raised} = false;")
        self.add(indent, "try {")
        self.region(s.body, indent + 1)
        self.add(indent, f"}} catch (rt::PyError& {e}) {{")
        self.add(indent + 1, f"frame.arrived({e});                     // recorded where it arrived (RL-221)")
        synthetic = sorted(_synthetic_stored(s.body, self.hidden), key=_creation, reverse=True)
        for name in synthetic:                   # stack values die during unwinding (RL-186)
            self.add(indent + 1, f"{self.vars[name]} = rt::none_ref();")
        if s.orelse:
            self.add(indent + 1, f"{raised} = true;")
        self.add(indent + 1, f"rt::Handling {self.aux('h')}({e}.exc);")
        self.handling.append(e)
        self.handlers(s.handlers, 0, e, indent + 1)
        self.handling.pop()
        self.add(indent, "}")
        if s.orelse:
            self.add(indent, f"if (!{raised}) {{")
            self.region(s.orelse, indent + 1)
            self.add(indent, "}")

    def handlers(self, handlers: tuple[G.Handler, ...], i: int, exc: str, indent: int) -> None:
        if i == len(handlers):
            self.add(indent, f"rt::rethrow({exc});")
            return
        h = handlers[i]
        self.add(indent, "{")
        self.region(h.match, indent + 1) if h.match else None
        matched = self.aux("h")
        if h.type is not None:
            self.add(indent + 1, f"bool {matched} = rt::exception_matches({exc}.exc.get(), {self.tn(h.type.n)}.get());")
            self.add(indent + 1, f"{self.tn(h.type.n)} = Ref{{}};")
        else:
            self.add(indent + 1, f"bool {matched} = true;")
        self.add(indent + 1, f"if ({matched}) {{")
        if h.name is not None:
            cleanup = (G.Store(h.name, G.Const(None)), G.Delete(h.name))
            self.add(indent + 2, self.store(h.name, f"Ref::share({exc}.exc.get())"))
            ex = _Exit("cleanup", body=cleanup)
            self.add(indent + 2, "try {")
            self.exits.append(ex)
            self.region(h.body, indent + 3)
            self.exits.pop()
            self.add(indent + 2, "} catch (...) {")
            for st in cleanup:
                self.stmt(st, indent + 3)
            self.add(indent + 3, "throw;")
            self.add(indent + 2, "}")
            if G.falls_through(h.body):
                for st in cleanup:
                    self.stmt(st, indent + 2)
        else:
            self.region(h.body, indent + 2)
        self.add(indent + 1, "} else {")
        self.handlers(handlers, i + 1, exc, indent + 2)
        self.add(indent + 1, "}")
        self.add(indent, "}")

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

    def _free_in_frame(self, name: str) -> bool:
        """A free variable of the code being emitted is free in the frame it runs in, unless the code is an inlined
        comprehension (PEP 709), whose frame is its first enclosing code that is not one: there the variable is that frame's own
        local or cell (CPython's LOAD_FAST_CHECK, LOAD_DEREF of a cell: UnboundLocalError) unless it is free there too (a free
        variable's NameError, with its name)."""
        c = self.code
        while dict(c.meta).get("inlined", False) and id(c) in self.parent_code:
            c = self.parent_code[id(c)]
        return c is self.code or name in c.freevars

    def load(self, r: G.NameRef) -> str:
        match r.kind:
            case "local":
                return f"rt::load_fast({self.vars[r.id]}, {c_string(r.id)})"
            case "cell":
                return f"rt::load_deref({self.vars[r.id]}, {c_string(r.id)}, false)"
            case "free":
                return f"rt::load_deref({self.vars[r.id]}, {c_string(r.id)}, {'true' if self._free_in_frame(r.id) else 'false'})"
            case "global" if self.cells:
                return f"rt::load_global(M, {self.cell(r.id)})"
            case "global":
                return f"rt::load_global(M, {self.name(r.id)})"
            case "name" if self.cells and (r.mapping == "module" or self.code.kind == "module"):   # the module's own names
                return f"rt::load_module_name(M, {self.cell(r.id)})"
            case "name" if r.mapping == "module":    # in a comprehension inlined into the module's code
                return f"rt::load_module_name(M, {self.name(r.id)})"
            case "name":
                return f"rt::load_name(ns, M, {self.name(r.id)})"
            case "classdict":
                # LOAD_FROM_DICT_OR_GLOBALS / _OR_DEREF: the class namespace first
                mapping = "ns" if r.mapping == "locals" else f"rt::cell_contents({self.vars['__classdict__']})"
                if r.then == "global":
                    return f"rt::load_classdict({mapping}, M, {self.name(r.id)})"
                return f"rt::load_classdict_free({mapping}, {self.name(r.id)}, {self.vars[r.id]}, {c_string(r.id)})"
        raise Unsupported(f"the C++ emitter: a {r.kind} load of {r.id}")

    def store(self, r: G.NameRef, value: str) -> str:
        match r.kind:
            case "local":
                return f"{self.vars[r.id]} = {value};"
            case "cell" | "free":
                return f"rt::store_deref({self.vars[r.id]}, {value});"
            case "global" if self.cells:
                return f"rt::store_global(M, {self.cell(r.id)}, {value});"
            case "global":
                return f"rt::store_global(M, {self.name(r.id)}, {value});"
            case "name" if self.cells and self.code.kind == "module":
                return f"rt::store_module_name(M, {self.cell(r.id)}, {value});"
            case "name":
                return f"rt::store_name(ns, {self.name(r.id)}, {value});"
        raise Unsupported(f"the C++ emitter: a {r.kind} store to {r.id}")

    def delete(self, r: G.NameRef) -> str:
        match r.kind:
            case "local":
                return f"rt::delete_fast({self.vars[r.id]}, {c_string(r.id)});"
            case "cell":
                return f"rt::delete_deref({self.vars[r.id]}, {c_string(r.id)}, false);"
            case "free":   # DELETE_DEREF's _PyEval_FormatExcUnbound: a free variable's NameError, a cell's UnboundLocalError
                return f"rt::delete_deref({self.vars[r.id]}, {c_string(r.id)}, {'true' if self._free_in_frame(r.id) else 'false'});"
            case "global" if self.cells:
                return f"rt::delete_global(M, {self.cell(r.id)});"
            case "global":
                return f"rt::delete_global(M, {self.name(r.id)});"
            case "name" if self.cells and self.code.kind == "module":
                return f"rt::delete_module_name(M, {self.cell(r.id)});"
            case "name":
                return f"rt::delete_name(ns, {self.name(r.id)});"
        raise Unsupported(f"the C++ emitter: a {r.kind} delete of {r.id}")

    # ---- operations ------------------------------------------------------------------------------

    def op(self, o: G.Op) -> str:
        a = self.atom
        match o:
            case G.Load(ref, bound=True):
                return f"Ref::share({self.vars[ref.id]}.get())"
            case G.Load(ref):
                return self.load(ref)
            case G.Copy(x):
                return f"Ref::share({a(x)})"
            case G.Locals():
                return "Ref::share(ns)"
            case G.CellOf(ref):
                return f"Ref::share({self.vars[ref.id]}.get())"
            case G.Builtin(name):
                return f"rt::builtin({c_string(name)})"
            case G.Binary(op, x, y):
                if _BINARY[op] in _HERE:
                    return f"rt::arith<rt::BinOp::{_BINARY[op]}>({a(x)}, {a(y)})"
                return f"rt::binary(rt::BinOp::{_BINARY[op]}, {a(x)}, {a(y)})"
            case G.InPlace(op, x, y):
                if _BINARY[op.rstrip("=")] in _HERE:
                    return f"rt::arith<rt::BinOp::{_BINARY[op.rstrip('=')]}, true>({a(x)}, {a(y)})"
                return f"rt::inplace(rt::BinOp::{_BINARY[op.rstrip('=')]}, {a(x)}, {a(y)})"
            case G.Unary(op, x):
                return f"rt::{_UNARY[op]}({a(x)})"
            case G.Not(G.Temp(n)) if n in self.truths:
                return f"Ref::steal(rt::boolean(!{self.cn(n)}))"
            case G.Truth(G.Temp(n)) if n in self.truths:
                return f"Ref::steal(rt::boolean({self.cn(n)}))"
            case G.Not(x):
                return f"Ref::steal(rt::boolean(!rt::is_true_obj({a(x)})))"
            case G.Truth(x):
                return f"rt::truth_ref({a(x)})"
            case G.Compare(op, x, y):
                if op in ("<", "<=", "==", "!=", ">", ">="):
                    return f"rt::order<rt::CmpOp::{_COMPARE[op]}>({a(x)}, {a(y)})"
                if op in _IDENTITY and is_in_on():
                    return f"Ref::steal(rt::boolean({_IDENTITY[op]}rt::is_here({a(x)}, {a(y)})))"
                return f"rt::compare(rt::CmpOp::{_COMPARE[op]}, {a(x)}, {a(y)})"
            case G.GetAttr(obj, name, _, True) if isinstance(obj, G.Temp):
                # LOAD_ATTR's method form: the object's temporary kept for the call, or emptied (rt::load_method); a prelude's
                # own field is read as one, and the object let go of as LOAD_ATTR does
                if name in self.state:
                    return f"rt::state_get_load({self.tn(obj.n)}, {self.name(name)})"
                return f"rt::load_method({self.tn(obj.n)}, {self.name(name)}, BELLA_SITE())"
            case G.GetAttr(obj, name):
                if name in self.state:
                    return f"rt::state_get({a(obj)}, {self.name(name)})"
                return f"rt::getattr({a(obj)}, {self.name(name)}, BELLA_SITE())"   # the place's inline cache (Question 82)
            case G.SetAttr(obj, name, value):
                if name in self.state:
                    return f"rt::state_set({a(obj)}, {self.name(name)}, {a(value)})"
                return f"rt::setattr({a(obj)}, {self.name(name)}, {a(value)}, BELLA_SITE())"   # the store's site (C-3-105)
            case G.DelAttr(obj, name):
                return f"rt::{'state_del' if name in self.state else 'delattr'}({a(obj)}, {self.name(name)})"
            case G.GetItem(obj, key):
                return f"rt::subscript({a(obj)}, {a(key)})"
            case G.SetItem(obj, key, value):
                return f"rt::store_subscript({a(obj)}, {a(key)}, {a(value)})"
            case G.DelItem(obj, key):
                return f"rt::delitem({a(obj)}, {a(key)})"
            case G.Iter(x):
                return f"rt::iter({a(x)})"
            case G.ForNext(it):
                if isinstance(it, G.Temp) and it.n in self.counted:      # a counted loop's step, or the iterator's
                    counted, at, step, left = self.counted[it.n]
                    return f"({counted} ? rt::range_step({at}, {step}, {left}) : rt::for_next({a(it)}))"
                return f"rt::for_next({a(it)})"
            case G.Call(f, args, kw, moved, method):
                # a moved argument is handed over (its Ref emptied), the call taking it or letting go of it (Question 30)
                given = [f"{self.tn(x.n)}.release()" if i in moved and isinstance(x, G.Temp) else a(x)
                         for i, x in enumerate([*args, *(v for _, v in kw)])]
                mask = sum(1 << i for i in moved if i >= 0)
                callable_handed = -1 in moved and isinstance(f, G.Temp)   # the callable handed over too (a bound method's self)
                callee = f"{self.tn(f.n)}.release()" if callable_handed and isinstance(f, G.Temp) else a(f)
                tail = f", {mask:#x}, true" if callable_handed else f", {mask:#x}"
                if method:                       # after rt::load_method: its object first, unless it emptied it
                    if not kw:
                        return f"rt::invoke_method_moving({callee}, {{{', '.join(given)}}}{tail})"
                    names = ", ".join(self.name(k) for k, _ in kw)
                    return f"rt::invoke_kw_method_moving({callee}, {{{', '.join(given)}}}, {{{names}}}{tail})"
                if not kw:
                    if mask or callable_handed:
                        return f"rt::invoke_moving({callee}, {{{', '.join(given)}}}{tail})"
                    return f"rt::invoke({a(f)}, {{{', '.join(given)}}})"
                names = ", ".join(self.name(k) for k, _ in kw)
                if mask or callable_handed:      # the positional arguments, then the keywords' values
                    return f"rt::invoke_kw_moving({callee}, {{{', '.join(given)}}}, {{{names}}}{tail})"
                return f"rt::invoke_kw({a(f)}, {{{', '.join(given)}}}, {{{names}}})"
            case G.CallEx(f, args, kwargs, moved):
                def ex(i: int, x: G.Atom | None) -> str:   # a moved tuple or dict is handed over (Question 30)
                    return f"{self.tn(x.n)}.release()" if i in moved and isinstance(x, G.Temp) else a(x)
                handed = sum(1 << i for i in moved)
                tail = f", {handed:#x}" if handed else ""
                return f"rt::call_ex({a(f)}, {ex(0, args)}, {ex(1, kwargs)}{tail})"
            case G.Runtime("slice", (start, stop, step), ()):
                return f"rt::build_slice({a(start)}, {a(stop)}, {a(step)})"   # BUILD_SLICE: PySlice_New, the type not called (D8)
            case G.Runtime("prep_reraise_star", (orig, raised), ()):
                # PREP_RERAISE_STAR consumes the original: the handler that caught it lets go of it here, the handler being
                # the innermost (the desugaring's own, desugar-try-star), named by the emitter (RL-1225)
                if not self.handling or self.handling[-1] is None:
                    raise AssertionError("prep_reraise_star outside the handler of a try/except*")
                return f"rt::prep_reraise_star_from({self.handling[-1]}, {a(orig)}, {a(raised)})"
            case G.Runtime(name, args, kw):
                tail = ""
                if kw:
                    tail = (f", {{{', '.join(self.name(k) for k, _ in kw)}}}, {{{', '.join(a(v) for _, v in kw)}}}")
                if name not in _RUNTIME_WITH_NAMESPACE:  # found once for the site (D8)
                    return f"rt::intrinsic_call(BELLA_INTRINSIC(), {c_string(name)}, {{{', '.join(map(a, args))}}}{tail})"
                ns = "ns" if self.code.kind in ("module", "classbody") else "Obj{}"
                return f"rt::runtime_call({c_string(name)}, {ns}, M, {{{', '.join(map(a, args))}}}{tail})"
            case G.BuildList(items):
                return f"rt::build_list({{{', '.join(map(a, items))}}})"
            case G.BuildTuple(items):
                return f"rt::build_tuple({{{', '.join(map(a, items))}}})"
            case G.BuildMap(keys, values):
                texts = {k.value for k in keys if isinstance(k, G.Const) and type(k.value) is str}
                at = "_at(BELLA_DICT_SHAPE(), " if keys and len(texts) == len(keys) else "("   # the table kept at the place
                return f"rt::build_map{at}{{{', '.join(map(a, keys))}}}, {{{', '.join(map(a, values))}}})"
            case G.BuildSet(items, folded):
                return f"rt::{'build_folded_set' if folded else 'build_set'}({{{', '.join(map(a, items))}}})"
            case G.SetAdd(t, v):
                return f"rt::set_add({a(t)}, {a(v)})"
            case G.SetUpdate(t, v):
                return f"rt::set_update({a(t)}, {a(v)})"
            case G.ListAppend(t, v):
                return f"rt::list_append({a(t)}, {a(v)})"
            case G.ListExtend(t, v):
                return f"rt::list_extend_star({a(t)}, {a(v)})"
            case G.ListToTuple(x):
                return f"rt::list_to_tuple({a(x)})"
            case G.DictUpdate(t, v):
                return f"rt::dict_update({a(t)}, {a(v)})"
            case G.DictMerge(t, v, f):
                return f"rt::dict_merge({a(t)}, {a(v)}, {a(f)})"
            case G.MapAdd(t, k, v):
                return f"rt::store_subscript({a(t)}, {a(k)}, {a(v)})"
            case G.CallInlined(code, closure, it):
                fn = self.by_code[id(code)]
                iterator = f"std::move({self.tn(it.n)})" if isinstance(it, G.Temp) else f"Ref::share({a(it)})"
                counter = self.counted.get(it.n, ()) if isinstance(it, G.Temp) else ()
                return f"{fn.entry}(M, {', '.join([iterator, *map(a, closure), *counter])})"
            case G.MakeFunction(code, defaults, kwdefaults, closure, annotate):
                fn = self.by_code[id(code)]
                cells = ", ".join(map(a, closure))
                return (f"rt::make_function({fn.cname}, {fn.entry}, M, {a(defaults)}, {a(kwdefaults)}, "
                        f"{{{cells}}}, {a(annotate)})")
            case G.Yield() | G.YieldFrom():
                raise Unsupported(f"yield outside a generator in {self.code.qualname}")
        return f"(throw rt::NotImplemented({c_string(f'the operation {type(o).__name__} in compiled code')}), Ref{{}})"


def _double(value: float) -> str:
    """A double as C++: the hexadecimal literal of a finite one, the bits of an infinity or a NaN."""
    if math.isfinite(value):
        return value.hex()
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    return f"std::bit_cast<double>({bits:#x}ULL)"


def _supported_constant(v: object) -> bool:
    if v is None or v is Ellipsis or type(v) in (bool, str, bytes, float, complex):
        return True
    if type(v) is int:
        return True
    return type(v) is tuple and all(_supported_constant(x) for x in v)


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
        params += ["bool rng0_on", "std::int64_t rng0_at", "std::int64_t rng0_step", "std::int64_t rng0_left"]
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


_TEMP = re.compile(r"^t\d+$")


def _yields(body: tuple[G.Stmt, ...]) -> bool:
    """These statements suspend the generator somewhere, a function they make being another's."""
    for s in body:
        match s:
            case G.Let(_, G.Yield() | G.YieldFrom()) | G.Do(G.Yield() | G.YieldFrom()):
                return True
            case G.If() | G.IfEnd() | G.Loop():
                if _yields(s.body) or _yields(s.orelse):
                    return True
            case G.Try():
                if _yields(s.body) or _yields(s.orelse) or _yields(s.finalbody):
                    return True
                if any(_yields(h.match) or _yields(h.body) for h in s.handlers):
                    return True
    return False


def _looking_break(stmts: tuple[G.Stmt, ...]) -> bool:
    """A break that looks (Break.looks) belongs to the loop these statements are the body of (as G.leaves_by)."""
    for s in stmts:
        if isinstance(s, G.Break) and s.looks:
            return True
        if isinstance(s, (G.If, G.IfEnd)) and (_looking_break(s.body) or _looking_break(s.orelse)):
            return True
        if isinstance(s, G.Loop) and _looking_break(s.orelse):
            return True
        if isinstance(s, G.Try) and any(_looking_break(b) for b in (s.body, s.orelse, s.finalbody, *(h.body for h in s.handlers))):
            return True
    return False


def _all_assigned(body: tuple[G.Stmt, ...]) -> set[int]:
    """The temporaries these statements assign that live in a generator's slots, a region that does not yield being its
    own (its temporaries are on the C++ stack, and unwinding drops them)."""
    if not _yields(body):
        return set()
    out = _assigned(body)
    for s in body:
        if isinstance(s, (G.If, G.IfEnd, G.Loop)):
            out |= _all_assigned(s.body) | _all_assigned(s.orelse)
        elif isinstance(s, G.Try):
            out |= _all_assigned(s.body) | _all_assigned(s.orelse) | _all_assigned(s.finalbody)
            for h in s.handlers:
                out |= _all_assigned(h.match) | _all_assigned(h.body)
    return out


def _assigned(body: tuple[G.Stmt, ...]) -> set[int]:
    """The temporaries a region assigns, nested regions excluded (a try body, a handler and a
    finally block own theirs); if-branches and loops belong to the region."""
    out: set[int] = set()
    for s in body:
        if isinstance(s, G.Let):
            out.add(s.t.n)
        elif isinstance(s, G.Unpack):
            out.update(t.n for t in s.targets)
        if isinstance(s, (G.If, G.IfEnd, G.Loop)):
            out |= _assigned(s.body) | _assigned(s.orelse)
    return out


def _views(code: G.Code, barriers: set[int]) -> dict[int, str]:
    """Each temporary the pass `views` marked (`Load.view`, pipeline/l2/views.py; wf2 checked), with its local: written as
    the local itself where it is used. A mark is a leave, not a duty, and two kinds are written as loads that count: one
    in a code that is no function's or lambda's (a generator's temporaries are the generator's slots; the pass marks none
    there), and one whose span a label of the boxed body stands in (`barriers`: the statements of the body a typed body
    resumes at, and where a loop region stands, resumes and ends), since a jump to that label has not passed the load's
    test."""
    if code.kind not in ("function", "lambda"):
        return {}
    found: dict[int, str] = {}
    for body in _view_lists(code.body):
        top = body is code.body
        for i, s in enumerate(body):
            if isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.view:
                end = next((j for j in range(i + 1, len(body)) if isinstance(r := body[j], G.Release) and r.t.n == s.t.n), len(body))
                if not (top and any(i < p <= end for p in barriers)):
                    found[s.t.n] = s.op.ref.id
    return found


def _truths(code: G.Code, barriers: set[int]) -> frozenset[int]:
    """The temporaries of `code` that are a truth and nothing else, each held in a machine bool: every assignment of one is
    a truth asked (`Truth`), a `not` (`Not`) or a copy of another such temporary (`Copy`: the operand that decided an `and`
    or `or` of a condition), and every use is an `If`'s test, a `Truth` or `Not` operand, such a copy's source, or its
    release. Such a temporary holds True or False and only branches read it: the bool object's truth is itself and runs
    nothing, and letting go of it lets go of nothing. None in a generator (its temporaries are the generator's slots), and
    none whose span a label of the boxed body stands in (`barriers`, as for `_views`): a jump to that label would not have
    passed its assignment."""
    if code.kind == "generator" or not truths_on():
        return frozenset()
    made: set[int] = set()
    spoiled: set[int] = set()                    # assigned or used as an object
    copies: list[tuple[int, int]] = []           # (the copy, its source)
    where: dict[int, list[int]] = {}             # the statements of the body, by index, in which each temporary stands

    def objects(x: object) -> None:
        if isinstance(x, G.Temp):
            spoiled.add(x.n)
        elif isinstance(x, tuple):
            for y in x:
                objects(y)
        elif dataclasses.is_dataclass(x) and not isinstance(x, (type, G.Code)):
            for f in dataclasses.fields(x):
                objects(getattr(x, f.name))

    def walk(body: tuple[G.Stmt, ...], top: int | None) -> None:
        for i, s in enumerate(body):
            at = i if top is None else top
            mentioned: list[int] = []
            match s:
                case G.Let(t, G.Truth(a)) | G.Let(t, G.Not(a)):
                    made.add(t.n)
                    mentioned = [t.n] + ([a.n] if isinstance(a, G.Temp) else [])
                case G.Let(t, G.Copy(a)) if isinstance(a, G.Temp):
                    made.add(t.n)
                    copies.append((t.n, a.n))
                    mentioned = [t.n, a.n]
                case G.Release(t, _):
                    mentioned = [t.n]
                case G.If(test, inner, orelse):
                    mentioned = [test.n]
                    walk(inner, at)
                    walk(orelse, at)
                case G.IfEnd(t, inner, orelse):
                    spoiled.add(t.n)
                    walk(inner, at)
                    walk(orelse, at)
                case G.Loop(inner, holds, orelse):
                    objects(holds)
                    walk(inner, at)
                    walk(orelse, at)
                case G.Try(inner, handlers, orelse, finalbody):
                    for part in (inner, orelse, finalbody):
                        walk(part, at)
                    for h in handlers:
                        walk(h.match, at)
                        walk(h.body, at)
                        objects(h.type)
                case _:                          # a Let of anything else and every other statement: objects
                    objects(s)
            for n in mentioned:
                where.setdefault(n, []).append(at)

    walk(code.body, None)
    found = {n for n in made - spoiled if not any(min(where[n]) < p <= max(where[n]) for p in barriers)}
    while True:                                  # a copy is a truth where its source is one, and a source copied into an
        gone = ({c for c, a in copies if c in found and a not in found}       # object's temporary is an object too
                | {a for c, a in copies if a in found and c not in found})
        if not gone:
            return frozenset(found)
        found -= gone


class _LiveAtDefs(_wf2._Checker):
    """wf2's walk with its lifetimes, keeping what is live where each temporary is assigned: per code object, the
    temporaries live just before the assignment (an operation's operands among them, which it releases after). A
    temporary may be assigned in more than one place (a conditional expression's value, in each branch): what is live at
    any of them."""

    def __init__(self) -> None:
        super().__init__(lifetimes=True)
        self.at: dict[int, dict[int, frozenset[int]]] = {}

    def define(self, code: G.Code, live: set[int], t: G.Temp) -> None:
        seen = self.at.setdefault(id(code), {})
        seen[t.n] = seen.get(t.n, frozenset()) | live
        super().define(code, live, t)


class _NoReuse(Exception):
    """The live sets do not order a region's temporaries (wf2 would have refused the code): each keeps a slot of its own."""


def _temp_slots(code: G.Code, live_at: dict[int, frozenset[int]]) -> dict[int, int]:
    """Each temporary's slot, the number its C++ variable is named by (Question 70's cost item: a frame the size of its deepest
    expression, not of its length). A region (`_assigned`: a function's body, a try body, a handler's match and body, an
    `else` block, a `finally` block) declares its slots at its start, so unwinding destroys the later declared first; a
    temporary takes the slot after the highest one live where it is assigned, so that the temporaries live together are
    declared in the order they were made, and unwinding still lets go of the newest first. A slot is taken again only
    once whatever had it was released or consumed, which empties its Ref. A region inside another numbers its slots after
    those of the regions around it, so no name is hidden; regions side by side share their numbers, as the C++ compiler
    shares their storage."""
    slots: dict[int, int] = {}
    method_pairs = _method_pairs(code.body)
    reserved = _reserved_temps(code.body)

    def region(body: tuple[G.Stmt, ...], base: int) -> int:
        own = _assigned(body)
        before: dict[int, frozenset[int]] = {}
        for t in own:
            seen = live_at.get(t)
            if seen is None:                     # not walked: no ordering known
                raise _NoReuse
            before[t] = seen & own
        # a method load's function before its object, which is made first: the object takes the slot above the function's,
        # so unwinding lets go of it first, as CPython's method form does (RL-1208). The function's slot is free when its
        # load fills it (above every other temporary live there), and whatever is made while the two are live goes above both
        for m, o in method_pairs.items():
            if m in before and o in before[m]:
                before[m] = before[m] - {o}
                before[o] = before[o] | {m}
        # a chain's middle operand below the left operand of its comparison, which is made first (to-anf numbers the middle
        # one's temporary before it: RL-1297), so unwinding lets go of the left one first, as CPython does of the value above
        # (SWAP 2, COPY 2). It takes its slot above the older temporaries live where it is assigned and below the newer ones:
        # the left operand, and the operands of the operation that makes it, which are let go of as it is assigned and
        # stand above the left one already
        # An augmented store reserves the same lower slot for the result of InPlace, below
        # the owner and key. Its slot stays empty if evaluating the right operand raises.
        for m in reserved:
            if m in before:
                newer = {p for p in before[m] if p > m}
                before[m] = before[m] - newer
                for p in newer:
                    before[p] = before[p] | {m}
        # each after every temporary live where it is assigned (the lowest number first among those ready); a temporary
        # assigned in two branches may come after one made later than its number says
        local: dict[int, int] = {}
        waiting = set(own)
        while waiting:
            ready = [t for t in waiting if before[t] <= local.keys()]
            if not ready:                        # a cycle: wf2 would have refused it
                raise _NoReuse
            t = min(ready)
            local[t] = 1 + max((local[p] for p in before[t]), default=0)
            waiting.discard(t)
        count = max(local.values(), default=0)
        slots.update((t, base + s) for t, s in local.items())
        for s in _tries(body):
            inner = base + count
            for part in (s.body, s.orelse, s.finalbody):
                region(part, inner)
            for h in s.handlers:                 # a handler's body, and the next handler, are inside its match's block
                inner += region(h.match, inner)
                region(h.body, inner)
        return count

    try:
        region(code.body, 0)
    except _NoReuse:
        return {}
    return slots


def _method_pairs(body: object) -> dict[int, int]:
    """Each method load's temporary and its object's (L2's GetAttr.method), in a body and the blocks inside it; code objects
    inside are not entered, their temporaries being their own."""
    out: dict[int, int] = {}
    if isinstance(body, G.Code):
        return out
    if isinstance(body, G.Let) and isinstance(body.op, G.GetAttr) and body.op.method and isinstance(body.op.obj, G.Temp):
        out[body.t.n] = body.op.obj.n
    if isinstance(body, tuple):
        for x in body:
            out.update(_method_pairs(x))
    elif dataclasses.is_dataclass(body) and not isinstance(body, type):
        for f in dataclasses.fields(body):
            out.update(_method_pairs(getattr(body, f.name)))
    return out


def _reserved_temps(body: object) -> set[int]:
    """Temporaries numbered before operands made earlier. A chain reserves its middle
    operand before the left one, and an augmented attribute or item store its result
    before loading the target. Nested code objects have their own numbering."""
    out: set[int] = set()
    if isinstance(body, G.Code):
        return out
    if isinstance(body, G.Let) and isinstance(body.op, G.Compare) and isinstance(body.op.a, G.Temp) \
            and isinstance(body.op.b, G.Temp) and body.op.b.n < body.op.a.n:
        out.add(body.op.b.n)
    if isinstance(body, G.Let) and isinstance(body.op, G.InPlace) and isinstance(body.op.a, G.Temp) and body.t.n < body.op.a.n:
        out.add(body.t.n)
    if isinstance(body, tuple):
        for x in body:
            out |= _reserved_temps(x)
    elif dataclasses.is_dataclass(body) and not isinstance(body, type):
        for f in dataclasses.fields(body):
            out |= _reserved_temps(getattr(body, f.name))
    return out


def _tries(body: tuple[G.Stmt, ...]) -> Iterator[G.Try]:
    """The try statements of a region, those in its ifs and loops included (`_assigned`'s walk)."""
    for s in body:
        if isinstance(s, G.Try):
            yield s
        elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
            yield from _tries(s.body)
            yield from _tries(s.orelse)


def _synthetic_stored(body: tuple[G.Stmt, ...], hidden: frozenset[str]) -> set[str]:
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


def _creation(name: str) -> int:
    digits = len(name) - len(name.rstrip("0123456789"))
    return int(name[-digits:]) if digits else -1


def _frame_locals(c: G.Code) -> list[str]:
    names = [*c.varnames, *(n for n in c.cellvars if n not in c.varnames), *c.freevars]
    if c.kind == "generator":
        # A suspended frame object takes the physical slots, a running one the guard's. Keep the same
        # prefix for the code record's local indices in both, including the generator expression's .0.
        stack = _hidden(c) - {p.name for p in c.params if p.public}
        names.sort(key=stack.__contains__)
    return names


def _hidden(code: G.Code) -> frozenset[str]:
    hidden = dict(code.meta).get("hidden", frozenset())
    return frozenset(n for n in hidden if isinstance(n, str)) if isinstance(hidden, frozenset) else frozenset()


def _has_try(body: tuple[G.Stmt, ...]) -> bool:
    """Whether a `try` stands anywhere in a code's statements (a `with` is one), the code objects inside left out."""
    for s in body:
        if isinstance(s, G.Try):
            return True
        if isinstance(s, (G.If, G.IfEnd, G.Loop)) and (_has_try(s.body) or _has_try(s.orelse)):
            return True
    return False


def _returns_through_finally(body: tuple[G.Stmt, ...], in_finally: bool = False) -> bool:
    for s in body:
        if isinstance(s, G.Return) and in_finally:
            return True
        if isinstance(s, G.Try):
            inside = in_finally or bool(s.finalbody)
            if _returns_through_finally(s.body, inside) or _returns_through_finally(s.orelse, inside):
                return True
            if any(_returns_through_finally(h.body, inside) for h in s.handlers):
                return True
            if _returns_through_finally(s.finalbody, in_finally):
                return True
        elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
            if _returns_through_finally(s.body, in_finally) or _returns_through_finally(s.orelse, in_finally):
                return True
    return False


def _targets(bodies: Iterable[TypedBody]) -> tuple[set[tuple[str, str]], set[str]]:
    """The methods (by the receiver's type and name) and the classes (whose __init__) the typed bodies' calls enter directly."""
    methods: set[tuple[str, str]] = set()
    inits: set[str] = set()

    def walk(stmts: tuple[object, ...]) -> None:
        for s in stmts:
            if isinstance(s, L3.Let) and isinstance(s.op, L3.LoadMethod) and s.op.direct is not None:
                methods.add(s.op.direct)
            elif isinstance(s, L3.Let) and isinstance(s.op, L3.Call) and s.op.init is not None:
                inits.add(s.op.init)
            elif isinstance(s, L3.If):
                walk(s.then)
                walk(s.orelse)
            elif isinstance(s, L3.RangeLoop):
                walk(s.prelude)
                walk(s.body)
    for b in bodies:
        walk(b.body)
    return methods, inits


def emit_module(module: G.Module, namespace: str, filename: str, prelude: bool = False, looks: bool = True,
                state: frozenset[str] = frozenset(), unseen: bool = False, refuse: tuple[tuple[str, str], ...] = ()) -> str:
    return Emitter(module, namespace, filename, prelude, looks, state, unseen, refuse).emit()
