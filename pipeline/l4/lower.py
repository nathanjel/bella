"""typed-cpp: L3 to L4 for the integer-loop slice (phase 2; docs/typed-slice.md). A typed body's C++, written into the function
the emitter writes (pipeline/backend/cpp.py), after the boxed body's temporaries are declared and before its statements, so a
guard's `goto` to the boxed body crosses no declaration. The emitter gives what only it knows (`Unit`): the frame's locals'
C++ names, a global's place, the boxed body's labels, whether the code looks for signals.

The names it declares: `xN` for L3's temporary N (`int`: an `Obj` the frame's local holds or a `Ref` it owns; `i64`:
`std::int64_t`), `v_` for the machine value of a range loop's variable `v`, `v_stop` for its bound, `range_v` for the global
range read at its loop."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from pipeline.l3 import grammar as T
from pipeline.l4 import grammar as C
from pipeline.passes.spec import Discharge, Level, Obligation, PassSpec, register


@dataclass(frozen=True)
class Unit:
    local: Callable[[str], str]                   # a frame local's C++ name
    global_args: Callable[[str], tuple[C.CExpr, ...]]   # rt::load_global's arguments after M, for a global
    label: Callable[[int], str]                   # the boxed body's label at its statement N
    looks: bool                                   # BELLA_LOOK at a loop's turns, as the boxed loop


@dataclass
class _Values:
    owned: set[int] = field(default_factory=set)  # the int temporaries held by a Ref (the others are Obj views of a local)


def _obj(a: T.Atom, unit: Unit, values: _Values) -> C.CExpr:
    """An exact int's value as an Obj."""
    if isinstance(a, T.IntConst):
        return C.CCall("Obj::small", (C.CInt(a.value),))
    assert isinstance(a, T.T) and a.rep == "int"
    return C.CMethod(C.CName(f"x{_n(a.n)}"), "get") if a.n in values.owned else C.CName(f"x{_n(a.n)}")


def _i64(a: T.Atom, unit: Unit) -> C.CExpr:
    if isinstance(a, T.Counter):
        return C.CName(unit.local(a.var) + "_")
    if isinstance(a, T.IntConst):
        return C.CInt(a.value)
    assert isinstance(a, T.T) and a.rep == "i64"
    return C.CName(f"x{_n(a.n)}")


def _n(n: int) -> str:
    return str(n) if n >= 0 else f"b{-n}"          # a box's own temporaries (negative in L3)


def _ref(a: T.Atom, unit: Unit, values: _Values) -> C.CExpr:
    """An exact int as a Ref to store or return: an owned temporary moved, a view shared, an immediate made."""
    if isinstance(a, T.T) and a.n in values.owned:
        return C.CCall("std::move", (C.CName(f"x{_n(a.n)}"),))
    return C.CCall("Ref::share", (_obj(a, unit, values),))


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
                out.append(C.CReturn(_ref(value, unit, values)))
            case T.Let(t, op):
                out.append(_let(t, op, unit, values))
            case T.RangeLoop():
                out.append(_range_loop(s, unit, values))
            case _:
                raise TypeError(f"typed-cpp: no C++ for {s!r}")
    return out


def _let(t: T.T, op: T.Op, unit: Unit, values: _Values) -> C.CStmt:
    name = f"x{_n(t.n)}"
    match op:
        case T.LoadLocal(local, checked):
            if checked:                                  # it may be unbound here: UnboundLocalError, as the boxed load
                values.owned.add(t.n)
                return C.CDecl("Ref", name, C.CCall("rt::load_fast", (C.CName(unit.local(local)), C.CStr(local))))
            return C.CDecl("Obj", name, C.CMethod(C.CName(unit.local(local)), "get"), const=True)
        case T.Mod(a, divisor, _):
            return C.CDecl("std::int64_t", name, C.CCall("rt::py_mod", (_i64(a, unit), C.CInt(divisor))), const=True)
        case T.AddInt(a, b):
            values.owned.add(t.n)
            return C.CDecl("Ref", name, C.CCall("rt::int_add_i64", (_obj(a, unit, values), _i64(b, unit))))
        case T.Box(a):
            values.owned.add(t.n)
            return C.CDecl("Ref", name, C.CCall("Ref::share", (C.CCall("Obj::small", (_i64(a, unit),)),)))
    raise TypeError(f"typed-cpp: no C++ for {op!r}")


def _range_loop(s: T.RangeLoop, unit: Unit, values: _Values) -> C.CStmt:
    var = unit.local(s.var)
    counter, stop, rng = var + "_", var + "_stop", "range_" + var
    label = unit.label(s.deopt)
    out: list[C.CStmt] = [
        C.CComment(f"for {s.var} in range(...): {s.var} a machine int in {list(s.cert.bounds[s.var])} (certificate); when range is"
                   f" not the builtin or a bound no immediate, the boxed loop"),
        C.CDecl("Ref", rng, C.CCall("rt::load_global", (C.CName("M"), *unit.global_args(s.range_name)))),
        *_stmts(s.prelude, unit, values),
    ]
    cond: C.CExpr = C.CNot(C.CCall("rt::is_range_type", (C.CMethod(C.CName(rng), "get"),)))
    for bound in (s.start, s.stop):
        if isinstance(bound, T.T):
            cond = C.CBin("||", cond, C.CNot(C.CMethod(_obj(bound, unit, values), "is_small")))
    out.append(C.CIf(cond, (C.CGoto(label),)))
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
                         "no use after a move, gotos to the boxed body's labels"),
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


def typed_cpp(tb: T.TypedBody, unit: Unit) -> tuple[C.CStmt, ...]:
    body = _stmts(tb.body, unit, _Values())
    if not tb.body or not isinstance(tb.body[-1], T.Return):
        body.append(C.CReturn(C.CCall("rt::none_ref")))     # never into the boxed body below
    return (C.CComment(f"typed body of {tb.qualname} (phase 2): exact ints, no dispatch; the boxed body below runs otherwise"),
            C.CBlock(tuple(body)))
