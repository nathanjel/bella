"""wf4: what an L4 tree must be before it is printed (pipeline/l4/grammar.py). Every name is declared before it is used (the
frame's locals and the unit's names given by the emitter); every call is to a function of the runtime the typed bodies use,
with its number of arguments; a declaration's type is one L4 knows; a `Ref` passed to std::move is not read again until it is
assigned (no use after a move); a `goto` names one of the labels the boxed body has."""
from __future__ import annotations

from collections.abc import Iterable

from pipeline.l4 import grammar as C

# the runtime's functions a typed body calls (runtime/include/bella/runtime.hpp, object.hpp), each with its numbers of arguments
CALLS: dict[str, tuple[int, ...]] = {
    "rt::is_exact_int": (1,), "rt::is_range_type": (1,), "rt::py_mod": (2,), "rt::int_add_i64": (2,), "rt::load_fast": (2,),
    "rt::load_global": (2, 4), "Ref::share": (1,), "Obj::small": (1,), "std::move": (1,), "BELLA_LOOK": (0,), "rt::none_ref": (0,),
    "rt::int_compare": (3,), "rt::add_fast": (2, 3), "rt::sub_fast": (2, 3), "rt::is_function_of": (2,), "rt::as_function": (1,),
    "rt::invoke_moving": (3, 4), "Ref::steal": (1,), "rt::load_global_cell": (4,), "rt::Owned::share": (1,), "rt::Owned::steal": (1,),
    # the methods row (Question 87): attribute and method sites, a class's call entered directly
    "rt::attr_at": (3,), "rt::set_attr_at": (4,), "rt::method_at": (4,), "rt::load_method_owned": (3,), "rt::init_function": (2,),
    "rt::construct_direct": tuple(range(3, 16)), "rt::invoke_method_moving": (3, 4), "BELLA_SITE": (0,), "rt::None": (0,),
    "Obj::of": (1,),
}
METHODS: dict[str, int] = {"get": 0, "is_small": 0, "small_value": 0, "release": 0, "reset": 0, "returning": 0}


class WellFormednessError(Exception):
    pass


MARK = C.CExprStmt(C.CMethod(C.CName("frame"), "returning"))


def _quiet(e: C.CExpr) -> bool:
    """A value made without raising (what a marked frame's return may make): names and integers, moved, shared or taken over,
    an immediate made, None."""
    match e:
        case C.CName() | C.CInt():
            return True
        case C.CCall("std::move" | "Ref::share" | "rt::Owned::share" | "Ref::steal" | "rt::Owned::steal" | "Obj::small"
                     | "rt::none_ref" | "rt::None", args):
            return all(_quiet(a) for a in args)
        case C.CMethod(obj, "get" | "release", ()):
            return _quiet(obj)
    return False


def check(body: tuple[C.CStmt, ...], names: Iterable[str], labels: Iterable[str],
          functions: dict[str, int] | None = None, marked: bool = False) -> None:
    """`names`: what the body may use without declaring it (the frame's locals, `frame`, `M`, the unit's S_ names, GLOBALS and
    its code objects' records); `labels`: the boxed body's labels a goto may name; `functions`: the unit's own functions a
    typed body may call (a direct entry: its number of arguments); `marked`: the frame is a MarkedFrameGuard, so every return
    comes right after `frame.returning()` and returns a value whose making cannot raise (a name, a move or a share of a name,
    None). A qualified name (`rt::CmpOp::Lt`) is the runtime's."""
    errors: list[str] = []
    known = set(names)
    targets = set(labels)
    own = dict(functions or {})

    def use(e: C.CExpr, scope: set[str], moved: set[str]) -> None:
        match e:
            case C.CName(id):
                if id not in scope and "::" not in id and id not in ("true", "false", "nullptr"):
                    errors.append(f"{id} is used where it is not declared")
                if id in moved:
                    errors.append(f"{id} is read after it was moved")
            case C.CCall(fn, args):
                if fn in own:
                    if len(args) != own[fn]:
                        errors.append(f"{fn} takes {own[fn]} arguments, given {len(args)}")
                elif fn not in CALLS:
                    errors.append(f"{fn} is no function a typed body calls")
                elif len(args) not in CALLS[fn]:
                    errors.append(f"{fn} takes {CALLS[fn]} arguments, given {len(args)}")
                for a in args:
                    use(a, scope, moved)
                if fn == "std::move" and len(args) == 1 and isinstance(args[0], C.CName):
                    moved.add(args[0].id)
            case C.CMethod(obj, name, args):
                if METHODS.get(name) != len(args):
                    errors.append(f".{name} is no method a typed body calls with {len(args)} arguments")
                use(obj, scope, moved)
                for a in args:
                    use(a, scope, moved)
                if name == "release" and isinstance(obj, C.CName):
                    moved.add(obj.id)                # Ref::release empties it as a move does
            case C.CBin(_, a, b):
                use(a, scope, moved)
                use(b, scope, moved)
            case C.CNot(a):
                use(a, scope, moved)
            case C.CAddr(id):
                if id not in scope:
                    errors.append(f"&{id}: {id} is no name of the unit")
            case C.CBraced(items):
                for i in items:
                    use(i, scope, moved)

    def block(body: tuple[C.CStmt, ...], outer: set[str], moved: set[str]) -> None:
        scope = set(outer)
        for s in body:
            match s:
                case C.CDecl(ctype, name, init, _):
                    if ctype not in C.CTYPES:
                        errors.append(f"{name} has the type {ctype}, which L4 does not know")
                    if init is not None:
                        use(init, scope, moved)
                    if name in scope and name not in outer:
                        errors.append(f"{name} is declared twice")
                    scope.add(name)
                    moved.discard(name)
                case C.CAssign(target, value):
                    use(value, scope, moved)
                    if target.partition(".")[0] not in scope:      # frame.line: a member of a declared name
                        errors.append(f"{target} is assigned where it is not declared")
                    moved.discard(target)
                case C.CRelease(name):
                    if name not in scope:
                        errors.append(f"{name} is released where it is not declared")
                case C.CExprStmt(e) | C.CReturn(e):
                    use(e, scope, moved)
                    if isinstance(s, C.CReturn) and marked:
                        k = body.index(s)
                        if k == 0 or body[k - 1] != MARK:
                            errors.append("a return of a marked frame comes after no frame.returning()")
                        if not _quiet(e):
                            errors.append("a return of a marked frame makes a value that may raise")
                case C.CIf(cond, then, orelse):
                    use(cond, scope, moved)
                    block(then, scope, set(moved))
                    block(orelse, scope, set(moved))
                case C.CFor(init, steps, body_):
                    inner = set(scope)
                    if init.init is not None:
                        use(init.init, inner, moved)
                    inner.add(init.name)
                    for x in steps:
                        if isinstance(x, C.CStep):
                            if x.name not in inner:
                                errors.append(f"{x.name} is stepped where it is not declared")
                        else:
                            use(x, inner, moved)
                    block(body_, inner, set(moved))
                case C.CGoto(label):
                    if label not in targets:
                        errors.append(f"goto {label}: the boxed body has no such label")
                case C.CBlock(body_):
                    block(body_, scope, moved)
                case C.CBreak() | C.CComment():
                    pass
    block(body, known, set())
    if errors:
        raise WellFormednessError("\n".join(errors))
