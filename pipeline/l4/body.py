"""Last control lowering. Structured scopes in prefix order, with explicit
arm boundaries. Paths identify lexical targets, never statement pointers.
An Arg in the final stream refers to a literal by identity, not to an L2 atom.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from pipeline.l1.grammar import Unsupported
from pipeline.l2 import grammar as G
from pipeline.l4 import control as C
from pipeline.l4.layout import Path
from pipeline.l4.operations import Arg, H, Row


@dataclass(frozen=True, slots=True)
class Action:
    kind: str
    path: Path = ()
    number: int = 0
    items: tuple[str | int, ...] = ()
    args: tuple[Arg, ...] = ()
    flags: tuple[C.Site, ...] = ()


@dataclass(frozen=True, slots=True)
class Apply:
    path: Path
    row: Row
    words: C.Words | None = None
    original: Path | None = None
    value: str = ""
    error: int = 0


type Instruction = Action | Apply


@dataclass(frozen=True)
class Body:
    steps: tuple[Instruction, ...]


class Lower:
    def __init__(self, inputs: C.Inputs, plan: C.Plan, values: dict[int, object]) -> None:
        self.inputs = inputs
        self.plan = plan
        self.native = plan.native
        self.machine = plan.machine
        self.layout = inputs.context.layout
        self.rows = inputs.operations.rows
        self.values = values
        self.steps: list[Instruction] = []
        self.copies: tuple[bool, ...] = ()

    def add(self, kind: str, path: Path = (), number: int = 0, items: tuple[str | int, ...] = (),
            args: tuple[Arg, ...] = (), flags: tuple[C.Site, ...] = ()) -> None:
        self.steps.append(Action(kind, path, number, items, args, flags))

    def literal(self, key: G.Const) -> int:
        value = key.value
        self.values[id(value)] = value
        return id(value)

    def atom(self, x: G.Atom | None, take: bool = False) -> Arg:
        if x is None:
            return Arg("unset")
        if isinstance(x, G.Const):
            return Arg("share" if take else "constant", self.literal(x))
        if x.n in self.layout.views:
            assert not take
            return Arg("view", self.layout.views[x.n], x.n)
        return Arg("move" if take else "read", self.layout.slots[x.n], x.n)

    def argument(self, a: Arg) -> Arg:
        return a._replace(key=self.literal(a.key)) if isinstance(a.key, G.Const) else a

    def stmt(self, path: Path, words: C.Words | None = None) -> None:
        row = self.rows[path]
        if row.helper is H.OMIT:
            return
        if any(isinstance(a, Arg) and isinstance(a.key, G.Const) or
               not isinstance(a, Arg) and any(isinstance(x.key, G.Const) for x in a) for a in row.args):
            row = replace(row, args=tuple(self.argument(a) if isinstance(a, Arg) else tuple(map(self.argument, a))
                                          for a in row.args))
        self.steps.append(Apply(path, row, words, self.native.stars.get((path, self.copies))))
        if row.helper is H.UNPACK:
            source, _, targets = row.args
            assert isinstance(source, Arg) and not isinstance(targets, Arg)
            if source.mode == "unpack":
                assert isinstance(source.key, int)
                self.add("clear", items=(source.key,))
            for i, t in enumerate(targets):
                self.add("unpacked", number=i, args=(t,))
            self.add("end")

    def events(self, route: C.Route, source: G.Stmt | None = None, owner: Path = ()) -> None:
        for e in route:
            k, p, n = e.kind, e.path, e.reason
            match k:
                case "destroy" | "pop" | "escape" | "loop" | "handlers" | "finally":
                    continue  # lexical destruction
                case "segment" | "restore-handled" | "save-handled" | "pop-delegate" | "reject-non-none":
                    continue  # entry or runtime
                case "save" | "return":
                    assert isinstance(source, G.Return)
                    self.add(k, args=(self.atom(source.value, True),))
                case "reraise" | "cause" | "raise":
                    assert isinstance(source, G.Raise)
                    self.add(k, args=() if k == "reraise" else (self.atom(source.exc), self.atom(source.cause)))
                    break  # remaining suffix is the error edge
                case "yield" | "install":
                    assert isinstance(source, (G.Let, G.Do))
                    if isinstance(source.op, G.Yield):
                        self.add(k, args=(self.atom(source.op.value, True),))
                    else:
                        assert isinstance(source.op, G.YieldFrom)
                        self.add(k, args=(self.atom(source.op.it),))
                case "save-line":
                    self.add("save-frame-line")
                case "step":
                    self.add("delegate-step")
                    self.add("return-unless-end")
                    self.add("end")
                case "case-row":
                    assert self.machine
                    self.add("resume-case", number=self.machine.rows[n].label.pc)
                case "keep-pop-throw":
                    for part in ("keep-error", "keep-recording", "pop-kept", "throw-kept"):
                        self.add(part, number=n)
                case "bind" | "unbind" | "delete":
                    t = self.native.targets[p]
                    self.steps.append(Apply(p, t.delete if k == "delete" else t.store,
                                            original=owner if k == "bind" else None, value=k, error=n))
                case "arrive" | "handling" | "raised" | "rethrow" | "skip-failure":
                    self.add(k, owner)
                case "matches" | "bare":
                    self.add("match", owner, items=e.drops)
                case _:
                    self.add(k, p, n, e.drops)

    def suspend(self, point: C.Point, s: G.Stmt) -> None:
        if point.delegate:
            self.events(point.delegate.install, s)
        self.events(point.suspend, s)
        self.add("resume-case", number=point.label.pc)
        self.events(point.send)

    def redispatch(self, row: C.Row) -> None:
        if row.finals:
            self.add("clear", items=row.finals)
        if row.flags:
            self.add("cancel-any", number=C.RETURN, flags=row.flags)
        if row.loops or row.clears:
            self.add("clear", items=row.loops + row.clears)
        self.events(row.transfer)

    def build(self) -> Body:
        m = self.machine
        if m:
            self.events(m.resume)
            self.events(m.start.send)
        elif self.plan.entry_look:
            self.add("poll")
        self.block(("body",), self.inputs.context.code.body)
        self.events(self.native.fall)
        if m:
            self.add("resume-catch")
            self.events(m.arrived)
            if len(m.rows) > 1:
                self.add("row-switch")
                for i, row in enumerate(m.rows[1:], 1):
                    self.add("row", number=i)
                    self.redispatch(row)
                self.add("default-escape")
            self.add("escape-row")
            self.redispatch(m.rows[0])
            self.add("end")
            self.add("end")
        return Body(tuple(self.steps))

    def block(self, p: Path, body: tuple[G.Stmt, ...], *, declare: bool = True) -> None:
        if not body:
            return
        top = p == ("body",)
        splices = self.plan.splices if top else ()
        whole = bool(splices and splices[0].after is None)
        block = self.plan.blocks[p]
        refs: tuple[int, ...] = ()
        if declare and block.owns:
            scope = self.layout.scopes[p]
            if scope.bools:
                self.add("bools", items=scope.bools)
            if not scope.persistent:
                refs = scope.refs
        late = whole and self.layout.entry_only
        if refs and not late:
            self.add("refs", items=refs)
        if whole:
            self.add("typed")
            self.add("boxed")
        starts = {s.at: i for i, s in enumerate(splices) if s.after}
        ends = dict(s.after for s in splices if s.after)
        misses = dict(pair for s in splices for pair in s.miss)
        for node in block.nodes:
            i = node if isinstance(node, int) else node.at
            if i in ends:
                self.add("label", (ends[i],))
            if i in starts:
                self.add("typed", number=starts[i])
            if i in misses:
                self.add("label", (misses[i],))
            if i == 0 and refs and late:
                self.add("refs", items=refs)
            path = (*p, i)
            site = path, self.copies
            s = body[i]
            if site in self.native.tries:
                assert isinstance(s, G.Try)
                t = self.native.tries[site]
                if self.machine and site in self.machine.flat:
                    self.flat_try(path, s, t, self.machine.flat[site])
                else:
                    if self.machine:
                        self.add("scope")
                    self.protected(path, s, t)
                    if self.machine:
                        self.add("end")
            elif site in self.native.jumps:
                self.events(self.native.jumps[site], s)
            elif self.machine and site in self.machine.points:
                self.suspend(self.machine.points[site], s)
            elif isinstance(node, C.Loop):
                assert isinstance(s, G.Loop)
                self.loop(path, s, node)
            elif isinstance(node, C.Test):
                assert isinstance(s, (G.If, G.IfEnd))
                self.add("if-" + node.kind, number=self.layout.slots[node.value])
                self.branch(path, s)
            elif isinstance(node, C.Fusion):
                self.branch_on_order(p, body, node)
            elif isinstance(node, C.Count):
                assert isinstance(s, G.Let) and isinstance(s.op, G.Call)
                self.counted_range(p, s.op, node)
            elif isinstance(node, C.Receive):
                assert self.plan.incoming
                self.add("receive", self.plan.incoming.words.producer)
                for k in node.miss:
                    self.stmt((*p, k))
                self.add("end")
            elif isinstance(node, C.Region):
                for k in node.ordinary:
                    self.stmt((*p, k))
            elif isinstance(node, C.SlotExit):
                self.stmt(path)
                self.add("end-error")
                if node.early.stack:
                    self.add("fail-stack")
                if node.early.fail_frame:
                    self.add("fail-frame")
                self.add("return-empty")
                self.add("end")
            elif path in self.rows:
                self.stmt(path, node.words if isinstance(node, C.Use) else None)
            elif isinstance(s, (G.Let, G.Do)):
                if isinstance(s.op, (G.Yield, G.YieldFrom)):
                    raise Unsupported(f"yield outside a generator in {self.inputs.context.code.qualname}")
                raise Unsupported(f"the C++ emitter: operation {type(s.op).__name__}")
            else:
                raise Unsupported(f"the C++ emitter: statement {type(s).__name__}")
        if len(body) in ends:
            self.add("label", (ends[len(body)],))

    def counted_range(self, p: Path, call: G.Call, node: C.Count) -> None:
        key = node.words.producer
        self.add("range", key, args=tuple(map(self.atom, (*call.args, call.func))))
        self.add("clear", items=tuple(self.layout.slots[x] for x in node.drops))
        self.add("else")
        for i in node.miss:
            self.stmt((*p, i))
        if node.child:
            self.add("zero-words", key)
        self.add("end")

    def branch(self, p: Path, s: G.If | G.IfEnd) -> None:
        self.block((*p, "body"), s.body)
        if s.orelse:
            self.add("else")
            self.block((*p, "orelse"), s.orelse)
        self.add("end")

    def branch_on_order(self, p: Path, body: tuple[G.Stmt, ...], f: C.Fusion) -> None:
        row = self.rows[*p, f.at]
        args = tuple(self.argument(a) for a in row.args if isinstance(a, Arg))
        dest = self.layout.slots[f.hit.writes] if f.hit.writes else 0
        self.add("compare-" + f.kind, number=dest, items=(f.op, row.operator, int(f.inverted)), args=args)
        if not f.inverted:
            for i in f.hit.run:
                self.stmt((*p, i))
        if f.kind != "identity":
            if not f.inverted:
                self.add("else")
            for i in f.miss.run:
                self.stmt((*p, i))
            if f.branch:
                self.add("assign-test", number=self.layout.slots[f.branch.value])
            self.add("end")
        if f.branch:
            self.add("if-taken")
            s = body[f.branch.at]
            assert isinstance(s, G.If)
            self.branch((*p, f.branch.at), s)

    def loop(self, p: Path, s: G.Loop, node: C.Loop) -> None:
        native = self.native.loops[p, self.copies]
        for kind, needed in (("ended", node.otherwise), ("broke", native.looking)):
            if needed:
                self.add(kind, p, flags=((p, self.copies),) if self.machine else ())
        if native.cleanup:
            self.add("try")
        self.add("turn" if node.turn == "increment" else "loop")
        self.block((*p, "body"), s.body)
        self.add("end")
        if native.cleanup:
            self.add("catch-all")
            self.add("clear", items=native.cleanup)
            self.add("throw")
            self.add("end")
        if native.looking:
            self.add("break-look", p)
        if node.otherwise:
            self.add("if-ended", p)
            self.block((*p, "orelse"), s.orelse)
            self.add("end")

    def scoped(self, path: Path, body: tuple[G.Stmt, ...]) -> None:
        self.add("scope")
        self.block(path, body)
        self.add("end")

    def chain(self, p: Path, s: G.Try, t: C.Protected, row: int = 0) -> None:
        for i, h in enumerate(t.handlers):
            clause = s.handlers[i]
            self.add("scope")
            self.block((*h.path, "match"), clause.match, declare=not row)
            if row:
                self.add("flat-match", number=row, items=h.match[0].drops)
                self.events(h.match[1:])
            else:
                self.events(h.match, owner=p)
                self.add("if-matched", p)
            self.events(h.bind, owner=p)
            if row:
                self.scoped((*h.path, "body"), clause.body)
                if h.failure:
                    self.add("after", h.path)
                    self.events(h.normal, owner=h.path)
                    self.events(h.failure)
                    self.add("join", h.path)
            else:
                if h.failure:
                    self.add("try")
                self.block((*h.path, "body"), clause.body)
                if h.failure:
                    self.add("catch-all")
                    self.events(h.failure)
                    self.add("end")
                self.events(h.normal)
            self.add("else")
            if row:
                self.events(h.match[1:])
        self.events(t.unmatched, owner=p)
        for _ in t.handlers:
            self.add("end")
            self.add("end")

    def dispatch(self, p: Path, t: C.Protected) -> None:
        for reason, route in t.dispatch:
            self.add("dispatch", p, reason)
            self.events(route)
            self.add("end")

    def protected(self, p: Path, s: G.Try, t: C.Protected) -> None:
        if t.normal:
            self.add("scope")
            self.add("reason", p)
            self.add("try")
        if t.catch:
            self.add("handlers", p, int(t.otherwise == "success"))
            self.block((*p, "body"), s.body)
            self.add("catch", p)
            self.events(t.catch, owner=p)
            self.chain(p, s, t)
            self.add("end")
            if t.otherwise == "success":
                self.add("success", p)
                self.block((*p, "orelse"), s.orelse)
                self.add("end")
        else:
            self.scoped((*p, "body"), s.body)
        if t.normal:
            assert t.exceptional
            previous = self.copies
            self.add("catch-final", p)
            self.events(t.final, owner=p)
            self.copies = t.exceptional[1]
            self.scoped(t.exceptional[0], s.finalbody)
            self.events(t.rethrow, owner=p)
            self.add("end")
            self.add("finally", p)
            self.add("try" if t.cancel else "scope")
            self.copies = t.normal[1]
            self.block(t.normal[0], s.finalbody)
            self.copies = previous
            if t.cancel:
                self.add("catch-all")
                self.events(t.cancel)
            self.add("end")
            self.dispatch(p, t)
            self.add("end")

    def flat_try(self, p: Path, s: G.Try, t: C.Protected, flat: C.Flat) -> None:
        end = (*p, "finalbody")
        if t.normal:
            self.add("reason", p, flags=((p, self.copies),))
            self.add("after", end)
        if t.catch:
            self.add("after", p)
        self.events(flat.begin)
        self.scoped((*p, "body"), s.body)
        self.events(flat.success)
        if t.otherwise == "success":
            self.scoped((*p, "orelse"), s.orelse)
        if t.catch:
            self.add("skip-failure", p)
            self.events(t.catch)
            row = t.catch[0].reason
            self.add("original-row", p, row)
            self.chain(p, s, t, row)
            self.events(flat.handled)
            self.add("skip-failure", p)
            self.events(flat.failed)
            self.add("join", p)
        if t.normal:
            assert t.exceptional
            previous = self.copies
            self.add("flat-finally", p)
            self.events(flat.normal)
            self.copies = t.normal[1]
            self.scoped(t.normal[0], s.finalbody)
            self.dispatch(p, t)
            self.add("skip-failure", end)
            self.events(t.final)
            self.copies = t.exceptional[1]
            self.scoped(t.exceptional[0], s.finalbody)
            self.copies = previous
            self.events(t.rethrow)
            self.events(flat.failed_final)
            self.add("join", end)
