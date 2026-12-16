"""typed-bodies: L2 to L3 for the integer-loop slice and the methods row (phase 2; docs/typed-slice.md).

A function gets a typed body when every statement of its body is one the slice lowers and every machine-int claim is proved;
otherwise it has none and runs boxed, as before. What the slice lowers:

* a parameter mypy types `int` at every load: the typed body's entry guard asks that it be an exact int (`int` admits `bool`
  and subclasses, which take the boxed body: the author's decision of 2026-11-03);
* a store of an int literal, a load of a local the function only ever gives exact ints, `x += y` and `x + y` on exact ints,
  `x % c` by a nonzero literal, a return;
* `for v in range(a[, b[, c]])`: the global `range` must be the builtin and its arguments immediates when the loop starts,
  else the boxed body runs from the loop; the step a nonzero literal; no `else`, `break` or `continue`;
* a call of a global's value with positional arguments: entered directly when the global is one of the unit's functions with
  a typed body (C4; its guard asks, at each call, that the global still holds a function of that code), else the generic call;
* the methods row (Question 87, docs/typed-slice.md section 6): a local of any object (a parameter typed other than `int`, or a
  local some store gives something other than an exact int), held as a reference of its own; `o.name` read and
  `o.name = v` stored at a site of their own, a program's instance's field read or written inline at the place the site's
  first entry names, and anything else the generic operation at the same site; `o.m(args)` entered directly into the typed
  body of a method of one of the program's classes when the site finds that method's function on the object's class and
  nothing of the name on the object, else the generic method call; `C(args)` for such a class whose `__init__` has a typed
  body, made and initialised directly while the class's own call would enter that `__init__`, else the generic call.

Exactness is Bella's own: a literal is an exact int, so is what range yields and what int's operations give for exact ints, and
a guarded parameter (the author, 2026-11-03: "Bella's own flow analysis proving what stays exact inside"). mypy's types only say
which parameters to guard. A machine int is used where a certificate (validation/certificates.py) proves its value fits;
an UNKNOWN or REFUTED verdict leaves the function boxed.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field

from pipeline.l2 import grammar as G
from pipeline.l3 import grammar as T
from pipeline.passes.spec import Discharge, Level, Obligation, PassSpec, register
from validation.certificates import Expr, Lit, Mod, RangeCertificate, Var, check_intervals

SMALL_MIN, SMALL_MAX = -(1 << 62), (1 << 62) - 1   # Obj's tagged immediate (runtime/include/bella/object.hpp)


class _NotTyped(Exception):
    """The body has a statement the slice does not lower: it stays boxed."""


class _ObjLocal(Exception):
    """A local found given something other than an exact int: the body is lowered again with it an object's local."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def proved(cert: RangeCertificate) -> bool:
    """The interval checker, then Z3 where it is installed and the intervals could not decide; only PROVED counts."""
    verdict = check_intervals(cert)
    if verdict.proved or verdict.refuted:
        return verdict.proved
    try:
        from validation.certificates import check_z3  # noqa: PLC0415
        return check_z3(cert).proved
    except ImportError:
        return False


@dataclass
class _Scope:
    assigned: frozenset[str]                                  # locals bound on every path to here
    counters: dict[str, tuple[int, int]] = field(default_factory=dict)   # a loop variable's bounds, in its loop's body
    temps: dict[int, T.Atom] = field(default_factory=dict)    # an L2 temporary's value in L3
    exprs: dict[int, Expr] = field(default_factory=dict)      # an i64 temporary's value as a certificate's expression
    origins: dict[int, str] = field(default_factory=dict)     # a temporary that holds a global's value: the global's name

    def branch(self) -> _Scope:
        return _Scope(self.assigned, dict(self.counters), dict(self.temps), dict(self.exprs), dict(self.origins))


def _method_call_args(body: tuple[G.Stmt, ...]) -> tuple[dict[int, int], dict[int, int]]:
    """For each method load of a body (L2's GetAttr.method), how many arguments the call of what it loaded gives, the receiver
    among them (-1 for a call with keywords); and each method load's object's temporary, with the load's. Code objects
    inside are not entered: their temporaries are their own."""
    out: dict[int, int] = {}
    owners: dict[int, int] = {}

    def walk(x: object) -> None:
        if isinstance(x, G.Code):
            return
        if isinstance(x, G.Call) and x.method and isinstance(x.func, G.Temp):
            out[x.func.n] = -1 if x.kw else len(x.args)
        if isinstance(x, G.Let) and isinstance(x.op, G.GetAttr) and x.op.method and isinstance(x.op.obj, G.Temp):
            owners[x.op.obj.n] = x.t.n
        if isinstance(x, tuple):
            for y in x:
                walk(y)
        elif dataclasses.is_dataclass(x) and not isinstance(x, type):
            for f in dataclasses.fields(x):
                walk(getattr(x, f.name))
    walk(body)
    return out, owners


class _Lower:
    def __init__(self, code: G.Code, int_params: tuple[str, ...], direct: Mapping[str, int],
                 methods: Mapping[tuple[str, str], int] | None = None, inits: Mapping[str, int] | None = None) -> None:
        self.code = code
        self.int_params = int_params
        self.direct = direct                     # the unit's functions a call may enter directly, by global name: their arity
        # the unit's classes' methods a method call may enter directly, by the receiver's type and the name: their arity (self
        # included); and the unit's classes whose call may enter __init__'s body directly, by global name: its arity (self too)
        self.methods = methods or {}
        self.inits = inits or {}
        # each method load's call: its arguments, the receiver among them; and each method load's object's temporary, whose
        # Let declares the load's temporary first (RL-1208)
        self.method_args, self.method_owners = _method_call_args(code.body)
        self.direct_calls = 0
        self.resumes: set[int] = set()
        self.handed: set[int] = set()            # the boxed body's temporaries a guard gives a value (a range loop's range)
        self.certificates: list[RangeCertificate] = []

    def certified(self, cert: RangeCertificate) -> RangeCertificate:
        if not proved(cert):
            raise _NotTyped(f"unproved: {cert}")
        self.certificates.append(cert)
        return cert

    # ---- atoms ----

    def atom(self, a: G.Atom, scope: _Scope) -> T.Atom:
        if isinstance(a, G.Const):
            if type(a.value) is int and SMALL_MIN <= a.value <= SMALL_MAX:
                return T.IntConst(a.value)
            if a.value is None:
                return T.NoneConst()
            if type(a.value) is str:
                return T.ObjConst(a.value)
            raise _NotTyped(f"constant {a.value!r}")
        if a.n not in scope.temps:
            raise _NotTyped(f"t{a.n} has no typed value")
        return scope.temps[a.n]

    def rep(self, a: T.Atom) -> str:
        if isinstance(a, T.Counter):
            return "i64"
        if isinstance(a, (T.NoneConst, T.ObjConst)):
            return "obj"
        return a.rep if isinstance(a, T.T) else "int"

    def expr_of(self, a: T.Atom, scope: _Scope) -> tuple[Expr, dict[str, tuple[int, int]]]:
        """A machine int's value as a certificate's expression over the loop counters, and their bounds."""
        if isinstance(a, T.Counter):
            return Var(a.var), {a.var: scope.counters[a.var]}
        if isinstance(a, T.T) and a.n in scope.exprs:
            e = scope.exprs[a.n]
            return e, {name: scope.counters[name] for name in _vars(e)}
        if isinstance(a, T.IntConst):
            return Lit(a.value), {}
        raise _NotTyped("no machine value")

    # ---- statements ----

    def block(self, body: tuple[G.Stmt, ...], scope: _Scope, top: bool) -> list[T.Stmt]:
        out: list[T.Stmt] = []
        i = 0
        while i < len(body):
            s = body[i]
            if top and isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.ref.kind == "global" and s.op.ref.id == "range":
                loop, i = self.range_loop(body, i, scope)
                out.append(loop)
                continue
            out.extend(self.stmt(s, scope))
            i += 1
        return out

    def stmt(self, s: G.Stmt, scope: _Scope) -> list[T.Stmt]:
        out = self.stmt_of(s, scope)
        if isinstance(s, G.Let) and s.t.n in self.method_owners:
            # the method load's temporary declared before its object's: C++ destroys the later declared first, so unwinding
            # lets go of the object first, as CPython's method form does (RL-1208); the load assigns it (`into`)
            out.insert(0, T.Declare(T.T(self.method_owners[s.t.n], "meth")))
        return out

    def stmt_of(self, s: G.Stmt, scope: _Scope) -> list[T.Stmt]:
        match s:
            case G.Line(n):
                return [T.Line(n)]
            case G.Release(t):
                v = scope.temps.get(t.n)          # an owned value goes where L2 lets it go (a finaliser could see an object's)
                return [T.Release(v)] if isinstance(v, T.T) and v.rep in ("int", "obj", "meth") else []
            case G.Let(t, G.Load(ref)) if ref.kind == "global":
                typed = T.T(t.n, "obj")
                scope.temps[t.n] = typed
                scope.origins[t.n] = ref.id
                return [T.Let(typed, T.LoadGlobal(ref.id))]
            case G.Let(t, G.Compare(op, a, b)) if op in ("<", "<=", "==", "!=", ">", ">="):
                out: list[T.Stmt] = []
                x, y = self.atom(a, scope), self.atom(b, scope)
                if self.rep(x) not in ("int", "i64") or self.rep(y) not in ("int", "i64"):
                    raise _NotTyped("a comparison of no exact ints")
                x = self.boxed(x, scope, out) if self.rep(x) == "i64" else x
                y = self.boxed(y, scope, out) if self.rep(y) == "i64" else y
                typed = T.T(t.n, "bool")
                scope.temps[t.n] = typed
                return [*out, T.Let(typed, T.Compare(op, x, y))]
            case G.Let(t, G.Truth(a)):
                v = self.atom(a, scope)
                if self.rep(v) != "bool":
                    raise _NotTyped("a truth test of no bool")
                scope.temps[t.n] = v               # TO_BOOL of a bool is the bool
                return []
            case G.Let(t, G.Copy(a)):
                v = self.atom(a, scope)
                if self.rep(v) not in ("int", "obj"):
                    raise _NotTyped("a copy of a machine value")
                typed = T.T(t.n, self.rep(v))
                scope.temps[t.n] = typed
                return [T.Let(typed, T.Copy(v))]
            case G.Let(t, G.Call(func, args, kw, moved, True)) if not kw:
                return self.call_method(t, func, args, moved, scope)
            case G.Let(t, G.Call(func, args, kw, moved)) if not kw:
                return self.call(t, func, args, moved, scope)
            case G.Let(t, G.GetAttr(obj, name, _, False)):
                o = self.atom(obj, scope)
                pre: list[T.Stmt] = []
                if self.rep(o) == "i64":
                    o = self.boxed(o, scope, pre)
                elif self.rep(o) not in ("int", "obj"):
                    raise _NotTyped("an attribute of no object")
                typed = T.T(t.n, "obj")
                scope.temps[t.n] = typed
                return [*pre, T.Let(typed, T.GetAttr(o, name))]
            case G.Let(t, G.GetAttr(obj, name, _, True)):
                o = self.atom(obj, scope)
                if not (isinstance(o, T.T) and o.rep == "obj"):
                    raise _NotTyped("a method load of no object a temporary holds")
                key = (obj.type, name) if isinstance(obj, G.Temp) else None
                # direct only for a call that gives as many arguments as the method has parameters: one that leaves a default
                # out, or gives keywords, is the generic call of what the load found, which binds them (RL-1204)
                direct = key if key is not None and key in self.methods and self.methods[key] == self.method_args.get(t.n) else None
                self.direct_calls += direct is not None
                # `o.append(x)` with one argument: an exact list's append, made directly (CALL_LIST_APPEND; in a region, Question
                # 89's 1 B, and in a typed body, Question 90's 1 B)
                appended = direct is None and name == "append" and self.method_args.get(t.n) == 2
                typed = T.T(t.n, "meth")
                scope.temps[t.n] = typed
                return [T.Let(typed, T.LoadMethod(o, name, direct, appended))]
            case G.Do(G.SetAttr(obj, name, value)):
                o, v = self.atom(obj, scope), self.atom(value, scope)
                pre = []
                if self.rep(o) == "i64":
                    o = self.boxed(o, scope, pre)
                if self.rep(v) == "i64":
                    v = self.boxed(v, scope, pre)
                if self.rep(o) not in ("int", "obj") or self.rep(v) not in ("int", "obj"):
                    raise _NotTyped("an attribute store of no object")
                return [*pre, T.SetAttr(o, name, v)]
            case G.Do(G.SetItem(obj, key, value)):
                o, k, v = self.atom(obj, scope), self.atom(key, scope), self.atom(value, scope)
                pre = []
                o, k, v = (self.boxed(x, scope, pre) if self.rep(x) == "i64" else x for x in (o, k, v))
                if any(self.rep(x) not in ("int", "obj") for x in (o, k, v)):
                    raise _NotTyped("a subscript store of no object")
                return [*pre, T.SetItem(o, k, v)]
            case G.If(test, body, orelse):
                return self.if_(test, body, orelse, scope)
            case G.Let(t, G.Load(ref)) if ref.kind == "local":
                if ref.id in scope.counters:       # the loop's variable in its body: the counter's machine value
                    scope.temps[t.n] = T.Counter(ref.id)
                    return []
                if ref.id in self.obj_locals:      # a new reference to whatever it holds, as L2's load
                    typed = T.T(t.n, "obj")
                    scope.temps[t.n] = typed
                    return [T.Let(typed, T.LoadLocal(ref.id, checked=ref.id not in scope.assigned, rep="obj"))]
                if ref.id not in self.int_locals:
                    raise _NotTyped(f"local {ref.id} is no exact int")
                typed = T.T(t.n, "int")
                scope.temps[t.n] = typed
                return [T.Let(typed, T.LoadLocal(ref.id, checked=ref.id not in scope.assigned))]
            case G.Let(t, G.Binary(op, a, b)):
                return self.arith(t, op, self.atom(a, scope), self.atom(b, scope), scope)
            case G.Let(t, G.InPlace(op, a, b)):    # an exact int has no __iadd__: += is +; another object's is its own
                return self.arith(t, op, self.atom(a, scope), self.atom(b, scope), scope, inplace=True)
            case G.Store(ref, value) if ref.kind == "local":
                if ref.id in scope.counters:
                    raise _NotTyped("the loop's variable is stored in its body")
                v = self.atom(value, scope)
                pre = []
                if self.rep(v) == "i64":
                    v = self.boxed(v, scope, pre)
                if ref.id in self.obj_locals:
                    if self.rep(v) not in ("int", "obj"):
                        raise _NotTyped(f"{ref.id} given a machine value")
                elif self.rep(v) != "int":
                    raise _ObjLocal(ref.id)         # not an exact int's local: lowered again, an object's
                scope.assigned = scope.assigned | {ref.id}
                return [*pre, T.SetLocal(ref.id, v)]
            case G.Return(value):
                v = self.atom(value, scope)
                out = []
                if self.rep(v) == "i64":
                    v = self.boxed(v, scope, out)
                elif self.rep(v) == "bool":
                    raise _NotTyped("a bool returned")
                return [*out, T.Return(v)]
        raise _NotTyped(type(s).__name__)

    def call(self, t: G.Temp, func: G.Atom, args: tuple[G.Atom, ...], moved: tuple[int, ...], scope: _Scope) -> list[T.Stmt]:
        """A call of a global's value with positional arguments: direct when the global is one of the unit's functions with a
        typed body and as many parameters as arguments (the guard asks, at each call, that it still is)."""
        f = self.atom(func, scope)
        if not (isinstance(func, G.Temp) and isinstance(f, T.T) and f.rep == "obj" and func.n in scope.origins):
            raise _NotTyped("a call of no global")
        out: list[T.Stmt] = []
        values = []
        for a in args:                               # a starred call is L2's CallEx, never here
            v = self.atom(a, scope)
            if self.rep(v) == "i64":
                v = self.boxed(v, scope, out)
            elif self.rep(v) == "bool":
                raise _NotTyped("a bool argument")
            values.append(v)
        name = scope.origins[func.n]
        direct = name if self.direct.get(name) == len(values) else None
        init = name if direct is None and self.inits.get(name) == len(values) + 1 else None
        self.direct_calls += direct is not None or init is not None
        # str of one argument and any built-in made directly where the value is one (CPython's specialised calls: in a region,
        # the author's B on Question 89, and in a typed body, the author's B on Question 90); not a gain that makes a body typed
        builtin = None
        if direct is None and init is None:
            builtin = "str" if name == "str" and len(values) == 1 else "builtin"
        typed = T.T(t.n, "obj")
        scope.temps[t.n] = typed
        return [*out, T.Let(typed, T.Call(f, tuple(values), direct, moved, init, builtin))]

    def call_method(self, t: G.Temp, func: G.Atom, args: tuple[G.Atom, ...], moved: tuple[int, ...], scope: _Scope) -> list[T.Stmt]:
        """The call after a method load, its first argument the receiver: direct when the load's method is one of the unit's
        classes' (its guard asked at the load) and the arguments are as many as its parameters."""
        m = self.atom(func, scope)
        if not (isinstance(m, T.T) and m.rep == "meth"):
            raise _NotTyped("a method call of no method load")
        out: list[T.Stmt] = []
        values = []
        for a in args:
            v = self.atom(a, scope)
            if self.rep(v) == "i64":
                v = self.boxed(v, scope, out)
            elif self.rep(v) not in ("int", "obj"):
                raise _NotTyped("an argument of no object")
            values.append(v)
        typed = T.T(t.n, "obj")
        scope.temps[t.n] = typed
        return [*out, T.Let(typed, T.CallMethod(m, tuple(values), moved))]

    def if_(self, test: G.Temp, body: tuple[G.Stmt, ...], orelse: tuple[G.Stmt, ...], scope: _Scope) -> list[T.Stmt]:
        cond = self.atom(test, scope)
        if self.rep(cond) != "bool":
            raise _NotTyped("an if on no bool")
        then_scope, else_scope = scope.branch(), scope.branch()
        then = self.block(body, then_scope, top=False)
        other = self.block(orelse, else_scope, top=False)

        def defined(stmts: tuple[G.Stmt, ...]) -> set[int]:
            return {s.t.n for s in stmts if isinstance(s, G.Let)}
        both = (defined(body) & defined(orelse)) - set(scope.temps)
        declared: list[T.Stmt] = []
        for n in sorted(both):                     # a value both branches give (into): made before the if, owned
            a, b = then_scope.temps.get(n), else_scope.temps.get(n)
            reps = {self.rep(a), self.rep(b)} if a is not None and b is not None else set()
            if not reps or not reps <= {"int", "obj"}:
                raise _NotTyped("a value the branches give as machine values")
            joined = T.T(n, "int" if reps == {"int"} else "obj")
            if n in self.method_owners:
                # a method call's object both branches give (`(a if c else b).m()`): its method's temporary is declared
                # before it here, not in each branch, so the load after the if assigns it and unwinding lets go of the
                # object first (RL-1208; review A60)
                meth = T.Declare(T.T(self.method_owners[n], "meth"))
                then = [x for x in then if x != meth]
                other = [x for x in other if x != meth]
                declared.append(meth)
            declared.append(T.Declare(joined))
            scope.temps[n] = joined
        scope.assigned = then_scope.assigned & else_scope.assigned
        return [*declared, T.If(cond, tuple(then), tuple(other))]

    def boxed(self, v: T.Atom, scope: _Scope, out: list[T.Stmt]) -> T.Atom:
        e, bounds = self.expr_of(v, scope)
        self.certified(RangeCertificate(e, bounds, 63))
        self.box_n -= 1
        t = T.T(self.box_n, "int")
        out.append(T.Let(t, T.Box(v)))
        return t

    box_n = 0                                     # the boxes' own temporaries: negative numbers, none of L2's

    def arith(self, t: G.Temp, op: str, a: T.Atom, b: T.Atom, scope: _Scope, inplace: bool = False) -> list[T.Stmt]:
        if op == "%" and self.rep(a) == "i64" and isinstance(b, T.IntConst) and b.value != 0:
            e, bounds = self.expr_of(a, scope)
            value = Mod(e, Lit(b.value))
            cert = self.certified(RangeCertificate(value, bounds, 63))
            typed = T.T(t.n, "i64")
            scope.temps[t.n] = typed
            scope.exprs[t.n] = value
            return [T.Let(typed, T.Mod(a, b.value, cert))]
        if op == "+":
            # exact ints: int.__add__, whose order of operands does not change what it gives
            if self.rep(a) == "int" and self.rep(b) == "i64" and not isinstance(a, T.IntConst):
                typed = T.T(t.n, "int")
                scope.temps[t.n] = typed
                return [T.Let(typed, T.AddInt(a, b))]
            if self.rep(a) == "i64" and self.rep(b) == "int" and not isinstance(b, T.IntConst):
                typed = T.T(t.n, "int")
                scope.temps[t.n] = typed
                return [T.Let(typed, T.AddInt(b, a))]
        if op in ("+", "-") and {self.rep(a), self.rep(b)} <= {"int", "obj", "i64"} and not (isinstance(a, T.IntConst) and isinstance(b, T.IntConst)):
            out: list[T.Stmt] = []
            a = self.boxed(a, scope, out) if self.rep(a) == "i64" else a
            b = self.boxed(b, scope, out) if self.rep(b) == "i64" else b
            # exact ints give an exact int; anything else the protocol's own result, whatever it is
            typed = T.T(t.n, "int" if self.rep(a) == "int" and self.rep(b) == "int" else "obj")
            scope.temps[t.n] = typed
            return [*out, T.Let(typed, T.Arith(op, a, b, inplace))]
        raise _NotTyped(f"{op} on {self.rep(a)}, {self.rep(b)}")

    def range_loop(self, body: tuple[G.Stmt, ...], i: int, scope: _Scope) -> tuple[T.RangeLoop, int]:
        """`t = range; [arguments' loads]; t' = call(t, args); it = iter(t'); release t'; loop holding it: ...`"""
        load = body[i]
        assert isinstance(load, G.Let) and isinstance(load.op, G.Load)
        range_name = load.op.ref.id

        def argument_load(s: G.Stmt) -> bool:
            return isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.ref.kind == "local"
        j = i + 1
        while j < len(body) and argument_load(body[j]):
            j += 1
        try:
            call, it, release, loop = body[j], body[j + 1], body[j + 2], body[j + 3]
        except IndexError:
            raise _NotTyped("no range loop") from None
        if not (isinstance(call, G.Let) and isinstance(call.op, G.Call) and call.op.func == load.t and not call.op.kw
                and 1 <= len(call.op.args) <= 3 and isinstance(it, G.Let) and isinstance(it.op, G.Iter) and it.op.obj == call.t
                and isinstance(release, G.Release) and release.t == call.t and isinstance(loop, G.Loop) and not loop.orelse
                and loop.holds == (it.t,)):
            raise _NotTyped("no range loop")
        loads: list[T.Stmt] = []
        for k in range(i + 1, j):
            loads.extend(self.stmt(body[k], scope))
        args = [self.atom(a, scope) for a in call.op.args]
        # an exact int's atom; in a region any object a temporary holds, whose guard asks for an immediate (an exact int)
        if any(self.rep(a) != "int" and not (self.region and isinstance(a, T.T) and a.rep == "obj") for a in args):
            raise _NotTyped("a range argument is no exact int")
        start, stop = (T.IntConst(0), args[0]) if len(args) == 1 else (args[0], args[1])
        step = 1
        if len(args) == 3:
            if not (isinstance(args[2], T.IntConst) and args[2].value != 0):
                raise _NotTyped("a range step that is no nonzero literal")
            step = args[2].value
        # loop: line; v = for_next(it); if is_end(v): end loop, else: store local var, v; the body
        head = loop.body
        if not (len(head) == 3 and isinstance(head[0], G.Line) and isinstance(head[1], G.Let) and isinstance(head[1].op, G.ForNext)
                and head[1].op.it == it.t and isinstance(head[2], G.IfEnd) and head[2].t == head[1].t
                and head[2].body == (G.EndLoop(),) and head[2].orelse and isinstance(head[2].orelse[0], G.Store)
                and head[2].orelse[0].ref.kind == "local" and head[2].orelse[0].value == head[1].t):
            raise _NotTyped("no range loop's head")
        var = head[2].orelse[0].ref.id
        if var in self.int_params or any(_stores(s, var) for s in head[2].orelse[1:]):
            raise _NotTyped("the loop's variable is stored elsewhere")
        # each bound a literal or any immediate (its guard): the counter's values lie between them, the stop excluded
        first = (start.value, start.value) if isinstance(start, T.IntConst) else (SMALL_MIN, SMALL_MAX)
        last = (stop.value, stop.value) if isinstance(stop, T.IntConst) else (SMALL_MIN, SMALL_MAX)
        bounds = (first[0], last[1] - 1) if step > 0 else (last[0] + 1, first[1])
        if bounds[0] > bounds[1]:
            raise _NotTyped("a range with no values")      # the boxed loop says it (and nothing to gain)
        # the variable is stored each turn (a tagged immediate) and the counter steps past the last value without overflow
        cert = self.certified(RangeCertificate(Var(var), {var: bounds}, 63))
        self.certified(RangeCertificate(_add(Var(var), step), {var: bounds}, 64))
        inner = _Scope(scope.assigned | {var}, {**scope.counters, var: bounds}, dict(scope.temps), dict(scope.exprs))
        rest = self.block(head[2].orelse[1:], inner, top=False)
        self.resumes.add(i + 1)                   # after the load: the boxed loop takes the value the typed one loaded
        self.handed.add(load.t.n)
        return T.RangeLoop(var, range_name, tuple(loads), start, stop, step, tuple(rest), i + 1, cert, head[0].n, load.t.n), j + 4

    int_locals: frozenset[str] = frozenset()
    obj_locals: frozenset[str] = frozenset()       # the locals that hold any object (a typed body keeps their references)
    region = False                                 # a loop region's (loop_regions): a range argument may be any object


def _add(e: Expr, step: int) -> Expr:
    from validation.certificates import Add  # noqa: PLC0415
    return Add(e, Lit(step))


def _vars(e: Expr) -> set[str]:
    if isinstance(e, Var):
        return {e.name}
    out: set[str] = set()
    for child in (getattr(e, "left", None), getattr(e, "right", None), getattr(e, "operand", None)):
        if child is not None:
            out |= _vars(child)
    return out


def _stores(s: object, name: str) -> bool:
    """Whether an L2 statement (or anything in it) stores or deletes `name`."""
    if isinstance(s, (G.Store, G.Delete)) and s.ref.id == name:
        return True
    if isinstance(s, tuple):
        return any(_stores(x, name) for x in s)
    if hasattr(s, "__dataclass_fields__") and not isinstance(s, G.Code):
        return any(_stores(getattr(s, f), name) for f in s.__dataclass_fields__)
    return False


def _uses(x: object, n: int) -> bool:
    """Whether an L3 statement (or anything in it) names the temporary n."""
    if isinstance(x, T.T):
        return x.n == n
    if isinstance(x, tuple):
        return any(_uses(y, n) for y in x)
    if hasattr(x, "__dataclass_fields__") and not isinstance(x, RangeCertificate):
        return any(_uses(getattr(x, f), n) for f in x.__dataclass_fields__)
    return False


def _sets(x: object, name: str) -> bool:
    """Whether an L3 statement (or anything in it) stores the frame local `name`: a SetLocal, or a range loop of that variable."""
    if isinstance(x, T.SetLocal):
        return x.name == name
    if isinstance(x, T.RangeLoop) and x.var == name:
        return True
    if isinstance(x, tuple):
        return any(_sets(y, name) for y in x)
    if hasattr(x, "__dataclass_fields__") and not isinstance(x, RangeCertificate):
        return any(_sets(getattr(x, f), name) for f in x.__dataclass_fields__)
    return False


def _handed(x: object, n: int) -> bool:
    """Whether an L3 statement (or anything in it) gives the temporary n where L4 needs a count of its own: a method load's
    receiver (rt::load_method_owned may empty it) or a call's callable (handed on or released by the call)."""
    if isinstance(x, T.LoadMethod):
        return x.recv.n == n
    if isinstance(x, T.Call) and isinstance(x.func, T.T) and x.func.n == n:
        return True
    if isinstance(x, tuple):
        return any(_handed(y, n) for y in x)
    if hasattr(x, "__dataclass_fields__") and not isinstance(x, RangeCertificate):
        return any(_handed(getattr(x, f), n) for f in x.__dataclass_fields__)
    return False


def _held_loads(body: tuple[T.Stmt, ...], after: tuple[T.Stmt, ...] = ()) -> tuple[T.Stmt, ...]:
    """Which loads of a frame local take a count of their own; L4 makes the others views (an `Obj` the local's own reference
    keeps, as CPython 3.15's LOAD_FAST_BORROW: the methods row, 2026-12-16; the local outlives the view, so no object dies at
    another moment). A load is held when its temporary is a method load's receiver or a call's callable (`_handed`), and when
    the local is stored before the temporary's last use (RL-1235: in `x + (x := 7)` the walrus's store lets go of what a view
    names before `+` reads it). The span runs from the load to the statement of its block that holds the temporary's last use,
    that statement whole and searched to any depth (an if's arms, a loop's later turns). `after`: what follows the block and may
    still use its temporaries (a range loop's bounds, read after its prelude and before its first turn)."""
    out = list(body)
    rest = (*out, *after)
    for i, s in enumerate(out):
        if isinstance(s, T.Let) and isinstance(s.op, T.LoadLocal) and not s.op.checked and not s.op.held:
            last = max((j for j in range(i + 1, len(rest)) if _uses(rest[j], s.t.n)), default=None)
            if last is not None and (any(_sets(rest[j], s.op.name) for j in range(i + 1, last + 1))
                                     or any(_handed(rest[j], s.t.n) for j in range(i + 1, last + 1))):
                out[i] = T.Let(s.t, dataclasses.replace(s.op, held=True))
    for i, s in enumerate(out):
        if isinstance(s, T.If):
            out[i] = dataclasses.replace(s, then=_held_loads(s.then), orelse=_held_loads(s.orelse))
        elif isinstance(s, T.RangeLoop):
            bounds = dataclasses.replace(s, prelude=(), body=())        # the bounds, read once before the first turn
            out[i] = dataclasses.replace(s, prelude=_held_loads(s.prelude, (bounds,)), body=_held_loads(s.body))
    return tuple(out)


def _deleted(s: object) -> set[str]:
    """The locals an L2 statement (or anything in it) deletes, a handler's name at its end included: L2 keeps that name in
    the handler (`G.Handler.name`), and the emitter writes its `e = None; del e` (review A60)."""
    if isinstance(s, G.Delete) and s.ref.kind == "local":
        return {s.ref.id}
    out: set[str] = set()
    if isinstance(s, G.Handler) and s.name is not None and s.name.kind == "local":
        out.add(s.name.id)
    if isinstance(s, tuple):
        for x in s:
            out |= _deleted(x)
    elif hasattr(s, "__dataclass_fields__") and not isinstance(s, G.Code):
        for f in s.__dataclass_fields__:
            out |= _deleted(getattr(s, f))
    return out


def _bound_at(code: G.Code, i: int) -> frozenset[str]:
    """The locals bound on every path to the body's statement i, whose loads need no check: the parameters and what the top
    level stores before it, less any local the function deletes anywhere."""
    bound = {p.name for p in code.params}
    for s in code.body[:i]:
        if isinstance(s, G.Store) and s.ref.kind == "local":
            bound.add(s.ref.id)
    return frozenset(bound - _deleted(code.body))


def _int_params(code: G.Code) -> tuple[str, ...]:
    """The parameters mypy types int at every load (guarded at entry); the others are locals of any object."""
    loads: dict[str, set[str]] = {}

    def walk(x: object) -> None:
        if isinstance(x, G.Load) and x.ref.kind == "local":
            loads.setdefault(x.ref.id, set()).add(x.ref.type)
        if isinstance(x, tuple):
            for y in x:
                walk(y)
        elif hasattr(x, "__dataclass_fields__") and not isinstance(x, G.Code):
            for f in x.__dataclass_fields__:
                walk(getattr(x, f))
    walk(code.body)
    params = [p.name for p in code.params]
    return tuple(p for p in params if p in loads and loads[p] == {"int"})


@register(PassSpec(
    name="typed-bodies", source=Level.L2, target=Level.L3,
    obligations=(
        Obligation("wf", "a typed body uses only L3's representations; every i64 value is under a PROVED certificate; every "
                         "guard resumes at a statement of the boxed body; a frame local's load that L4 makes a view holds a "
                         "count of its own when the local is stored before the temporary's last use (RL-1235, _held_loads)"),
        Obligation("semantics", "the compiled program with typed bodies == CPython: pipeline/tests/test_typed_slice.py (the "
                                "exactness rows: overflow into big ints, bool and int subclasses, range shadowed, a negative "
                                "step, a traceback and a signal inside the loop; C4's direct calls: bool, an int subclass, big "
                                "ints, the name rebound inside the recursion, mutual recursion, the recursion limit, a "
                                "traceback through direct calls), pipeline/tests/test_typed_methods.py and C-3-108 (the methods "
                                "row: ints past 63 bits, an int subclass, a subclass's own method, the method replaced in the "
                                "middle of a loop, an attribute named as the method on one instance, an attribute deleted, "
                                "`__dict__` written to, a property over an attribute, `__init__` returning something, "
                                "`__slots__`, recursion through direct method calls, D-45 and D-46), C-3-111 and C-3-112 (CPython's "
                                "specialised calls in a typed body: str shadowed in the globals and str, hex and len replaced in "
                                "builtins, before the call and from inside the body; a list subclass's append, one replaced in "
                                "the loop, another object's; arguments that raise and that die at the call), the compiled "
                                "corpus, the six targets"),
        Obligation("fact_sound", "exactness from literals, range and int's own operations under the guards; machine ints only "
                                 "under certificates validation/certificates.py proves at each build (rung 2's checker, used); "
                                 "a call direct only while its guard finds a function of the callee's code in the global; an "
                                 "attribute read or store inline only for a program's instance whose class has the site's "
                                 "first entry's version, at the entry's place; a method call direct only while that entry finds "
                                 "a function of the method's code on the class, nothing of the name on the object and no "
                                 "`__getattr__`; a class call direct only while the class's call would enter an `__init__` of "
                                 "that code (rt::init_function); a call made as CPython's specialised form (CALL_STR_1, "
                                 "CALL_BUILTIN_O and its kin, CALL_LIST_APPEND; Question 90's 1 B) only while its guard holds "
                                 "at that call, the generic call otherwise. A check build (BELLA_CHECK_SITE_HITS, "
                                 "BELLA_CHECK_INIT_ENTRY) makes the generic plan at every inline hit and stops on a difference. "
                                 "A frame local's load a view with no count of its own (CPython 3.15's LOAD_FAST_BORROW) only where "
                                 "the local outlives it: not checked, not an if's join, not stored before the temporary's last use "
                                 "(RL-1235), not a method load's receiver or a call's callable (_held_loads); nothing else writes a "
                                 "frame's locals (E-02), so no object dies at another moment; counts are E-05's, the collector's "
                                 "moments D-04's"),
        Obligation("terminates", "one walk of the body, and one of each block for the held loads"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("conformance/cases/C-6-32", "conformance/cases/C-3-108", "conformance/cases/C-3-111", "conformance/cases/C-3-112",
              "conformance/cases/C-9-16", "pipeline/tests/test_typed_slice.py",
              "pipeline/tests/test_typed_methods.py", "pipeline/tests/test_review_2026_12_16_a62.py",
              "validation/tests/test_certificates.py", "make compiled-corpus", "make targets-compiled"),
))
def typed_bodies_pass(code: G.Code) -> T.TypedBody | None:
    """The pass as the registry runs it: one code object, no direct functions."""
    return typed_body(code)


def typed_body(code: G.Code, direct: Mapping[str, int] | None = None, methods: Mapping[tuple[str, str], int] | None = None,
               inits: Mapping[str, int] | None = None, entry: bool = False) -> T.TypedBody | None:
    """The code object's typed body, or None (it stays boxed). `direct`: the unit's functions a call may enter directly (the
    emitter's: each with a typed body of its own, by its global name, with its number of parameters); `methods` and `inits`:
    the unit's classes' methods and `__init__`s a call may enter directly (the methods row, Question 87); `entry`: the code is
    one of those a call enters directly, so it has a typed body whenever its statements lower, loop or no loop."""
    if code.kind != "function" or code.cellvars or code.freevars or dict(code.meta).get("inlined", False):
        return None
    int_params = _int_params(code)
    # a local is an exact int if every store to it is one: assumed for every local but a parameter typed otherwise, and
    # refuted by the first store that is not, after which the body is lowered again with it a local of any object
    obj_locals = {p.name for p in code.params} - set(int_params)
    while True:
        low = _Lower(code, int_params, direct or {}, methods, inits)
        low.int_locals = frozenset(code.varnames) - obj_locals
        low.obj_locals = frozenset(obj_locals)
        try:
            body = low.block(code.body, _Scope(frozenset(p.name for p in code.params)), top=True)
        except _ObjLocal as again:
            obj_locals.add(again.name)
            continue
        except _NotTyped:
            return None
        break
    if not any(isinstance(s, T.RangeLoop) for s in body) and not low.direct_calls and not entry:
        return None                                # a loop or a direct call: what the typed path has to gain so far
    head: list[T.Stmt] = [T.EnterGuard(int_params)] if int_params else []
    if int_params:
        low.resumes.add(0)
    return T.TypedBody(code.qualname, _held_loads((*head, *body)), frozenset(low.resumes), tuple(low.certificates),
                       frozenset(low.handed))


@register(PassSpec(
    name="loop-regions", source=Level.L2, target=Level.L3,
    obligations=(
        Obligation("wf", "a region is one range loop of the function's top level, in a function with no typed body; it uses "
                         "only L3's representations, every i64 value under a PROVED certificate; its guard resumes at the "
                         "statement after the range load, with the value loaded"),
        Obligation("semantics", "the compiled program with loop regions == CPython: C-3-109 and C-3-110 (what may change between "
                                "a region's turns: str, hex and range replaced in the globals and in builtins before the loop "
                                "and from inside it, the list and the dict subclasses or rebound, bounds past 63 bits, an int "
                                "subclass and bools, the variable read after the loop, after an empty loop and after an "
                                "exception, a traceback's line, a str constant's identity), pipeline/tests/test_loop_regions.py "
                                "(which functions have a region, a signal's handler raising at a region's turn, the specialised "
                                "calls with their guards failing: str and a built-in function replaced by a Python function, "
                                "append on a list subclass, a store to a dict subclass's item), the compiled corpus, the six "
                                "targets"),
        Obligation("fact_sound", "the loop's variable a machine int only under the certificates validation/certificates.py "
                                 "proves at each build; the loop typed only while the global range is the builtin and each bound "
                                 "an immediate when it starts; every other local an object's, read with a check unless every "
                                 "path to the loop binds it and the function deletes it nowhere; a call made as CPython's specialised "
                                 "form (CALL_STR_1, CALL_BUILTIN_O and its kin, CALL_LIST_APPEND) only while its guard holds at "
                                 "that call, the generic call otherwise; a local's load a view only where the local outlives it, "
                                 "as in a typed body (_held_loads)"),
        Obligation("terminates", "one walk of the body, one lowering per range loop"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("conformance/cases/C-3-109", "conformance/cases/C-3-110", "pipeline/tests/test_loop_regions.py",
              "validation/tests/test_certificates.py", "make compiled-corpus", "make targets-compiled"),
))
def loop_regions_pass(code: G.Code) -> tuple[T.Region, ...]:
    """The pass as the registry runs it: one code object, no direct functions."""
    return loop_regions(code)


def loop_regions(code: G.Code, direct: Mapping[str, int] | None = None, methods: Mapping[tuple[str, str], int] | None = None,
                 inits: Mapping[str, int] | None = None) -> tuple[T.Region, ...]:
    """The loop regions of a code object with no typed body (the emitter asks only of such): each range loop of its top level
    whose statements the typed lowering lowers, every local but the loop's variable an object's (C3; Question 89's 1 B)."""
    if code.kind != "function" or code.cellvars or code.freevars or dict(code.meta).get("inlined", False):
        return ()
    out: list[T.Region] = []
    for i, s in enumerate(code.body):
        if not (isinstance(s, G.Let) and isinstance(s.op, G.Load) and s.op.ref.kind == "global" and s.op.ref.id == "range"):
            continue
        low = _Lower(code, (), direct or {}, methods, inits)
        low.region = True
        low.obj_locals = frozenset(code.varnames)
        try:
            loop, j = low.range_loop(code.body, i, _Scope(_bound_at(code, i)))
        except (_NotTyped, _ObjLocal):
            continue
        held = _held_loads((loop,))[0]
        assert isinstance(held, T.RangeLoop)
        out.append(T.Region(i, j - 1, held, tuple(low.certificates), frozenset(low.handed)))
    return tuple(out)
