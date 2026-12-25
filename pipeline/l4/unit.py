"""Plan one translation unit, including exec/eval, annotation and prelude units."""
from __future__ import annotations

import math
import os
import re
import shutil
import struct
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pipeline.backend.sequence_end import sequence_end
from pipeline.l1.constants import constant_key
from pipeline.l2 import grammar as G
from pipeline.l3.doubles import double_locals_on
from pipeline.l4 import body as B, control as C, frames as F, grammar as T, joins as J, operations as O
from pipeline.l4.layout import Path as Origin
from pipeline.passes.spec import Fact, Obligation, PassSpec, Level, register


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


def _ident(qualname: str) -> str:
    """A qualified name as the readable part of a code record's or function's C++ name: the same on
    every run (a non-ASCII character is its code point), and never with `__`, which C++ reserves
    (review 2026-11-03, A9-20). Names this maps alike are told apart by `unique`."""
    text = qualname.replace("<locals>", "locals").replace("<lambda>", "lambda").replace("<module>", "module")
    text = "".join(c if c.isascii() and (c.isalnum() or c == "_") else "_" if c.isascii() else f"_u{ord(c):x}_"
                   for c in text)
    return re.sub(r"_+", "_", text).strip("_") or "anonymous"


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


@dataclass(frozen=True)
class Policy:
    namespace: str
    filename: str
    prelude: bool
    looks: bool
    state: frozenset[str]
    unseen: bool
    refuse: tuple[tuple[str, str], ...]
    macros: frozenset[str]
    typed: bool
    views: bool
    entries: bool
    identity: bool
    counted: bool
    sequence: bool
    doubles: bool
    local_raise: bool


@dataclass(frozen=True)
class Inputs:
    module: G.Module
    policy: Policy
    selection: J.Inputs
    joins: J.Joins
    controls: dict[int, tuple[C.Inputs, C.Plan]]


@dataclass(frozen=True)
class CodeRecord:
    name: str
    qualname: str
    kind: str
    file: str
    first: int
    positional: int
    posonly: int
    kwonly: int
    varargs: bool
    varkw: bool
    doc: str | None
    shown: bool
    flags: int
    inline: bool
    quiet: bool
    end: str | None
    doc_length: int | None


@dataclass(frozen=True)
class Function:
    key: int
    path: Origin
    symbol: str
    wrapper: str
    before: F.Signature | None
    record: CodeRecord
    frame: F.Frame
    entries: tuple[F.Entry, ...]
    fragments: tuple[J.Tree, ...]
    body: B.Body


@dataclass(frozen=True)
class Reference:
    kind: str
    number: int = 0
    message: str = ""


@dataclass(frozen=True)
class Literal:
    kind: str
    digits: tuple[str, ...] = ()
    data: bytes = b""
    items: tuple[Reference, ...] = ()


@dataclass(frozen=True)
class Unit:
    filename: str
    namespace: str
    names: tuple[tuple[str, str], ...]
    globals: tuple[str, ...] | None
    pool: tuple[Literal, ...]
    constants: dict[int, Reference]
    functions: tuple[Function, ...]
    prototypes: tuple[F.Signature, ...]


class Symbols:
    def __init__(self, macros: frozenset[str]) -> None:
        self.macros = macros
        self.used: set[str] = set()

    def unique(self, base: str) -> str:
        name, i = base, 1
        while name in self.used or name in self.macros:
            i += 1
            name = f"{base}_{i}"
        self.used.add(name)
        return name


def _shown(c: G.Code, policy: Policy) -> bool:
    meta = dict(c.meta)
    return bool(meta.get("frame_file")) or not (policy.prelude or policy.unseen or meta.get("inlined"))


class Planner:
    def __init__(self, module: G.Module, namespace: str, filename: str, prelude: bool = False, looks: bool = True,
                 state: frozenset[str] = frozenset(), unseen: bool = False, refuse: tuple[tuple[str, str], ...] = ()) -> None:
        self.module = module
        self.policy = Policy(namespace, filename, prelude, looks, state, unseen, refuse, header_macros(),
                             not (prelude or unseen) and typed_paths(), views_on(), entries_on(), C.is_in_on(),
                             counted_on(), J.seq_end_on(), double_locals_on(), C.local_raise_on())
        self.symbols: dict[int, J.Symbol] = {}
        self.parents: dict[int, G.Code] = {}
        self.names = Symbols(self.policy.macros)

    def collect(self, code: G.Code) -> None:
        record = self.names.unique("code_" + _ident(code.qualname))
        name = "module_body" if code.kind == "module" else self.names.unique("f_" + _ident(code.qualname))
        self.symbols[id(code)] = J.Symbol(code, record, name)
        for child in _nested_codes(code.body):
            self.parents[id(child)] = code
            self.collect(child)

    def prepare(self) -> J.Inputs:
        self.collect(self.module.code)
        p = self.policy
        eligible = frozenset(k for k, s in self.symbols.items() if p.sequence and not p.unseen and _shown(s.code, p) and not G.resumes(s.code.kind))
        return J.prepare(self.module, self.symbols, p.namespace, p.typed, frozenset(dict(p.refuse)), p.looks and not p.prelude,
                         p.views, p.entries, cpp_name, lambda q: self.names.unique("f_" + _ident(q) + "_body"),
                         eligible, sequence_end, lambda q: self.names.unique("f_seq_end_" + _ident(q)))

    def inputs(self) -> Inputs:
        from validation import control, joins, operations
        selected = self.prepare()
        checking = J.check_layout_on()
        linked = J.joins(selected)
        if checking:
            try:
                joins.check(selected, linked)
            except joins.InvalidJoin:
                raise
            except Exception as exc:
                raise RuntimeError(f"L4 joins checker failed for {self.policy.filename}") from exc
        controls = {}
        incoming: dict[int, C.Incoming] = {}
        p = self.policy
        for key, symbol in self.symbols.items():
            code = frame = symbol.code
            while dict(frame.meta).get("inlined") and id(frame) in self.parents:
                frame = self.parents[id(frame)]
            inline = bool(dict(code.meta).get("inlined")) and not (p.prelude or p.unseen)
            entry = linked.entries.get(key)
            ctx = O.Context(code, selected.layouts[key], frame, not p.namespace.startswith("bella::staged"),
                            inline, p.identity, p.state, entry)
            rows = O.operations(ctx)
            if checking:
                try:
                    operations.check(ctx, rows)
                except operations.InvalidOperation:
                    raise
                except Exception as exc:
                    raise RuntimeError(f"L4 operations checker failed for {code.qualname}") from exc
            cert = selected.ends[key][1] if key in selected.ends else None
            src = C.Inputs(ctx, rows, linked.fragments.get(key, ()), selected.looks, p.counted, entry, _shown(code, p),
                           p.entries, incoming.get(key), key in selected.eligible, cert, p.doubles, p.local_raise)
            plan = C.control(src)
            # An ordinary build checks the plans that hold a doubles region: the pass that leaves checks out answers
            # for them in every build. The other plans are checked in the checking mode, as before the pass.
            region = any(isinstance(n, C.Region) and n.doubles is not None for b in plan.blocks.values() for n in b.nodes)
            if checking or region:
                try:
                    control.check(src, plan)
                except control.InvalidControl:
                    raise
                except Exception as exc:
                    raise RuntimeError(f"L4 control checker failed for {code.qualname}") from exc
            controls[key] = src, plan
            for path, block in plan.blocks.items():
                for node in block.nodes:
                    if isinstance(node, C.Count) and node.child:
                        target = rows.rows[*path, node.use].args[0]
                        assert isinstance(target, O.Arg) and isinstance(target.key, int)
                        incoming[target.key] = node.child
        return Inputs(self.module, p, selected, linked, controls)


def _double(value: float) -> str:
    if math.isfinite(value):
        return value.hex()
    return hex(struct.unpack("<Q", struct.pack("<d", value))[0])


class Pool(Symbols):
    def __init__(self, inputs: Inputs) -> None:
        super().__init__(inputs.policy.macros)
        self.names: dict[str, str] = {}
        self.globals: dict[str, int] = {}
        self.pool: list[Literal] = []
        self.keys: dict[tuple[object, ...], Reference] = {}
        self.constants: dict[int, Reference] = {}
        self.values: dict[int, object] = {}

    def intern(self, text: str) -> str:
        if text not in self.names:
            dunder = len(text) > 4 and text.startswith("__") and text.endswith("__")
            self.names[text] = self.unique("S_" + ("dunder_" if dunder else "") + _ident(text))
        return self.names[text]

    def constant(self, value: object) -> Reference:
        if value is None:
            return Reference("none")
        if value is Ellipsis:
            return Reference("ellipsis")
        if type(value) is bool:
            return Reference("bool", int(value))
        if type(value) is int and -(1 << 62) <= value < (1 << 62):
            return Reference("long" if abs(value) > 2**31 else "small", value)
        key = constant_key(value)
        if key in self.keys:
            return self.keys[key]
        if type(value) is int:
            item = Literal("int", (str(value) if value.bit_length() < 14000 else hex(value),))
        elif type(value) is bytes:
            item = Literal("bytes", data=value)
        elif type(value) is str:
            if any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                item = Literal("codepoints", tuple(hex(ord(c)) for c in value))
            else:
                item = Literal("sized" if "\0" in value else "str", data=value.encode())
        elif type(value) is float:
            item = Literal("float", (_double(value),))
        elif type(value) is complex:
            item = Literal("complex", (_double(value.real), _double(value.imag)))
        elif type(value) is tuple and C.supported_constant(value):
            item = Literal("tuple", items=tuple(self.constant(v) for v in value))
        else:
            return Reference("unsupported", message=f"a {type(value).__name__} constant: {value!r}")
        self.pool.append(item)
        self.keys[key] = ref = Reference("pool", len(self.pool))
        return ref

    def fragment(self, fragment: J.Fragment) -> J.Tree:
        names: dict[str, T.CExpr] = {}
        for tag, text in fragment.pool:
            if tag == "@g":
                names[tag + text] = T.CInt(self.globals.setdefault(text, len(self.globals)))
            elif tag == "@k":
                names[tag + text] = T.CName(f"K_{self.constant(text).number}")
            else:
                names[tag + text] = T.CName(self.intern(text))
        return J.resolve(fragment.tree, names)

    def argument(self, a: O.Arg) -> None:
        k = a.key
        if a.mode in ("share", "constant"):
            assert isinstance(k, int)
            if k not in self.constants:
                self.constants[k] = self.constant(self.values[k])
        elif a.mode in ("cell", "intern"):
            assert isinstance(k, str)
            if a.mode == "cell":
                self.globals.setdefault(k, len(self.globals))
            self.intern(k)

    def visit(self, body: B.Body) -> None:
        for step in body.steps:
            if isinstance(step, B.Apply):
                r = step.row
                for i in r.order or range(len(r.args)):
                    part = r.args[i]
                    if isinstance(part, O.Arg):
                        self.argument(part)
                    else:
                        for a in part:
                            self.argument(a)
            else:
                for a in step.args:
                    self.argument(a)


def record(module: G.Module, src: C.Inputs, f: F.Frame, p: Policy, parent: str, nested: bool) -> CodeRecord:
    c = src.context.code
    kinds = [a.kind for a in f.params if a.public is not None]
    posonly = kinds.count("positional-only")
    pos = posonly + kinds.count("positional-or-keyword")
    star, kw = "*args" in kinds, "**kwargs" in kinds
    flags = 0 if c.kind in ("module", "classbody") else 3
    if flags and parent == "classbody":
        flags |= 0x8000000
    flags |= (4 if star else 0) | (8 if kw else 0) | (16 if nested else 0)
    if "annotations" in module.future:
        flags |= 0x1000000
    if "barry_as_FLUFL" in module.future:
        flags |= 0x400000
    flags |= {"generator": 0x20, "coroutine": 0x80, "async generator": 0x200}.get(c.kind, 0)
    if c.docstring is not None:
        flags |= 0x4000000
    end = src.entry.end.name if src.entry and src.entry.end else None
    doc_length = len(c.docstring.encode("utf-8", "surrogatepass")) if c.docstring and "\0" in c.docstring else None
    return CodeRecord(c.name, c.qualname, c.kind, str(dict(c.meta).get("frame_file") or p.filename), c.first_line,
                      pos, posonly, kinds.count("keyword-only"), star, kw, c.docstring, src.shown, flags,
                      src.context.inlined, p.unseen, end, doc_length)


@register(PassSpec(
    name="unit", source=Level.L2, target=Level.L4,
    requires=frozenset({Fact.LIFETIMES_EXPLICIT, Fact.LAYOUT, Fact.JOINS, Fact.OPERATIONS, Fact.CONTROL}),
    produces=frozenset({Fact.UNIT}),
    obligations=(
        Obligation("wf", "One record and ordered definitions per code, distinct factory and resume for each coroutine, closed symbols, literal and scope references."),
        Obligation("semantics", "Preserve frame visibility, binding, lookup, segmented retry and all control transfers."),
        Obligation("fact_sound", "Reconstruct entry, control stream, symbol and pool links from checked inputs and policy."),
        Obligation("terminates", "Finite code, block and literal descent, fresh suffix search over finite exclusions."),
    ), status="tested", evidence=("validation/tests/test_unit_plan.py", "pipeline/tests/test_suspension.py",
                                 "pipeline/tests/test_completions.py", "pipeline/tests/test_control_compiled.py", "make emitted-text"),
))
def unit(inputs: Inputs) -> Unit:
    pool = Pool(inputs)
    policy = inputs.policy
    refuse = dict(policy.refuse)
    functions = []
    prototypes = []
    parents: dict[int, tuple[str, bool]] = {}
    for key, symbol in inputs.selection.symbols.items():
        c = symbol.code
        src, plan = inputs.controls[key]
        parent, nested = parents.get(key, ("", False))
        for child in _nested_codes(c.body):
            parents[id(child)] = c.kind, nested or c.kind not in ("module", "classbody")
        names = {n: cpp_name(n) for n in src.context.layout.frame}
        frame = F.frame(src, plan, names)
        entries = F.entries(src, plan, frame, symbol.entry, refuse.get(c.qualname))
        before = None
        for e in entries:
            if e.signature.kind == "sequence":
                before = e.signature
            elif e.signature.kind not in ("module", "resume"):
                prototypes.append(e.signature)
        code = record(inputs.module, src, frame, policy, parent, nested)
        body = B.Body(())
        fragments: tuple[J.Tree, ...] = ()
        if any(a.kind == "body" for e in entries for a in e.actions):
            fragments = tuple(map(pool.fragment, src.fragments))
            body = B.Lower(src, plan, pool.values).build()
            pool.visit(body)
        functions.append(Function(key, plan.path, symbol.cname, symbol.entry, before, code, frame, entries, fragments, body))
    names_in_order = tuple(sorted(pool.names.items(), key=lambda kv: kv[1]))
    cells = None if policy.namespace.startswith("bella::staged") else tuple(pool.globals)
    return Unit(policy.filename, policy.namespace, names_in_order, cells, tuple(pool.pool), pool.constants,
                tuple(functions), tuple(prototypes))


def emit_module(module: G.Module, namespace: str, filename: str, prelude: bool = False, looks: bool = True,
                state: frozenset[str] = frozenset(), unseen: bool = False, refuse: tuple[tuple[str, str], ...] = ()) -> str:
    from pipeline.backend.cpp import Emitter
    inputs = Planner(module, namespace, filename, prelude, looks, state, unseen, refuse).inputs()
    result = unit(inputs)
    if J.check_layout_on():
        from validation.unit import InvalidUnit, check
        try:
            check(inputs, result)
        except InvalidUnit:
            raise
        except Exception as exc:
            raise RuntimeError(f"L4 unit checker failed for {filename}") from exc
    return Emitter(result).emit()
