"""typed-cpp: L3 to L4 (phase 2; docs/typed-slice.md). A typed body's C++, written into the function the emitter writes
(pipeline/backend/cpp.py), after the boxed body's temporaries are declared and before its statements, so a guard's `goto` to
the boxed body crosses no declaration. The emitter gives what only it knows (`Unit`): the frame's locals' C++ names, a global's
place, the boxed body's labels, whether the code looks for signals, and the unit's functions a call may enter directly.

The names it declares, each of a form the emitter keeps from the program's names (pipeline/backend/cpp.py, _COMPILER_NAME):
`tvN` for L3's temporary N and `tvbN` for a box's (`int`: an `Obj` view of a frame local's exact int, or an `rt::Owned` it
owns, a Ref whose destructor is inlined; `obj`: an `rt::Owned`, or an `Obj` view of a frame local's value where L3 holds no
count for it; `bool`: a C++ bool; `i64`: `std::int64_t`), `ctr_v` for the machine value of a range loop's variable
`v`, `ctr_v_stop` for its bound, `ctr_v_range` for the global range read at its loop; for the methods row `site_tvN` and
`fn_tvN` for a method load's site and the function it found inline, `held_tvN` for the method a direct method call holds while
it runs, `init_tvN` for the `__init__` a class's call enters directly, `hold_tvN_f` and `hold_tvN_K` for the callable and the
K-th argument that call holds until it returns (let go of the last first, as the generic call's Handed does: D-45)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from pipeline.l3 import grammar as T
from pipeline.l3.lower import _uses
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
    # a name's interned str (S_...), for an attribute's site
    attr: Callable[[str], str] = lambda name: f"S_{name}"
    # a method of the unit's classes a call may enter directly, by the receiver's type and the name; a class of the unit whose
    # call may enter its __init__'s body directly, by global name: each its code object's record and its body's C++ name
    method: Callable[[tuple[str, str]], tuple[str, str] | None] = lambda key: None
    init: Callable[[str], tuple[str, str] | None] = lambda name: None
    # a constant's C++ name, the one the boxed body reads (K_...): the module's own object
    constant: Callable[[str], str] = lambda value: _no_constant(value)
    receiver_locals: frozenset[str] = frozenset()  # views' fast locals, empty with BELLA_VIEWS=off


def _no_constant(value: str) -> str:
    raise TypeError(f"typed-cpp: no constant table for {value!r}")


@dataclass
class _Values:
    owned: set[int] = field(default_factory=set)  # the int and obj temporaries held by a Ref (an int's others are Obj views)
    declared: set[int] = field(default_factory=set)   # a value both branches of an if give: declared before it, assigned there
    found: dict[int, tuple[str, str]] = field(default_factory=dict)   # a method load's direct target: its function's C++
                                                                      # variable (null: no hit) and the body to enter
    appends: dict[int, str] = field(default_factory=dict)   # an `o.append` load: the flag that its receiver is an exact list
    fallback: dict[int, str] = field(default_factory=dict)  # a receiver view's owner on the generic arm alone


def _name(a: T.T) -> str:
    return f"tv{a.n}" if a.n >= 0 else f"tvb{-a.n}"   # a box's own temporaries: negative in L3


def _obj(a: T.Atom, unit: Unit, values: _Values) -> C.CExpr:
    """An exact int's or an object's value as an Obj."""
    if isinstance(a, T.IntConst):
        return C.CCall("Obj::small", (C.CInt(a.value),))
    if isinstance(a, T.NoneConst):
        return C.CCall("rt::None")
    if isinstance(a, T.ObjConst):
        return C.CName(unit.constant(a.value))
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
    if isinstance(a, T.NoneConst):                 # immortal: no count to take
        return C.CCall("rt::none_ref") if kind == "Ref" else C.CCall("rt::Owned::steal", (C.CCall("rt::None"),))
    return C.CCall("Ref::share" if kind == "Ref" else "rt::Owned::share", (_obj(a, unit, values),))


def _shared(a: T.Atom, unit: Unit, values: _Values) -> C.CExpr:
    """A new reference to an exact int or an object, the temporary keeping its own."""
    return C.CCall("rt::Owned::share", (_obj(a, unit, values),))


def _append_view(body: tuple[T.Stmt, ...], i: int, recv: T.T) -> bool:
    """A load followed by CALL_LIST_APPEND's lookup and call in one straight stretch of typed code. L2's Load.view
    cannot mark a method receiver: the generic lookup may empty it. Here the exact arm reads it and the other arm
    takes its own count before lookup. No store (including a walrus), branch or guard resume may split the stretch.
    wf2 checks consumption at the call, wf4 the view through its last read."""
    method: T.T | None = None
    for j in range(i + 1, len(body)):
        s = body[j]
        if isinstance(s, T.Line):
            continue
        if method is None:
            if not (isinstance(s, T.Let) and isinstance(s.op, T.LoadMethod) and s.op.list_append and s.op.recv == recv):
                return False
            method = s.t
        elif isinstance(s, T.Let) and isinstance(s.op, T.CallMethod) and s.op.method == method:
            return (len(s.op.args) == 2 and s.op.args[0] == recv and s.op.args[1] != recv
                    and 0 in s.op.moved and -1 in s.op.moved)
        elif not isinstance(s, (T.Let, T.Release, T.Declare)) or _uses(s, recv.n) or _uses(s, method.n):
            return False
    return False


def _stmts(body: tuple[T.Stmt, ...], unit: Unit, values: _Values) -> list[C.CStmt]:
    out: list[C.CStmt] = []
    for i, s in enumerate(body):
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
            case T.Let(t, T.LoadLocal(local, checked, "obj")) if (
                    local in unit.receiver_locals and t.n not in values.declared and _append_view(body, i, t)):
                slot = C.CName(unit.local(local))
                if checked:
                    out.append(C.CExprStmt(C.CCall("rt::bound", (slot, C.CStr(local)))))
                out.append(C.CDecl("Obj", _name(t), C.CMethod(slot, "get"), const=True))
                values.fallback[t.n] = f"held_{_name(t)}"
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
            case T.SetItem(obj, key, value):
                out.append(C.CExprStmt(C.CCall("rt::setitem", (_obj(obj, unit, values), _obj(key, unit, values), _obj(value, unit, values)))))
            case T.SetAttr(obj, attr, value):
                out.append(C.CExprStmt(C.CCall("rt::set_attr_at", (_obj(obj, unit, values), C.CName(unit.attr(attr)),
                                                                   _obj(value, unit, values), C.CCall("BELLA_SITE")))))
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
        case T.LoadLocal(local, checked, _, held):
            if checked:                                  # it may be unbound here: UnboundLocalError, as the boxed load
                return owned(C.CCall("rt::load_fast", (C.CName(unit.local(local)), C.CStr(local))))
            # a reference of its own where L3 says the temporary needs one (its local stored before its last use, RL-1235; a
            # method's receiver; a call's callable) or an if's arms assign it; else a view, as CPython 3.15's LOAD_FAST_BORROW
            if into or held:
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
        case T.GetAttr(obj, attr):
            return owned(C.CCall("rt::attr_at", (_obj(obj, unit, values), C.CName(unit.attr(attr)), C.CCall("BELLA_SITE"))))
        case T.LoadMethod():
            return _load_method(t, op, unit, values, into)
        case T.CallMethod():
            return _call_method(t, op, unit, values, into)
    raise TypeError(f"typed-cpp: no C++ for {op!r}")


def _load_method(t: T.T, op: T.LoadMethod, unit: Unit, values: _Values, into: bool) -> list[C.CStmt]:
    """LOAD_ATTR's method form at the load's place: where the receiver's class may have a method of the unit, the site's entry
    asked inline for a function of its code (held, as the method load holds what it finds); else, or when it does not find
    one, the generic load at the same site, which may empty the receiver."""
    name = _name(t)
    values.owned.add(t.n)
    recv = C.CName(_name(op.recv))
    target = unit.method(op.direct) if op.direct is not None else None
    if target is None and op.list_append:
        # CALL_LIST_APPEND's guard at the load: an exact list's append needs no load (list's type is immutable)
        flag = f"list_{name}"
        values.appends[t.n] = flag
        guard = C.CCall("rt::is_exact_list", (_obj(op.recv, unit, values),))
        out: list[C.CStmt] = [C.CDecl("bool", flag, guard, const=True)]
        if not into:
            out.append(C.CDecl("rt::Owned", name))
        fallback: list[C.CStmt] = []
        if op.recv.n in values.fallback:
            owner = values.fallback[op.recv.n]
            out.append(C.CDecl("rt::Owned", owner))   # after the method, before the arguments (RL-1208)
            fallback.append(C.CAssign(owner, C.CCall("rt::Owned::share", (recv,))))
            recv = C.CName(owner)
        load = C.CCall("rt::load_method_owned", (recv, C.CName(unit.attr(op.name)), C.CCall("BELLA_SITE")))
        return [*out, C.CIf(C.CNot(C.CName(flag)), (*fallback, C.CAssign(name, load)))]
    if target is None:
        load = C.CCall("rt::load_method_owned", (recv, C.CName(unit.attr(op.name)), C.CCall("BELLA_SITE")))
        return [C.CAssign(name, load)] if into else [C.CDecl("rt::Owned", name, load)]
    code, body = target
    site, found = f"site_{name}", f"fn_{name}"
    values.found[t.n] = (found, body)
    load = C.CCall("rt::load_method_owned", (recv, C.CName(unit.attr(op.name)), C.CName(site)))
    return [C.CDecl("rt::Site*", site, C.CCall("BELLA_SITE")),
            C.CDecl("rt::PyFunction*", found, C.CCall("rt::method_at", (C.CMethod(recv, "get"), C.CName(unit.attr(op.name)),
                                                                          C.CName(site), C.CAddr(code)))),
            *([] if into else [C.CDecl("rt::Owned", name)]),
            C.CIf(C.CName(found), (C.CAssign(name, C.CCall("rt::Owned::share", (C.CCall("Obj::of", (C.CName(found),)),))),),
                  (C.CAssign(name, load),))]


def _generic_args(args: tuple[T.Atom, ...], moved: set[int], unit: Unit, values: _Values) -> tuple[list[C.CExpr], int]:
    """A call's arguments as the boxed body gives them: a moved one's reference handed over, the others as they are."""
    out: list[C.CExpr] = []
    mask = 0
    for i, a in enumerate(args):
        if i in moved and isinstance(a, T.T) and (a.n in values.owned or a.n in values.fallback):
            out.append(C.CMethod(C.CName(values.fallback.get(a.n, _name(a))), "release"))
            mask |= 1 << i
        else:
            out.append(_obj(a, unit, values))
    return out, mask


def _call_method(t: T.T, op: T.CallMethod, unit: Unit, values: _Values, into: bool) -> list[C.CStmt]:
    """The call after a method load: when the load found the method's function, its body entered directly with the receiver
    and the arguments as its parameters (the function held until it returns, as the call holds its callable); otherwise the
    generic call of what the load gave, its object first unless the load emptied it (invoke_method_moving)."""
    name = _name(t)
    values.owned.add(t.n)
    method = C.CName(_name(op.method))
    moved = set(op.moved)
    given, mask = _generic_args(op.args, moved, unit, values)
    generic = C.CCall("rt::invoke_method_moving", (C.CMethod(method, "release"), C.CBraced(tuple(given)), C.CInt(mask), C.CName("true")))
    out: list[C.CStmt] = [] if into else [C.CDecl("rt::Owned", name)]
    if op.method.n in values.appends:              # an exact list's append (CALL_LIST_APPEND), else the generic call
        recv, arg = op.args
        appended = [C.CAssign(name, C.CCall("rt::list_append_call", (_obj(recv, unit, values), _obj(arg, unit, values)))),
                    *_let_go(op.args, moved, values)]
        return [*out, C.CIf(C.CName(values.appends[op.method.n]), tuple(appended), (C.CAssign(name, generic),))]
    if op.method.n not in values.found:
        return [*out, C.CAssign(name, generic)]
    found, body = values.found[op.method.n]
    direct_args = tuple(C.CMethod(C.CName(_name(a)), "release") if i in moved and isinstance(a, T.T) and a.n in values.owned
                        else C.CMethod(_shared(a, unit, values), "release") for i, a in enumerate(op.args))
    held = f"held_{name}"
    direct = C.CBlock((C.CDecl("rt::Owned", held, C.CCall("std::move", (method,))),
                       C.CAssign(name, C.CCall(body, (C.CName(found), *direct_args)))))
    return [*out, C.CIf(C.CName(found), (direct,), (C.CAssign(name, generic),))]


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
    if op.init is not None and (made := unit.init(op.init)) is not None:
        return [*out, *_construct(name, op, made, func, moved, generic, unit, values)]
    if op.builtin is not None:
        return [*out, *_specialised(name, op, func, moved, generic, values, unit)]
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


def _let_go(args: tuple[T.Atom, ...], moved: set[int], values: _Values) -> list[C.CStmt]:
    """After a call made directly, what the generic call would have let go of: the moved arguments, the last first
    (rt::Handed's order)."""
    return [C.CRelease(_name(a)) for i, a in reversed(list(enumerate(args))) if i in moved and isinstance(a, T.T) and a.n in values.owned]


def _specialised(name: str, op: T.Call, func: C.CName, moved: set[int], generic: C.CExpr, values: _Values,
                 unit: Unit) -> list[C.CStmt]:
    """A call CPython specialises (in a region or a typed body), made directly where the guard holds (CALL_STR_1: the str
    type with one argument; CALL_BUILTIN_O and CALL_BUILTIN_FAST: a built-in), each the call the generic one ends in for that
    callable; the arguments stay the caller's and go after it, the last first, then the callable, as the generic call lets go
    of them."""
    given = tuple(_obj(a, unit, values) for a in op.args)
    if op.builtin == "str":
        guard: C.CExpr = C.CCall("rt::is_str_type", (C.CMethod(func, "get"),))
        call: C.CExpr = C.CCall("rt::str_call_1", given)
    else:
        guard = C.CCall("rt::is_builtin_call", (C.CMethod(func, "get"),))
        call = C.CCall("rt::call_builtin_with", (C.CMethod(func, "get"), C.CBraced(given)))
    direct = [C.CAssign(name, call), *_let_go(op.args, moved, values), *([C.CRelease(func.id)] if -1 in moved else [])]
    return [C.CIf(guard, tuple(direct), (C.CAssign(name, generic),))]


def _construct(name: str, op: T.Call, made: tuple[str, str], func: C.CName, moved: set[int], generic: C.CExpr, unit: Unit,
               values: _Values) -> list[C.CStmt]:
    """A class of the unit called: when its entry names a function of its __init__'s code (and nothing comes before type_call),
    the instance made and __init__'s body entered with it and the arguments, which the call keeps until it returns and then
    lets go of, the arguments last to first and the callable after them, as the generic call's hand-over does (rt::Handed);
    otherwise the generic call."""
    code, body = made
    init = f"init_{name}"
    holders: list[C.CStmt] = []
    if -1 in moved:
        holders.append(C.CDecl("rt::Owned", f"hold_{name}_f", C.CCall("std::move", (func,))))
        callee: C.CExpr = C.CMethod(C.CName(f"hold_{name}_f"), "get")
    else:
        callee = C.CMethod(func, "get")
    args: list[C.CExpr] = []
    for i, a in enumerate(op.args):
        if i in moved and isinstance(a, T.T) and a.n in values.owned:
            holders.append(C.CDecl("rt::Owned", f"hold_{name}_{i}", C.CCall("std::move", (C.CName(_name(a)),))))
            args.append(C.CMethod(C.CName(f"hold_{name}_{i}"), "get"))
        else:
            args.append(_obj(a, unit, values))
    direct = C.CBlock((*holders, C.CAssign(name, C.CCall("rt::construct_direct", (callee, C.CName(init), C.CName(body), *args)))))
    return [C.CDecl("rt::PyFunction*", init, C.CCall("rt::init_function", (C.CMethod(func, "get"), C.CAddr(code)))),
            C.CIf(C.CName(init), (direct,), (C.CAssign(name, generic),))]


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
                         "no use after a move, no view read after what it views was assigned, moved, reset or let go of on any "
                         "path (RL-1235), gotos to the boxed body's labels, and in a marked frame each return right after "
                         "frame.returning() with a value whose making cannot raise"),
        Obligation("semantics", "the printed C++ does what L3 says: the compiled program == CPython on "
                                "pipeline/tests/test_typed_slice.py, pipeline/tests/test_typed_methods.py, C-3-108, C-9-16, the "
                                "compiled corpus and the six targets; a direct method or class call lets go of what it holds "
                                "in the generic call's order (D-45, D-46 rows); a load L3 does not hold is an Obj view, which "
                                "no Release lets go of and no call is handed"),
        Obligation("terminates", "structural recursion over L3"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("conformance/cases/C-6-32", "conformance/cases/C-3-108", "conformance/cases/C-3-109", "conformance/cases/C-9-16",
              "pipeline/tests/test_typed_slice.py", "pipeline/tests/test_typed_methods.py", "pipeline/tests/test_loop_regions.py",
              "pipeline/tests/test_review_2026_12_16_a62.py", "validation/tests/test_certificates.py", "make compiled-corpus",
              "make targets-compiled"),
))
def typed_cpp_pass(job: tuple[T.TypedBody, Unit]) -> tuple[C.CStmt, ...]:
    """The pass as the registry runs it: one argument, the typed body and what the emitter knows of its unit."""
    return typed_cpp(*job)


def _returning(ret: C.CReturn, unit: Unit) -> list[C.CStmt]:
    """A return, marked where the frame is a MarkedFrameGuard: the mark first, then the return of a value whose making cannot
    raise (a move, a share, None), so the frame's exit is a normal one exactly when it is marked."""
    return [C.CExprStmt(C.CMethod(C.CName("frame"), "returning")), ret] if unit.marked else [ret]


def region_cpp(r: T.Region, unit: Unit, qualname: str) -> tuple[C.CStmt, ...]:
    """A loop region's C++ (the pass typed-cpp, for a region): its loop typed, then a jump past the boxed statements it stands
    for (`after_<start>`, which the emitter puts after the boxed loop); its guard jumps into them instead."""
    return (C.CComment(f"loop region of {qualname} (phase 2): the loop at line {r.loop.line} typed, the boxed loop below it when "
                       f"its guard does not hold"),
            _range_loop(r.loop, unit, _Values()),
            C.CGoto(f"after_{r.start}"))


def typed_cpp(tb: T.TypedBody, unit: Unit) -> tuple[C.CStmt, ...]:
    body = _stmts(tb.body, unit, _Values())
    if not tb.body or not isinstance(tb.body[-1], T.Return):
        body.extend(_returning(C.CReturn(C.CCall("rt::none_ref")), unit))     # never into the boxed body below
    return (C.CComment(f"typed body of {tb.qualname} (phase 2): what its guards prove, entered directly; the boxed body below "
                       "runs otherwise"),
            C.CBlock(tuple(body)))
