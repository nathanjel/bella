"""Refute boxed control against checked L2, layout, joins and operations.

Consume each statement list once, independently of window selection. A covering
arm must end at the same cut with the same logical destinations as the ordinary
rows. Conditional iterator storage is allowed only at its matching step or ABI.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace

from pipeline.l2 import grammar as G, wf
from pipeline.l2.resolve import moved_on_use
from pipeline.l4 import control as C
from pipeline.l4.layout import Body, Path
from pipeline.l4.operations import Arg, H
from validation import doubles
from validation.joins import InvalidJoin, _exact
from validation.sequence_end import Tail, check_sequence_end


class InvalidControl(Exception):
    pass


def need(ok: bool, why: str) -> None:
    if not ok:
        raise InvalidControl(why)


def _exits(body: Body) -> Iterator[G.Stmt]:
    """Only exits addressed to this loop. Nested else is outside its loop."""
    for s in body:
        if isinstance(s, (G.Break, G.Continue, G.EndLoop)):
            yield s
        if isinstance(s, (G.If, G.IfEnd, G.Try)):
            yield from _exits(s.body)
        if isinstance(s, (G.If, G.IfEnd, G.Loop, G.Try)):
            yield from _exits(s.orelse)
        if isinstance(s, G.Try):
            yield from _exits(s.finalbody)
            for h in s.handlers:
                yield from _exits(h.body)


def _guard(n: C.Count, args: tuple[G.Atom, ...]) -> None:
    """range_here accepts only exact signed 63-bit immediates and a nonzero step.
    Check both directions even when the step is unknown until the guard."""
    lo, hi = -2**62, 2**62-1
    bounds = []
    for arg in args:
        if isinstance(arg, G.Temp):
            bounds.append((lo, hi))
        elif type(arg.value) is int:
            bounds.append((arg.value, arg.value))
        else:
            bounds.append((1, 0))                   # impossible hit
    if len(args) == 1:
        bounds.insert(0, (0, 0))
    if len(args) != 3:
        bounds.append((1, 1))
    need(n.bounds == tuple(bounds), "counter bounds")
    first, stop, step = bounds
    signs = []
    if all(lo <= a <= b <= hi for a, b in bounds):
        if step[0] <= -1:
            signs.append(-1)
            need(first[1] - stop[0] <= n.limit and stop[0] + 1 + step[0] >= -2**63, "descending")
        if step[1] >= 1:
            signs.append(1)
            need(stop[1] - first[0] <= n.limit and stop[1] - 1 + step[1] < 2**63, "ascending")
    need(n.signs == tuple(signs) and n.limit == 2**63-1, "step sign or count limit")


def _sole_step(loop: G.Loop, it: G.Temp) -> int:
    counts: dict[int, int] = {}
    wf._mentions(loop, counts)
    steps = [i for i, s in enumerate(loop.body) if isinstance(s, G.Let) and s.op == G.ForNext(it)]
    need(loop.holds == (it,) and counts.get(it.n) == 2 and len(steps) == 1, "iterator consumption")
    return steps[0]


def _receive(code: G.Code, incoming: C.Incoming) -> Path:
    need(code.kind == "function" and bool(dict(code.meta).get("inlined")) and len(code.params) == 1, "child ABI")
    name = code.params[0].name
    hidden = dict(code.meta).get("hidden")
    need(isinstance(hidden, frozenset) and moved_on_use(name, hidden) and name not in code.cellvars, "hidden parameter")
    k = incoming.load
    need(0 <= k < len(code.body)-2, "child site")
    load, delete, loop = code.body[k:k+3]
    if not (isinstance(load, G.Let) and isinstance(load.op, G.Load) and isinstance(loop, G.Loop)):
        raise InvalidControl("child loop")
    ref = load.op.ref
    need(load.t.n == incoming.iterator and ref.kind == "local" and ref.id == name and not load.op.view
         and delete == G.Delete(ref), "child iterator")
    counts: dict[int, int] = {}
    wf._mentions(code.body, counts)
    # Count hidden name occurrences including stores, deletes and cell references.
    refs = [r for body in wf._statement_lists(code.body) for s in body
            if (r := getattr(s.op if isinstance(s, (G.Let, G.Do)) else s, "ref", None)) and r.id == name]
    need(len(refs) == 2 and counts[load.t.n] == 3, "observed child iterator")
    return ("body", k+2, "body", _sole_step(loop, load.t))


@dataclass
class _Check:
    inp: C.Inputs
    plan: C.Plan
    paths: set[Path] = field(default_factory=set)
    users: dict[Path, C.Words] = field(default_factory=dict)
    supplied: dict[Path, C.Words] = field(default_factory=dict)
    cuts: set[int] = field(default_factory=set)
    counts: dict[int, int] = field(default_factory=dict)
    tails: dict[Path, Tail] = field(default_factory=dict)

    def slot_exits(self) -> None:
        """Check the selected tails even if a window suppresses the ordinary row."""
        ctx, cert = self.inp.context, self.inp.certificate
        end = ctx.entry.end if ctx.entry else None
        if cert is not None:
            if not (self.inp.eligible and end and check_sequence_end(ctx.code, cert)):
                raise InvalidControl("disabled or uncertified slot exit")
            for tail in cert.tails:
                path = tuple(part for pair in tail.path for part in pair)
                self.tails[path] = tail
                # Splices are top-level. Protect the operand definitions through
                # Return, or the enclosing If for a tail inside a branch.
                first = ctx.layout.index[id(tail.receiver.op)][1]
                last = tail.path[0][1] + (3 if len(tail.path) == 1 else 0)
                assert isinstance(first, int)
                for splice in self.plan.splices:
                    need(splice.after is not None and (splice.after[0] <= first or splice.at > last)
                         and not any(first < i <= last for i, _ in splice.miss), "typed splice across slot exit")
            need(tuple(self.tails) == end.paths, "slot exit paths")
        else:
            need(end is None, "missing slot certificate")
        sites = {p for p, r in self.inp.operations.rows.items()
                 if r.early is not None or r.helper in (H.LIST_END, H.SLOT_EXIT)}
        need(sites == self.tails.keys(), "slot operation coverage")

    def slot(self, node: C.SlotExit, body: Body, here: Path) -> None:
        ctx = self.inp.context
        tail = self.tails.pop(here, None)
        if not tail or not ctx.entry:
            raise InvalidControl("uncertified slot occurrence")
        need(body[node.at] is tail.item and node.result == node.at + 3 and body[node.result] is tail.result,
             "slot return")
        row = self.inp.operations.rows[here]
        need(row.helper is H.LIST_END and row.early == node.early and node.early.helper is H.SLOT_EXIT,
             "slot operation")
        layout = ctx.layout
        step = layout.steps[here]
        need(node.early.refs == tuple(layout.slots[n] for n in step.unwind)
             and node.early.stack == layout.stack and node.early.fail_frame == (not ctx.entry.marked),
             "slot unwind")

    def test(self, t: C.Test, path: Path, s: G.Stmt) -> None:
        if not isinstance(s, (G.If, G.IfEnd)):
            raise InvalidControl("branch")
        layout = self.inp.context.layout
        n = s.test.n if isinstance(s, G.If) else s.t.n
        kind = "bool" if n in layout.truths else "boxed"
        need(t.value == n and t.kind == ("end" if isinstance(s, G.IfEnd) else kind), "test read")
        step = layout.steps.get(path)
        if not step:                              # textual but unreachable else
            need(t.join is None, "dead join")
            return
        need(n in step.before, "uninitialised test")
        arms = []
        for field_name, body in (("body", s.body), ("orelse", s.orelse)):
            initial = step.before if isinstance(s, G.IfEnd) and field_name == "orelse" else step.before - {n}
            if body:
                key = (*path, field_name)
                need(layout.steps[*key, 0].before == initial, "arm entry")
                end = layout.steps[*key, len(body)-1].success
                if end is not None:
                    arms.append(end)
            else:
                arms.append(initial)
        need(all(a == step.success for a in arms) and bool(arms) == (step.success is not None), "arm assignments")
        need(t.join == (tuple(sorted(arms[0])) if arms else None), "branch join")

    def fusion(self, f: C.Fusion, body: Body, path: Path) -> int:
        k = f.at
        s = body[k]
        if not isinstance(s, G.Let) or not isinstance(s.op, G.Compare):
            raise InvalidControl("comparison")
        op = s.op.op
        order = op in ("<", "<=", ">", ">=", "==", "!=")
        need(op == f.op and (order or self.inp.context.identity and op in ("is", "is-not", "in", "not-in")), "operator")
        kind = "order" if order else "identity" if op.startswith("is") else "membership"
        row = self.inp.operations.rows[*path, k]
        need(f.kind == kind and f.modes == tuple(x.mode for x in row.args if isinstance(x, Arg)), "comparison ABI")
        j = f.truth
        need(k < j < len(body)-1, "truth position")
        hook = body[j]
        if not (isinstance(hook, G.Let) and hook.op == G.Truth(s.t) and body[j+1] == G.Release(s.t)):
            raise InvalidControl("truth hook and result lifetime")
        layout = self.inp.context.layout
        machine = hook.t.n in layout.truths
        need(self.inp.operations.rows[*path, j].helper is (H.TEST if machine else H.TRUTH), "truth mode")
        end = j + 2
        if machine:
            need(f.branch is None, "bool destination")
        else:
            if f.branch is None or end >= len(body):
                raise InvalidControl("missing consuming branch")
            need(f.branch.at == end and isinstance(body[end], G.If) and f.branch.value == hook.t.n, "truth consumer")
            self.test(f.branch, (*path, end), body[end])
            end += 1
        # The intermediate has no other use between definition and death. The
        # checked layout closes machine definitions/uses (including copies).
        drops = tuple(r.t.n for r in body[k+1:j] if isinstance(r, G.Release))
        need(len(drops) == j-k-1 and s.t.n not in drops, "intervening effects")
        need(f.hit.cover == f.miss.cover == tuple(range(k, end)), "comparison cover")
        need(f.hit.run == tuple(range(k+1, j)) and f.hit.drops == drops, "hit releases")
        need(f.miss.run == tuple(range(k, j+2)) and f.miss.drops == (*drops, s.t.n), "ordinary releases or truth")
        need(f.inverted == (machine and all(t in layout.views for t in drops)), "empty hit")
        need(f.hit.writes == f.miss.writes == (hook.t.n if machine else 0), "unassigned truth")
        if before := layout.steps.get((*path, k)):
            after = layout.steps[*path, j+1].success
            need(s.t.n not in before.before and after == (before.before - set(drops)) | {hook.t.n}, "fusion join")
        return end

    def count(self, n: C.Count, body: Body, path: Path) -> int:
        k = n.at
        c = self.inp.context.code
        need(self.inp.counted and c.kind in ("function", "lambda") and 0 <= n.load < k
             and k+3 <= n.use < len(body), "range window")
        load, call, it, use = body[n.load], body[k], body[k+1], body[n.use]
        if not (isinstance(load, G.Let) and isinstance(load.op, G.Load) and isinstance(call, G.Let)
                and isinstance(call.op, G.Call) and isinstance(it, G.Let)):
            raise InvalidControl("producer")
        if not self.counts:
            wf._mentions(c.body, self.counts)
        op = call.op
        need(load.op.ref.kind == "global" and load.op.ref.id == "range" and op.func == load.t
             and self.counts[load.t.n] == 2, "global range origin")
        need(not op.kw and not op.method and 1 <= len(op.args) <= 3, "range arguments")
        _guard(n, op.args)
        here = (*path, k)
        need(n.words.producer == self.plan.path + here and n.words.fields == ("on", "at", "step", "left"), "words")
        positions = [i for i, x in enumerate(op.args) if isinstance(x, G.Temp)]
        row = self.inp.operations.rows[here]
        need(row.helper is H.MOVING and row.cleanup == (*reversed(positions), -1), "ordinary transfers")
        drops = tuple(x.n for x in (*reversed(op.args), load.t) if isinstance(x, G.Temp))
        need(n.drops == drops and n.hit == n.miss == (k, k+1, k+2), "range cover or drops")
        need(self.counts[call.t.n] == 3 and body[k+2] == G.Release(call.t), "range ownership")
        layout = self.inp.context.layout
        if step := layout.steps.get(here):
            need(step.handed == frozenset(drops) and layout.steps[*path, k+2].success == step.handover | {it.t.n},
                 "iterator join")
        if isinstance(use, G.Loop):
            need(n.child is None and n.use == k+3 and it.op == G.Iter(call.t) and self.counts[it.t.n] == 3, "loop hold")
            target = (*path, n.use, "body", _sole_step(use, it.t))
        elif isinstance(use, G.Let) and isinstance(use.op, G.CallInlined) and n.child:
            cells = []
            for s in body[k+3:n.use]:
                if isinstance(s, G.Line):
                    continue
                if not isinstance(s, G.Let) or not isinstance(s.op, G.CellOf):
                    raise InvalidControl("unprotected counter use")
                cells.append(s.t)
            need(it.op == G.Runtime("iter", (call.t,)) and use.op.it == it.t and self.counts[it.t.n] == 2
                 and tuple(cells) == use.op.closure and n.child.words == n.words, "handoff")
            _receive(use.op.code, n.child)
            target = (*path, n.use)
        else:
            raise InvalidControl("counter consumer")
        need(target not in self.supplied, "overlapping counters")
        self.supplied[target] = n.words
        return k+3

    def block(self, body: Body, path: Path, stack: tuple[G.Loop, ...] = (), *, owns: bool = True,
              protected: bool = False) -> None:
        self.paths.add(path)
        if path not in self.plan.blocks:
            raise InvalidControl(f"missing block {path}")
        block = self.plan.blocks[path]
        layout = self.inp.context.layout
        need(block.owns == owns == (path in layout.scopes), "block scope")
        top = path == ("body",)
        k = 0
        for node in block.nodes:
            need(k < len(body) and (node if isinstance(node, int) else node.at) == k, f"source cover {path}")
            s = body[k]
            here = (*path, k)
            end = k+1
            if isinstance(node, C.SlotExit):
                need(not stack and not protected, "slot exit inside loop or protected block")
                self.slot(node, body, here)
            elif isinstance(node, C.Fusion):
                end = self.fusion(node, body, path)
            elif isinstance(node, C.Count):
                end = self.count(node, body, path)
            elif top and self.inp.incoming and self.inp.incoming.load == k:
                need(isinstance(node, C.Receive) and node.miss == (k, k+1), "ordinary child iterator")
                end = k+2
            elif isinstance(node, C.Region):
                end = k + len(node.ordinary)
                need(bool(node.ordinary) and end <= len(body) and node.ordinary == tuple(range(k, end))
                     and (not protected or node.doubles is not None)
                     and self.inp.context.code.kind == "function", "ordinary region")
                if node.doubles is not None:
                    arm = node.doubles
                    need(self.inp.doubles, "disabled double arm")
                    cover = node.ordinary
                    if arm.tail is not None:
                        f = arm.tail
                        need(k <= f.at < end and not f.branch and self.fusion(f, body, path) == end, "double truth join")
                        cover = cover[:-2]
                    try:
                        doubles.check(self.inp.context.code, layout, body, path, cover, arm.certificate)
                    except doubles.InvalidDoubles as exc:
                        raise InvalidControl(str(exc)) from exc
                    misses = tuple((i, f"slow{i}") for i in node.ordinary if isinstance(op := body[i], G.Let)
                                   and isinstance(op.op, (G.Binary, G.InPlace, G.Unary, G.Call)))
                    need(arm.splice == C.Splice(k, misses, (end, "after")), "double continuation")
                need(all((*path, i) in self.inp.operations.rows
                         and self.inp.operations.rows[*path, i].helper not in (H.INLINED, H.NEXT)
                         for i in node.ordinary), "region rows")
            elif isinstance(s, (G.If, G.IfEnd)):
                if not isinstance(node, C.Test):
                    raise InvalidControl("test")
                self.test(node, here, s)
            elif isinstance(s, G.Loop):
                if not isinstance(node, C.Loop):
                    raise InvalidControl("loop")
                holds = tuple(h.n for h in layout.loops[here].holds)
                need(node.holds == holds and node.otherwise == bool(s.orelse), "holds or exhaustion")
                exits = list(_exits(s.body))
                turn = G.falls_through(s.body) or any(isinstance(j, G.Continue) for j in exits)
                looking = any(isinstance(j, G.Break) and j.looks for j in exits)
                need(node.turn == ("increment" if turn and self.inp.looks else "none")
                     and node.looking_break == (looking and self.inp.looks), "look edge")
                if step := layout.steps.get(here):
                    need(set(holds) <= step.before, "entry hold")
                    if s.body:
                        need(layout.steps[*here, "body", 0].before == step.before, "loop entry")
                        back = layout.steps[*here, "body", len(s.body)-1].success
                        need(back is None or back == step.before, "loop backedge")
                self.block(s.body, (*here, "body"), (*stack, s), owns=False, protected=protected)
                self.block(s.orelse, (*here, "orelse"), stack, owns=False, protected=protected)
            elif isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.ForNext, G.CallInlined)) and isinstance(s.op.it, G.Temp):
                if not isinstance(node, C.Use) or node.iterator != s.op.it.n:
                    raise InvalidControl("iterator use")
                if node.words:
                    self.users[here] = node.words
            elif stack and (isinstance(s, (G.EndLoop, G.Break, G.Continue)) or
                            (not protected and self.inp.context.code.kind not in ("generator", "coroutine", "async generator") and isinstance(s, G.Return))):
                if not isinstance(node, C.Jump):
                    raise InvalidControl("loop exit")
                kind = {G.EndLoop: "end", G.Break: "break", G.Continue: "continue", G.Return: "return"}[type(s)]
                leaving = stack[::-1] if kind == "return" else () if kind == "continue" else stack[-1:]
                drops = tuple(t.n for loop in leaving for t in loop.holds)
                need(node.kind == kind and node.drops == drops, "exit drops")
                need(node.run_else == (kind == "end" and bool(stack[-1].orelse)), "else after break")
                need(node.look == (self.inp.looks and isinstance(s, G.Break) and s.looks), "exit look")
                if step := layout.steps.get(here):
                    need(set(drops) <= step.before, "missing exit value")
                    lp = layout.index[id(stack[-1])]
                    if kind == "continue":
                        need(step.before == layout.steps[lp].before, "continue state")
                    elif kind == "end" and stack[-1].orelse:
                        need(step.before - set(drops) == layout.steps[*lp, "orelse", 0].before, "exhaustion state")
                    elif kind == "break":
                        need(step.before - set(drops) == layout.steps[lp].success, "break state")
            else:
                need(type(node) is int, "unexpected replacement")
                if isinstance(s, G.Try):
                    for name, part in (("body", s.body), ("orelse", s.orelse), ("finalbody", s.finalbody)):
                        self.block(part, (*here, name), protected=True)
                    for i, h in enumerate(s.handlers):
                        for name, part in (("match", h.match), ("body", h.body)):
                            self.block(part, (*here, "handlers", i, name), protected=True)
            if top:
                stop = node.use+1 if isinstance(node, C.Count) else end
                need(not any(k < cut < stop for cut in self.cuts), "resume inside window")
            last = body[end-1]
            if isinstance(last, (G.If, G.IfEnd)):
                self.block(last.body, (*path, end-1, "body"), stack, owns=False, protected=protected)
                self.block(last.orelse, (*path, end-1, "orelse"), stack, owns=False, protected=protected)
            k = end
        need(k == len(body), f"incomplete cover {path}")


def check(inputs: C.Inputs, plan: C.Plan) -> None:
    try:
        _exact(plan, C.Plan)
    except InvalidJoin as exc:
        raise InvalidControl("control record shape") from exc
    ctx = inputs.context
    need(plan.path == ctx.layout.code_path and plan.incoming == inputs.incoming, "code or parent ABI")
    resumes = ctx.code.kind in ("generator", "coroutine", "async generator")
    if resumes:
        need(not (inputs.entry or inputs.eligible or inputs.fragments or inputs.incoming or ctx.inlined), "resume ABI")
    need(plan.entry_look == (inputs.looks and not ctx.inlined and not resumes), "entry look")
    v = _Check(inputs, plan)
    if inputs.incoming:
        v.supplied[_receive(ctx.code, inputs.incoming)] = inputs.incoming.words
        v.cuts.add(inputs.incoming.load)  # no region may swallow the guarded load/delete
    need(len(plan.splices) == len(inputs.fragments), "splice count")
    for splice, fragment in zip(plan.splices, inputs.fragments, strict=True):
        edges = fragment.boundaries
        v.cuts.update(b.at for b in edges)
        need(splice.at == edges[0].at, "typed entry")
        if fragment.region:
            need(splice.after == (edges[-1].at, edges[-1].label), "typed success")
            edges = edges[:-1]
        else:
            need(splice.after is None, "whole body continuation")
        need(splice.miss == tuple((b.at, b.label) for b in edges[1:]), "typed resume")
    v.slot_exits()
    v.block(ctx.code.body, ("body",))
    need(not v.tails, "slot exit missing or inside a window")
    need(v.paths == plan.blocks.keys(), "unused block")
    need(v.users == v.supplied, "missing or wrong counter words")
    need(resumes == (plan.machine is not None), "generator control")
    _Simulation(inputs, plan.native, plan.machine).run()
    for (p, _), t in plan.native.tries.items():
        if t.local:
            need(not plan.machine, "local transfer in a generator")
            plain = {i for i in plan.blocks[*p, "body"].nodes if type(i) is int}
            need(all(edge.at in plain for edge in t.local), "local transfer in a control window")


@dataclass(frozen=True)
class _State:
    # Throw has one lexical successor, independent of how this block was
    # entered. A jump first performs explicit cleanup, then C++ unwinds
    # the scopes between its source and the actual transfer destination.
    error: C.Route
    exits: C.Route = ()
    copies: tuple[bool, ...] = ()
    handler: Path = ()

    parents: tuple[int, ...] = ()
    handling: tuple[int, ...] = ()
    pending: tuple[C.Site, ...] = ()

    @property
    def current(self) -> int:
        return self.parents[-1] if self.parents else 0

    def cover(self, k: int, p: Path, exits: C.Route) -> _State:
        return replace(self, error=(C.Event("row", p, reason=k),), parents=(*self.parents, k), exits=(*exits, *self.exits))

    def enter(self, event: C.Event) -> _State:
        return replace(self, error=(event, *self.error), exits=(event, *self.exits))


def _quiet(value: object) -> bool:
    if type(value) is tuple:
        return all(map(_quiet, value))
    return value is None or value is Ellipsis or type(value) in (str, bytes, int, float, complex, bool)


class _Simulation:
    """Check the graph by forward substitution of lexical continuations.
    Only the nonzero normal reasons use the dispatcher. Follow each from
    its source all the way to its loop or function, checking intermediate
    destinations and the lifetime of ret, even in unreachable text."""
    def __init__(self, inputs: C.Inputs, native: C.Native, machine: C.Machine | None) -> None:
        self.inputs, self.n = inputs, native
        self.layout = inputs.context.layout
        self.reasons: dict[C.Site, set[int]] = {}
        self.loops: dict[C.Site, G.Loop] = {}
        self.targets: set[Path] = set()
        self.stars: dict[C.Site, Path] = {}
        self.jumps: set[C.Site] = set()
        self.blocks: set[C.Site] = set()
        self.gen = _Resume(self, machine) if machine else None

    def run(self) -> None:
        inp, layout, n = self.inputs, self.layout, self.n
        code = inp.context.code
        marked = (inp.entry.marked if inp.entry is not None else
                  bool(inp.entries and inp.shown and not layout.stack and code.kind in ("function", "lambda")
                       and not any(isinstance(s, G.Try) for b in wf._statement_lists(code.body) for s in b)))
        need(n.marked == marked and n.pending == layout.pending, "frame and pending declarations")
        fall: C.Route = ()
        if G.falls_through(code.body):
            fall = (C.Event("none"), C.Event("destroy", ("body",)))
            if marked:
                fall = (C.Event("mark"), *fall)
            if self.gen:
                fall = (C.Event("finish"), C.Event("none"))
        need(n.fall == fall, "implicit return")
        need(n.destroy.keys() == {p for p, scope in layout.scopes.items() if not scope.persistent}, "native declaration coverage")
        for path, scope in layout.scopes.items():
            if scope.persistent:
                continue
            need(n.destroy[path] == tuple(reversed(scope.refs)), "Ref destruction order")
        escape = C.Event("row") if self.gen else C.Event("escape", drops=layout.stack)
        self.walk(code.body, ("body",), _State((escape,)))
        if self.gen:
            self.gen.done()
        need(self.reasons.keys() == n.tries.keys() and self.loops.keys() == n.loops.keys(), "protected coverage")
        need(self.jumps == n.jumps.keys() and self.blocks == n.unwind.keys(), "completion coverage")
        need(self.stars == n.stars and self.targets == n.targets.keys(), "handler coverage")
        need(layout.pending == any(1 in reasons for reasons in self.reasons.values()), "unneeded pending return")

    def ranks(self, route: C.Route) -> tuple[dict[int, int], frozenset[int]]:
        # Empty RAII slots are harmless, including a slot explicitly cleared
        # on leaving an inner loop. Only the first clear can release its owner.
        first: dict[int, int] = {}
        for event in route:
            if event.kind == "destroy":
                drops: tuple[int | str, ...] = self.n.destroy[event.path]
            elif event.kind == "loop":
                drops = event.drops
            elif event.kind == "row" and self.gen:
                row = self.gen.m.rows[event.reason]
                drops = (*row.finals, *row.loops, *row.clears)
            else:
                continue
            for slot in drops:
                if isinstance(slot, int):
                    first.setdefault(slot, len(first))
        sink = route[-1]
        entry = self.layout.steps.get(sink.path)
        return first, entry.before if entry else frozenset()

    def order(self, path: Path, unwind: tuple[int, ...], first: dict[int, int], survives: frozenset[int]) -> None:
        previous = -1
        for logical in unwind:
            slot = self.layout.slots[logical]
            if logical in survives:
                need(slot not in first, "destroyed owner visible to catch")
            else:
                rank = first.get(slot, -1)
                need(rank > previous, f"missing or out-of-order unwind at {path}")
                previous = rank

    def walk(self, body: Body, path: Path, state: _State) -> None:
        if path in self.n.destroy:
            state = state.enter(C.Event("destroy", path))
        key = path, state.copies
        self.blocks.add(key)
        need(self.n.unwind.get(key) == state.error, f"exception destination or cleanup at {path}")
        if not self.gen:
            first, survives = self.ranks(state.error)
        for i, s in enumerate(body):
            p = (*path, i)
            site = p, state.copies
            row = self.inputs.operations.rows.get(p)
            if row and row.helper is H.STAR:
                need(bool(state.handler), "missing original exception")
                self.stars[site] = state.handler
            if self.gen and isinstance(s, G.Line):
                need(row is not None and row.helper is H.LINE and row.line == s.n, "generator frame write")
            if self.gen and isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.YieldFrom, G.Yield, G.Await)):
                self.gen.point(site, state, s)
            if (isinstance(s, G.Raise) or (row and row.helper.value.raises != "never")
                    or isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.YieldFrom, G.Await))):
                # The cut is after any transfer, before filling a result.
                # Include borrowed raise operands, and unpack's source.
                step = self.layout.steps.get(p)
                if step:
                    if self.gen:
                        self.gen.cuts.append((p, state.error, step.unwind))
                    else:
                        self.order(p, step.unwind, first, survives)
            if isinstance(s, (G.If, G.IfEnd)):
                self.walk(s.body, (*p, "body"), state)
                self.walk(s.orelse, (*p, "orelse"), state)
            elif isinstance(s, G.Loop):
                self.loops[site] = s
                loop = self.n.loops.get(site)
                if loop is None:
                    raise InvalidControl("missing native loop")
                look = self.inputs.looks and not any(state.copies) and any(
                    isinstance(j, G.Break) and j.looks for j in _exits(s.body))
                storage = self.layout.loops[p]
                cleanup = () if storage.folded else storage.unwind
                if self.gen:
                    if s.orelse:
                        self.gen.ints.append(("ended", site))
                    if look:
                        self.gen.ints.append(("broke", site))
                need(loop.looking == look and loop.cleanup == cleanup, "native loop cleanup or look")
                error = state.error
                if cleanup:
                    error = (C.Event("loop", p, cleanup), *error)
                inner = replace(state, exits=(C.Event("loop", p), *state.exits), error=error)
                self.walk(s.body, (*p, "body"), inner)
                if self.gen:
                    self.gen.loop(p, state)
                self.walk(s.orelse, (*p, "orelse"), state)
            elif isinstance(s, G.Try):
                if self.gen and p not in self.layout.native:
                    self.gen.protected(p, s, state)
                else:
                    self.protected(p, s, state)
            elif isinstance(s, (G.Raise, G.Return, G.Break, G.Continue, G.EndLoop)):
                self.jumps.add(site)
                if isinstance(s, G.Raise):
                    kind = "reraise" if s.exc is None else "cause" if s.has_cause else "raise"
                    need(self.n.jumps.get(site) == (C.Event(kind), *state.error), "raise and propagation")
                else:
                    self.jump(p, s, state)

    def jump(self, p: Path, s: G.Return | G.Break | G.Continue | G.EndLoop, state: _State) -> None:
        reason = {G.Return: 1, G.Break: 2, G.Continue: 3, G.EndLoop: 4}[type(s)]
        if isinstance(s, G.Break) and s.looks and self.inputs.looks and not any(state.copies):
            reason = 5
        pending = reason == 1 and any(x.kind == "finally" for x in state.exits)
        writes = [C.Event("save")] if pending else []
        implicit: list[C.Event] = []
        route = self.n.jumps.get((p, state.copies))
        for edge in state.exits:
            # An outer loop or try belongs only to the finally copies that
            # enclose it. A return may unwind past a copy, a loop jump may not.
            copies = state.copies[:edge.path.count("finalbody")]
            if edge.kind in ("loop", "finally") and isinstance(s, (G.Break, G.Continue)):
                need(copies == state.copies, f"{type(s).__name__.lower()} leaving finally")
            key = edge.path, copies
            if edge.kind in ("restore", "pop-row"):
                writes.append(edge)
            elif edge.kind == "target":
                writes.extend((C.Event("unbind", edge.path), C.Event("delete", edge.path)))
            elif edge.kind == "finally":
                writes.append(C.Event("goto", edge.path, reason=reason))
                need(route == (*writes, *implicit), "transfer to finally")
                need((reason == 1) == pending, "pending return on entry")
                self.reasons[key].add(reason)
                route = dict(self.n.tries[key].dispatch).get(reason)
                writes.clear()
                implicit.clear()
            elif edge.kind == "loop":
                loop = self.loops[key]
                if reason != 3 and loop.holds:
                    drops = tuple(self.layout.slots[t.n] for t in loop.holds)
                    writes.append(C.Event("clear", edge.path, drops))
                if reason == 1:
                    continue
                if reason == 4 and loop.orelse:
                    writes.append(C.Event("exhausted", edge.path))
                if reason == 5:
                    writes.append(C.Event("look", edge.path))
                writes.append(C.Event("continue" if reason == 3 else "break", edge.path))
                need(not pending and route == (*writes, *implicit), "loop continuation")
                return
            else:
                implicit.append(edge)
        if not isinstance(s, G.Return):
            raise InvalidControl("missing loop destination")
        if self.gen:
            writes.append(C.Event("finish"))
        if pending:
            need(self.layout.pending, "missing pending slot")
            writes.append(C.Event("move-ret" if self.gen else "take"))
        else:
            if self.n.marked and (isinstance(s.value, G.Temp) or _quiet(s.value.value)):
                writes.append(C.Event("mark"))
            writes.append(C.Event("return"))
        need(route == (*writes, *implicit), "return transfer or mark")

    def target(self, p: Path, ref: G.NameRef) -> None:
        # Reuse the independent operations ABI checker. Replace the checked
        # opaque caught operand by a literal for its ordinary Store rule.
        from validation.operations import InvalidOperation, _same, _verify
        self.targets.add(p)
        target = self.n.targets.get(p)
        if target is None or not target.store.args or not _same(target.store.args[-1], Arg("caught")):
            raise InvalidControl("target store")
        value = G.Const(None)
        store = replace(target.store, args=(*target.store.args[:-1], Arg("share", value)))
        for stmt, row in ((G.Store(ref, value), store), (G.Delete(ref), target.delete)):
            need(row == type(row)(row.helper, row.args), "synthetic row metadata")
            try:
                _verify(self.inputs.context, p, stmt, row)
            except InvalidOperation as exc:
                raise InvalidControl("target binding ABI") from exc

    def protected(self, p: Path, s: G.Try, outside: _State) -> None:
        site = p, outside.copies
        t = self.n.tries.get(site)
        if t is None:
            raise InvalidControl("missing try")
        self.reasons[site] = set()
        layout = self.layout.native[p]
        inner = outside
        if s.finalbody:
            final = C.Event("finally", p)
            inner = replace(outside, exits=(final, *outside.exits), error=(final,))
        body = replace(inner, error=(C.Event("handlers", p),)) if s.handlers else inner
        self.walk(s.body, (*p, "body"), body)
        code = self.inputs.context.code
        names = dict(code.meta).get("hidden")
        hidden = names if isinstance(names, frozenset) else frozenset()
        expected: list[C.LocalEdge] = []
        if (self.inputs.local_raise and code.kind == "function" and not s.finalbody and s.handlers
                and all(h.type is not None and (not h.name or h.name.id not in hidden) for h in s.handlers)):
            for i, stmt in enumerate(s.body):
                path = (*p, "body", i)
                step = self.layout.steps.get(path)
                if step is None:
                    continue
                if isinstance(stmt, G.Raise) and stmt.exc is not None:
                    kind = "cause" if stmt.has_cause else "raise"
                elif isinstance(stmt, G.Let) and isinstance(stmt.op, G.GetItem):
                    kind = "subscript"
                elif (isinstance(stmt, G.Let) and isinstance(stmt.op, G.GetAttr) and not stmt.op.method
                      and stmt.op.name not in self.inputs.context.state):
                    kind = "getattr"
                else:
                    continue
                owners = tuple(self.layout.slots[n] for n in step.unwind)
                expected.append(C.LocalEdge(i, kind, owners))
        need(t.local == tuple(expected), "local raise operation, occurrence or owners")
        if expected:
            bp = (*p, "body")
            need(self.n.unwind[bp, outside.copies] == (C.Event("destroy", bp), C.Event("handlers", p)),
                 "local raise crosses cleanup")
        need(t.otherwise == ("success" if s.orelse else "absent"), "else requires body success")
        self.walk(s.orelse, (*p, "orelse"), inner)
        need(len(t.handlers) == len(s.handlers), "handler count")
        throw = C.Event("throw")
        rethrow = (C.Event("rethrow"),)
        if s.handlers:
            caught = [C.Event("arrive"), C.Event("clear", drops=layout.to_handlers)]
            if s.orelse:
                caught.append(C.Event("raised"))
            unmatched = (C.Event("propagate", p),) if expected else rethrow
            need(t.catch == (*caught, C.Event("handling")) and t.unmatched == unmatched, "catch entry or no match")
        else:
            need(not t.catch and not t.unmatched, "unexpected catch")
        chain = replace(inner.enter(C.Event("pop", p)), handler=p)
        for i, clause in enumerate(s.handlers):
            h = t.handlers[i]
            hp = (*p, "handlers", i)
            need(h.path == hp, "clause order")
            mp = (*hp, "match")
            self.walk(clause.match, mp, chain)
            # exception_matches can throw with type still live. On either
            # boolean result drop it before the bind or next test.
            chain = chain.enter(C.Event("destroy", mp))
            if clause.type is not None:
                slot = (self.layout.slots[clause.type.n],)
                need(h.match == (C.Event("matches", drops=slot), C.Event("clear", drops=slot)), "type lifetime")
                need(slot[0] in self.n.destroy[mp], "match failure cleanup")
            else:
                need(h.match == (C.Event("bare"),), "bare handler")
            matched = chain
            if clause.name is not None:
                self.target(hp, clause.name)
                need(h.bind == (C.Event("bind", hp),), "bind target")
                remove = (C.Event("unbind", hp), C.Event("delete", hp))
                need(h.normal == (remove if G.falls_through(clause.body) else ()), "normal target deletion")
                failure = (C.Event("clear", drops=layout.before_delete[i]), *remove, throw)
                need(h.failure == failure, "exceptional target deletion")
                matched = replace(chain, error=(*failure, *chain.error), exits=(C.Event("target", hp), *chain.exits))
            else:
                need(not (h.bind or h.normal or h.failure), "spurious target")
            self.walk(clause.body, (*hp, "body"), matched)
        reasons = sorted(self.reasons[site])
        need(tuple(k for k, _ in t.dispatch) == tuple(reasons), "completion arms")
        if not s.finalbody:
            need(t.normal is t.exceptional is None and not (t.final or t.rethrow or t.cancel), "unexpected finally")
            return
        fp = (*p, "finalbody")
        need(t.final == (C.Event("arrive"), C.Event("clear", drops=layout.to_finally), C.Event("handling"))
             and t.rethrow == rethrow, "exceptional finally")
        cold = replace(outside.enter(C.Event("pop", fp)), copies=(*outside.copies, True), handler=())
        warm = replace(outside, copies=(*outside.copies, False))
        need(t.exceptional == (fp, cold.copies) and t.normal == (fp, warm.copies), "finally origins")
        if 1 in reasons:
            cancel = (C.Event("clear", drops=self.layout.scopes[fp].hidden), C.Event("cancel", p, reason=1), throw)
            need(t.cancel == cancel, "clear pending value only on returning edge")
            warm = replace(warm, error=(*cancel, *warm.error))
        else:
            need(not t.cancel, "spurious cancellation")
        self.walk(s.finalbody, fp, cold)
        self.walk(s.finalbody, fp, warm)


class _Resume:
    """Follow both kinds of switch edge. PC order is the order in which
    L2 introduces the destinations, not the order of the case labels.
    A catch starts at the parent, with a saved error, before any push."""
    def __init__(self, sim: _Simulation, m: C.Machine) -> None:
        self.sim, self.m = sim, m
        self.layout = layout = sim.layout
        inp = sim.inputs
        code = inp.context.code
        self.pc = self.k = 0
        self.points: set[C.Site] = set()
        self.flat: set[C.Site] = set()
        self.ints: list[tuple[str, C.Site]] = []
        self.loops: dict[int, list[int | str]] = {}
        self.finals: dict[int, list[int | str]] = {}
        self.flags: dict[int, list[C.Site]] = {}
        self.returning: dict[int, set[C.Site]] = {}
        self.groups: dict[int, list[tuple[Path, tuple[int | str, ...]]]] = {}
        self.matches: dict[Path, int] = {}
        self.cuts: list[tuple[Path, C.Route, tuple[int, ...]]] = []
        need(not inp.fragments and not inp.incoming and not layout.views and not layout.truths, "generator splice or transient")
        need(m.fields == layout.generator and len(set(m.fields)) == len(m.fields), "persistent field identities")
        need(m.release == tuple(range(len(layout.generator)-1, -1, -1)), "clear_frame")
        need(set(m.fields) == set(layout.frame) | set(layout.escape) | ({None} if layout.pending else set()), "frame coverage")
        args = tuple(p.name for kind in ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
                     for p in code.params if p.kind == kind)
        make = "make" if code.kind == "generator" else "make-" + code.kind.replace(" ", "-")
        init = [C.Event(make), C.Event("aliases", drops=layout.frame), C.Event("arguments", drops=args),
                C.Event("frame" if code.kind == "generator" else "captured-frame")]
        for i, n in enumerate(code.freevars):
            init.append(C.Event("closure", (n,), reason=i))
        for n in code.cellvars:
            init.append(C.Event("wrap" if n in args else "cell", (n,)))
        need(m.factory == (*init, C.Event("made")), "bind before frame, closure and parameter cells")
        prefix = (C.Event("segment"),) if inp.shown else ()
        need(m.resume == (*prefix, C.Event("restore-handled"), C.Event("line"), C.Event("resume"),
                          C.Event("pending"), C.Event("switch")), "pending before entry")
        entry = (C.Event("case"), C.Event("poll")) if inp.looks else (C.Event("case"),)
        need(m.start.send == (C.Event("reject-non-none"), *entry) and m.start.throw == (C.Event("pending"), C.Event("row"))
             and m.start.close == (C.Event("clear-frame"),), "created generator")
        end = C.EntryEdges((C.Event("stop"),), (C.Event("propagate"),), (C.Event("none"),))
        if code.kind != "generator":
            end = (C.EntryEdges((C.Event("reuse-error"),), (C.Event("reuse-error"),), (C.Event("none"),))
                   if code.kind == "coroutine" else C.EntryEdges((C.Event("stop-async"),), (C.Event("propagate"),), (C.Event("none"),)))
        need(m.finished == end, "finished generator or coroutine")
        stop = "stop-async" if code.kind == "async generator" else "stop-value"
        need(m.arrived == (C.Event("arrive-resume"),) and m.returned == (C.Event("clear-frame"), C.Event(stop)),
             "frame arrival or StopIteration value")
        need(m.close_result == (C.Event("swallow-exit"), C.Event("return-value"), C.Event("ignored-exit"),
                                C.Event("propagate")), "close outcome")
        need(bool(m.rows), "missing escape")
        escape = m.rows[0]
        need(escape.site == ((), ()) and escape.kind == "escape" and escape.clears == layout.escape
             and not escape.live and escape.label == C.Label(-1, (), (), ()), "escape arm")
        need(escape.transfer == (C.Event("empty", drops=layout.stack), C.Event("finish"), C.Event("uncaught")),
             "escaping hidden values and PEP 479")

    def label(self, dest: C.Label, state: _State) -> None:
        self.pc += 1
        need(dest.pc == self.pc, "PC allocation")
        need(not dest.scopes and state.error == (C.Event("row", state.error[-1].path, reason=state.current),),
             "case crosses an initialisation or a native catch")
        need(dest.parents == state.parents and dest.handling == state.handling, "row or handling stack")

    def row(self, p: Path, kind: str, state: _State, drops: tuple[int | str, ...]) -> int:
        self.k += 1
        k = self.k
        need(k < len(self.m.rows), "missing row")
        r = self.m.rows[k]
        self.label(r.label, state)
        need(r.site == (p, state.copies) and r.kind == kind and r.clears == drops, "handler location or clear order")
        entry = self.layout.steps.get(p if kind != "named" else p[:-2])
        live = tuple(sorted(self.layout.generator.index(t) for t in entry.before)) if entry else ()
        need(r.live == live, "retained owners on redispatch")
        need(r.transfer == (C.Event("caught", reason=k), C.Event("pc", reason=self.pc),
                            C.Event("restore", reason=state.current), C.Event("again")), "redispatch")
        return k

    def line(self, p: Path) -> int:
        # Search backwards through dominating lists, including a handler
        # test whose last frame write can also serve the clause's body.
        while p:
            body, pos = p[:-1], int(p[-1])
            for i in reversed(range(pos)):
                row = self.sim.inputs.operations.rows.get((*body, i))
                if row and row.helper is H.LINE:
                    assert row.line is not None
                    return row.line
            if len(body) >= 3 and body[-3] == "handlers":
                if body[-1] == "body":
                    match = (*body[:-1], "match")
                    p = (*match, self.matches[match])
                    continue
                p = body[:-3]
            else:
                p = body[:-1]
        return self.sim.inputs.context.code.first_line

    def point(self, key: C.Site, state: _State, stmt: G.Let | G.Do) -> None:
        p = key[0]
        r = self.m.points.get(key)
        if r is None:
            raise InvalidControl("missing suspension")
        self.points.add(key)
        self.label(r.label, state)
        line = self.line(p)
        need(r.line == line and state.pending == r.pending, "saved line or pending return")
        step = self.layout.steps.get(p)
        live = set(step.before if step else ())
        op = stmt.op
        assert isinstance(op, (G.YieldFrom, G.Yield, G.Await))
        kind = self.sim.inputs.context.code.kind
        need((kind == "generator" and not isinstance(op, G.Await))
             or (kind == "coroutine" and isinstance(op, G.Await))
             or (kind == "async generator" and not isinstance(op, G.YieldFrom)), "suspension kind")
        source = op.it if isinstance(op, (G.YieldFrom, G.Await)) else op.value
        if isinstance(source, G.Temp) and step:
            # GET_YIELD_FROM_ITER and GET_AWAITABLE can fail before the release. The other
            # cut is YIELD_VALUE's transfer or the delegated SEND.
            live.remove(source.n)
        locations = {v: i for i, v in enumerate(self.layout.generator)}
        flags = []
        for i, (flag_kind, (origin, copies)) in enumerate(self.ints):
            if p[:len(origin)] != origin or state.copies[:len(copies)] != copies:
                continue
            part = p[len(origin)]
            if flag_kind == "fin":
                if part != "finalbody" or not state.copies[len(copies)]:
                    flags.append(i)
            elif part == "body":
                flags.append(i)
        need(r.flags == tuple(flags) and r.bindings == tuple(locations[n] for n in self.layout.frame),
             "suspended flag or binding state")
        need(live <= locations.keys() and r.live == tuple(sorted(locations[t] for t in live)), "suspended owners")
        if step:
            self.cuts.append((p, state.error, tuple(t for t in step.unwind if t in live)))
        take = C.Event("sent", drops=(stmt.t.n,) if isinstance(stmt, G.Let) else ())
        save = (C.Event("save-pc", reason=self.pc), C.Event("save-line", reason=line))
        sink = C.Event("row", reason=state.current)
        pending = (C.Event("pending"), sink)
        if isinstance(op, G.Yield):
            action = "yield-async" if kind == "async generator" else "yield"
            need(r.suspend == (*save, C.Event(action), C.Event("save-handled")) and r.delegate is None, "yield")
            need(r.send == ((take, C.Event("poll")) if self.sim.inputs.looks else (take,)), "sent or look")
            need(r.throw == pending, "throw route")
            close = (C.Event("exit"), *pending) if state.parents else (C.Event("clear-frame"),)
            need(r.close == close, "close route")
        else:
            d = r.delegate
            if d is None:
                raise InvalidControl("missing delegate")
            kind = "install"
            if isinstance(op, G.Await):
                need(op.mode in ("await", "enter", "exit", "anext"), "await conversion")
                kind = f"install-{op.mode}"
            install = [C.Event(kind)]
            if isinstance(source, G.Temp):
                install.append(C.Event("clear", drops=(source.n,)))
            need(d.install == tuple(install) and r.suspend == (*save, C.Event("save-handled")), "delegate installation")
            need(d.repeat == (C.Event("step"), C.Event("yield-step")) and d.forwarded == (C.Event("yield-forwarded"),),
                 "live delegate")
            need(d.end == (C.Event("pop-delegate"), take) and r.send == (C.Event("step"), *d.end),
                 "one delegation result")
            need(d.pending_stop == (C.Event("pending"), C.Event("stop-value"), C.Event("pop-delegate"), C.Event("ended"), take)
                 and d.exit == (C.Event("close-delegate"), C.Event("exit-or-error"), *pending)
                 and d.lookup_error == (C.Event("stay-suspended"), C.Event("propagate")), "forwarded error or completion")
            need(d.failure == (C.Event("pop-delegate"), sink) and r.throw == (C.Event("throw-delegate"), *pending)
                 and r.close == (C.Event("close-delegate"), C.Event("exit-or-error"), *pending), "delegate unwind")

    def loop(self, path: Path, state: _State) -> None:
        loop = self.layout.loops[path]
        if loop.folded:
            k = state.current
            # Layout appends the holds to the body's drops. They are live
            # on entry (e.g. at the delete of a genexpr's iterator parameter),
            # so only the preceding drops belong to the body for sibling checks.
            body_drops = loop.unwind[:len(loop.unwind) - len(loop.holds)]
            self.groups.setdefault(k, []).append(((*path, "body"), body_drops))
            target = self.finals if state.pending and state.pending[-1] in self.returning.get(k, ()) else self.loops
            target.setdefault(k, []).extend(loop.unwind)

    def done(self) -> None:
        m = self.m
        need(self.points == m.points.keys() and self.flat == m.flat.keys() and len(m.rows) == self.k+1, "switch coverage")
        need(m.integers == tuple(self.ints), "persistent integer order")
        for k, r in enumerate(m.rows):
            need(r.finals == tuple(self.finals.get(k, ())) and r.flags == tuple(self.flags.get(k, ()))
                 and r.loops == tuple(self.loops.get(k, ())), "folded cleanup order")
        hidden = _hidden_owners(self.sim.inputs.context.code, self.layout.stack) if self.groups else {}
        for p, route, unwind in self.cuts:
            first, survives = self.sim.ranks(route)
            self.sim.order(p, unwind, first, survives)
            # A shared row may clear a live loop hold before loop entry.
            # Check its first clear above along with all other temporaries.
            # Owners defined inside an inactive body must still be absent.
            sink = route[-1]
            if sink.kind == "row":
                for origin, group in self.groups.get(sink.reason, ()):
                    if p[:len(origin)] != origin:
                        need(set(unwind).isdisjoint(group), "occupied sibling in folded drop")
                        need(hidden.get(p, set()).isdisjoint(group), "synthetic owner in inactive sibling")

    def protected(self, p: Path, s: G.Try, outside: _State) -> None:
        site = p, outside.copies
        self.flat.add(site)
        t, f = self.sim.n.tries.get(site), self.m.flat.get(site)
        if t is None or f is None:
            raise InvalidControl("missing flat try")
        self.sim.reasons[site] = set()
        need(t.otherwise == ("success" if s.orelse else "absent") and not t.cancel, "flat else or cancellation")
        inner = outside
        begin = []
        if s.finalbody:
            self.ints.append(("fin", site))
            final = self.row(p, "finally", outside, self.layout.finals[p])
            begin.append(C.Event("enter", reason=final))
            inner = outside.cover(final, p, (C.Event("finally", p),))
        body = inner
        if s.handlers:
            caught = self.row(p, "handlers", inner, self.layout.scopes[*p, "body"].clears)
            begin.append(C.Event("enter", reason=caught))
            restore = C.Event("restore", reason=inner.current)
            body = inner.cover(caught, p, (restore,))
            need(f.success == (restore,), "else under own handler")
        need(f.begin == tuple(begin), "protected row on entry")
        self.sim.walk(s.body, (*p, "body"), body)
        self.sim.walk(s.orelse, (*p, "orelse"), inner)
        need(len(t.handlers) == len(s.handlers), "flat handler count")
        if s.handlers:
            active = replace(inner, handling=(*inner.handling, caught), handler=p)
            pop = self.row(p, "pop", active, self.layout.handlers[p])
            leave = C.Event("pop-row", reason=caught)
            need(t.catch == (C.Event("case-row", reason=caught), C.Event("push", reason=caught), C.Event("enter", reason=pop))
                 and t.unmatched == (C.Event("original", reason=caught),), "caught or unmatched")
            need(f.handled == (leave, restore) and f.failed == (C.Event("case-row", reason=pop), leave,
                                                               C.Event("retry", reason=pop)), "handler pop")
            chain = active.cover(pop, p, (leave, restore))
            for i, clause in enumerate(s.handlers):
                hp = (*p, "handlers", i)
                h = t.handlers[i]
                need(h.path == hp, "clause order")
                self.matches[*hp, "match"] = len(clause.match)
                self.sim.walk(clause.match, (*hp, "match"), chain)
                if clause.type is None:
                    need(h.match == (C.Event("bare"),), "bare")
                else:
                    n = clause.type.n
                    need(h.match == (C.Event("matches", drops=(n,)), C.Event("clear", drops=(n,)))
                         and n in self.layout.handlers[p], "flat match lifetime")
                matched = chain
                if clause.name:
                    self.sim.target(hp, clause.name)
                    named = self.row(hp, "named", chain, self.layout.scopes[*hp, "body"].clears)
                    need(h.bind == (C.Event("bind", hp, reason=caught), C.Event("enter", reason=named)), "bind and protect")
                    remove = (C.Event("unbind", hp), C.Event("delete", hp))
                    back = C.Event("restore", reason=pop)
                    normal = (back, *remove, C.Event("skip-failure")) if G.falls_through(clause.body) else (back,)
                    need(h.normal == normal and h.failure == (C.Event("case-row", reason=named), *remove,
                                                              C.Event("retry", reason=named)), "flat target removal")
                    matched = chain.cover(named, p, (C.Event("target", hp), back))
                else:
                    need(not (h.bind or h.normal or h.failure), "spurious target")
                self.sim.walk(clause.body, (*hp, "body"), matched)
        else:
            need(not (f.success or f.handled or f.failed or t.catch or t.unmatched), "extra handler")
        reasons = self.sim.reasons[site]
        need(tuple(k for k, _ in t.dispatch) == tuple(sorted(reasons)), "generator completion arms")
        if not s.finalbody:
            need(t.normal is t.exceptional is None and not (t.final or t.rethrow or f.normal or f.failed_final), "extra final")
            return
        dest = outside.current
        fp = (*p, "finalbody")
        warm = replace(outside, copies=(*outside.copies, False))
        if 1 in reasons:
            warm = replace(warm, pending=(*outside.pending, site))
            self.returning.setdefault(dest, set()).add(site)
        need(t.normal == (fp, warm.copies) and f.normal == (C.Event("restore", reason=dest),), "hot final")
        self.sim.walk(s.finalbody, fp, warm)
        if 1 in reasons:
            clears = self.layout.scopes[fp].clears
            self.groups.setdefault(dest, []).append((fp, clears))
            self.flags.setdefault(dest, []).append(site)
            self.finals.setdefault(dest, []).extend(clears)
        cold = replace(outside, handling=(*outside.handling, final), handler=())
        fail = self.row(p, "pop-final", cold, self.layout.scopes[fp].clears)
        need(t.final == (C.Event("case-row", reason=final), C.Event("push", reason=final), C.Event("enter", reason=fail)),
             "cold final entry")
        need(t.rethrow == (C.Event("restore", reason=dest), C.Event("keep-pop-throw", reason=final))
             and f.failed_final == (C.Event("case-row", reason=fail), C.Event("pop-row", reason=final),
                                    C.Event("retry", reason=fail)), "restore original or propagate replacement")
        cold = replace(cold.cover(fail, p, (C.Event("pop-row", reason=final), C.Event("restore", reason=dest))),
                       copies=(*outside.copies, True))
        need(t.exceptional == (fp, cold.copies), "cold final copy")
        self.sim.walk(s.finalbody, fp, cold)


def _hot_with_exit(previous: G.Stmt | None, region: G.Try, hidden: frozenset[str]) -> str | None:
    """Recognise _expand's saved exit on normal transfers through finally.

    The handler sets False before calling the exit. On falling through,
    either the normal call consumes the saved exit or the else clears it.
    Check both resets against the callable actually loaded by the handler.
    """
    from pipeline.l2.views import lists

    def steps(block: Body) -> Body:
        return tuple(s for s in block if not isinstance(s, (G.Line, G.Release)))

    if not (isinstance(previous, G.Store) and isinstance(previous.value, G.Const) and previous.value.value is True
            and previous.ref.kind == "local" and previous.ref.id in hidden and not region.handlers and not region.orelse):
        return None
    flag = previous.ref
    match region.body:
        case (G.Try(body, (G.Handler(pattern, caught, error, handler),), (), ()),):
            if caught is None or steps(pattern) != (G.Let(caught, G.Builtin("BaseException")),) or error is None:
                return None
        case _:
            return None
    for block in lists(body):
        for stmt in block:
            if isinstance(stmt, (G.Store, G.Delete)) and stmt.ref == flag:
                return None
            if isinstance(stmt, G.Try) and any(h.name == flag for h in stmt.handlers):
                return None
    match steps(handler):
        case (G.Store(value, G.Const(None)), G.Store(target, G.Const(False)), G.Let(fn, G.Load(slot)),
              G.Let(e1, G.Load(a)), G.Let(typ, G.Runtime("type", (b,), ())), G.Let(exc, G.Load(c)),
              G.Let(e2, G.Load(d)), G.Let(tb, G.Runtime("exception_traceback", (e,), ())),
              G.Let(result, G.Call(f, args, ())), *wait, G.Let(t, G.Truth(arg)), G.Let(n, G.Not(x)),
              G.Let(u, G.Truth(y)), G.If(test, (G.Raise(None, None, False),), ())):
            if (target != flag or value.kind != "local" or value.id not in hidden or slot.kind != "local"
                    or slot.id not in hidden or len({flag, value, slot, error}) != 4
                    or not a == c == d == error or b != e1 or e != e2 or fn != f or args != (typ, exc, tb)
                    or x != t or y != n or test != u):
                return None
            if wait:
                if not isinstance(arg, G.Temp) or wait != [G.Let(arg, G.Await(result, "exit"))]:
                    return None
            elif arg != result:
                return None
        case _:
            return None
    match steps(region.finalbody):
        case (G.Let(v, G.Load(ref)), G.Let(truth, G.Truth(w)), G.If(cond, yes, (G.Store(other, G.Const(None)),))):
            if ref != flag or v != w or truth != cond or other != slot:
                return None
        case _:
            return None
    match steps(yes):
        case (G.Let(saved, G.Load(source)), G.Store(dest, G.Const(None)),
              G.Let(out, G.Call(call, (G.Const(None), G.Const(None), G.Const(None)), ())), *tail):
            if source != slot or dest != slot or call != saved:
                return None
            if wait:
                if len(tail) != 1 or not isinstance(tail[0], G.Let) or tail[0].op != G.Await(out, "exit"):
                    return None
            elif tail:
                return None
            return slot.id
    return None


def _hidden_owners(code: G.Code, stack: tuple[str, ...]) -> dict[Path, set[str]]:
    """May a folded synthetic still hold a user value? Union predecessors,
    separating loop exits until their destination. A None reset can leave
    a nonempty Ref, but has no user owner. For a caught exception the
    checked try clears the protected stores before matching or running
    the cold copy, so only incoming names can survive that edge."""
    type Flow = dict[int, set[str]]
    before: dict[Path, set[str]] = {}
    hidden = frozenset(stack)

    def merge(out: Flow, other: Flow) -> None:
        for reason, live in other.items():
            out.setdefault(reason, set()).update(live)

    def run(body: Body, path: Path, entry: set[str]) -> Flow:
        out = {0: entry.copy()}
        for i, s in enumerate(body):
            if 0 not in out:
                break
            p = (*path, i)
            names = out.pop(0)
            before.setdefault(p, set()).update(names)
            if isinstance(s, (G.If, G.IfEnd)):
                merge(out, run(s.body, (*p, "body"), names))
                merge(out, run(s.orelse, (*p, "orelse"), names))
            elif isinstance(s, G.Loop):
                while True:
                    turn = run(s.body, (*p, "body"), names)
                    again = turn.pop(0, set()) | turn.pop(3, set())
                    if again <= names:
                        break
                    names |= again
                if 2 in turn:
                    merge(out, {0: turn.pop(2)})
                if 4 in turn:
                    merge(out, run(s.orelse, (*p, "orelse"), turn.pop(4)))
                merge(out, turn)
            elif isinstance(s, G.Try):
                exits = run(s.body, (*p, "body"), names)
                if 0 in exits:
                    merge(exits, run(s.orelse, (*p, "orelse"), exits.pop(0)))
                for j, clause in enumerate(s.handlers):
                    hp = (*p, "handlers", j)
                    tested = run(clause.match, (*hp, "match"), names)
                    if 0 in tested:
                        merge(exits, run(clause.body, (*hp, "body"), tested[0]))
                if s.finalbody:
                    # Cold copy always rethrows. A normal copy preserves the
                    # incoming completion exactly on its fallthrough.
                    run(s.finalbody, (*p, "finalbody"), names)
                    cleared = _hot_with_exit(body[i-1] if i else None, s, hidden)
                    for reason, live in exits.items():
                        final = run(s.finalbody, (*p, "finalbody"), live)
                        if 0 in final:
                            if cleared is not None:
                                final[0].discard(cleared)
                            merge(out, {reason: final[0]})
                else:
                    merge(out, exits)
            elif isinstance(s, (G.Break, G.Continue, G.EndLoop, G.Return)):
                reason = {G.Return: 1, G.Break: 2, G.Continue: 3, G.EndLoop: 4}[type(s)]
                merge(out, {reason: names})
            elif not isinstance(s, G.Raise):
                if isinstance(s, (G.Store, G.Delete)) and s.ref.id in hidden:
                    if isinstance(s, G.Store) and isinstance(s.value, G.Temp):
                        names.add(s.ref.id)
                    else:
                        names.discard(s.ref.id)
                elif isinstance(s, (G.Let, G.Do)) and isinstance(s.op, G.Load) and moved_on_use(s.op.ref.id, hidden):
                    names.discard(s.op.ref.id)
                out[0] = names
        return out

    run(code.body, ("body",), {p.name for p in code.params if p.name in hidden})
    return before
