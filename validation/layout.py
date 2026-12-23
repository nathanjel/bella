"""Refute an L4 location plan against its checked L2 code. No allocation or slot search here.

The first walk checks lexical ownership and declaration order, including the C++
nesting of successive handler matches. The second visits definitions with wf2's
live set on that particular edge, after operands have been taken over.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from pipeline.l2 import grammar as G
from pipeline.l2 import wf
from pipeline.l2.resolve import moved_on_use
from pipeline.l4.layout import Body, Drops, Layout, Path


class InvalidLayout(Exception):
    pass


def _require(ok: bool, path: Path, reason: str) -> None:
    if not ok:
        raise InvalidLayout(f"{path}: {reason}")


def _newest(names: set[str]) -> tuple[str, ...]:
    return tuple(sorted(names, key=lambda n: int(m[0]) if (m := re.search(r"[0-9]+$", n)) else -1, reverse=True))


@dataclass
class _Block:
    local: set[int] = field(default_factory=set)      # defs outside nested try regions
    saved: set[int] = field(default_factory=set)      # nested suspending regions
    stores: set[str] = field(default_factory=set)
    suspends: bool = False

    def include(self, part: _Block, *, nested: bool = False) -> None:
        self.stores.update(part.stores)
        self.suspends |= part.suspends
        self.saved.update(part.saved)
        if not nested:
            self.local.update(part.local)
        elif part.suspends:
            self.saved.update(part.local)

    def drops(self) -> Drops:
        return (*sorted(self.local | self.saved, reverse=True), *_newest(self.stores)) if self.suspends else _newest(self.stores)


class _Replay(wf._Checker):
    def __init__(self, c: G.Code, plan: Layout) -> None:
        super().__init__(lifetimes=True)
        self.root = c
        self.plan = plan
        self.gen = c.kind == "generator"
        self.reserved: set[int] = set()
        self.methods: dict[int, int] = {}
        self.unpack: set[int] = set()
        self.seen: set[Path] = set()
        self.paths: dict[int, Path] = {}
        self.path: Path = ()

    def code(self, code: G.Code) -> None:
        if code is self.root:
            super().code(code)

    def block(self, code: G.Code, body: Body, live: set[int], loops: list[wf._Loop]) -> set[int] | None:
        parent = self.path
        self.path = (*self.paths.get(id(body), ()), 0)
        end = super().block(code, body, live, loops)
        self.path = parent
        return end

    def define(self, code: G.Code, live: set[int], t: G.Temp) -> None:
        n = t.n
        slots = self.plan.slots
        for other in live:
            a, b = slots[n], slots[other]
            _require(a != b, self.path, f"live t{n} and t{other} share t{a}")
            if other == self.methods.get(n):
                _require(a < b, self.path, "method above receiver")
            elif n in self.reserved:
                _require((a < b) == (n < other), self.path, "reserved result or middle operand")
            elif n in self.unpack:
                _require(a > b, self.path, "unpack order")
            elif not self.gen:
                _require(a > b, self.path, f"t{n} below live t{other}")
        super().define(code, live, t)

    def stmt(self, code: G.Code, s: G.Stmt, live: set[int], loops: list[wf._Loop]) -> set[int] | None:
        path, p = self.path, self.plan
        step = p.steps.get(path)
        if step is None or step.before != live:
            raise InvalidLayout(f"{path}: missing or wrong live set before effect")
        self.seen.add(path)
        given: list[G.Atom | None] = []
        if isinstance(s, (G.Let, G.Do)):
            op = s.op
            if isinstance(op, G.Call):
                args = [*op.args, *(v for _, v in op.kw)]
                given = [op.func if i == -1 else args[i] for i in op.moved]
            elif isinstance(op, G.CallEx):
                given = [(op.args, op.kwargs)[i] for i in op.moved]
            elif isinstance(op, G.CallInlined):
                given = [op.it]
            elif isinstance(op, G.Yield):
                given = [op.value]
        elif isinstance(s, (G.Store, G.Return)):
            given = [s.value]
        handed = {a.n for a in given if isinstance(a, G.Temp)}
        _require(step.handed == handed and not (handed & (p.views.keys() | p.truths)), path, "move of non-owner")
        owners = live - handed - p.views.keys() - p.truths
        _require(step.unwind == tuple(sorted(owners, key=p.slots.__getitem__, reverse=True)), path, "unwind before result")
        if isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.Yield, G.YieldFrom)):
            _require(all(n in p.generator for n in owners), path, "generator owner on native stack")
        result = super().stmt(code, s, live, loops)
        _require(step.success == result, path, "live set after success")
        assert isinstance(path[-1], int)
        self.path = (*path[:-1], path[-1] + 1)
        return result


def check(code: G.Code, plan: Layout, barriers: frozenset[int] | None = None) -> None:
    """Check a single code. The actual splice positions come from the caller, independently of the plan."""
    p = plan
    if barriers is None:
        barriers = p.barriers
    replay = _Replay(code, p)
    gen = replay.gen
    raw = dict(code.meta).get("hidden")
    hidden = frozenset(n for n in raw if isinstance(n, str)) if isinstance(raw, frozenset) else frozenset()
    frame = [*code.varnames, *(n for n in code.cellvars if n not in code.varnames), *code.freevars]
    if gen:
        frame.sort(key=(hidden - {a.name for a in code.params if a.public}).__contains__)
    _require(tuple(frame) == p.frame, (), "frame declarations")
    _require(p.barriers == barriers, (), "resume locations")
    _require(not (p.truths & p.views.keys()) and not (gen and (p.views or p.truths)), (), "storage kind")
    declarations_ok: dict[Path, bool] = {}
    scopes: set[Path] = set()
    loops: set[Path] = set()
    finals: dict[Path, Drops] = {}
    handlers: dict[Path, Drops] = {}
    index: dict[int, Path] = {}
    bound: set[Path] = set()
    moves: dict[Path, tuple[int, ...]] = {}
    views: dict[int, str] = {}
    defined: set[int] = set()
    saved: set[int] = set()
    # Generator slots must increase in stack order. Classify each by its first push:
    # frame prefix, enclosing loop or synthetic, pending return, finally stack, expression.
    pushes: dict[str | int, tuple[int, int]] = {}
    returns = False
    spans: dict[int, list[int]] = {}
    local: dict[Path, set[int]] = {}
    loads: dict[int, int] = {}
    for statements in wf._statement_lists(code.body):
        for st in statements:
            if isinstance(st, G.Let):
                defined.add(st.t.n)
            elif isinstance(st, G.Unpack):
                defined.update(t.n for t in st.targets)
    _require(defined == p.slots.keys() and p.truths <= defined, (), "missing or unused slot")

    def declarations(path: Path, b: _Block, force: bool = False) -> None:
        scope = p.scopes.get(path)
        if scope is None:
            raise InvalidLayout(f"{path}: missing scope")
        scopes.add(path)
        _require(scope.temps == b.local, path, "logical scope")
        slots = {p.slots[t] for t in b.local}
        local[path] = slots
        refs = {p.slots[t] for t in b.local if t not in p.views and t not in p.truths}
        bools = {p.slots[t] for t in b.local & p.truths}
        declarations_ok[path] = scope.refs == tuple(sorted(refs)) and scope.bools == tuple(sorted(bools))
        _require(scope.hidden == _newest(b.stores), path, "hidden exception order")
        _require(scope.persistent == (gen and (force or b.suspends)), path, "generator declaration")
        _require(scope.clears == (b.drops() if gen else ()), path, "generator row clears")
        if scope.persistent:
            saved.update(b.local)

    def scan(body: Body, path: Path, protected: bool = False) -> _Block:
        nonlocal returns
        b = _Block()
        if body:
            index[id(body)] = replay.paths[id(body)] = path
        for i, s in enumerate(body):
            here = (*path, i)
            if isinstance(s, (G.Store, G.Unpack, G.Return)) and isinstance(s.value, G.Temp):
                _require(s.value.n not in p.truths, here, "bool consumed as object")
            if isinstance(s, G.Raise):
                _require(not any(isinstance(a, G.Temp) and a.n in p.truths for a in (s.exc, s.cause)),
                         here, "bool raised as object")
            if isinstance(s, (G.Let, G.Do)):
                op = s.op
                index[id(op)] = here
                if isinstance(op, (G.MakeFunction, G.CallInlined)):
                    index[id(op.code)] = here
                if isinstance(op, G.Load) and op.bound:
                    bound.add(here)
                if isinstance(op, (G.Call, G.CallEx)):
                    moves[here] = op.moved
                if isinstance(op, (G.Yield, G.YieldFrom)):
                    b.suspends = True
                if isinstance(s, G.Let):
                    n = s.t.n
                    b.local.add(n)
                    if isinstance(op, G.GetAttr) and op.method and isinstance(op.obj, G.Temp):
                        replay.methods[n] = op.obj.n
                    if isinstance(op, G.Compare) and isinstance(op.a, G.Temp) and isinstance(op.b, G.Temp) and op.a.n > op.b.n:
                        replay.reserved.add(op.b.n)
                    if isinstance(op, G.InPlace) and isinstance(op.a, G.Temp) and op.a.n > n:
                        replay.reserved.add(n)
                    if isinstance(op, G.Load) and op.view:
                        views[n] = op.ref.id
                        loads[n] = i
                    if n in p.truths:
                        _require(isinstance(op, (G.Truth, G.Not)) or (isinstance(op, G.Copy)
                                 and isinstance(op.a, G.Temp) and op.a.n in p.truths), here, "bool definition")
                        spans.setdefault(n, []).append(int(here[1]))
                for atom in wf._operands(op):
                    if isinstance(atom, G.Temp) and atom.n in p.truths:
                        _require(isinstance(op, (G.Truth, G.Not)) or (isinstance(op, G.Copy)
                                 and isinstance(s, G.Let) and s.t.n in p.truths), here, "bool used as object")
                        spans.setdefault(atom.n, []).append(int(here[1]))
            elif isinstance(s, G.Release):
                if s.t.n in p.views and path == ("body",):
                    _require(s.t.n in loads and not any(loads[s.t.n] < pos <= i for pos in barriers),
                             here, "view across resume")
                if s.t.n in p.truths:
                    spans.setdefault(s.t.n, []).append(int(here[1]))
            elif isinstance(s, G.Unpack):
                b.local.update(t.n for t in s.targets)
                replay.unpack.update(t.n for t in s.targets)
            elif isinstance(s, G.Store) and s.ref.id in hidden:
                b.stores.add(s.ref.id)
                pushes.setdefault(s.ref.id, (3 if "finalbody" in path else 1, len(pushes)))
            elif isinstance(s, G.Return):
                returns |= protected
            elif isinstance(s, (G.If, G.IfEnd, G.Loop)):
                if isinstance(s, G.IfEnd):
                    _require(s.t.n not in p.truths, here, "bool tested as end marker")
                if isinstance(s, G.If) and s.test.n in p.truths:
                    spans.setdefault(s.test.n, []).append(int(here[1]))
                if isinstance(s, G.Loop):
                    for h in s.holds:
                        _require(h.n not in p.truths, here, "bool as loop hold")
                        pushes.setdefault(h.n, (3 if "finalbody" in path else 1, len(pushes)))
                inner = scan(s.body, (*here, "body"), protected)
                if isinstance(s, G.Loop):
                    loops.add(here)
                    index[id(s)] = here
                    loop = p.loops.get(here)
                    if loop is None or loop.holds != s.holds:
                        raise InvalidLayout(f"{here}: loop holds")
                    explicit = bool(inner.stores and s.holds)
                    folded = explicit and gen and inner.suspends
                    drops: Drops = ()
                    if explicit:
                        own = {p.slots[t] for t in inner.local if t not in p.views and t not in p.truths}
                        drops = inner.drops() if folded else (*sorted(own, reverse=True), *_newest(inner.stores))
                        drops += tuple(p.slots[t.n] for t in s.holds)
                    _require(loop.folded == folded and loop.unwind == drops, here, "loop unwind order")
                b.include(inner)
                b.include(scan(s.orelse, (*here, "orelse"), protected))
            elif isinstance(s, G.Try):
                _require(not any(h.type and h.type.n in p.truths for h in s.handlers), here, "bool as handler type")
                inside = protected or bool(s.finalbody)
                tried = scan(s.body, (*here, "body"), inside)
                parts = [(scan(h.match, (*here, "handlers", j, "match"), inside),
                          scan(h.body, (*here, "handlers", j, "body"), inside)) for j, h in enumerate(s.handlers)]
                other = scan(s.orelse, (*here, "orelse"), inside)
                final = scan(s.finalbody, (*here, "finalbody"), protected)
                chain, whole = _Block(), _Block()
                whole.include(tried)
                for test, handler in parts:
                    whole.include(test)
                    whole.include(handler)
                    chain.include(handler)
                whole.include(other)
                flat = gen and (whole.suspends or final.suspends)
                if flat:
                    index[id(s)] = here
                    if s.finalbody:
                        finals[here] = whole.drops()
                    if parts:
                        matches = {t for test, _ in parts for t in test.local}
                        handlers[here] = (*sorted(matches, reverse=True), *chain.drops())
                for name, part in (("body", tried), ("orelse", other), ("finalbody", final)):
                    declarations((*here, name), part)
                    b.include(part, nested=True)
                for j, (test, handler) in enumerate(parts):
                    declarations((*here, "handlers", j, "match"), test, flat)
                    declarations((*here, "handlers", j, "body"), handler)
                    b.include(test, nested=True)
                    b.include(handler, nested=True)
        return b

    root = scan(code.body, ("body",))
    declarations(("body",), root)
    # A handler block is inside all preceding matches and its own match. Adjacent
    # bodies may share offsets. A slot in a child cannot hide any enclosing slot.
    for path, numbers in local.items():
        enclosing: set[int] = set()
        for i, field_name in enumerate(path):
            enclosing.update(local.get(path[:i], ()))
            if field_name == "handlers":
                j = path[i + 1]
                assert isinstance(j, int)
                for k in range(j + int(path[i + 2] == "body")):
                    enclosing.update(local[(*path[:i], "handlers", k, "match")])
        # A generator uses distinct logical numbers even in a native subregion.
        _require(numbers.isdisjoint(enclosing) and all(n > 0 for n in numbers), path, "declaration hides enclosing slot")
    _require(p.scopes.keys() == scopes and loops == p.loops.keys(), (), "unused scope or loop")
    _require(p.finals == finals and p.handlers == handlers, (), "generator exception rows")
    _require(p.index == index, (), "source index")
    _require(p.bound == bound, (), "bound marks")
    _require(p.moves == moves, (), "move positions")
    _require(all(n in views and views[n] == name for n, name in p.views.items()), (), "unmarked view")
    _require(not any(min(at) < k <= max(at) for at in spans.values() for k in barriers), (), "bool across resume")
    args = {a.name for a in code.params if a.name in hidden and (not gen or moved_on_use(a.name, hidden))}
    _require(p.stack == _newest(root.stores | args), (), "hidden guard")
    _require(p.pending == returns, (), "pending return")
    if gen:
        # A combined row spans several regions. Even a native sibling's number can be
        # named by the clears (empty then), so the resume needs a binding for it too.
        for drops in (*finals.values(), *handlers.values()):
            saved.update(n for n in drops if isinstance(n, int))
        ranks: dict[str | int | None, tuple[int, int]] = {name: (0, i) for i, name in enumerate(frame)}
        ranks.update({n: (4, n) for n in saved})
        if returns:
            ranks[None] = (2, 0)
        for key in pushes.keys() & ranks.keys():
            ranks[key] = pushes[key]
        _require(tuple(sorted(ranks, key=ranks.__getitem__)) == p.generator, (), "generator stack order")
        _require(all(t == slot for t, slot in p.slots.items()), (), "generator temporary numbering")
    else:
        _require(not p.generator, (), "unexpected generator slots")
    _require(p.escape == tuple(sorted(saved, reverse=True)), (), "generator escape order")
    replay.code(code)
    _require(replay.seen == p.steps.keys(), (), "unexpected step")
    _require(not replay.errors, (), str(replay.errors[:1]))
    for path, correct in declarations_ok.items():
        _require(correct, path, "declaration order or set")
