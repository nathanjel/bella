"""Frame and entry ABI for a single definition. The body instruction in a
prologue is the only splice of that definition's checked control stream."""
from __future__ import annotations

from dataclasses import dataclass

from pipeline.l2 import grammar as G
from pipeline.l4 import control as C


@dataclass(frozen=True)
class Parameter:
    name: str
    public: str | None
    kind: str


@dataclass(frozen=True)
class Frame:
    params: tuple[Parameter, ...]
    namespace: str
    names: tuple[str, ...]
    cells: tuple[str, ...]
    free: tuple[str, ...]
    slots: tuple[int, ...]
    locals: tuple[tuple[str, str], ...]
    fields: tuple[str | int | None, ...]
    integers: tuple[tuple[str, C.Site], ...]
    errors: int
    incoming: C.Words | None


@dataclass(frozen=True)
class Setup:
    kind: str
    names: tuple[str, ...] = ()
    index: int = 0


@dataclass(frozen=True)
class Signature:
    kind: str
    symbol: str
    arity: int = 0
    words: tuple[str, ...] = ()


@dataclass(frozen=True)
class Entry:
    signature: Signature
    actions: tuple[Setup, ...]


def frame(inputs: C.Inputs, plan: C.Plan, local: dict[str, str]) -> Frame:
    c, layout = inputs.context.code, inputs.context.layout
    order = ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
    meta = dict(c.meta)
    hidden = meta.get("hidden")
    hidden_names: frozenset[str] = hidden if isinstance(hidden, frozenset) else frozenset()
    # A generator's hidden arguments without an alias are stack values.
    # Keep both physical arguments, but only the iterable has a public name (.0).
    params = tuple(Parameter(p.name, p.public or (None if G.resumes(c.kind) and p.name in hidden_names else p.name), p.kind)
                   for p in sorted(c.params, key=lambda p: order.index(p.kind)))
    co_vars, co_cells = meta.get("co_varnames"), meta.get("co_cellvars")
    variables = co_vars if isinstance(co_vars, tuple) else c.varnames
    public = {p.name: p.public for p in params if p.public is not None}
    names = (*public.values(), *(n for n in variables if n not in public and n not in hidden_names))
    cells = tuple(n for n in (co_cells if isinstance(co_cells, tuple) else c.cellvars) if n not in hidden_names)
    free = tuple(n for n in c.freevars if n not in hidden_names)
    visible = (*names, *(n for n in cells if n not in names), *free)
    internal = {alias: name for name, alias in public.items()}
    deref = {*c.cellvars, *c.freevars}
    indices = {n: 2 * i + (n in deref) for i, n in enumerate(layout.frame)}
    slots = [indices.get(internal.get(n, n), -1) for n in visible]
    shadows = meta.get("shadows")
    if isinstance(shadows, tuple):
        # A negative entry links to (active result, private slot, fallback).
        # Append outer first so the innermost active binding wins.
        for alias, name, result, cell in shadows:
            for i, public_name in enumerate(visible):
                if public_name == name:
                    offset = len(slots)
                    slots.extend((indices[result] // 2, indices[alias] | int(cell), slots[i]))
                    slots[i] = -2 - offset
    space = {"module": "module", "classbody": "mapping"}.get(c.kind, "fast")
    m = plan.machine
    return Frame(params, space, names, cells, free, tuple(slots), tuple(local.items()), m.fields if m else (),
                 m.integers if m else (), len(m.rows) if m else 0, inputs.incoming.words if inputs.incoming else None)


def entries(inputs: C.Inputs, plan: C.Plan, f: Frame, name: str, refusal: str | None) -> tuple[Entry, ...]:
    c, layout = inputs.context.code, inputs.context.layout
    params = tuple(p.name for p in f.params)
    plain = (inputs.entries and inputs.shown and c.kind in ("function", "lambda") and len(params) <= 64
             and all(p.kind.startswith("positional") for p in f.params))
    abi = inputs.entry
    binding = abi.binding if abi else ("rt::bind_here" if plain else "rt::bind")
    bind = Setup(binding, params)
    retry = [Setup("retry", (name,))] if inputs.shown else []
    stop = [Setup("stop", (refusal,))] if refusal is not None else []
    sig = Signature("ordinary", name)
    direct = c.kind == "function" and bool(dict(c.meta).get("inlined"))
    split = abi.body if abi else None
    result: list[Entry] = []
    actions: list[Setup] = []
    if m := plan.machine:
        resume = name + "_resume"
        if m.resume[0].kind == "segment":
            actions.append(Setup("resume-retry", (resume,)))
        guard = "frame" if c.kind == "generator" else "captured-frame"
        actions.extend((Setup("generator-module"), Setup("aliases"), Setup(guard, layout.frame), *stop, Setup("body")))
        factory = [Setup("module")]
        for e in m.factory:
            if e.kind in ("make", "make-coroutine", "make-async-generator"):
                factory.append(Setup(e.kind, (resume,)))
            elif e.kind in ("aliases", "arguments"):
                factory.append(Setup("factory-" + e.kind, tuple(str(k) for k in e.drops)))
            else:
                factory.append(Setup(e.kind, tuple(str(k) for k in e.path), e.reason))
        return (Entry(Signature("resume", resume), tuple(actions)), Entry(Signature("factory", name), tuple(factory)))
    if c.kind == "module":
        sig = Signature("module", name)
        actions.extend((Setup("invocation"), Setup("init"), Setup("start")))
        if inputs.context.cells:
            actions.append(Setup("globals"))
        actions.append(Setup("module-ns"))
    elif c.kind == "classbody":
        sig = Signature("class", name)
        actions.extend((*retry, Setup("module"), Setup("mapping")))
    elif direct:
        words = inputs.incoming.words.fields if inputs.incoming else ()
        sig = Signature("inline", name, len(c.freevars), words)
        actions.extend(stop)
    elif split:
        result.append(Entry(sig, (*retry, Setup("declare", params), bind, Setup("forward", (split, *params)))))
        sig = Signature("split", split, len(params))
        actions.append(Setup("parameters", params))
        if inputs.shown:
            actions.append(Setup("split-retry", (split, *params)))
        actions.append(Setup("module"))
    else:
        if abi and abi.end:
            result.append(Entry(sig, (Setup("no-output", (abi.end.name,)),)))
            sig = Signature("sequence", abi.end.name)
        actions.extend((*retry, Setup("module")))
    actions.append(Setup("declare", tuple(n for n in layout.frame if not split or n not in params)))
    if direct:
        actions.append(Setup("handed", params))
    elif not split and f.namespace == "fast":
        actions.append(bind)
    if not direct:
        actions.extend(stop)   # a refused function still binds the call and reports argument errors
    actions.append(Setup("marked" if plan.native.marked else "frame", layout.frame))
    if f.namespace == "mapping":
        actions.append(Setup("expose"))
    if layout.stack:
        actions.append(Setup("stack", layout.stack))
    if f.namespace != "module":
        closure = [Setup("share" if direct else "closure", (n,), i) for i, n in enumerate(c.freevars)]
        cells = [Setup("wrap" if n in params and f.namespace == "fast" else "cell", (n,)) for n in c.cellvars]
        actions.extend(cells + closure if f.namespace == "mapping" else closure + cells)
    if plan.native.pending:
        actions.append(Setup("pending"))
    actions.append(Setup("body"))
    result.append(Entry(sig, tuple(actions)))
    return tuple(result)
