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
                     and not protected and self.inp.context.code.kind == "function", "ordinary region")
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
                            (not protected and self.inp.context.code.kind != "generator" and isinstance(s, G.Return))):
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
    need(plan.entry_look == (inputs.looks and not ctx.inlined and ctx.code.kind != "generator"), "entry look")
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
    if ctx.code.kind == "generator":
        need(plan.native is None, "native claim for a generator")
    elif plan.native is None:
        raise InvalidControl("missing native control")
    else:
        _Simulation(inputs, plan.native).run()


@dataclass(frozen=True)
class _State:
    # Throw has one lexical successor, independent of how this block was
    # entered. A jump first performs explicit cleanup, then C++ unwinds
    # the scopes between its source and the actual transfer destination.
    error: C.Route
    exits: C.Route = ()
    copies: tuple[bool, ...] = ()
    handler: Path = ()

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
    def __init__(self, inputs: C.Inputs, native: C.Native) -> None:
        self.inputs, self.n = inputs, native
        self.layout = inputs.context.layout
        self.reasons: dict[C.Site, set[int]] = {}
        self.loops: dict[C.Site, G.Loop] = {}
        self.targets: set[Path] = set()
        self.stars: dict[C.Site, Path] = {}
        self.jumps: set[C.Site] = set()
        self.blocks: set[C.Site] = set()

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
        need(n.fall == fall, "implicit return")
        need(n.destroy.keys() == layout.scopes.keys(), "native declaration coverage")
        for path, scope in layout.scopes.items():
            need(not scope.persistent and n.destroy[path] == tuple(reversed(scope.refs)), "Ref destruction order")
        escape = C.Event("escape", drops=layout.stack)
        self.walk(code.body, ("body",), _State((escape,)))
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
            else:
                continue
            for slot in drops:
                if isinstance(slot, int):
                    first.setdefault(slot, len(first))
        sink = route[-1]
        entry = self.layout.steps.get(sink.path)
        return first, entry.before if entry else frozenset()

    def walk(self, body: Body, path: Path, state: _State) -> None:
        if path in self.layout.scopes:
            state = state.enter(C.Event("destroy", path))
        key = path, state.copies
        self.blocks.add(key)
        need(self.n.unwind.get(key) == state.error, f"exception destination or cleanup at {path}")
        first, survives = self.ranks(self.n.unwind[key])
        for i, s in enumerate(body):
            p = (*path, i)
            site = p, state.copies
            row = self.inputs.operations.rows.get(p)
            if row and row.helper is H.STAR:
                need(bool(state.handler), "missing original exception")
                self.stars[site] = state.handler
            if isinstance(s, G.Raise) or (row and row.helper.value.raises != "never"):
                # The cut is after any transfer, before filling a result.
                # Include borrowed raise operands, and unpack's source.
                step = self.layout.steps.get(p)
                if step:
                    previous = -1
                    for logical in step.unwind:
                        slot = self.layout.slots[logical]
                        if logical in survives:
                            need(slot not in first, "destroyed owner visible to catch")
                        else:
                            rank = first.get(slot, -1)
                            need(rank > previous, f"missing or out-of-order unwind at {p}")
                            previous = rank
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
                cleanup = self.layout.loops[p].unwind
                need(loop.looking == look and loop.cleanup == cleanup, "native loop cleanup or look")
                error = state.error
                if cleanup:
                    error = (C.Event("loop", p, cleanup), *error)
                inner = replace(state, exits=(C.Event("loop", p), *state.exits), error=error)
                self.walk(s.body, (*p, "body"), inner)
                self.walk(s.orelse, (*p, "orelse"), state)
            elif isinstance(s, G.Try):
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
            key = edge.path, state.copies
            if edge.kind == "target":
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
        if pending:
            need(self.layout.pending, "missing pending slot")
            writes.append(C.Event("take"))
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
        need(t.otherwise == ("success" if s.orelse else "absent"), "else requires body success")
        self.walk(s.orelse, (*p, "orelse"), inner)
        need(len(t.handlers) == len(s.handlers), "handler count")
        throw = C.Event("throw")
        rethrow = (C.Event("rethrow"),)
        if s.handlers:
            caught = [C.Event("arrive"), C.Event("clear", drops=layout.to_handlers)]
            if s.orelse:
                caught.append(C.Event("raised"))
            need(t.catch == (*caught, C.Event("handling")) and t.unmatched == rethrow, "catch entry or no match")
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
