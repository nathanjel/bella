"""typed-cpp: L3 to L4 (phase 2; docs/typed-slice.md). A typed body's C++, written into the function the emitter writes
(pipeline/backend/cpp.py), after the boxed body's temporaries are declared and before its statements, so a guard's `goto` to
the boxed body crosses no declaration. The emitter gives what only it knows (`Unit`): the frame's locals' C++ names, a global's
place, the boxed body's labels, whether the code looks for signals, and the unit's functions a call may enter directly.

The names it declares, each of a form the emitter keeps from the program's names (pipeline/backend/cpp.py, _COMPILER_NAME):
`tvN` for L3's temporary N and `tvbN` for a box's (`int`: an `Obj` view of a frame local's exact int, or an `rt::Owned` it
owns, a Ref whose destructor is inlined; `obj`: an `rt::Owned`; `bool`: a C++ bool; `i64`: `std::int64_t`), `ctr_v` for the machine value of a range loop's variable
`v`, `ctr_v_stop` for its bound, `ctr_v_range` for the global range read at its loop."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from pipeline.l3 import grammar as T
from pipeline.l4 import grammar as C
from pipeline.passes.spec import Discharge, Level, Obligation, PassSpec, register

CMPOPS = {"<": "Lt", "<=": "Le", "==": "Eq", "!=": "Ne", ">": "Gt", ">=": "Ge"}


@dataclass(frozen=True)
class Unit:
    local: Callable[[str], str]                   # a frame local's C++ name
    global_args: Callable[[str], tuple[C.CExpr, ...]]   # rt::load_global's arguments after M, for a global
    label: Callable[[int], str]                   # the boxed body's label at its statement N
    looks: bool                                   # BELLA_LOOK at a loop's turns, as the boxed loop
    # a function of the unit a call may enter directly, by its global name: its code object's record and its body's C++ name
    direct: Callable[[str], tuple[str, str] | None] = lambda name: None
    # what reads a global: rt::load_global_cell when the unit lays its globals out in cells (inlined), rt::load_global otherwise
    global_load: str = "rt::load_global"
    # what the function returns: Ref, or rt::Owned for a body a direct call enters (its result taken over with no Ref made)
    returns: str = "Ref"
    # the frame is a MarkedFrameGuard (runtime.hpp): each return is preceded by frame.returning(), once its value is made
    marked: bool = False
    # the boxed body's C++ variable for an L2 temporary: where a guard hands it a value the typed body made (a range loop's range)
    boxed_temp: Callable[[int], str] = lambda n: f"t{n}"


@dataclass
class _Values:
    owned: set[int] = field(default_factory=set)  # the int and obj temporaries held by a Ref (an int's others are Obj views)
    declared: set[int] = field(default_factory=set)   # a value both branches of an if give: declared before it, assigned there


def _name(a: T.T) -> str:
    return f"tv{a.n}" if a.n >= 0 else f"tvb{-a.n}"   # a box's own temporaries: negative in L3


def _obj(a: T.Atom, unit: Unit, values: _Values) -> C.CExpr:
    """An exact int's or an object's value as an Obj."""
    if isinstance(a, T.IntConst):
        return C.CCall("Obj::small", (C.CInt(a.value),))
    assert isinstance(a, T.T) and a.rep in ("int", "obj"), a
    return C.CMethod(C.CName(_name(a)), "get") if a.n in values.owned else C.CName(_name(a))


def _i64(a: T.Atom, unit: Unit) -> C.CExpr:
    if isinstance(a, T.Counter):
        return C.CName("ctr_" + unit.local(a.var))
    if isinstance(a, T.IntConst):
        return C.CInt(a.value)
    assert isinstance(a, T.T) and a.rep == "i64"
    return C.CName(_name(a))


def _ref(a: T.Atom, unit: Unit, values: _Values, kind: str = "Ref") -> C.CExpr:
    """An exact int or an object as a `kind` (Ref or rt::Owned) to store or return: an owned temporary's reference handed on,
    a view shared, an immediate made."""
    if isinstance(a, T.T) and a.n in values.owned:
        if kind == "rt::Owned":
            return C.CCall("std::move", (C.CName(_name(a)),))
        return C.CCall("Ref::steal", (C.CMethod(C.CName(_name(a)), "release"),))
    return C.CCall("Ref::share" if kind == "Ref" else "rt::Owned::share", (_obj(a, unit, values),))


def _shared(a: T.Atom, unit: Unit, values: _Values) -> C.CExpr:
    """A new reference to an exact int or an object, the temporary keeping its own."""
    return C.CCall("rt::Owned::share", (_obj(a, unit, values),))


def _stmts(body: tuple[T.Stmt, ...], unit: Unit, values: _Values) -> list[C.CStmt]:
    out: list[C.CStmt] = []
    for s in body:
        match s:
            case T.EnterGuard(params):
                cond: C.CExpr = C.CNot(C.CCall("rt::is_exact_int", (C.CMethod(C.CName(unit.local(params[0])), "get"),)))
                for p in params[1:]:
                    cond = C.CBin("||", cond, C.CNot(C.CCall("rt::is_exact_int", (C.CMethod(C.CName(unit.local(p)), "get"),))))
                out.append(C.CComment("int admits bool and subclasses: they take the boxed body (the author, 2026-11-03)"))
                out.append(C.CIf(cond, (C.CGoto(unit.label(0)),)))
            case T.Line(n):
                out.append(C.CAssign("frame.line", C.CInt(n)))
            case T.SetLocal(name, value):
                out.append(C.CAssign(unit.local(name), _ref(value, unit, values)))
            case T.Return(value):
                out.extend(_returning(C.CReturn(_ref(value, unit, values, unit.returns)), unit))
            case T.Let(t, op):
                out.extend(_let(t, op, unit, values))
            case T.Declare(t):
                values.owned.add(t.n)
                values.declared.add(t.n)
                out.append(C.CDecl("rt::Owned", _name(t)))
            case T.Release(t):
                if t.n in values.owned:              # a view of a frame local holds no reference of its own
                    out.append(C.CRelease(_name(t)))
            case T.If(test, then, orelse):
                assert isinstance(test, T.T) and test.rep == "bool"
                out.append(C.CIf(C.CName(_name(test)), tuple(_stmts(then, unit, values)), tuple(_stmts(orelse, unit, values))))
            case T.RangeLoop():
                out.append(_range_loop(s, unit, values))
            case _:
                raise TypeError(f"typed-cpp: no C++ for {s!r}")
    return out


def _let(t: T.T, op: T.Op, unit: Unit, values: _Values) -> list[C.CStmt]:
    name = _name(t)
    into = t.n in values.declared                    # a value an if's branches give: assigned, owned, not declared here

    def owned(value: C.CExpr) -> list[C.CStmt]:
        values.owned.add(t.n)
        return [C.CAssign(name, value)] if into else [C.CDecl("rt::Owned", name, value)]

    match op:
        case T.LoadLocal(local, checked):
            if checked:                                  # it may be unbound here: UnboundLocalError, as the boxed load
                return owned(C.CCall("rt::load_fast", (C.CName(unit.local(local)), C.CStr(local))))
            if into:
                return owned(C.CCall("rt::Owned::share", (C.CMethod(C.CName(unit.local(local)), "get"),)))
            return [C.CDecl("Obj", name, C.CMethod(C.CName(unit.local(local)), "get"), const=True)]
        case T.Mod(a, divisor, _):
            return [C.CDecl("std::int64_t", name, C.CCall("rt::py_mod", (_i64(a, unit), C.CInt(divisor))), const=True)]
        case T.AddInt(a, b):
            return owned(C.CCall("rt::int_add_i64", (_obj(a, unit, values), _i64(b, unit))))
        case T.Box(a):
            return owned(C.CCall("rt::Owned::steal", (C.CCall("Obj::small", (_i64(a, unit),)),)))   # an immediate: no count
        case T.LoadGlobal(g):
            return owned(C.CCall(unit.global_load, (C.CName("M"), *unit.global_args(g))))
        case T.Arith(o, a, b, inplace):
            fn = "rt::add_fast" if o == "+" else "rt::sub_fast"
            args = (_obj(a, unit, values), _obj(b, unit, values), *((C.CName("true"),) if inplace else ()))
            return owned(C.CCall(fn, args))
        case T.Compare(o, a, b):
            return [C.CDecl("bool", name, C.CCall("rt::int_compare", (C.CName(f"rt::CmpOp::{CMPOPS[o]}"), _obj(a, unit, values),
                                                                      _obj(b, unit, values))), const=True)]
        case T.Copy(a):
            return owned(_shared(a, unit, values))
        case T.Call():
            return _call(t, op, unit, values, into)
    raise TypeError(f"typed-cpp: no C++ for {op!r}")


def _call(t: T.T, op: T.Call, unit: Unit, values: _Values, into: bool) -> list[C.CStmt]:
    """The call: when the global still holds a function of the direct entry's code, its body entered directly with the
    arguments as its parameters (the frame, the recursion count and the signal check are the body's own); otherwise the generic
    call, as the boxed body makes it (invoke, handing over what L2 hands over)."""
    name = _name(t)
    values.owned.add(t.n)
    assert isinstance(op.func, T.T) and op.func.n in values.owned
    func = C.CName(_name(op.func))
    moved = set(op.moved)
    out: list[C.CStmt] = [] if into else [C.CDecl("rt::Owned", name)]
    generic_args: list[C.CExpr] = []
    mask = 0
    for i, a in enumerate(op.args):
        if i in moved and isinstance(a, T.T) and a.n in values.owned:
            generic_args.append(C.CMethod(C.CName(_name(a)), "release"))
            mask |= 1 << i
        else:
            generic_args.append(_obj(a, unit, values))
    callable_moved = -1 in moved
    generic = C.CCall("rt::invoke_moving", (C.CMethod(func, "release") if callable_moved else C.CMethod(func, "get"),
                                            C.CBraced(tuple(generic_args)), C.CInt(mask),
                                            *((C.CName("true"),) if callable_moved else ())))
    target = unit.direct(op.direct) if op.direct is not None else None
    if target is None:
        return [*out, C.CAssign(name, generic)]
    code, body = target
    # each argument a reference handed to the body, which owns it as its parameter (what binding does with a handed one)
    direct_args = tuple(C.CMethod(C.CName(_name(a)), "release") if i in moved and isinstance(a, T.T) and a.n in values.owned
                        else C.CMethod(_shared(a, unit, values), "release") for i, a in enumerate(op.args))
    direct: list[C.CStmt] = [C.CAssign(name, C.CCall(body, (C.CCall("rt::as_function", (C.CMethod(func, "get"),)), *direct_args)))]
    if callable_moved:
        direct.append(C.CRelease(_name(op.func)))   # the call took it: the callee's frame lets it go as it returns
    guard = C.CCall("rt::is_function_of", (C.CMethod(func, "get"), C.CAddr(code)))
    return [*out, C.CIf(guard, tuple(direct), (C.CAssign(name, generic),))]


def _range_loop(s: T.RangeLoop, unit: Unit, values: _Values) -> C.CStmt:
    var = unit.local(s.var)
    counter = "ctr_" + var
    stop, rng = counter + "_stop", counter + "_range"
    label = unit.label(s.deopt)
    out: list[C.CStmt] = [
        C.CComment(f"for {s.var} in range(...): {s.var} a machine int in {list(s.cert.bounds[s.var])} (certificate); when range is"
                   f" not the builtin or a bound no immediate, the boxed loop"),
        C.CDecl("rt::Owned", rng, C.CCall(unit.global_load, (C.CName("M"), *unit.global_args(s.range_name)))),
        *_stmts(s.prelude, unit, values),
    ]
    cond: C.CExpr = C.CNot(C.CCall("rt::is_range_type", (C.CMethod(C.CName(rng), "get"),)))
    for bound in (s.start, s.stop):
        if isinstance(bound, T.T):
            cond = C.CBin("||", cond, C.CNot(C.CMethod(_obj(bound, unit, values), "is_small")))
    handed = C.CAssign(unit.boxed_temp(s.range_temp), C.CCall("Ref::steal", (C.CMethod(C.CName(rng), "release"),)))
    out.append(C.CIf(cond, (handed, C.CGoto(label))))    # the boxed loop goes on from after its load, with this value
    out.append(C.CRelease(rng))                  # the call takes it (CALL), and the range object it would make is not made:
                                                  # nothing could see it, nor the iterator (neither is tracked by the collector)
    stop_value = C.CInt(s.stop.value) if isinstance(s.stop, T.IntConst) else C.CMethod(_obj(s.stop, unit, values), "small_value")
    start_value = C.CInt(s.start.value) if isinstance(s.start, T.IntConst) else C.CMethod(_obj(s.start, unit, values), "small_value")
    out.append(C.CDecl("std::int64_t", stop, stop_value, const=True))
    ended = C.CNot(C.CBin("<" if s.step > 0 else ">", C.CName(counter), C.CName(stop)))
    body: list[C.CStmt] = [C.CAssign("frame.line", C.CInt(s.line)), C.CIf(ended, (C.CBreak(),)),
                           C.CAssign(var, C.CCall("Ref::share", (C.CCall("Obj::small", (C.CName(counter),)),))),
                           *_stmts(s.body, unit, values)]
    steps: list[C.CStep | C.CExpr] = [C.CStep(counter, s.step)]
    if unit.looks:
        steps.append(C.CCall("BELLA_LOOK"))
    out.append(C.CFor(C.CDecl("std::int64_t", counter, start_value), tuple(steps), tuple(body)))
    return C.CBlock(tuple(out))


@register(PassSpec(
    name="typed-cpp", source=Level.L3, target=Level.L4,
    obligations=(
        Obligation("wf", "the tree satisfies wf4 (pipeline/l4/wf.py): names declared, the runtime's calls with their arities, "
                         "no use after a move, gotos to the boxed body's labels, and in a marked frame each return right after "
                         "frame.returning() with a value whose making cannot raise"),
        Obligation("semantics", "the printed C++ does what L3 says: the compiled program == CPython on "
                                "pipeline/tests/test_typed_slice.py, the compiled corpus and the six targets"),
        Obligation("terminates", "structural recursion over L3"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("conformance/cases/C-6-32", "pipeline/tests/test_typed_slice.py", "validation/tests/test_certificates.py",
              "make compiled-corpus", "make targets-compiled"),
))
def typed_cpp_pass(job: tuple[T.TypedBody, Unit]) -> tuple[C.CStmt, ...]:
    """The pass as the registry runs it: one argument, the typed body and what the emitter knows of its unit."""
    return typed_cpp(*job)


def _returning(ret: C.CReturn, unit: Unit) -> list[C.CStmt]:
    """A return, marked where the frame is a MarkedFrameGuard: the mark first, then the return of a value whose making cannot
    raise (a move, a share, None), so the frame's exit is a normal one exactly when it is marked."""
    return [C.CExprStmt(C.CMethod(C.CName("frame"), "returning")), ret] if unit.marked else [ret]


def typed_cpp(tb: T.TypedBody, unit: Unit) -> tuple[C.CStmt, ...]:
    body = _stmts(tb.body, unit, _Values())
    if not tb.body or not isinstance(tb.body[-1], T.Return):
        body.extend(_returning(C.CReturn(C.CCall("rt::none_ref")), unit))     # never into the boxed body below
    return (C.CComment(f"typed body of {tb.qualname} (phase 2): exact ints, no dispatch; the boxed body below runs otherwise"),
            C.CBlock(tuple(body)))
