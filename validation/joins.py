"""Translation validation of existing typed splices. No candidate search or lowering.

Consume L2 and L3 together, including the zero-width translations (counter reads,
boolean aliases, releases) and check L4 against the closed instruction patterns of
this slice. Layout and the unit's code symbols are inputs. Do not trust the
selector's candidate sets, guesses about types, or certificate hypotheses.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from collections.abc import Iterator
from functools import cache
from types import UnionType
from typing import Any, TypeAliasType, get_args, get_origin, get_type_hints

from pipeline.l2 import grammar as G
from pipeline.l4 import grammar as C, wf
from pipeline.l4.layout import Body, Path, blocks
from pipeline.l4.joins import Boundary, Entry, Guard, Fragment, Inputs, Joins
from pipeline.l3 import grammar as T
from validation import certificates as V
from validation.sequence_end import check_sequence_end


class InvalidJoin(Exception):
    pass


def need(ok: bool, why: str) -> None:
    if not ok:
        raise InvalidJoin(why)


@cache
def _schema(cls: type) -> dict[str, Any]:
    return get_type_hints(cls)


def _exact(value: Any, schema: Any) -> None:
    """Check the closed record grammar before equality, indexing or set conversion.
    In particular True and 1 compare equal even inside a certificate or a CInt.
    The unions here are disjoint by concrete class."""
    if isinstance(schema, TypeAliasType):
        schema = schema.__value__
    origin = get_origin(schema)
    if origin is UnionType:
        for option in get_args(schema):
            if type(value) is (get_origin(option) or option):
                _exact(value, option)
                return
        raise InvalidJoin("variant")
    elif origin is dict:
        need(type(value) is dict, "dictionary")
        key, item = get_args(schema)
        for k, v in value.items():
            _exact(k, key)
            _exact(v, item)
        return
    elif origin in (tuple, frozenset):
        need(type(value) is origin, "sequence")
        args = get_args(schema)
        if origin is frozenset or args[-1] is Ellipsis:
            for v in value:
                _exact(v, args[0])
        else:
            need(len(args) == len(value), "tuple size")
            for v, field in zip(value, args, strict=True):
                _exact(v, field)
        return
    need(type(value) is schema, "record or scalar")
    if is_dataclass(value):
        for name, field in _schema(schema).items():
            _exact(getattr(value, name), field)


def nodes(x: object) -> Iterator[Any]:
    if isinstance(x, tuple):
        for item in x:
            yield from nodes(item)
    elif is_dataclass(x) and not isinstance(x, (type, G.Code, V.RangeCertificate)):
        yield x
        for field in fields(x):
            yield from nodes(getattr(x, field.name))


def _definition(module: G.Code, key: tuple[str, ...]) -> G.Code:
    """Follow a single binding backwards through Store, class call and MakeFunction."""
    kind, owner, *rest = key

    def producer(c: G.Code, name: str) -> G.Op:
        writes = [s for s in c.body if isinstance(s, (G.Store, G.Delete)) and s.ref.id == name
                  and s.ref.kind in ("name", "global") and (c is not module or isinstance(s, G.Store))]
        need(len(writes) == 1, "ambiguous definition")
        store = writes[0]
        if isinstance(store, G.Store):
            return next(s.op for s in c.body if isinstance(s, G.Let) and s.t == store.value)
        raise InvalidJoin("deleted method")

    if kind == "global":
        made = producer(module, owner)
    else:
        name = owner.removeprefix("__main__.")
        call = producer(module, name)
        if not isinstance(call, G.Call) or call.kw or len(call.args) < 2:
            raise InvalidJoin("class call")
        cls = next(s.op.code for s in module.body if isinstance(s, G.Let) and s.t == call.args[0]
                   and isinstance(s.op, G.MakeFunction))
        need(cls.kind == "classbody" and cls.qualname == name, "receiver class")
        made = producer(cls, rest[0] if rest else "__init__")
    if not isinstance(made, G.MakeFunction):
        raise InvalidJoin("missing definition")
    return made.code


def _rep(a: T.Atom) -> str:
    if isinstance(a, T.T):
        return a.rep
    if isinstance(a, T.Counter):
        return "i64"
    return "int" if isinstance(a, T.IntConst) else "obj"


@dataclass
class _State:
    values: dict[int, T.Atom]
    assigned: set[str]
    counter: str = ""

    def branch(self) -> _State:
        return _State(self.values.copy(), self.assigned.copy(), self.counter)

    def atom(self, a: G.Atom) -> T.Atom:
        if isinstance(a, G.Temp):
            return self.values[a.n]
        if a.value is None:
            return T.NoneConst()
        if type(a.value) is str:
            return T.ObjConst(a.value)
        if type(a.value) is int and -(1 << 62) <= a.value < (1 << 62):
            return T.IntConst(a.value)
        raise InvalidJoin("literal")


class _Source:
    def __init__(self, inputs: Inputs, plan: Joins, code: G.Code, f: Fragment) -> None:
        self.inputs, self.plan, self.code, self.f = inputs, plan, code, f
        self.proofs: list[tuple[int, V.RangeCertificate]] = []
        self.edges: set[Path] = set()
        self.method_paths: dict[int, Path] = {}
        self.globals: dict[int, str] = {}
        self.methods: dict[int, T.LoadMethod] = {}
        self.owners = {s.op.obj.n: s.t.n for s in nodes(code.body) if isinstance(s, G.Let)
                       and isinstance(s.op, G.GetAttr) and s.op.method and isinstance(s.op.obj, G.Temp)}
        self.exprs: dict[T.Atom, V.Expr] = {}
        self.start = self.boxes = 0
        self.bounds: V.Bounds = {}
        self.exact: set[str] = set()
        self.unknown: set[str] = set()
        self.guards: list[Guard] = []
        self.misses: dict[int, int] = {}

    def edge(self, path: Path, key: tuple[str, ...], argc: int) -> None:
        need(key[0] == "global" or self.inputs.namespace == "bella::m_main", "method namespace")
        target = _definition(self.inputs.module.code, key)
        dest = self.plan.entries[id(target)]
        need(dest.body is not None and
             self.f.edges[path] == dest and len(target.params) == argc, "direct target or arity")
        self.edges.add(path)

    def proof(self, expr: V.Expr, bits: int = 63) -> V.RangeCertificate:
        cert = V.RangeCertificate(expr, self.bounds, bits)
        verdict = V.check_intervals(cert)
        need(verdict.proved or (not verdict.refuted and V.check_z3(cert).proved), "arithmetic")
        self.proofs.append((self.start, cert))
        return cert

    def loop(self, src: Body, i: int, r: T.RangeLoop, state: _State, offset: int) -> int:
        load = src[i]
        self.start = i + offset
        if not (isinstance(load, G.Let) and isinstance(load.op, G.Load) and load.op.ref.kind == "global"
                and load.op.ref.id == r.range_name == "range" and r.range_temp == load.t.n and r.deopt == self.start + 1):
            raise InvalidJoin("range origin or miss")
        self.guards.append(Guard((*self.f.entry.path, "body", self.start), r))
        self.misses[r.deopt] = load.t.n
        j = i + 1
        while isinstance(s := src[j], G.Let) and isinstance(s.op, G.Load) and s.op.ref.kind == "local":
            j += 1
        self.block(src[i+1:j], r.prelude, state)
        call, it, drop, loop = src[j:j+4]
        if not (isinstance(call, G.Let) and isinstance(call.op, G.Call) and call.op.func == load.t
                and not call.op.kw and not call.op.method and isinstance(it, G.Let) and it.op == G.Iter(call.t)
                and isinstance(drop, G.Release) and drop.t == call.t and isinstance(loop, G.Loop)
                and not loop.orelse and loop.holds == (it.t,)):
            raise InvalidJoin("iterator")
        args = tuple(map(state.atom, call.op.args))
        need(len(args) in (1, 2, 3) and r.step != 0 and
             (r.start, r.stop, T.IntConst(r.step)) == ((T.IntConst(0),) if len(args) == 1 else ()) + args
             + ((T.IntConst(1),) if len(args) < 3 else ()), "range operands")
        line, nxt, test = loop.body
        if not (line == G.Line(r.line) and isinstance(nxt, G.Let) and nxt.op == G.ForNext(it.t)
                and isinstance(test, G.IfEnd) and test.t == nxt.t and test.body == (G.EndLoop(),)):
            raise InvalidJoin("loop head")
        store = test.orelse[0]
        need(isinstance(store, G.Store) and store.value == nxt.t and store.ref.kind == "local"
             and store.ref.id == r.var, "loop target")
        # Every nonliteral operand must pass is_small in the corresponding L4 guard.
        lo = r.start.value if isinstance(r.start, T.IntConst) else -(1 << 62)
        hi = r.stop.value if isinstance(r.stop, T.IntConst) else (1 << 62) - 1
        if r.step < 0:
            lo = r.stop.value if isinstance(r.stop, T.IntConst) else -(1 << 62)
            hi = r.start.value if isinstance(r.start, T.IntConst) else (1 << 62) - 1
        self.bounds = {r.var: (lo + (r.step < 0), hi - (r.step > 0))}
        var = V.Var(r.var)
        self.exprs = {T.Counter(r.var): var}
        need(r.cert == self.proof(var), "counter certificate")
        self.proof(V.Add(var, V.Lit(r.step)), 64)
        inner = state.branch()
        inner.counter = r.var
        inner.assigned.add(r.var)
        self.block(test.orelse[1:], r.body, inner)
        return j + 4

    def block(self, src: Body, typed: tuple[T.Stmt, ...], env: _State, *, top: bool = False,
              offset: int = 0, joined: frozenset[int] = frozenset()) -> None:
        pos = 0

        def take() -> T.Stmt:
            nonlocal pos
            pos += 1
            return typed[pos - 1]

        def expect(st: T.Stmt) -> None:
            got = take()
            if got != st:
                raise InvalidJoin(f"source statement {st} vs {got}")

        def boxed(a: T.Atom) -> T.Atom:
            if _rep(a) != "i64":
                need(_rep(a) in ("int", "obj"), "object operand")
                return a
            self.proof(self.exprs[a])
            self.boxes += 1
            t = T.T(-self.boxes, "int")
            expect(T.Let(t, T.Box(a)))
            return t

        def declare(n: int) -> None:
            if n in self.owners and n not in joined:
                expect(T.Declare(T.T(self.owners[n], "meth")))

        atom = env.atom
        i = 0
        while i < len(src):
            st = src[i]
            if top and pos < len(typed) and isinstance(r := typed[pos], T.RangeLoop):
                i = self.loop(src, i, r, env, offset)
                pos += 1
                continue
            i += 1
            match st:
                case G.Line(line):
                    expect(T.Line(line))
                case G.Release(t):
                    v = atom(t)
                    if isinstance(v, T.T) and v.rep in ("obj", "int", "meth"):
                        expect(T.Release(v))
                case G.Return(value):
                    expect(T.Return(boxed(atom(value))))
                case G.Store(ref, value):
                    need(ref.kind == "local" and ref.id != env.counter, "counter write")
                    v = boxed(atom(value))
                    if _rep(v) != "int":
                        self.unknown.add(ref.id)
                    expect(T.SetLocal(ref.id, v))
                    env.assigned.add(ref.id)
                case G.Do(G.SetAttr(obj, name, value)):
                    expect(T.SetAttr(boxed(atom(obj)), name, boxed(atom(value))))
                case G.Do(G.SetItem(obj, key, value)):
                    expect(T.SetItem(boxed(atom(obj)), boxed(atom(key)), boxed(atom(value))))
                case G.If(test, left, right):
                    both = ({x.t.n for x in left if isinstance(x, G.Let)} &
                            {x.t.n for x in right if isinstance(x, G.Let)}) - env.values.keys()
                    decls = {}
                    for n in sorted(both):
                        declare(n)
                        decls[n] = take()
                    branch = take()
                    if not isinstance(branch, T.If) or branch.cond != atom(test) or _rep(branch.cond) != "bool":
                        raise InvalidJoin("branch condition")
                    a, b = env.branch(), env.branch()
                    self.block(left, branch.then, a, joined=frozenset(both))
                    self.block(right, branch.orelse, b, joined=frozenset(both))
                    env.assigned = a.assigned & b.assigned
                    for n in both:
                        reps = {_rep(a.values[n]), _rep(b.values[n])}
                        t3 = T.T(n, "int" if reps == {"int"} else "obj")
                        need(reps <= {"int", "obj"} and decls[n] == T.Declare(t3), "branch join")
                        env.values[n] = t3
                case G.Let(t, op):
                    n = t.n
                    path = self.f.entry.path + self.inputs.layouts[id(self.code)].index[id(op)]
                    declare(n)
                    rep = "obj"
                    operation: T.Op
                    match op:
                        case G.Load(ref) if ref.kind == "local":
                            if ref.id == env.counter:
                                env.values[n] = T.Counter(ref.id)
                                continue
                            item = typed[pos]
                            if not isinstance(item, T.Let) or not isinstance(item.op, T.LoadLocal):
                                raise InvalidJoin("local load")
                            rep = item.t.rep
                            need(rep in ("int", "obj"), "load representation")
                            if rep == "int":
                                self.exact.add(ref.id)
                            # Walk back from last use, including writes inside the use itself.
                            held = used = False
                            for tail in reversed(typed[pos+1:]):
                                for x in nodes(tail):
                                    if isinstance(x, T.T) and x.n == n:
                                        used = True
                                    if ((isinstance(x, T.LoadMethod) and x.recv == item.t) or
                                            (isinstance(x, T.Call) and x.func == item.t)):
                                        held = True
                                if used and any((isinstance(x, T.SetLocal) and x.name == ref.id) or
                                                (isinstance(x, T.RangeLoop) and x.var == ref.id) for x in nodes(tail)):
                                    held = True
                            checked = ref.id not in env.assigned
                            operation = T.LoadLocal(ref.id, checked, rep, held and not checked)
                        case G.Load(ref) if ref.kind == "global":
                            self.globals[n] = ref.id
                            operation = T.LoadGlobal(ref.id)
                        case G.Truth(arg):
                            need(_rep(atom(arg)) == "bool", "truth alias")
                            env.values[n] = atom(arg)
                            continue
                        case G.Copy(arg):
                            rep = _rep(atom(arg))
                            need(rep in ("int", "obj"), "copy")
                            operation = T.Copy(atom(arg))
                        case G.Compare(cmp, x1, x2):
                            u, v = boxed(atom(x1)), boxed(atom(x2))
                            need(_rep(u) == _rep(v) == "int", "comparison")
                            rep, operation = "bool", T.Compare(cmp, u, v)
                        case G.Binary(operator, x1, x2) | G.InPlace(operator, x1, x2):
                            u, v = atom(x1), atom(x2)
                            if operator == "%" and isinstance(v, T.IntConst) and v.value:
                                expr = V.Mod(self.exprs[u], V.Lit(v.value))
                                self.exprs[T.T(n, "i64")] = expr
                                rep, operation = "i64", T.Mod(u, v.value, self.proof(expr))
                            elif operator == "+" and {_rep(u), _rep(v)} == {"int", "i64"} and not isinstance((u if _rep(u) == "int" else v), T.IntConst):
                                rep, operation = "int", T.AddInt(u, v) if _rep(u) == "int" else T.AddInt(v, u)
                            else:
                                need(operator in ("+", "-"), "arithmetic")
                                u, v = boxed(u), boxed(v)
                                rep = "int" if _rep(u) == _rep(v) == "int" else "obj"
                                operation = T.Arith(operator, u, v, isinstance(op, G.InPlace))
                        case G.GetAttr(recv, attr, _, False):
                            operation = T.GetAttr(boxed(atom(recv)), attr)
                        case G.GetAttr(G.Temp() as recv, attr, _, True):
                            item = typed[pos]
                            if not isinstance(item, T.Let) or not isinstance(item.op, T.LoadMethod):
                                raise InvalidJoin("method load")
                            self.method_paths[n] = path
                            m = self.methods[n] = item.op
                            need(m.recv == atom(recv) and m.recv.rep == "obj" and m.name == attr and
                                 (not m.direct or (m.direct == (recv.type, attr) and recv.type.startswith("__main__.")
                                                   and not m.list_append)), "receiver")
                            rep, operation = "meth", m
                        case G.Call(G.Temp() as fn, args, (), moved, method):
                            actual = tuple(boxed(atom(x)) for x in args)
                            if method:
                                m = self.methods[fn.n]
                                need(actual[0] == m.recv and -1 in moved and
                                     (not m.list_append or (m.name == "append" and len(args) == 2)), "method arguments")
                                if m.direct:
                                    self.edge(self.method_paths[fn.n], ("method", *m.direct), len(args))
                                operation = T.CallMethod(T.T(fn.n, "meth"), actual, moved)
                            else:
                                name = self.globals[fn.n]
                                item = typed[pos]
                                if not isinstance(item, T.Let) or not isinstance(item.op, T.Call):
                                    raise InvalidJoin("call")
                                call = item.op
                                builtin = None
                                if call.direct or call.init:
                                    need((call.direct, call.init) in ((name, None), (None, name)), "global target")
                                    self.edge(path, ("global" if call.direct else "init", name), len(args) + bool(call.init))
                                else:
                                    builtin = "str" if name == "str" and len(args) == 1 else "builtin"
                                operation = T.Call(atom(fn), actual, call.direct, moved, call.init, builtin)
                        case _:
                            raise InvalidJoin(f"unexpected operation {op}")
                    if isinstance(operation, T.Call) or (isinstance(operation, T.LoadMethod) and
                                                         (operation.direct or operation.list_append)):
                        self.guards.append(Guard(path, operation))
                    env.values[n] = T.T(n, rep)
                    expect(T.Let(T.T(n, rep), operation))
                case _:
                    raise InvalidJoin("unexpected L2 statement")
        need(pos == len(typed), "extra L3 statement")

    def verify(self) -> None:
        src, code = self.f.source, self.code
        layout = self.inputs.layouts[id(code)]
        params = {p.name for p in code.params}
        assigned = params.copy()
        cuts = []
        guarded: set[str] = set()
        region = isinstance(src, T.Region)
        start = src.start if isinstance(src, T.Region) else 0
        if isinstance(src, T.TypedBody):
            need(src.qualname == code.qualname, "body name")
            body = src.body
            if body and isinstance(body[0], T.EnterGuard):
                self.guards.append(Guard(layout.code_path, body[0]))
                guarded.update(body[0].params)
                need(bool(guarded) and len(guarded) == len(body[0].params) and guarded <= params, "entry guard")
                body = body[1:]
            source = code.body
        else:
            body = (src.loop,)
            source = code.body[start:src.end+1]
            assigned.update(s.ref.id for s in code.body[:start] if isinstance(s, G.Store) and s.ref.kind == "local")
            assigned -= {x.ref.id for x in nodes(code.body) if isinstance(x, G.Delete) and x.ref.kind == "local"}
            assigned -= {x.name.id for x in nodes(code.body) if isinstance(x, G.Handler) and x.name and x.name.kind == "local"}
        self.unknown = set(code.varnames) if region else params - guarded
        self.block(source, body, _State({}, assigned), top=True, offset=start)
        need(self.exact.isdisjoint(self.unknown), "int load without proof")
        need(tuple(self.guards) == self.f.guards, "guard origin")
        need(self.edges == self.f.edges.keys(), "extra direct edge")
        need(tuple(self.proofs) == self.f.proofs and tuple(v for _, v in self.proofs) == src.certificates, "proof origin")
        need(src.handed_temps == frozenset(self.misses.values()), "handover set")
        need(self.f.locals == {n: self.inputs.local(n) for n in layout.frame}, "frame slots")
        need(self.f.slots == {n: f"t{layout.slots[n]}" for n in src.handed_temps}
             and all(n not in layout.views and n not in layout.truths and layout.slots[n] in layout.scope(code.body).refs
                     for n in src.handed_temps), "boxed slots")
        points = [(start, "", frozenset[int]())]
        if guarded:
            points.append((0, "boxed_0", frozenset()))
        for i, t in self.misses.items():
            need(layout.steps["body", i-1].success == frozenset({t}) and not layout.steps["body", i-1].before, "load state")
            points.append((i, f"boxed_{i}", frozenset({t})))
        if isinstance(src, T.Region):
            need(layout.steps["body", src.end].success == frozenset(), "region exit")
            points.append((src.end+1, f"after_{start}", frozenset()))
        else:
            need(src.resumes == frozenset(i for i, label, _ in points if label), "resume set")
        for i, label, live in points:
            need(i == len(code.body) or layout.steps["body", i].before == live, "live state")
            bound = params.copy()
            for s in code.body[:i]:
                if isinstance(s, G.Store) and s.ref.kind == "local":
                    bound.add(s.ref.id)
                bound -= {x.ref.id for x in nodes(s) if isinstance(x, G.Delete)}
                bound -= {x.name.id for x in nodes(s) if isinstance(x, G.Handler) and x.name}
            cuts.append(Boundary(i, label, live, frozenset(bound)))
        need(tuple(cuts) == self.f.boundaries, "boxed continuation")


def check(inputs: Inputs, plan: Joins) -> None:
    try:
        _check(inputs, plan)
    except (IndexError, KeyError, TypeError, ValueError, StopIteration, AttributeError, wf.WellFormednessError) as e:
        raise InvalidJoin(f"malformed splice: {e}") from e


def _check(inputs: Inputs, plan: Joins) -> None:
    _exact(plan, Joins)
    need(plan.entries.keys() == inputs.selected.keys() | inputs.bodies.keys() | inputs.ends.keys(), "entry coverage")
    need(plan.fragments.keys() == inputs.selected.keys(), "fragment coverage")
    need(plan.fragments.keys() <= plan.entries.keys() and (inputs.enabled or not (inputs.selected or inputs.bodies)), "missing or disabled entry")
    for key in inputs.targets.values():
        need(key in inputs.bodies and key in inputs.symbols and inputs.symbols[key].code.kind == "function",
             "direct call requires an ordinary function body")
    names = {n for sym in inputs.symbols.values() for n in (sym.cname, sym.entry)}
    for k, entry in plan.entries.items():
        sym, layout = inputs.symbols[k], inputs.layouts[k]
        need(entry.body == inputs.bodies.get(k), "split body")
        need(tuple(f.source for f in plan.fragments.get(k, ())) == inputs.selected.get(k, ()), "selected sources")
        c = sym.code
        need(c.qualname not in inputs.refuse and not dict(c.meta).get("inlined"), "entry eligibility")
        if k in inputs.selected or k in inputs.bodies:
            need(c.kind == "function" and not c.cellvars and not c.freevars, "typed entry")
        if k in inputs.ends:
            name, cert = inputs.ends[k]
            need(k in inputs.eligible and check_sequence_end(c, cert), "sequence certificate")
            need(name.startswith("f_seq_end_") and name not in names, "sequence symbol")
            names.add(name)
            need(entry.end is not None and entry.end.name == name and
                 entry.end.paths == tuple(layout.index[id(t.item.op)] for t in cert.tails), "sequence sites")
        else:
            need(entry.end is None, "uncertified entry")
        owner: Any = inputs.module.code
        for part in entry.path:
            owner = owner[part] if isinstance(part, int) else getattr(owner, part)
        need(owner is c and entry.path == layout.code_path and (entry.wrapper, entry.record) == (sym.entry, sym.cname), "identity")
        params = tuple(p.name for kind in ("positional-only", "positional-or-keyword", "keyword-only", "*args", "**kwargs")
                       for p in c.params if p.kind == kind)
        positional = all(p.kind in ("positional-only", "positional-or-keyword") for p in c.params)
        plain = inputs.entries and positional and len(params) <= 64
        need(params == entry.params and entry.binding == ("rt::bind_here" if plain else "rt::bind"), "entry signature")
        if entry.body is not None:
            need(positional and entry.body not in names and entry.body.startswith("f_"), "split signature")
            names.add(entry.body)
        spans = plan.fragments.get(k, ())
        whole = any(isinstance(f.source, T.TypedBody) for f in spans)
        need(entry.end is None or (not whole and entry.body is None), "sequence entry with typed body")
        need((bool(spans) or bool(entry.body) or entry.end is not None) and (not whole or len(spans) == 1), "splice overlap")
        marked = not layout.stack and (whole or (inputs.entries and not any(isinstance(s, G.Try)
                                             for _, block, _ in blocks(c.body) for s in block)))
        need(marked == entry.marked, "frame mark")
        barriers: set[int] = set()
        last = -1
        for f in spans:
            need(f.entry == entry, "fragment identity")
            if isinstance(f.source, T.Region):
                r = f.source
                need(last < r.start <= r.end < len(c.body), "region overlap")
                last = r.end
                barriers.update((r.start, r.start + 1, r.end + 1))
            else:
                barriers.update(f.source.resumes)
            try:
                _Source(inputs, plan, c, f).verify()
                _Tree(inputs, f, c).verify()
            except InvalidJoin as exc:
                raise InvalidJoin(f"{c.qualname} {entry.path}: {exc}") from exc
        need(barriers == layout.barriers, "storage barriers")


def _tv(t: T.T) -> str:
    return f"tv{t.n}" if t.n >= 0 else f"tvb{-t.n}"


def _call(fn: str, *args: C.CExpr) -> C.CCall:
    return C.CCall(fn, args)


def _get(name: str) -> C.CMethod:
    return C.CMethod(C.CName(name), "get")


def _either(conditions: list[C.CExpr]) -> C.CExpr:
    cond = conditions[0]
    for term in conditions[1:]:
        cond = C.CBin("||", cond, term)
    return cond


type Tree = tuple[C.CStmt, ...]
OWN = "rt::Owned"
I64 = "std::int64_t"


class _Tree:
    """Closed L4 instruction contracts. Match exact trees (including const, masks,
    transfer order, comments and block boundaries).
    Only the declared join and method slots can start empty. A view of an append
    receiver needs the paired conditional owner on the miss arm."""
    def __init__(self, inputs: Inputs, f: Fragment, code: G.Code) -> None:
        self.inputs, self.f = inputs, f
        self.local = f.locals
        hidden = dict(code.meta).get("hidden")
        self.hidden = hidden if isinstance(hidden, frozenset) else frozenset()
        self.qualname = code.qualname
        # _Source checked the guard occurrences in statement order. At a method
        # load keep that occurrence's target across the evaluation of arguments.
        self.direct = (g for g in f.guards if g.path in f.edges)
        self.method_targets: dict[int, Entry] = {}
        self.declared: set[int] = set()
        self.views: set[int] = set()
        self.append_views: set[int] = set()
        self.methods: dict[int, T.LoadMethod] = {}
        self.pool: dict[tuple[str, str], None] = {}
        self.cleanup: dict[Path, tuple[str, ...]] = {}

    def target(self, op: T.Call | T.LoadMethod) -> Entry:
        guard = next(self.direct)
        need(guard.test == op, "direct guard occurrence")
        return self.f.edges[guard.path]

    def external(self, kind: str, value: str) -> C.CName:
        self.pool[kind, value] = None
        return C.CName(kind + value)

    def global_read(self, name: str) -> C.CExpr:
        if self.inputs.namespace.startswith("bella::staged"):
            return _call("rt::load_global", C.CName("M"), self.external("@s", name))
        return _call("rt::load_global_cell", C.CName("M"), C.CName("GLOBALS"),
                     self.external("@g", name), self.external("@s", name))

    def word(self, a: T.Atom) -> C.CExpr:
        if isinstance(a, T.Counter):
            return C.CName("ctr_" + self.local[a.var])
        if isinstance(a, T.IntConst):
            return C.CInt(a.value)
        if isinstance(a, T.T) and a.rep == "i64":
            return C.CName(_tv(a))
        raise InvalidJoin("machine integer")

    def obj(self, a: T.Atom) -> C.CExpr:
        if isinstance(a, T.T) and a.rep in ("obj", "int"):
            return C.CName(_tv(a)) if a.n in self.views else _get(_tv(a))
        if isinstance(a, T.NoneConst):
            return _call("rt::None")
        if isinstance(a, T.ObjConst):
            return self.external("@k", a.value)
        if isinstance(a, T.IntConst):
            return _call("Obj::small", C.CInt(a.value))
        raise InvalidJoin("object")

    def transfer(self, a: T.Atom, split: bool) -> C.CExpr:
        if isinstance(a, T.T) and a.n not in self.views:
            owned = C.CName(_tv(a))
            return _call("std::move", owned) if split else _call("Ref::steal", C.CMethod(owned, "release"))
        if isinstance(a, T.NoneConst):
            return _call("rt::Owned::steal", self.obj(a)) if split else _call("rt::none_ref")
        return _call("rt::Owned::share" if split else "Ref::share", self.obj(a))

    def loop(self, r: T.RangeLoop) -> C.CBlock:
        local = self.local[r.var]
        counter = "ctr_" + local
        rng, stop = counter + "_range", counter + "_stop"
        load = self.global_read("range")
        prelude = self.sequence(r.prelude)
        tests: list[C.CExpr] = [C.CNot(_call("rt::is_range_type", _get(rng)))]
        bounds: list[C.CExpr] = []
        for a in (r.start, r.stop):
            if isinstance(a, T.IntConst):
                bounds.append(self.word(a))
            else:
                tests.append(C.CNot(C.CMethod(self.obj(a), "is_small")))
                bounds.append(C.CMethod(self.obj(a), "small_value"))
        hand = C.CAssign(self.f.slots[r.range_temp], _call("Ref::steal", C.CMethod(C.CName(rng), "release")))
        cond = C.CBin(">" if r.step < 0 else "<", C.CName(counter), C.CName(stop))
        steps: tuple[C.CStep | C.CExpr, ...] = (C.CStep(counter, r.step),)
        if self.inputs.looks:
            steps += (_call("BELLA_LOOK"),)
        turn = (C.CAssign("frame.line", C.CInt(r.line)), C.CIf(C.CNot(cond), (C.CBreak(),)),
                C.CAssign(local, _call("Ref::share", _call("Obj::small", C.CName(counter)))), *self.sequence(r.body))
        comment = (f"for {r.var} in range(...): {r.var} a machine int in {list(r.cert.bounds[r.var])} (certificate); "
                   "when range is not the builtin or a bound no immediate, the boxed loop")
        return C.CBlock((C.CComment(comment), C.CDecl(OWN, rng, load), *prelude,
                         C.CIf(_either(tests), (hand, C.CGoto(f"boxed_{r.deopt}"))), C.CRelease(rng),
                         C.CDecl(I64, stop, bounds[1], True), C.CFor(C.CDecl(I64, counter, bounds[0]), steps, turn)))

    def method(self, t: T.T, op: T.LoadMethod) -> Tree:
        self.methods[t.n] = op
        name, receiver = _tv(t), _tv(op.recv)
        attr = self.external("@s", op.name)
        slot = C.CName(receiver)
        site = _call("BELLA_SITE")
        prefix: Tree = () if t.n in self.declared else (C.CDecl(OWN, name),)
        if op.list_append:
            flag = "list_" + name
            fallback: Tree = ()
            if op.recv.n in self.append_views:
                held = "held_" + receiver
                prefix += (C.CDecl(OWN, held),)
                fallback = (C.CAssign(held, _call("rt::Owned::share", slot)),)
                slot = C.CName(held)
            load = C.CAssign(name, _call("rt::load_method_owned", slot, attr, site))
            return (C.CDecl("bool", flag, _call("rt::is_exact_list", self.obj(op.recv)), True),
                    *prefix, C.CIf(C.CNot(C.CName(flag)), (*fallback, load)))
        if not op.direct:
            lookup = _call("rt::load_method_owned", slot, attr, site)
            return (C.CAssign(name, lookup),) if not prefix else (C.CDecl(OWN, name, lookup),)
        found, cache = C.CName("fn_" + name), C.CName("site_" + name)
        dest = self.method_targets[t.n] = self.target(op)
        guard = _call("rt::method_at", _get(receiver), attr, cache, C.CAddr(dest.record))
        return (C.CDecl("rt::Site*", cache.id, site), C.CDecl("rt::PyFunction*", found.id, guard), *prefix,
                C.CIf(found, (C.CAssign(name, _call("rt::Owned::share", _call("Obj::of", found))),),
                      (C.CAssign(name, _call("rt::load_method_owned", slot, attr, cache)),)))

    def invocation(self, t: T.T, op: T.Call | T.CallMethod) -> Tree:
        method = isinstance(op, T.CallMethod)
        fn = op.method if isinstance(op, T.CallMethod) else op.func
        if not isinstance(fn, T.T) or fn.n in self.views:
            raise InvalidJoin("borrowed callable")
        name, callee = _tv(t), _tv(fn)
        prefix: Tree = () if t.n in self.declared else (C.CDecl(OWN, name),)
        # One list of handed positions determines the generic mask, direct shares
        # and the reverse order for calls retaining the arguments until return.
        moved = {i: _tv(a) for i, a in enumerate(op.args) if i in op.moved and isinstance(a, T.T) and a.n not in self.views}
        generic = moved.copy()
        for i, a in enumerate(op.args):
            if isinstance(a, T.T) and a.n in self.append_views:
                need(method and i == 0 and i in op.moved, "append receiver handover")
                generic[i] = "held_" + _tv(a)
        args = tuple(self.obj(a) for a in op.args)
        given = tuple(C.CMethod(C.CName(generic[i]), "release") if i in generic else x for i, x in enumerate(args))
        own = -1 in op.moved
        slow = C.CAssign(name, _call("rt::invoke_method_moving" if method else "rt::invoke_moving",
                          C.CMethod(C.CName(callee), "release" if own else "get"), C.CBraced(given),
                          C.CInt(sum(1 << i for i in generic)), *((C.CName("true"),) if own else ())))
        releases = tuple(C.CRelease(n) for n in reversed(moved.values()))
        direct = tuple(C.CMethod(C.CName(moved[i]) if i in moved else _call("rt::Owned::share", x), "release")
                       for i, x in enumerate(args))
        guard: C.CExpr
        hit: Tree
        if isinstance(op, T.CallMethod):
            lookup = self.methods[fn.n]
            if lookup.list_append:
                guard = C.CName("list_" + callee)
                hit = (C.CAssign(name, _call("rt::list_append_call", *args)), *releases)
            elif lookup.direct:
                guard = C.CName("fn_" + callee)
                hit = (C.CBlock((C.CDecl(OWN, "held_" + name, _call("std::move", C.CName(callee))),
                                 C.CAssign(name, _call(self.method_targets[fn.n].body or "", guard, *direct)))),)
            else:
                return (*prefix, slow)
        elif op.init:
            dest = self.target(op)
            guard = C.CName("init_" + name)
            prefix += (C.CDecl("rt::PyFunction*", guard.id, _call("rt::init_function", _get(callee), C.CAddr(dest.record))),)
            holders: list[C.CStmt] = []
            ctor = [_get(callee), guard, C.CName(dest.body or ""), *args]
            for i, owner in ({**({-1: callee} if own else {}), **moved}).items():
                label = f"hold_{name}_{'f' if i < 0 else i}"
                holders.append(C.CDecl(OWN, label, _call("std::move", C.CName(owner))))
                ctor[0 if i < 0 else i + 3] = _get(label)
            hit = (C.CBlock((*holders, C.CAssign(name, _call("rt::construct_direct", *ctor)))),)
        else:
            if op.direct:
                dest = self.target(op)
                guard = _call("rt::is_function_of", _get(callee), C.CAddr(dest.record))
                result = _call(dest.body or "", _call("rt::as_function", _get(callee)), *direct)
                releases = ()
            elif op.builtin == "str":
                guard, result = _call("rt::is_str_type", _get(callee)), _call("rt::str_call_1", *args)
            else:
                guard = _call("rt::is_builtin_call", _get(callee))
                result = _call("rt::call_builtin_with", _get(callee), C.CBraced(args))
            hit = (C.CAssign(name, result), *releases, *((C.CRelease(callee),) if own else ()))
        return (*prefix, C.CIf(guard, hit, (slow,)))

    def let(self, t: T.T, op: T.Op, tail: tuple[T.Stmt, ...]) -> Tree:
        n = _tv(t)
        into = t.n in self.declared
        value: C.CExpr
        match op:
            case T.LoadLocal(local, checked, rep, held):
                slot = self.local[local]
                # The only exception to L3's held bit. Require an unbroken
                # receiver/load/append stretch with no intervening publication.
                uses = [s for s in tail if any(x == t for x in nodes(s))]
                if (self.inputs.views and local not in self.hidden and not into and rep == "obj" and len(uses) == 2 and
                        isinstance(uses[0], T.Let) and isinstance(uses[0].op, T.LoadMethod) and uses[0].op.list_append and
                        isinstance(uses[1], T.Let) and isinstance(uses[1].op, T.CallMethod) and
                        uses[1].op.method == uses[0].t and uses[1].op.args[1] != t and
                        all(isinstance(s, T.Line) for s in tail[:tail.index(uses[0])]) and
                        all(isinstance(s, (T.Line, T.Let, T.Release, T.Declare)) for s in tail[:tail.index(uses[1])])):
                    self.append_views.add(t.n)
                if t.n in self.append_views or not (into or held or checked):
                    self.views.add(t.n)
                    test = C.CExprStmt(_call("rt::bound", C.CName(slot), C.CStr(local)))
                    return (*((test,) if checked else ()), C.CDecl("Obj", n, _get(slot), True))
                value = _call("rt::load_fast", C.CName(slot), C.CStr(local)) if checked else _call("rt::Owned::share", _get(slot))
            case T.LoadGlobal(g):
                value = self.global_read(g)
            case T.Arith(operator, a, b, inplace):
                value = _call("rt::add_fast" if operator == "+" else "rt::sub_fast", self.obj(a), self.obj(b),
                              *((C.CName("true"),) if inplace else ()))
            case T.Mod(a, divisor):
                return (C.CDecl(I64, n, _call("rt::py_mod", self.word(a), C.CInt(divisor)), True),)
            case T.Compare(operator, a, b):
                cmps = dict(zip("< <= == != > >=".split(), "Lt Le Eq Ne Gt Ge".split(), strict=True))
                test_op = _call("rt::int_compare", C.CName("rt::CmpOp::" + cmps[operator]), self.obj(a), self.obj(b))
                return (C.CDecl("bool", n, test_op, True),)
            case T.Box(a):
                value = _call("rt::Owned::steal", _call("Obj::small", self.word(a)))
            case T.Copy(a):
                value = _call("rt::Owned::share", self.obj(a))
            case T.AddInt(a, b):
                value = _call("rt::int_add_i64", self.obj(a), self.word(b))
            case T.GetAttr(obj, name):
                value = _call("rt::attr_at", self.obj(obj), self.external("@s", name), _call("BELLA_SITE"))
            case T.Call() | T.CallMethod():
                return self.invocation(t, op)
            case T.LoadMethod():
                return self.method(t, op)
        return (C.CAssign(n, value) if into else C.CDecl(OWN, n, value),)

    def returning(self, value: C.CExpr) -> Tree:
        return (*((wf.MARK,) if self.f.entry.marked else ()), C.CReturn(value))

    def sequence(self, body: tuple[T.Stmt, ...]) -> Tree:
        out: list[C.CStmt] = []
        for i, st in enumerate(body):
            match st:
                case T.EnterGuard(params):
                    cond = _either([C.CNot(_call("rt::is_exact_int", _get(self.local[p]))) for p in params])
                    comment = "int admits bool and subclasses: they take the boxed body (the author, 2026-11-03)"
                    out.extend((C.CComment(comment), C.CIf(cond, (C.CGoto("boxed_0"),))))
                case T.Line(line):
                    out.append(C.CAssign("frame.line", C.CInt(line)))
                case T.Declare(t):
                    self.declared.add(t.n)
                    out.append(C.CDecl(OWN, _tv(t)))
                case T.Let(t, op):
                    out.extend(self.let(t, op, body[i+1:]))
                case T.Release(t):
                    if t.n not in self.views:
                        out.append(C.CRelease(_tv(t)))
                case T.SetLocal(name, val):
                    out.append(C.CAssign(self.local[name], self.transfer(val, False)))
                case T.SetAttr(obj, name, val):
                    out.append(C.CExprStmt(_call("rt::set_attr_at", self.obj(obj), self.external("@s", name),
                                                 self.obj(val), _call("BELLA_SITE"))))
                case T.SetItem(obj, key, val):
                    out.append(C.CExprStmt(_call("rt::setitem", self.obj(obj), self.obj(key), self.obj(val))))
                case T.Return(val):
                    out.extend(self.returning(self.transfer(val, bool(self.f.entry.body))))
                case T.If(T.T() as test, left, right):
                    out.append(C.CIf(C.CName(_tv(test)), self.sequence(left), self.sequence(right)))
                case T.RangeLoop():
                    out.append(self.loop(st))
        return tuple(out)

    def match(self, actual: Tree, spec: Tree, path: Path = (), stack: tuple[str, ...] = ()) -> None:
        outer = len(stack)
        need(len(actual) == len(spec), f"L4 statement count at {path}")
        for i, (s, rule) in enumerate(zip(actual, spec, strict=True)):
            here = (*path, i)
            if not isinstance(s, (C.CBlock, C.CFor, C.CBreak, C.CRelease, C.CComment)):
                self.cleanup[here] = stack[::-1]
            match s, rule:
                case C.CComment(text), C.CComment():
                    need(s == rule, f"comment at {here}")
                    need("\n" not in text and "\r" not in text and not text.rstrip().endswith("\\"), "multiline comment")
                case C.CIf(), C.CIf():
                    need(s.cond == rule.cond, f"guard at {here}")
                    self.match(s.then, rule.then, (*here, "then"), stack)
                    self.match(s.orelse, rule.orelse, (*here, "orelse"), stack)
                case C.CFor(), C.CFor():
                    need((s.init, s.steps) == (rule.init, rule.steps), "counter and steps")
                    self.match(s.body, rule.body, (*here, "body"), stack)
                    self.cleanup[*here, "steps"] = stack[::-1]
                case C.CBlock(), C.CBlock():
                    self.match(s.body, rule.body, (*here, "body"), stack)
                case _:
                    if s != rule:
                        raise InvalidJoin(f"instruction at {here}: {s} vs {rule}")
            if isinstance(s, C.CDecl) and s.ctype == OWN:
                stack += (s.name,)
        self.cleanup[*path, "end"] = stack[outer:][::-1]

    def verify(self) -> None:
        src = self.f.source
        if isinstance(src, T.Region):
            comment = (f"loop region of {self.qualname} (phase 2): the loop at line {src.loop.line} typed, "
                       "the boxed loop below it when its guard does not hold")
            spec: Tree = (C.CComment(comment), self.loop(src.loop), C.CGoto(f"after_{src.start}"))
        else:
            body = self.sequence(src.body)
            if not src.body or not isinstance(src.body[-1], T.Return):
                body += self.returning(_call("rt::none_ref"))
            comment = (f"typed body of {self.qualname} (phase 2): what its guards prove, entered directly; "
                       "the boxed body below runs otherwise")
            spec = C.CComment(comment), C.CBlock(body)
        self.match(self.f.tree, spec)
        need(tuple(self.pool) == self.f.pool, "pool operands or discovery order")
        need(self.cleanup == self.f.cleanup, "owner scope exit")
        names = {*self.local.values(), *self.f.slots.values(), "frame", "M", "GLOBALS", *(k + n for k, n in self.pool)}
        calls = {e.body: len(e.params) + 1 for e in self.f.edges.values() if e.body}
        names.update(calls)
        names.update(e.record for e in self.f.edges.values())
        wf.check(self.f.tree, names, {b.label for b in self.f.boundaries if b.label}, calls, self.f.entry.marked)
