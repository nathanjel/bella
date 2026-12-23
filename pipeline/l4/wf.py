"""wf4: what an L4 tree must be before it is printed (pipeline/l4/grammar.py). Every name is declared before it is used (the
frame's locals and the unit's names given by the emitter); every call is to a function of the runtime the typed bodies use,
with its number of arguments; a declaration's type is one L4 knows; a `Ref` passed to std::move is not read again until it is
assigned (no use after a move); a view (`Obj v = n.get()`, held by n's reference) is not read once n is assigned, moved, reset
or let go of, on any path (RL-1235), nor handed where the callee takes a reference (`Ref::steal`, a body entered directly, a
generic call's argument whose bit says it is handed over: review A62); a `goto` names one of the labels the boxed body has."""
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
    "rt::construct_direct": tuple(range(3, 34)), "rt::invoke_method_moving": (3, 4), "BELLA_SITE": (0,), "rt::None": (0,),
    "Obj::of": (1,),
    # the specialised calls of a loop region (Question 89's 1 B) and a typed body (Question 90's 1 B)
    "rt::is_str_type": (1,), "rt::str_call_1": (1,), "rt::is_builtin_call": (1,), "rt::call_builtin_with": (2,),
    "rt::is_exact_list": (1,), "rt::list_append_call": (2,), "rt::setitem": (3,), "rt::bound": (2,),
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
    views: dict[str, str] = {}                    # a view's name: the name whose reference keeps what it names (RL-1235)

    def gone(name: str, moved: set[str]) -> None:
        """`name`'s reference is given up (assigned, moved, reset, let go of): every view of it names what may be freed."""
        moved.update(v for v, of in views.items() if of == name)

    def handed(e: C.CExpr, to: str) -> None:
        """`e` given where the callee takes over a reference: a view has none to give (review A62)."""
        if isinstance(e, C.CName) and e.id in views:
            errors.append(f"{e.id}, a view of {views[e.id]}, is handed to {to}, which takes a reference")

    def use(e: C.CExpr, scope: set[str], moved: set[str]) -> None:
        match e:
            case C.CName(id):
                if id not in scope and "::" not in id and id not in ("true", "false", "nullptr"):
                    errors.append(f"{id} is used where it is not declared")
                if id in moved and id in views:
                    errors.append(f"{id} is read after {views[id]}, whose value it views, was assigned or let go of")
                elif id in moved:
                    errors.append(f"{id} is read after it was moved")
            case C.CCall(fn, args):
                if fn in own or fn in ("Ref::steal", "rt::Owned::steal"):
                    for a in args:
                        handed(a, fn)
                if fn in ("rt::invoke_moving", "rt::invoke_method_moving") and len(args) >= 3 \
                        and isinstance(args[1], C.CBraced) and isinstance(args[2], C.CInt):
                    for at, given in enumerate(args[1].items):
                        if args[2].value >> at & 1:
                            handed(given, fn)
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
                    gone(args[0].id, moved)
            case C.CMethod(obj, name, args):
                if METHODS.get(name) != len(args):
                    errors.append(f".{name} is no method a typed body calls with {len(args)} arguments")
                use(obj, scope, moved)
                for a in args:
                    use(a, scope, moved)
                if name == "release" and isinstance(obj, C.CName):
                    moved.add(obj.id)                # Ref::release empties it as a move does
                if name in ("release", "reset") and isinstance(obj, C.CName):
                    gone(obj.id, moved)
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

    def block(body: tuple[C.CStmt, ...], outer: set[str], moved: set[str], breaks: list[set[str]] | None) -> bool:
        """Checks `body` with `moved` the names moved (or released) on the way in, which it updates to those moved on the
        way out; whether the block falls through (a goto, a return or a break ends it). A break's moved names go to `breaks`,
        the innermost loop's: what follows the loop sees them (review A59, RL-1213)."""
        scope = set(outer)
        for k, s in enumerate(body):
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
                    if ctype == "Obj" and isinstance(init, C.CMethod) and init.name == "get" and isinstance(init.obj, C.CName):
                        views[name] = init.obj.id
                case C.CAssign(target, value):
                    use(value, scope, moved)
                    if target.partition(".")[0] not in scope:      # frame.line: a member of a declared name
                        errors.append(f"{target} is assigned where it is not declared")
                    moved.discard(target)
                    gone(target, moved)
                case C.CRelease(name):
                    if name not in scope:
                        errors.append(f"{name} is released where it is not declared")
                    moved.add(name)                  # empty until assigned, as after a move
                    gone(name, moved)
                case C.CExprStmt(e):
                    use(e, scope, moved)
                case C.CReturn(e):
                    use(e, scope, moved)
                    if marked:
                        if k == 0 or body[k - 1] != MARK:
                            errors.append("a return of a marked frame comes after no frame.returning()")
                        if not _quiet(e):
                            errors.append("a return of a marked frame makes a value that may raise")
                    return False
                case C.CIf(cond, then, orelse):
                    use(cond, scope, moved)
                    after_then, after_else = set(moved), set(moved)
                    through_then = block(then, scope, after_then, breaks)
                    through_else = block(orelse, scope, after_else, breaks)
                    if not (through_then or through_else):
                        return False
                    moved.clear()                    # what either arm that falls through moved is moved after the if
                    moved.update((after_then if through_then else set()) | (after_else if through_else else set()))
                case C.CFor(init, steps, body_):
                    inner = set(scope)
                    if init.init is not None:
                        use(init.init, inner, moved)
                    inner.add(init.name)
                    # a turn starts with what was moved before the loop or by the end of an earlier turn: to a fixed point,
                    # quietly, then once more with the errors kept
                    start = set(moved)
                    while True:
                        turn = set(start)
                        turn_breaks: list[set[str]] = []
                        kept = len(errors)
                        through = block(body_, inner, turn, turn_breaks)
                        del errors[kept:]
                        grown = start | (turn if through else set())
                        if grown == start:
                            break
                        start = grown
                    turn, turn_breaks = set(start), list[set[str]]()
                    for x in steps:
                        if isinstance(x, C.CStep):
                            if x.name not in inner:
                                errors.append(f"{x.name} is stepped where it is not declared")
                        else:
                            use(x, inner, start)
                    block(body_, inner, turn, turn_breaks)
                    if not turn_breaks:              # no way out but a goto or a return
                        return False
                    moved.clear()
                    moved.update(set().union(*turn_breaks))
                case C.CGoto(label):
                    if label not in targets:
                        errors.append(f"goto {label}: the boxed body has no such label")
                    return False
                case C.CBlock(body_):
                    if not block(body_, scope, moved, breaks):
                        return False
                case C.CBreak():
                    if breaks is not None:
                        breaks.append(set(moved))
                    return False
                case C.CComment():
                    pass
        return True
    block(body, known, set(), None)
    if errors:
        raise WellFormednessError("\n".join(errors))
