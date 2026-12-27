"""Translation validation of the final unit. The trusted inputs are the
checked source, build policy, and earlier checked plans, including the
selected set of splits. No producer callback is used for reconstruction.
"""
from __future__ import annotations

import math
import re
import struct
from collections.abc import Iterator
from dataclasses import fields, is_dataclass
from typing import Any

from pipeline.l2 import grammar as G
from pipeline.l4 import control as C, grammar as T, unit as U
from pipeline.l4.body import Apply, Body
from pipeline.l4.frames import Entry, Frame, Parameter, Setup, Signature
from pipeline.l4.joins import Fragment
from pipeline.l4.layout import Path
from pipeline.l4.operations import Arg
from validation.body import Cursor, InvalidUnit as InvalidUnit, need, same


def _tree(c: G.Code, path: Path = (), parents: tuple[G.Code, ...] = ()) -> Iterator[tuple[G.Code, Path, tuple[G.Code, ...]]]:
    yield c, path, parents

    def visit(body: tuple[G.Stmt, ...], prefix: Path) -> Iterator[tuple[G.Code, Path, tuple[G.Code, ...]]]:
        for i, s in enumerate(body):
            here = (*prefix, i)
            if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.CallInlined, G.MakeFunction)):
                yield from _tree(s.op.code, (*here, "op", "code"), (*parents, c))
            elif isinstance(s, (G.If, G.IfEnd, G.Loop, G.Try)):
                yield from visit(s.body, (*here, "body"))
                yield from visit(s.orelse, (*here, "orelse"))
                if isinstance(s, G.Try):
                    yield from visit(s.finalbody, (*here, "finalbody"))
                    for j, h in enumerate(s.handlers):
                        yield from visit(h.match, (*here, "handlers", j, "match"))
                        yield from visit(h.body, (*here, "handlers", j, "body"))

    yield from visit(c.body, (*path, "body"))


def _base(text: str) -> str:
    name = re.sub(r"<(lambda|locals|module)>", r"\1", text)
    parts = "".join(x if x.isascii() else f"_u{ord(x):x}_" for x in name)
    return "_".join(re.findall("[a-zA-Z0-9]+", parts)) or "anonymous"


def _local(n: str, macros: frozenset[str]) -> str:
    # The reserved vocabulary and compiler-name grammar are declarative ABI inputs.
    if (n.isascii() and "__" not in n and not re.match("_[A-Z]", n)
            and n not in U._KEYWORDS and n not in macros and not U._COMPILER_NAME.fullmatch(n)):
        return n
    encoded = n.replace("_", "_1")
    return "py" + re.sub(r"[^\x00-\x7f]", lambda m: f"_2{ord(m[0]):06x}", encoded)


class Names:
    def __init__(self, macros: frozenset[str]) -> None:
        self.used = set(macros)

    def allocate(self, base: str) -> str:
        suffix = 1
        while (result := base if suffix == 1 else f"{base}_{suffix}") in self.used:
            suffix += 1
        self.used.add(result)
        return result


def _bits(v: float) -> bytes:
    return struct.pack(">d", v)


def _double(value: float, digits: str) -> None:
    if math.isfinite(value):
        need("p" in digits and _bits(float.fromhex(digits)) == _bits(value) and digits == value.hex(), "hex float")
    else:
        bits = int.from_bytes(_bits(value))
        need(digits == f"{bits:#x}", "non-finite bits")


def _supported(v: object) -> bool:
    if type(v) is tuple:
        return all(_supported(x) for x in v)
    return v is None or v is Ellipsis or type(v) in (str, bytes, int, float, complex, bool)


class Literals:
    def __init__(self, unit: U.Unit, macros: frozenset[str]) -> None:
        self.pool = unit.pool
        self.names = Names(macros)
        self.strings: dict[str, str] = {}
        self.cells: dict[str, int] = {}
        self.constants: dict[int, U.Reference] = {}
        self.index: dict[object, int] = {}
        self.values: dict[int, object] = {}

    def reference(self, v: object) -> U.Reference:
        if v is Ellipsis or v is None:
            return U.Reference("ellipsis" if v is Ellipsis else "none")
        if type(v) is bool:
            return U.Reference("bool", int(v))
        if type(v) is int and -2**62 <= v <= 2**62-1:
            return U.Reference("small" if -2**31 <= v <= 2**31 else "long", v)
        if not _supported(v):
            return U.Reference("unsupported", message=f"a {type(v).__name__} constant: {v!r}")
        items: tuple[U.Reference, ...] = ()
        parts: tuple[float, ...] = ()
        key: object = type(v), v
        if type(v) is tuple:
            items = tuple(self.reference(x) for x in v)
            key = tuple, items
        elif isinstance(v, (complex, float)):
            parts = (v.real, v.imag) if isinstance(v, complex) else (v,)
            key = type(v), tuple(map(_bits, parts)), id(v) if any(map(math.isnan, parts)) else None
        if key not in self.index:
            i = len(self.index)
            self.index[key] = i + 1
            lit = self.pool[i]
            need(type(lit) is U.Literal, "literal")
            if parts:
                need(type(lit.digits) is tuple and len(lit.digits) == len(parts), "float parts")
                for x, digits in zip(parts, lit.digits, strict=True):
                    need(type(digits) is str, "digits")
                    _double(x, digits)
                expected = U.Literal(type(v).__name__, lit.digits)
            elif type(v) is int:
                digits, = lit.digits
                base = 16 if abs(v) >= 1 << 13999 else 10
                need(type(digits) is str and int(digits, base) == v and digits == (hex(v) if base == 16 else str(v)), "integer")
                expected = U.Literal("int", (digits,))
            elif type(v) is bytes:
                expected = U.Literal("bytes", data=v)
            elif type(v) is str:
                try:
                    data = v.encode("utf-8")
                except UnicodeEncodeError:
                    expected = U.Literal("codepoints", tuple(f"{ord(ch):#x}" for ch in v))
                else:
                    expected = U.Literal("sized" if 0 in data else "str", data=data)
            else:
                expected = U.Literal("tuple", items=items)
            need(same(lit, expected), f"literal {i+1}")
        return U.Reference("pool", self.index[key])

    def intern(self, text: str) -> str:
        if text not in self.strings:
            prefix = "S_dunder_" if re.fullmatch(r"__.+__", text, re.S) else "S_"
            self.strings[text] = self.names.allocate(prefix + _base(text))
        return self.strings[text]

    def visit(self, body: Body) -> None:
        # Cursor has already consumed and checked every operand and permutation.
        for instruction in body.steps:
            if isinstance(instruction, Apply):
                row = instruction.row
                groups = tuple(row.args[i] for i in row.order) if row.order else row.args
            else:
                groups = instruction.args
            for group in groups:
                for a in (group,) if isinstance(group, Arg) else group:
                    key = a.key
                    if a.mode in ("share", "constant"):
                        assert isinstance(key, int)
                        self.constants[key] = self.reference(self.values[key])
                    elif a.mode in ("intern", "cell"):
                        assert isinstance(key, str)
                        self.intern(key)
                        if a.mode == "cell" and key not in self.cells:
                            self.cells[key] = len(self.cells)

    def typed(self, f: Fragment, tree: tuple[T.CStmt, ...]) -> None:
        bindings: dict[str, T.CExpr] = {}
        for tag, text in f.pool:
            if tag == "@g":
                if text not in self.cells:
                    self.cells[text] = len(self.cells)
                bindings[tag+text] = T.CInt(self.cells[text])
            elif tag == "@k":
                bindings[tag+text] = T.CName("K_" + str(self.reference(text).number))
            else:
                bindings[tag+text] = T.CName(self.intern(text))

        def compare(x: Any, y: Any) -> None:
            if type(x) is T.CName and x.id.startswith("@"):
                need(same(y, bindings[x.id]), "typed pool link")
            elif type(x) is tuple:
                need(type(y) is tuple and len(x) == len(y), "typed sequence")
                for a, b in zip(x, y, strict=True):
                    compare(a, b)
            elif is_dataclass(x):
                need(type(y) is type(x), "typed record")
                for field in fields(x):
                    compare(getattr(x, field.name), getattr(y, field.name))
            else:
                need(same(y, x), "typed operand")
        compare(f.tree, tree)


def _frame(c: G.Code, src: C.Inputs, plan: C.Plan, macros: frozenset[str]) -> Frame:
    layout = src.context.layout
    # In a genexpr CPython passes only the iterable. The extra iterator is
    # received by the factory but does not occupy a public local.
    params = tuple(Parameter(x.name, x.public if c.name == "<genexpr>" else x.public or x.name, kind)
                   for kind in ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
                   for x in c.params if x.kind == kind)
    meta = dict(c.meta)
    hidden = meta.get("hidden")
    skip = hidden if isinstance(hidden, frozenset) else frozenset()
    varnames, cellvars = meta.get("co_varnames"), meta.get("co_cellvars")
    public = {p.public: p.name for p in params if p.public is not None}
    reserved = skip.union(p.name for p in params)
    variables = list(public)
    variables.extend(n for n in (varnames if isinstance(varnames, tuple) else c.varnames) if n not in reserved)
    cells = tuple(n for n in (cellvars if isinstance(cellvars, tuple) else c.cellvars) if n not in skip)
    free = tuple(n for n in c.freevars if n not in skip)
    slots = []
    for name in [*variables, *(n for n in cells if n not in variables), *free]:
        n = public.get(name, name)
        if n not in layout.frame:
            slots.append(-1)
        else:
            slots.append(layout.frame.index(n) << 1 | int(n in c.cellvars or n in c.freevars))
    shadows = meta.get("shadows")
    if isinstance(shadows, tuple):
        visible = [*variables, *(n for n in cells if n not in variables), *free]
        for alias, name, result, cell in shadows:
            need(alias in c.varnames and result in skip and name in visible, "comprehension binding")
            for i in [i for i, n in enumerate(visible) if n == name]:
                previous, slots[i] = slots[i], -len(slots) - 2
                slots.extend((layout.frame.index(result), 2 * layout.frame.index(alias) + int(cell), previous))
    locals_ = tuple((n, _local(n, macros)) for n in layout.frame)
    for fragment in src.fragments:
        need(fragment.locals == dict(locals_), "typed names")
    space = "mapping" if c.kind == "classbody" else "module" if c.kind == "module" else "fast"
    m = plan.machine
    return Frame(params, space, tuple(variables), cells, free, tuple(slots), locals_, layout.generator if m else (),
                 m.integers if m else (), len(m.rows) if m else 0, src.incoming.words if src.incoming else None)


def _record(inputs: U.Inputs, c: G.Code, parents: tuple[G.Code, ...], shown: bool, inline: bool) -> U.CodeRecord:
    kinds = [p.kind for p in c.params if c.name != "<genexpr>" or p.public is not None]
    pos = sum(k.startswith("positional") for k in kinds)
    star = "*args" in kinds
    kw = "**kwargs" in kinds
    ordinary = c.kind not in ("module", "classbody")
    flags = sum(1 << bit for bit, enabled in (
        (0, ordinary), (1, ordinary), (2, star), (3, kw),
        (4, any(a.kind not in ("module", "classbody") for a in parents)), (5, c.kind == "generator"),
        (7, c.kind == "coroutine"), (9, c.kind == "async generator"),
        (22, "barry_as_FLUFL" in inputs.module.future), (24, "annotations" in inputs.module.future),
        (26, c.docstring is not None), (27, ordinary and bool(parents) and parents[-1].kind == "classbody")) if enabled)
    file = str(dict(c.meta).get("frame_file", "") or "") or inputs.policy.filename
    end = inputs.selection.ends.get(id(c))
    doc = (c.docstring or "").encode("utf-8", "surrogatepass")
    return U.CodeRecord(c.name, c.qualname, c.kind, file, c.first_line, pos, kinds.count("positional-only"),
                        kinds.count("keyword-only"), star, kw, c.docstring, shown, flags, inline,
                        inputs.policy.unseen, end[0] if end else None, len(doc) if 0 in doc else None)


def _entries(c: G.Code, name: str, f: Frame, src: C.Inputs, plan: C.Plan, refusal: str | None) -> Iterator[Entry]:
    layout = src.context.layout
    names = tuple(p.name for p in f.params)
    if c.kind in ("generator", "coroutine", "async generator"):
        resume = name + "_resume"
        prologue = (Setup("resume-retry", (resume,)),) if src.shown else ()
        make = "make" if c.kind == "generator" else "make-" + c.kind.replace(" ", "-")
        frame_kind = "frame" if c.kind == "generator" else "captured-frame"
        stop = (Setup("stop", (refusal,)),) if refusal is not None else ()
        yield Entry(Signature("resume", resume), (*prologue, Setup("generator-module"), Setup("aliases"),
                                                 Setup(frame_kind, layout.frame), *stop, Setup("body")))
        yield Entry(Signature("factory", name), (
            Setup("module"), Setup(make, (resume,)), Setup("factory-aliases", layout.frame),
            Setup("factory-arguments", names), Setup(frame_kind),
            *(Setup("closure", (x,), i) for i, x in enumerate(c.freevars)),
            *(Setup("wrap" if x in names else "cell", (x,)) for x in c.cellvars), Setup("made")))
        return

    entry = src.entry
    split = entry.body if entry else None
    direct = c.kind == "function" and bool(dict(c.meta).get("inlined"))
    plain = (src.entries and src.shown and c.kind in ("function", "lambda") and len(names) <= 64
             and not any(p.kind in ("keyword-only", "*args", "**kwargs") for p in f.params))
    bind = Setup("rt::bind_here" if plain else "rt::bind", names)
    guard = (Setup("retry", (name,)),) if src.shown else ()
    stop = (Setup("stop", (refusal,)),) if refusal is not None else ()
    sig = Signature("ordinary", name)
    pre: list[Setup]
    if c.kind == "module":
        sig = Signature("module", name)
        pre = [Setup("invocation"), Setup("init"), Setup("start")]
        if src.context.cells:
            pre.append(Setup("globals"))
        pre.append(Setup("module-ns"))
    elif c.kind == "classbody":
        sig = Signature("class", name)
        pre = [*guard, Setup("module"), Setup("mapping")]
    elif direct:
        sig = Signature("inline", name, len(c.freevars), ("on", "at", "step", "left") if src.incoming else ())
        pre = list(stop)
    elif split:
        yield Entry(sig, (*guard, Setup("declare", names), bind, Setup("forward", (split, *names))))
        sig = Signature("split", split, len(names))
        pre = [Setup("parameters", names)]
        if guard:
            pre.append(Setup("split-retry", (split, *names)))
        pre.append(Setup("module"))
    else:
        if entry and entry.end:
            yield Entry(sig, (Setup("no-output", (entry.end.name,)),))
            sig = Signature("sequence", entry.end.name)
        pre = [*guard, Setup("module")]
    declared = tuple(n for n in layout.frame if n not in names) if split else layout.frame
    pre.append(Setup("declare", declared))
    if direct:
        pre.append(Setup("handed", names))
    elif not split and c.kind not in ("module", "classbody"):
        pre.append(bind)
    if not direct:
        pre.extend(stop)   # after the binding: a refused function reports a bad call as CPython does, then stops
    marked = entry.marked if entry else (src.entries and src.shown and c.kind in ("function", "lambda")) and (
        not layout.stack and not layout.native)
    need(marked is plan.native.marked, "mark policy")
    pre.append(Setup("marked" if marked else "frame", layout.frame))
    if c.kind == "classbody":
        pre.append(Setup("expose"))
    if layout.stack:
        pre.append(Setup("stack", layout.stack))
    if c.kind == "classbody":
        pre.extend(Setup("cell", (x,)) for x in c.cellvars)
    if c.kind != "module":
        pre.extend(Setup("share" if direct else "closure", (x,), i) for i, x in enumerate(c.freevars))
    if c.kind not in ("classbody", "module"):
        pre.extend(Setup("wrap" if x in names else "cell", (x,)) for x in c.cellvars)
    if layout.pending:
        pre.append(Setup("pending"))
    pre.append(Setup("body"))
    yield Entry(sig, tuple(pre))


def _check(inputs: U.Inputs, unit: U.Unit) -> None:
    p, selected = inputs.policy, inputs.selection
    need(type(unit) is U.Unit and same(unit.filename, p.filename) and same(unit.namespace, p.namespace), "build identity")
    need(type(unit.functions) is tuple and type(unit.pool) is tuple and type(unit.constants) is dict, "unit containers")
    need(selected.module is inputs.module and same(selected.namespace, p.namespace) and selected.views is p.views
         and selected.entries is p.entries and selected.enabled is p.typed and selected.refuse == frozenset(dict(p.refuse))
         and selected.looks is (p.looks and not p.prelude), "selection policy")
    cells = not p.namespace.startswith("bella::staged")
    codes = tuple(_tree(inputs.module.code))
    keys = tuple(id(c) for c, _, _ in codes)
    need(len(keys) == len(set(keys)) == len(unit.functions) and tuple(selected.symbols) == keys
         and inputs.controls.keys() == set(keys), "code coverage")
    names = Names(p.macros)
    for c, _, _ in codes:
        sym = selected.symbols[id(c)]
        need(sym.code is c and same(sym.cname, names.allocate("code_" + _base(c.qualname))), "record identity")
        expected = "module_body" if c.kind == "module" else names.allocate("f_" + _base(c.qualname))
        need(same(sym.entry, expected), "wrapper")
    for key, split in selected.bodies.items():
        need(same(split, names.allocate("f_" + _base(selected.symbols[key].code.qualname) + "_body")), "direct symbol")
    for c, _, _ in codes:
        if id(c) in selected.ends:
            need(same(selected.ends[id(c)][0], names.allocate("f_seq_end_" + _base(c.qualname))), "sequence symbol")
    eligible = set()
    pool = Literals(unit, p.macros)
    signatures = []
    incoming: dict[int, C.Incoming] = {}
    seen_entries: set[str] = set()
    for (c, path, parents), f in zip(codes, unit.functions, strict=True):
        key = id(c)
        sym = selected.symbols[key]
        need(type(f) is U.Function and same((f.key, f.path, f.symbol, f.wrapper), (key, path, sym.cname, sym.entry)),
             "function order and symbols")
        src, plan = inputs.controls[key]
        meta = dict(c.meta)
        inline = bool(meta.get("inlined")) and not p.unseen and not p.prelude
        shown = bool(meta.get("frame_file")) or not (p.unseen or p.prelude or meta.get("inlined"))
        if p.sequence and shown and not p.unseen and c.kind not in ("generator", "coroutine", "async generator"):
            eligible.add(key)
        frame = c
        for parent in reversed(parents):
            if not dict(frame.meta).get("inlined"):
                break
            frame = parent
        ctx = src.context
        need(ctx.code is c and ctx.frame is frame and ctx.layout is selected.layouts[key] and ctx.cells is cells and
             ctx.inlined is inline and ctx.identity is p.identity and ctx.state == p.state and ctx.entry is src.entry,
             "scope, lookup and field policy")
        need(src.shown is shown and src.looks is selected.looks and src.counted is p.counted and src.entries is p.entries
             and src.eligible is (key in eligible) and src.entry is inputs.joins.entries.get(key)
             and src.fragments is inputs.joins.fragments.get(key, ()) and same(src.incoming, incoming.get(key))
             and src.doubles is p.doubles and src.local_raise is p.local_raise and same(plan.path, path), "control inputs")
        for prefix, block in plan.blocks.items():
            for node in block.nodes:
                if isinstance(node, C.Count) and node.child:
                    owner: Any = c
                    for part in prefix:
                        owner = getattr(owner, part) if isinstance(part, str) else owner[part]
                    child = owner[node.use].op
                    need(type(child) is G.CallInlined, "counter ABI")
                    incoming[id(child.code)] = node.child
        need(same(f.record, _record(inputs, c, parents, shown, inline)), "code record")
        fr = _frame(c, src, plan, p.macros)
        need(same(f.frame, fr), "public and physical frame")
        entries = tuple(_entries(c, sym.entry, fr, src, plan, dict(p.refuse).get(c.qualname)))
        need(same(f.entries, entries), "entry order and binding")
        early = selected.ends.get(key)
        need(same(f.before, Signature("sequence", early[0]) if early else None), "prototype before record")
        for e in entries:
            sig = e.signature
            if sig.kind == "resume":
                # A resume can overload an ordinary entry. Its C++ parameter type is distinct.
                continue
            need(sig.symbol not in seen_entries, "duplicate definition")
            seen_entries.add(sig.symbol)
            if sig.kind not in ("module", "sequence"):
                signatures.append(sig)
        need(type(f.fragments) is tuple and len(f.fragments) == len(src.fragments), "typed coverage")
        for fragment, tree in zip(src.fragments, f.fragments, strict=True):
            pool.typed(fragment, tree)
        Cursor(src, plan, f.body, pool.values).check()
        pool.visit(f.body)
    need(selected.eligible == eligible, "sequence visibility")
    need(same(unit.prototypes, tuple(signatures)), "prototype coverage")
    need(same(unit.globals, tuple(pool.cells) if cells else None) and (cells or not pool.cells), "globals layout")
    need(same(unit.names, tuple(sorted(pool.strings.items(), key=lambda pair: pair[1]))), "intern table")
    need(len(unit.pool) == len(pool.index) and same(tuple(unit.constants.items()), tuple(pool.constants.items())),
         "literal references or extra initializer")


def check(inputs: U.Inputs, unit: U.Unit) -> None:
    try:
        _check(inputs, unit)
    except InvalidUnit:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        raise InvalidUnit(f"malformed unit: {exc}") from exc
