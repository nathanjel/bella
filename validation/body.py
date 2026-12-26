"""Consume the final control stream against checked blocks and source lists.

The cursor is advanced by the expected construct, never by the submitted
opcode. In particular implicit edges do not license any emitted instruction.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass, replace
from typing import Any

from pipeline.l2 import grammar as G
from pipeline.l4 import control as C
from pipeline.l4.body import Action, Apply, Body
from pipeline.l4.layout import Path
from pipeline.l4.operations import Arg, H


class InvalidUnit(ValueError):
    pass


def need(test: bool, what: str) -> None:
    if not test:
        raise InvalidUnit(what)


def same(actual: Any, expected: Any) -> bool:
    """Compare to independently typed expectations. Includes NamedTuple members."""
    if actual is expected:
        return True
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, tuple):
        return len(actual) == len(expected) and all(same(a, b) for a, b in zip(actual, expected, strict=True))
    if is_dataclass(expected):
        return all(same(getattr(actual, f.name), getattr(expected, f.name)) for f in fields(expected))
    return bool(actual == expected)


class Cursor:
    def __init__(self, src: C.Inputs, plan: C.Plan, body: Body, values: dict[int, object]) -> None:
        need(type(body) is Body and type(body.steps) is tuple, "body")
        self.regions = 0
        self.stream = iter(body.steps)
        self.src, self.c, self.values = src, plan, values
        self.l = src.context.layout

    def expect(self, *steps: Action | Apply) -> None:
        for wanted in steps:
            actual = next(self.stream, None)
            if not same(actual, wanted):
                raise InvalidUnit(f"{self.src.context.code.qualname}: expected {wanted}, got {actual}")

    def arg(self, a: Arg) -> Arg:
        if not isinstance(a.key, G.Const):
            return a
        value = a.key.value
        self.values[id(value)] = value
        return Arg(a.mode, id(value), a.logical)

    def read(self, atom: G.Atom | None, transfer: bool = False) -> Arg:
        if isinstance(atom, G.Temp):
            n = atom.n
            if transfer:
                need(n not in self.l.views and n not in self.l.truths, "transfer needs owner")
                return Arg("move", self.l.slots[n], n)
            if n in self.l.views:
                return Arg("view", self.l.views[n], n)
            return Arg("read", self.l.slots[n], n)
        return self.arg(Arg("share" if transfer else "constant", atom)) if atom is not None else Arg("unset")

    def ordinary(self, p: Path, copies: tuple[bool, ...], words: C.Words | None = None) -> None:
        r = self.src.operations.rows[p]
        if r.helper is H.OMIT:
            return
        args = tuple(self.arg(a) if isinstance(a, Arg) else tuple(self.arg(v) for v in a) for a in r.args)
        checked = r if args == r.args else replace(r, args=args)
        origin = self.c.native.stars[p, copies] if r.helper is H.STAR else None
        self.expect(Apply(p, checked, words, origin))
        if r.helper is H.UNPACK:
            x, _, result = r.args
            assert isinstance(x, Arg) and not isinstance(result, Arg)
            if x.mode == "unpack":
                self.expect(Action("clear", items=(self.l.slots[x.logical],)))
            for k, dest in enumerate(result):
                self.expect(Action("unpacked", number=k, args=(dest,)))
            self.expect(Action("end"))

    def route(self, route: C.Route, p: Path = (), stmt: G.Stmt | None = None) -> None:
        for e in route:
            n, k = e.reason, e.kind
            if k in ("return", "save"):
                assert isinstance(stmt, G.Return)
                self.expect(Action(k, args=(self.read(stmt.value, True),)))
            elif k in ("raise", "cause", "reraise"):
                assert isinstance(stmt, G.Raise)
                pair = () if stmt.exc is None else (self.read(stmt.exc), self.read(stmt.cause))
                self.expect(Action(k, args=pair))
                return
            elif k in ("delete", "bind", "unbind"):
                target = self.c.native.targets[e.path]
                op = target.store if k != "delete" else target.delete
                self.expect(Apply(e.path, op, None, p if k == "bind" else None, k, n))
            elif k == "case-row":
                assert self.c.machine
                self.expect(Action("resume-case", number=self.c.machine.rows[n].label.pc))
            elif k == "keep-pop-throw":
                self.expect(Action("keep-error", number=n), Action("keep-recording", number=n),
                            Action("pop-kept", number=n), Action("throw-kept", number=n))
            elif k in ("skip-failure", "arrive", "handling", "raised", "rethrow"):
                self.expect(Action(k, p))
            elif k not in ("destroy", "pop", "escape", "loop", "handlers", "finally"):
                self.expect(Action(k, e.path, n, e.drops))

    def check(self) -> None:
        m = self.c.machine
        if self.src.context.code.kind in ("coroutine", "async generator"):
            need(m is not None, "async body needs a resume machine")
            if self.src.context.code.kind == "async generator":
                need(m is not None and not m.points and not m.flat, "async generator suspension")
        if m:
            self.expect(Action("line"), Action("resume"), Action("pending"), Action("switch"), Action("case"))
            if self.src.looks:
                self.expect(Action("poll"))
        elif self.c.entry_look:
            self.expect(Action("poll"))
        self.block(("body",), self.src.context.code.body, ())
        self.route(self.c.native.fall)
        if m:
            self.expect(Action("resume-catch"), Action("arrive-resume"))
            if m.rows[1:]:
                self.expect(Action("row-switch"))
                for i in range(1, len(m.rows)):
                    self.expect(Action("row", number=i))
                    self.error(m.rows[i])
                self.expect(Action("default-escape"))
            self.expect(Action("escape-row"))
            self.error(m.rows[0])
            self.expect(Action("end"), Action("end"))
        need(next(self.stream, self) is self, "trailing body")

    def error(self, r: C.Row) -> None:
        if r.finals:
            self.expect(Action("clear", items=r.finals))
        if r.flags:
            self.expect(Action("cancel-any", number=1, flags=r.flags))
        if r.loops or r.clears:
            self.expect(Action("clear", items=(*r.loops, *r.clears)))
        self.route(r.transfer)

    def suspension(self, s: G.Let | G.Do, q: C.Point) -> None:
        op = s.op
        pc = q.label.pc
        if isinstance(op, (G.YieldFrom, G.Await)):
            self.expect(Action(f"install-{op.mode}" if isinstance(op, G.Await) else "install", args=(self.read(op.it),)))
            if isinstance(op.it, G.Temp):
                self.expect(Action("clear", items=(self.l.slots[op.it.n],)))
        self.expect(Action("save-pc", number=pc), Action("save-frame-line"))
        if isinstance(op, G.Yield):
            self.expect(Action("yield", args=(self.read(op.value, True),)))
        self.expect(Action("resume-case", number=pc))
        if isinstance(op, (G.YieldFrom, G.Await)):
            self.expect(Action("delegate-step"), Action("return-unless-end"), Action("end"))
        self.expect(Action("sent", items=(self.l.slots[s.t.n],) if isinstance(s, G.Let) else ()))
        if self.src.looks and isinstance(op, G.Yield):
            self.expect(Action("poll"))

    def block(self, p: Path, body: tuple[G.Stmt, ...], bits: tuple[bool, ...], flat_match: bool = False,
              local: tuple[C.LocalEdge, ...] = ()) -> None:
        if not body:
            return
        b = self.c.blocks[p]
        fragments = self.src.fragments if p == ("body",) else ()
        whole = bool(fragments and not fragments[0].region)
        late: tuple[int, ...] = ()
        if b.owns and not flat_match:
            sc = self.l.scopes[p]
            if sc.bools:
                self.expect(Action("bools", items=sc.bools))
            if sc.refs and not sc.persistent:
                if whole and not self.l.barriers.difference({0}):
                    late = sc.refs
                else:
                    self.expect(Action("refs", items=sc.refs))
        if whole:
            self.expect(Action("typed"), Action("boxed"))
        m = self.c.machine
        for node in b.nodes:
            i = node if isinstance(node, int) else node.at
            for f in fragments:
                if f.region and f.boundaries[-1].at == i:
                    self.expect(Action("label", (f.boundaries[-1].label,)))
            for index, f in enumerate(fragments):
                if f.region and f.boundaries[0].at == i:
                    self.expect(Action("typed", number=index))
            for f in fragments:
                for edge in (f.boundaries[1:-1] if f.region else f.boundaries[1:]):
                    if edge.at == i:
                        self.expect(Action("label", (edge.label,)))
            if i == 0 and late:
                self.expect(Action("refs", items=late))
            s, path = body[i], (*p, i)
            site = path, bits
            transfer = next((e for e in local if e.at == i), None)
            if transfer:
                if isinstance(s, G.Raise):
                    self.expect(Action("local-" + transfer.kind, p[:-1], args=(self.read(s.exc), self.read(s.cause))))
                else:
                    row = self.src.operations.rows[path]
                    args = tuple(self.arg(a) for a in row.args if isinstance(a, Arg))
                    assert row.dest
                    self.expect(Action("local-" + transfer.kind, p[:-1], args=(row.dest, *args)))
            elif isinstance(s, G.Try):
                self.protected(path, s, bits)
            elif isinstance(s, (G.Raise, G.Return, G.Continue, G.Break, G.EndLoop)):
                self.route(self.c.native.jumps[site], stmt=s)
            elif isinstance(s, (G.Let, G.Do)) and isinstance(s.op, (G.YieldFrom, G.Yield, G.Await)):
                assert m
                self.suspension(s, m.points[site])
            elif isinstance(node, C.Count):
                assert isinstance(s, G.Let) and isinstance(s.op, G.Call)
                args = tuple(self.read(x) for x in s.op.args) + (self.read(s.op.func),)
                self.expect(Action("range", node.words.producer, args=args),
                            Action("clear", items=tuple(self.l.slots[x] for x in node.drops)), Action("else"))
                for k in node.miss:
                    self.ordinary((*p, k), bits)
                if node.child:
                    self.expect(Action("zero-words", node.words.producer))
                self.expect(Action("end"))
            elif isinstance(node, C.Receive):
                assert self.src.incoming
                self.expect(Action("receive", self.src.incoming.words.producer))
                for k in node.miss:
                    self.ordinary((*p, k), bits)
                self.expect(Action("end"))
            elif isinstance(node, C.Region) and node.doubles:
                self.doubles(p, body, bits, node)
            elif isinstance(node, C.Region):
                for k in node.ordinary:
                    self.ordinary((*p, k), bits)
            elif isinstance(node, C.Fusion):
                self.fusion(p, body, bits, node)
            elif isinstance(node, C.Test):
                assert isinstance(s, (G.If, G.IfEnd))
                self.expect(Action("if-" + node.kind, number=self.l.slots[node.value]))
                self.branch(path, s, bits)
            elif isinstance(node, C.Loop):
                assert isinstance(s, G.Loop)
                info = self.c.native.loops[site]
                if s.orelse:
                    self.expect(Action("ended", path, flags=(site,) if m else ()))
                if info.looking:
                    self.expect(Action("broke", path, flags=(site,) if m else ()))
                if info.cleanup:
                    self.expect(Action("try"))
                self.expect(Action("loop" if node.turn == "none" else "turn"))
                self.block((*path, "body"), s.body, bits)
                self.expect(Action("end"))
                if info.cleanup:
                    self.expect(Action("catch-all"), Action("clear", items=info.cleanup), Action("throw"), Action("end"))
                if info.looking:
                    self.expect(Action("break-look", path))
                if s.orelse:
                    self.expect(Action("if-ended", path))
                    self.block((*path, "orelse"), s.orelse, bits)
                    self.expect(Action("end"))
            else:
                self.ordinary(path, bits, node.words if isinstance(node, C.Use) else None)
                if isinstance(node, C.SlotExit):
                    self.expect(Action("end-error"))
                    if self.l.stack:
                        self.expect(Action("fail-stack"))
                    if not self.c.native.marked:
                        self.expect(Action("fail-frame"))
                    self.expect(Action("return-empty"), Action("end"))
        for f in fragments:
            if f.region and f.boundaries[-1].at == len(body):
                self.expect(Action("label", (f.boundaries[-1].label,)))

    def fusion(self, p: Path, body: tuple[G.Stmt, ...], bits: tuple[bool, ...], node: C.Fusion) -> None:
        path, s = (*p, node.at), body[node.at]
        assert isinstance(s, G.Let) and isinstance(s.op, G.Compare)
        r = self.src.operations.rows[path]
        target = 0 if node.branch else self.l.slots[node.hit.writes or 0]
        self.expect(Action("compare-" + node.kind, number=target, items=(node.op, r.operator, int(node.inverted)),
                           args=(self.read(s.op.a), self.read(s.op.b))))
        if not node.inverted:
            for k in node.hit.run:
                self.ordinary((*p, k), bits)
        if node.kind != "identity":
            if not node.inverted:
                self.expect(Action("else"))
            for k in node.miss.run:
                self.ordinary((*p, k), bits)
            if node.branch:
                self.expect(Action("assign-test", number=self.l.slots[node.branch.value]))
            self.expect(Action("end"))
        if node.branch:
            self.expect(Action("if-taken"))
            test = body[node.branch.at]
            assert isinstance(test, G.If)
            self.branch((*p, node.branch.at), test, bits)

    def doubles(self, p: Path, body: tuple[G.Stmt, ...], bits: tuple[bool, ...], node: C.Region) -> None:
        arm = node.doubles
        assert arm
        cert = arm.certificate
        slots = self.l.slots
        self.regions += 1
        serial = self.regions
        guards = tuple(Arg("input", x) for x in cert.inputs) + tuple(Arg("output", x) for x in cert.outputs)
        if cert.absolute is not None:
            guards += (Arg("builtin-abs", slots[cert.absolute]),)
        self.expect(Action("double-entry", (*p, node.at), serial, args=guards))
        for x in cert.inputs:
            self.expect(Action("double-unpack", items=(x,)))
        for x in cert.outputs:
            self.expect(Action("double-local", items=(x,)))

        def operand(a: G.Atom) -> str | int:
            if isinstance(a, G.Const):
                assert type(a.value) is float
                return float.hex(a.value)
            return a.n

        # Walk the covered source independently of the selector's action kinds.
        # The checked certificate supplies the counted owners at each operation.
        restores = {a.at: a.restore for a in cert.actions}
        misses = set()
        for i in node.ordinary:
            if arm.tail and i == arm.tail.truth:
                break
            s, path = body[i], (*p, i)
            if isinstance(s, G.Line):
                self.ordinary(path, bits)
            elif isinstance(s, G.Store):
                self.expect(Action("double-publish", path, items=(s.ref.id, operand(s.value))))
            elif isinstance(s, G.Let):
                n, op = s.t.n, s.op
                if isinstance(op, G.Load):
                    self.expect(Action("double-load", path, n, (op.ref.id,)))
                    continue
                if isinstance(op, G.Compare):
                    args = op.op, operand(op.a), operand(op.b)
                    if arm.tail:
                        truth = body[arm.tail.truth]
                        assert isinstance(truth, G.Let)
                        self.expect(Action("double-truth", path, slots[truth.t.n], args))
                    else:
                        self.expect(Action("double-bool", path, slots[n], args))
                    continue
                fit = Action("double-fit", path, n)
                if isinstance(op, (G.Binary, G.InPlace)):
                    token = op.op.rstrip("=")
                    lhs, rhs = operand(op.a), operand(op.b)
                    if token in ("/", "**"):
                        self.expect(Action("double-result", path, n))
                        fit = Action("double-div-fit" if token == "/" else "double-pow-fit", path, n, (lhs, rhs))
                    else:
                        self.expect(Action("double-arith", path, n, (token, lhs, rhs)))
                elif isinstance(op, G.Unary):
                    self.expect(Action("double-negate", path, n, (operand(op.a),)))
                else:
                    assert isinstance(op, G.Call)
                    self.expect(Action("double-abs", path, n, (operand(op.args[0]),)))
                self.expect(fit)
                for t in restores[i]:
                    self.expect(Action("double-restore", path, slots[t], (t,)))
                misses.add(i)
                self.expect(Action("double-goto", path, serial, (f"slow{i}",)), Action("end"))
                if isinstance(op, G.Call):
                    assert isinstance(op.func, G.Temp)
                    self.expect(Action("double-release", path, slots[op.func.n]), Action("double-pack", path, slots[n], (n,)))
            else:
                need(isinstance(s, G.Release), "unexpected double row")
        self.expect(Action("double-goto", number=serial, items=("after",)), Action("end"))
        for i in node.ordinary:
            if arm.tail and i == arm.tail.at:
                self.fusion(p, body, bits, arm.tail)
                break
            if i in misses:
                self.expect(Action("double-label", (*p, i), serial, (f"slow{i}",)))
            self.ordinary((*p, i), bits)
        self.expect(Action("double-label", (*p, node.ordinary[-1] + 1), serial, ("after",)))

    def branch(self, p: Path, s: G.If | G.IfEnd, bits: tuple[bool, ...]) -> None:
        self.block((*p, "body"), s.body, bits)
        if s.orelse:
            self.expect(Action("else"))
            self.block((*p, "orelse"), s.orelse, bits)
        self.expect(Action("end"))

    def protected(self, p: Path, s: G.Try, bits: tuple[bool, ...]) -> None:
        t = self.c.native.tries[p, bits]
        m = self.c.machine
        flat = m.flat[p, bits] if m and p not in self.l.native else None
        fp = (*p, "finalbody")
        if m and not flat:
            self.expect(Action("scope"))
        if flat:
            if s.finalbody:
                self.expect(Action("reason", p, flags=((p, bits),)), Action("after", fp))
            if s.handlers:
                self.expect(Action("after", p))
            self.route(flat.begin)
        elif s.finalbody:
            self.expect(Action("scope"), Action("reason", p), Action("try"))
        if flat or not s.handlers:
            self.expect(Action("scope"))
        else:
            self.expect(Action("local-handlers" if t.local else "handlers", p, int(bool(s.orelse))))
        self.block((*p, "body"), s.body, bits, local=t.local)
        if flat or not s.handlers:
            self.expect(Action("end"))
        if flat:
            self.route(flat.success)
            if s.orelse:
                self.expect(Action("scope"))
                self.block((*p, "orelse"), s.orelse, bits)
                self.expect(Action("end"))
        if s.handlers:
            self.expect(Action("skip-failure" if flat else "local-catch" if t.local else "catch", p))
            self.route(t.catch, p)
            row = t.catch[0].reason if flat else 0
            if row:
                self.expect(Action("original-row", p, row))
            self.clause(p, s, t, 0, bits, row)
            if flat:
                self.route(flat.handled)
                self.expect(Action("skip-failure", p))
                self.route(flat.failed)
                self.expect(Action("join", p))
            else:
                self.expect(Action("end"))
                if t.local:
                    self.expect(Action("end"))
                if s.orelse:
                    self.expect(Action("success", p))
                    self.block((*p, "orelse"), s.orelse, bits)
                    self.expect(Action("end"))
        if s.finalbody:
            for cold in ((False, True) if flat else (True, False)):
                if cold:
                    self.expect(Action("skip-failure", fp) if flat else Action("catch-final", p))
                    self.route(t.final, p)
                elif flat:
                    self.expect(Action("flat-finally", p))
                    self.route(flat.normal)
                else:
                    self.expect(Action("finally", p))
                cancel = not cold and bool(t.cancel)
                self.expect(Action("try" if cancel else "scope"))
                self.block(fp, s.finalbody, (*bits, cold))
                if cancel:
                    self.expect(Action("catch-all"))
                    self.route(t.cancel)
                self.expect(Action("end"))
                if cold:
                    self.route(t.rethrow, p)
                    if flat:
                        self.route(flat.failed_final)
                        self.expect(Action("join", fp))
                else:
                    for n, events in t.dispatch:
                        self.expect(Action("dispatch", p, n))
                        self.route(events)
                        self.expect(Action("end"))
                if not flat:
                    self.expect(Action("end"))
        if m and not flat:
            self.expect(Action("end"))

    def clause(self, p: Path, s: G.Try, t: C.Protected, i: int, bits: tuple[bool, ...], row: int) -> None:
        if i == len(s.handlers):
            self.route(t.unmatched, p)
            return
        h, events = s.handlers[i], t.handlers[i]
        hp = (*p, "handlers", i)
        self.expect(Action("scope"))
        self.block((*hp, "match"), h.match, bits, bool(row))
        match = (self.l.slots[h.type.n],) if h.type else ()
        self.expect(Action("flat-match", number=row, items=match) if row else Action("match", p, items=match))
        if match:
            self.expect(Action("clear", items=match))
        if not row:
            self.expect(Action("if-matched", p))
        self.route(events.bind, p)
        if row or h.name:
            self.expect(Action("scope" if row else "try"))
        self.block((*hp, "body"), h.body, bits)
        if row:
            self.expect(Action("end"))
            if h.name:
                self.expect(Action("after", hp))
                self.route(events.normal, hp)
                self.route(events.failure)
                self.expect(Action("join", hp))
        elif h.name:
            self.expect(Action("catch-all"))
            self.route(events.failure)
            self.expect(Action("end"))
            self.route(events.normal)
        self.expect(Action("else"))
        if row and match:
            self.expect(Action("clear", items=match))
        self.clause(p, s, t, i+1, bits, row)
        self.expect(Action("end"), Action("end"))
