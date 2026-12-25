"""Existing typed joins, Question 111 step 2. Select spans before layout, link against
the final records and physical slots afterwards. Pool keys stay symbolic until the
unit pass visits this function (the unit numbers them in first-use order).
"""
from __future__ import annotations

import dataclasses
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from pipeline.l2 import grammar as G
from pipeline.l2.views import fast_locals
from pipeline.l3 import grammar as L3
from pipeline.l3.grammar import TypedBody
from pipeline.l3.lower import loop_regions, typed_body
from pipeline.l4 import grammar as C, layout as L, wf
from pipeline.l4.lower import Unit, region_cpp, typed_cpp
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register
from validation.certificates import RangeCertificate
from validation.sequence_end import SequenceEnd

type Source = TypedBody | L3.Region
type Tree = tuple[C.CStmt, ...]


@dataclass(frozen=True)
class Symbol:
    code: G.Code
    cname: str
    entry: str


@dataclass(frozen=True)
class Inputs:
    module: G.Module
    symbols: dict[int, Symbol]
    namespace: str
    enabled: bool
    refuse: frozenset[str]
    looks: bool
    views: bool
    entries: bool
    local: Callable[[str], str]
    layouts: dict[int, L.Layout]
    selected: dict[int, tuple[Source, ...]]
    bodies: dict[int, str]
    targets: dict[tuple[str, ...], int]
    eligible: frozenset[int]                    # frames visible to the sequence-end caller
    ends: dict[int, tuple[str, SequenceEnd]]


@dataclass(frozen=True)
class End:
    name: str
    paths: tuple[L.Path, ...]                  # boxed operations with an exceptional output


@dataclass(frozen=True)
class Entry:
    path: L.Path
    record: str
    wrapper: str
    params: tuple[str, ...]
    body: str | None
    marked: bool
    binding: str
    end: End | None = None


@dataclass(frozen=True)
class Boundary:
    at: int
    label: str
    live: frozenset[int]
    bound: frozenset[str]


@dataclass(frozen=True)
class Guard:
    path: L.Path                              # source occurrence, or the entry's code path
    test: L3.EnterGuard | L3.LoadMethod | L3.Call | L3.RangeLoop


@dataclass(frozen=True)
class Fragment:
    entry: Entry
    source: Source
    locals: dict[str, str]
    slots: dict[int, str]
    pool: tuple[tuple[str, str], ...]
    guards: tuple[Guard, ...]
    edges: dict[L.Path, Entry]                     # call or method load occurrence
    boundaries: tuple[Boundary, ...]           # entry, guard misses, region success
    proofs: tuple[tuple[int, RangeCertificate], ...]  # range load index, certificate
    tree: Tree
    cleanup: dict[L.Path, tuple[str, ...]]     # RAII slots at a throw or transfer, newest first

    @property
    def region(self) -> bool:
        return isinstance(self.source, L3.Region)


@dataclass(frozen=True)
class Joins:
    entries: dict[int, Entry]
    fragments: dict[int, tuple[Fragment, ...]]


class _Select:
    def __init__(self, module: G.Module, namespace: str, by_code: dict[int, Symbol], refuse: frozenset[str],
                 enabled: bool, body_name: Callable[[str], str]) -> None:
        self.module, self.namespace, self.by_code, self.refuse = module, namespace, by_code, refuse
        self.targets: dict[tuple[str, ...], int] = {}
        self.direct_bodies: dict[int, str] = {}
        self.direct_arity: dict[str, int] = {}
        self.method_arity: dict[tuple[str, str], int] = {}
        self.init_arity: dict[str, int] = {}
        self.entered: set[int] = set()
        if not enabled:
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
            if (code is not None and not G.resumes(code.kind) and code.kind == "function" and not code.cellvars and not code.freevars and id(code) in self.by_code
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

        def target(key: tuple[str, ...], code: G.Code) -> None:
            if id(code) not in self.direct_bodies:
                self.direct_bodies[id(code)] = body_name(code.qualname)
            self.targets[key] = id(code)

        for name in arity:
            target(("global", name), candidates[name])
        for key in method_arity:
            target(("method", *key), methods[key])
        for name in init_arity:
            target(("init", name), inits[name])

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
                if (code is not None and not G.resumes(code.kind) and code.kind == "function" and not code.cellvars and not code.freevars
                        and id(code) in self.by_code and code.params
                        and all(p.kind in ("positional-only", "positional-or-keyword") for p in code.params)
                        and not dict(code.meta).get("inlined", False) and code.qualname not in self.refuse):
                    methods[(f"__main__.{st.ref.id}", m)] = code
                    if m == "__init__":
                        inits[st.ref.id] = code
        return methods, inits


def _has_try(body: L.Body) -> bool:
    """Whether a `try` stands anywhere in a code's statements (a `with` is one), the code objects inside left out."""
    for s in body:
        if isinstance(s, G.Try):
            return True
        if isinstance(s, (G.If, G.IfEnd, G.Loop)) and (_has_try(s.body) or _has_try(s.orelse)):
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


def _switch(name: str, default: str) -> bool:
    value = os.environ.get(name, default)
    if value not in ("on", "off"):
        raise ValueError(f"{name} is {value!r}: it is on or off")
    return value == "on"


def check_layout_on() -> bool:
    return _switch("BELLA_CHECK_LAYOUT", "off")


def seq_end_on() -> bool:
    return _switch("BELLA_SEQ_END", "on")


def prepare(module: G.Module, symbols: dict[int, Symbol], namespace: str, enabled: bool, refuse: frozenset[str],
            looks: bool, views: bool, entries: bool, local: Callable[[str], str], body_name: Callable[[str], str],
            eligible: frozenset[int], certify: Callable[[G.Code], SequenceEnd | None], end_name: Callable[[str], str]) -> Inputs:
    from validation import layout as validator
    checking = check_layout_on()
    checked_paths = None
    select = _Select(module, namespace, symbols, refuse, enabled, body_name)
    args = select.direct_arity, select.method_arity, select.init_arity
    paths: dict[int, L.Path] = {id(module.code): ()}
    layouts: dict[int, L.Layout] = {}
    selected: dict[int, tuple[Source, ...]] = {}
    ends: dict[int, tuple[str, SequenceEnd]] = {}
    for key, symbol in symbols.items():
        c = symbol.code
        barriers: frozenset[int] = frozenset()
        if enabled and not G.resumes(c.kind) and c.kind == "function" and c.qualname not in refuse:
            tb = typed_body(c, *args, entry=key in select.entered)
            if tb:
                selected[key] = (tb,)
                barriers = tb.resumes
            elif regions := loop_regions(c, *args):
                selected[key] = regions
                barriers = frozenset(k for r in regions for k in (r.start, r.start + 1, r.end + 1))
        # A split or whole typed body has its own entry ABI. A loop region
        # can coexist with an ordinary tail outside the loop.
        if (key in eligible and c.qualname not in refuse and key not in select.direct_bodies
                and not (key in selected and isinstance(selected[key][0], TypedBody))
                and (cert := certify(c)) is not None):
            ends[key] = end_name(c.qualname), cert
        plan = layouts[key] = L.layout(c, barriers, code_path=paths[key])
        if checking:
            try:
                if checked_paths is None:
                    checked_paths = validator.CodePaths(module.code)
                validator.check(c, plan, barriers, checked_paths)
            except validator.InvalidLayout:
                raise
            except Exception as exc:
                # The staged-text and source-depth handlers must never swallow checker faults.
                raise RuntimeError(f"L4 layout checker failed for {c.qualname}") from exc
        for child, path in plan.index.items():
            if child in symbols:
                paths[child] = (*plan.code_path, *path, "op", "code")
    return Inputs(module, symbols, namespace, enabled, refuse, looks, views, entries, local, layouts,
                  selected, select.direct_bodies, select.targets, eligible, ends)


def _entry(inputs: Inputs, key: int) -> Entry:
    symbol, layout = inputs.symbols[key], inputs.layouts[key]
    c = symbol.code
    marked = not layout.stack and ((key in inputs.selected and isinstance(inputs.selected[key][0], TypedBody)) or
                                   (inputs.entries and not _has_try(c.body)))
    plain = inputs.entries and len(c.params) <= 64 and all(p.kind.startswith("positional") for p in c.params)
    order = ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
    params = tuple(p.name for p in sorted(c.params, key=lambda p: order.index(p.kind)))
    end = None
    if key in inputs.ends:
        name, cert = inputs.ends[key]
        end = End(name, tuple(tuple(part for step in t.path for part in step) for t in cert.tails))
    return Entry(layout.code_path, symbol.cname, symbol.entry, params,
                 inputs.bodies.get(key), marked, "rt::bind_here" if plain else "rt::bind", end)


def _cleanup(tree: Tree, path: L.Path = (), owners: tuple[str, ...] = ()) -> Iterator[tuple[L.Path, tuple[str, ...]]]:
    """The declaration in progress is not yet a destructor on the error edge.
    Moved and reset slots still run their (empty) destructors."""
    outer = len(owners)
    for i, s in enumerate(tree):
        here = (*path, i)
        if isinstance(s, (C.CDecl, C.CAssign, C.CExprStmt, C.CReturn, C.CGoto, C.CIf)):
            yield here, owners
        if isinstance(s, C.CDecl) and s.ctype in ("Ref", "rt::Owned"):
            owners = (s.name, *owners)
        if isinstance(s, (C.CBlock, C.CFor)):
            yield from _cleanup(s.body, (*here, "body"), owners)
            if isinstance(s, C.CFor):
                yield (*here, "steps"), owners
        if isinstance(s, C.CIf):
            yield from _cleanup(s.then, (*here, "then"), owners)
            yield from _cleanup(s.orelse, (*here, "orelse"), owners)
    yield (*path, "end"), owners[:len(owners) - outer]


def _link(inputs: Inputs, key: int, entries: dict[int, Entry], src: Source) -> Fragment:
    layout, entry, code = inputs.layouts[key], entries[key], inputs.symbols[key].code
    local = {n: inputs.local(n) for n in layout.frame}
    slots = {n: f"t{layout.slots[n]}" for n in src.handed_temps}
    pool: dict[tuple[str, str], None] = {}
    cells = not inputs.namespace.startswith("bella::staged")

    def operand(kind: str, text: str) -> str:
        pool[kind, text] = None
        return kind + text

    def global_args(name: str) -> tuple[C.CExpr, ...]:
        index = (C.CName("GLOBALS"), C.CName(operand("@g", name))) if cells else ()
        return (*index, C.CName(operand("@s", name)))

    edges: dict[L.Path, Entry] = {}
    guards: list[Guard] = []
    # Conditional expressions can write both calls into one temporary.
    # Their global loads are distinct, as are method receiver occurrences.
    sites: dict[tuple[int, int], L.Path] = {}
    for _, block, _ in L.blocks(code.body):
        for s in block:
            if isinstance(s, G.Let) and isinstance(s.op, (G.Call, G.GetAttr)):
                operand_source = s.op.func if isinstance(s.op, G.Call) else s.op.obj
                if isinstance(operand_source, G.Temp):
                    sites[s.t.n, operand_source.n] = layout.code_path + layout.index[id(s.op)]
    links: dict[tuple[str, ...], tuple[str, str]] = {}

    def calls(body: tuple[L3.Stmt, ...]) -> None:
        for st in body:
            match st:
                case L3.If(_, left, right):
                    calls(left)
                    calls(right)
                case L3.EnterGuard():
                    guards.append(Guard(layout.code_path, st))
                case L3.RangeLoop():
                    guards.append(Guard((*layout.code_path, "body", st.deopt - 1), st))
                    calls(st.body)
                case L3.Let(t, op):
                    if isinstance(op, L3.Call) or (isinstance(op, L3.LoadMethod) and (op.direct or op.list_append)):
                        receiver = op.func if isinstance(op, L3.Call) else op.recv
                        assert isinstance(receiver, L3.T)
                        guards.append(Guard(sites[t.n, receiver.n], op))
                    target: tuple[str, ...]
                    if isinstance(op, L3.Call) and op.direct:
                        target = ("global", op.direct)
                    elif isinstance(op, L3.Call) and op.init:
                        target = ("init", op.init)
                    elif isinstance(op, L3.LoadMethod) and op.direct:
                        target = ("method", *op.direct)
                    else:
                        continue
                    dest = edges[guards[-1].path] = entries[inputs.targets[target]]
                    assert dest.body
                    links[target] = dest.record, dest.body

    stmts = src.body if isinstance(src, TypedBody) else (src.loop,)
    calls(stmts)
    labels = src.resumes if isinstance(src, TypedBody) else {src.start + 1}
    misses = {i: f"boxed_{i}" for i in sorted(labels)}
    unit = Unit(local.__getitem__, global_args, misses.__getitem__, inputs.looks,
                direct=lambda n: links.get(("global", n)), method=lambda k: links.get(("method", *k)),
                init=lambda n: links.get(("init", n)), global_load="rt::load_global_cell" if cells else "rt::load_global",
                returns="rt::Owned" if entry.body else "Ref", marked=entry.marked, boxed_temp=slots.__getitem__,
                attr=lambda n: operand("@s", n), constant=lambda v: operand("@k", v),
                receiver_locals=fast_locals(code) if inputs.views else frozenset())
    tree = typed_cpp(src, unit) if isinstance(src, TypedBody) else region_cpp(src, unit, code.qualname)
    cuts = [(src.start if isinstance(src, L3.Region) else 0, ""), *misses.items()]
    if isinstance(src, L3.Region):
        cuts.append((src.end + 1, f"after_{src.start}"))
    boundaries = []
    for at, label in cuts:
        live = layout.steps["body", at].before if at < len(code.body) else frozenset()
        bound = {p.name for p in code.params}
        for st in code.body[:at]:
            if isinstance(st, G.Store) and st.ref.kind == "local":
                bound.add(st.ref.id)
            elif isinstance(st, (G.Delete, G.If, G.IfEnd, G.Loop, G.Try)):
                for _, block, _ in L.blocks((st,)):
                    for s in block:
                        if isinstance(s, G.Delete):
                            bound.discard(s.ref.id)
                        if isinstance(s, G.Try):
                            bound.difference_update(h.name.id for h in s.handlers if h.name)
        boundaries.append(Boundary(at, label, live, frozenset(bound)))
    ranges = {id(s.cert): s.deopt - 1 for s in stmts if isinstance(s, L3.RangeLoop)}
    proofs = []
    start = -1
    for cert in src.certificates:
        if id(cert) in ranges:
            start = ranges[id(cert)]
        assert start >= 0, "certificate outside a range"
        proofs.append((start, cert))
    known = {*local.values(), *slots.values(), "frame", "M", "GLOBALS", *(k + n for k, n in pool),
             *(s for pair in links.values() for s in pair)}
    wf.check(tree, known, {b.label for b in boundaries if b.label},
             {e.body: len(e.params) + 1 for e in edges.values() if e.body}, marked=entry.marked)
    return Fragment(entry, src, local, slots, tuple(pool), tuple(guards), edges, tuple(boundaries), tuple(proofs), tree, dict(_cleanup(tree)))


@register(PassSpec(
    name="joins", source=Level.L3, target=Level.L4,
    requires=frozenset({Fact.LAYOUT, Fact.LIFETIMES_EXPLICIT}), produces=frozenset({Fact.JOINS}),
    obligations=(
        Obligation("wf", "Each typed entry and direct target has a definition and each exit has a matching continuation."),
        Obligation("semantics", "Preserve L2 effects, guard misses, owners and returns at every splice."),
        Obligation("fact_sound", "Check guards, arithmetic hypotheses and operand locations against their L2 occurrences."),
        Obligation("terminates", "Finite walks of selected fragments and lookups in the final definition table."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("validation/tests/test_joins_plan.py", "refmodel/tests/test_joins.py", "pipeline/tests/test_joins_compiled.py",
              "pipeline/tests/test_typed_methods.py", "pipeline/tests/test_loop_regions.py", "make slice"),
))
def joins(inputs: Inputs) -> Joins:
    entries = {k: _entry(inputs, k) for k in inputs.selected.keys() | inputs.bodies.keys() | inputs.ends.keys()}
    return Joins(entries, {k: tuple(_link(inputs, k, entries, s) for s in spans) for k, spans in inputs.selected.items()})


def resolve(tree: Tree, names: dict[str, C.CExpr]) -> Tree:
    """Replace only pool operands. Strings in comments and literals are opaque."""
    def visit(x: Any) -> Any:
        if isinstance(x, C.CName):
            return names[x.id] if x.id.startswith("@") else x
        if isinstance(x, tuple):
            return tuple(map(visit, x))
        if dataclasses.is_dataclass(x) and not isinstance(x, type):
            return type(x)(*(visit(getattr(x, f.name)) for f in dataclasses.fields(x)))
        return x
    return tuple(map(visit, tree)) if names else tree
