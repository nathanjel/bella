"""Question 111, step 3. Ordinary boxed paths, including the slow arms of windows.

A site is the source occurrence, expanded at each textual copy. Interns and global
indices stay keyed by spelling until unit numbering. Keep constants themselves,
including NaN identity and every bit, through to the unit's constant pool.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple

from pipeline.l2 import grammar as G
from pipeline.l4.joins import Entry
from pipeline.l4.layout import Layout, Path, blocks
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register


class Contract(NamedTuple):
    name: str
    signature: str
    result: str = "Ref"
    raises: str = "before result"
    reenters: bool = True
    ownership: str = "borrow"
    frame: str = "keep"


class H(Enum):
    """Obj arguments borrow unless explicitly handed. Ref& names an owner.
    Braces delimit initializer lists. Re-entry includes possible finalizers."""
    LINE = Contract("line", "int", "void", "never", False, frame="set")
    ENCLOSING = Contract("enclosing_line", "int", "void", "never", False, frame="set both")
    OMIT = Contract("omit", "", "void", "never", False)
    BOUND = Contract("bound", "Ref& text", "void", "unbound", False)
    FAST = Contract("load_fast", "Ref& text", raises="unbound", reenters=False, ownership="share")
    SHARE = Contract("share", "Obj", "Ref", "never", False, "share")
    STORE = Contract("assign", "Ref& Ref", "void", "never", True, "install then drop")
    RESET = Contract("reset", "Ref&", "void", "never", True, "drop")
    HELD = Contract("release_held", "Ref&", "void", "never", False, "drop held")
    DELETE = Contract("delete_fast", "Ref& text", "void", "unbound", True, "clear then drop")
    DEREF = Contract("load_deref", "Ref& text bool")
    GLOBAL = Contract("load_global", "M [index] name")
    MODULE = Contract("load_module_name", "M [index] name")
    NAME = Contract("load_name", "namespace M name")
    CLASS = Contract("load_classdict", "namespace M name")
    CLASS_FREE = Contract("load_classdict_free", "namespace name Ref& text")
    STORE_DEREF = Contract("store_deref", "Ref& Ref", "void", "after transfer", ownership="consume")
    STORE_GLOBAL = Contract("store_global", "M [index] name Ref", "void", "after transfer", ownership="consume")
    STORE_MODULE = Contract("store_module_name", "M index name Ref", "void", "after transfer", ownership="consume")
    STORE_NAME = Contract("store_name", "namespace name Ref", "void", "after transfer", ownership="consume")
    DEL_DEREF = Contract("delete_deref", "Ref& text bool", "void", ownership="clear then drop")
    DEL_GLOBAL = Contract("delete_global", "M [index] name", "void", ownership="delete")
    DEL_MODULE = Contract("delete_module_name", "M index name", "void", ownership="delete")
    DEL_NAME = Contract("delete_name", "namespace name", "void", ownership="delete")
    BUILTIN = Contract("builtin", "text")
    ARITH = Contract("arith", "<BinOp> Obj Obj")
    IARITH = Contract("arith", "<BinOp,true> Obj Obj")
    BINARY = Contract("binary", "BinOp Obj Obj")
    INPLACE = Contract("inplace", "BinOp Obj Obj")
    NEG = Contract("unary_neg", "Obj")
    POS = Contract("unary_pos", "Obj")
    INVERT = Contract("unary_invert", "Obj")
    ORDER = Contract("order", "<CmpOp> Obj Obj")
    COMPARE = Contract("compare", "CmpOp Obj Obj")
    IS = Contract("is_here", "Obj Obj", "Ref", "never", False)
    IS_NOT = Contract("!is_here", "Obj Obj", "Ref", "never", False)
    TRUTH = Contract("truth_ref", "Obj")
    TEST = Contract("truth_here", "Obj", "bool")
    BOOL = Contract("bool", "bool", "bool", "never", False)
    NOT = Contract("!", "bool", "bool", "never", False)
    NOT_OBJ = Contract("!is_true_obj", "Obj", "bool", "never", False)
    BOX = Contract("boolean", "bool", "Ref", "never", False)
    BOX_NOT = Contract("boolean_not", "bool", "Ref", "never", False)
    BOX_NOT_OBJ = Contract("boolean_not_obj", "Obj", "Ref", "never", False)
    GETITEM = Contract("subscript", "Obj Obj")
    LIST_END = Contract("list_end", "Obj Obj SeqEnd*", "Ref or empty", "before result or exact list miss in output")
    SLOT_EXIT = Contract("slot_exit", "populated SeqEnd*", "return empty Ref", "never",
                         ownership="unwind temporaries then stack", frame="exceptional")
    SETITEM = Contract("store_subscript", "Obj Obj Obj", "void")
    DELITEM = Contract("delitem", "Obj Obj", "void")
    UNPACK = Contract("unpack", "Obj Ref[] int", "void", "before source drop", ownership="drop source then move items")
    NEXT = Contract("for_next", "Obj", "Ref or end")
    INLINED = Contract("inlined", "entry M Ref Obj*", raises="after transfer", ownership="consume iterator")
    ITER = Contract("iter", "Obj")
    INVOKE = Contract("invoke", "Obj {Obj}")
    KW = Contract("invoke_kw", "Obj {Obj} {name}")
    MOVING = Contract("invoke_moving", "Obj {Obj} mask [callable]", raises="after handover", ownership="Handed")
    KW_MOVING = Contract("invoke_kw_moving", "Obj {Obj} {name} mask [callable]", raises="after handover", ownership="Handed")
    METHOD_CALL = Contract("invoke_method_moving", "Obj {Obj} mask [callable]", raises="after handover", ownership="Handed/self")
    KW_METHOD = Contract("invoke_kw_method_moving", "Obj {Obj} {name} mask [callable]", raises="after handover", ownership="Handed/self")
    EX = Contract("call_ex", "Obj Obj Obj [mask]", raises="after handover", ownership="Hold")
    METHOD = Contract("load_method", "Ref& name site", ownership="keep or empty receiver")
    GETATTR = Contract("getattr", "Obj name site")
    SETATTR = Contract("setattr", "Obj name Obj site", "void")
    DELATTR = Contract("delattr", "Obj name", "void")
    STATE_METHOD = Contract("state_get_load", "Ref& name", ownership="empty receiver on success")
    STATE_GET = Contract("state_get", "Obj name")
    STATE_SET = Contract("state_set", "Obj name Obj", "void")
    STATE_DEL = Contract("state_del", "Obj name", "void")
    LIST = Contract("build_list", "{Obj}")
    TUPLE = Contract("build_tuple", "{Obj}")
    SET = Contract("build_set", "{Obj}")
    FOLDED = Contract("build_folded_set", "{Obj}")
    MAP = Contract("build_map", "{Obj} {Obj}")
    MAP_AT = Contract("build_map_at", "shape {Obj} {Obj}")
    SET_ADD = Contract("set_add", "Obj Obj", "void")
    SET_UPDATE = Contract("set_update", "Obj Obj", "void")
    APPEND = Contract("list_append", "Obj Obj", "void")
    EXTEND = Contract("list_extend_star", "Obj Obj", "void")
    TO_TUPLE = Contract("list_to_tuple", "Obj")
    UPDATE = Contract("dict_update", "Obj Obj", "void")
    MERGE = Contract("dict_merge", "Obj Obj Obj", "void")
    ASYNC_SPECIAL = Contract("async_special", "Obj Obj")
    MAKE_CELL = Contract("make_cell", "")
    ASYNC_ITER = Contract("async_iter", "Ref", ownership="consume source")
    TRACEBACK = Contract("exception_traceback_get", "Obj", raises="never", reenters=False, ownership="share")
    SLICE = Contract("build_slice", "Obj Obj Obj")
    STAR = Contract("prep_reraise_star_from", "handler Obj Obj", ownership="consume original")
    RUNTIME = Contract("runtime_call", "text namespace M {Obj} [{name} {Obj}]")
    INTRINSIC = Contract("intrinsic_call", "cache text {Obj} [{name} {Obj}]")
    FUNCTION = Contract("make_function", "code entry M Obj Obj {Obj} Obj")


class Arg(NamedTuple):
    mode: str
    key: str | int | G.Const | None = None
    logical: int = 0


type Arguments = tuple[Arg | tuple[Arg, ...], ...]


@dataclass(frozen=True, slots=True)
class SlotExit:
    helper: H
    refs: tuple[int, ...]           # physical live owners, in destructor order
    stack: tuple[str, ...]          # hidden owners dropped before the frame
    fail_frame: bool                # a marked guard already defaults to failure


@dataclass(frozen=True, slots=True)
class Row:
    helper: H
    args: Arguments = ()
    operator: str = ""
    site: Path | None = None
    mask: int | None = None
    callable: bool = False
    cleanup: tuple[int, ...] = ()  # unclaimed positions on either exit, callable -1 last
    order: tuple[int, ...] = ()      # pool discovery permutation, empty for left to right
    dest: Arg | None = None
    line: int | None = None        # most recent Line in this straight stretch, else inherited
    releases: tuple[int, ...] = ()  # immediately following Release rows in execution order
    early: SlotExit | None = None


@dataclass(frozen=True)
class Table:
    code_path: Path
    rows: dict[Path, Row]
    index: dict[int, Path]


@dataclass(frozen=True)
class Context:
    code: G.Code
    layout: Layout
    frame: G.Code                  # first non-inlined enclosing frame, for free vs cell errors
    cells: bool
    inlined: bool
    identity: bool
    state: frozenset[str]
    entry: Entry | None = None


_BINARY = dict(zip("+ - * / // % ** << >> & | ^ @".split(),
                   "Add Sub Mul TrueDiv FloorDiv Mod Pow LShift RShift And Or Xor MatMul".split(), strict=True))
COMPARE = {"<": "Lt", "<=": "Le", "==": "Eq", "!=": "Ne", ">": "Gt", ">=": "Ge", "in": "In", "not in": "NotIn",
           "is": "Is", "is not": "IsNot", "not-in": "NotIn", "is-not": "IsNot"}
_NAMESPACE = {"import_name", "import_from", "class_module", "import_star", "setup_annotations"}
_MODULE, _NS = Arg("module"), Arg("namespace")


def binding(ctx: Context, r: G.NameRef, action: str, *value: Arg) -> tuple[H, Arguments]:
    """The same ABI for source names and the emitter's synthetic handler cleanup."""
    n = r.id
    local, text, name = Arg("local", n), Arg("text", n), Arg("intern", n)
    if r.kind == "local":
        if value:
            return H.STORE, (local, *value)
        return (H.FAST if action == "load" else H.DELETE), (local, text)
    if r.kind in ("cell", "free"):
        if value:
            return H.STORE_DEREF, (local, *value)
        free = r.kind == "free" and (ctx.code is ctx.frame or n in ctx.frame.freevars)
        return (H.DEREF if action == "load" else H.DEL_DEREF), (local, text, Arg("true" if free else "false"))
    if r.kind == "classdict" and action == "load":
        ns = _NS if r.mapping == "locals" else Arg("contents", "__classdict__")
        if r.then == "global":
            return H.CLASS, (ns, _MODULE, name)
        return H.CLASS_FREE, (ns, name, local, text)
    module = ctx.cells and ctx.code.kind == "module" or (action == "load" and r.mapping == "module")
    if r.kind == "global" or (r.kind == "name" and module):
        helpers = ((H.GLOBAL, H.STORE_GLOBAL, H.DEL_GLOBAL) if r.kind == "global"
                   else (H.MODULE, H.STORE_MODULE, H.DEL_MODULE))
        return helpers[("load", "store", "delete").index(action)], (_MODULE, Arg("cell", n) if ctx.cells else name, *value)
    if r.kind == "name":
        if action == "load":
            return H.NAME, (_NS, _MODULE, name)
        return (H.STORE_NAME if value else H.DEL_NAME), (_NS, name, *value)
    from pipeline.l1.grammar import Unsupported
    prep = {"load": "of", "store": "to", "delete": "of"}[action]
    raise Unsupported(f"the C++ emitter: a {r.kind} {action} {prep} {n}")


class _Plan:
    def __init__(self, ctx: Context) -> None:
        self.ctx, self.layout = ctx, ctx.layout

    def arg(self, x: G.Atom | None, mode: str = "read") -> Arg:
        if x is None:
            return Arg("unset")
        if isinstance(x, G.Const):
            return Arg("share" if mode == "move" else "constant", x)
        n = x.n
        if n in self.layout.views:
            assert mode == "read"
            return Arg("view", self.layout.views[n], n)
        return Arg("bool" if n in self.layout.truths else mode, self.layout.slots[n], n)

    def select(self, s: G.Stmt, path: Path, line: int | None, releases: tuple[int, ...]) -> Row | None:
        a, layout = self.arg, self.layout
        dest = a(s.t, "slot") if isinstance(s, G.Let) and s.t.n not in layout.views else None
        machine = dest is not None and dest.mode == "bool"

        def row(h: H, args: Arguments = (), operator: str = "", *, site: bool = False,
                moves: tuple[int, ...] | None = None, order: tuple[int, ...] = (), early: SlotExit | None = None) -> Row:
            mask = None if moves is None else sum(1 << i for i in moves if i >= 0)
            return Row(h, args, operator, path if site else None, mask, moves is not None and -1 in moves,
                       tuple(sorted(moves, reverse=True)) if moves else (), order, dest, line, releases, early)

        if isinstance(s, G.Line):
            return row(H.ENCLOSING if self.ctx.inlined else H.LINE)
        if isinstance(s, G.Release):
            if s.t.n in layout.views or s.t.n in layout.truths:
                return row(H.OMIT)
            return row(H.HELD if s.held else H.RESET, (a(s.t, "slot"),))
        if isinstance(s, G.Unpack):
            return row(H.UNPACK, (a(s.value, "unpack"), Arg("star", s.star), tuple(a(t, "slot") for t in s.targets)))
        if isinstance(s, G.Store):
            return row(*binding(self.ctx, s.ref, "store", a(s.value, "move")))
        if isinstance(s, G.Delete):
            return row(*binding(self.ctx, s.ref, "delete"))
        if not isinstance(s, (G.Let, G.Do)):
            return None
        o = s.op
        match o:
            case G.Load(r):
                if isinstance(s, G.Let) and s.t.n in layout.views:
                    return row(H.OMIT) if path in layout.bound else row(H.BOUND, (Arg("local", r.id), Arg("text", r.id)))
                if path in layout.bound:
                    return row(H.SHARE, (Arg("get", r.id),))
                return row(*binding(self.ctx, r, "load"))
            case G.Copy(x):
                return row(H.BOOL if machine else H.SHARE, (a(x),))
            case G.Locals():
                return row(H.SHARE, (_NS,))
            case G.CellOf(r):
                return row(H.SHARE, (Arg("get", r.id),))
            case G.Builtin(name):
                return row(H.BUILTIN, (Arg("text", name),))
            case G.Binary(op, x, y) | G.InPlace(op, x, y):
                token = op.rstrip("=")
                aug = isinstance(o, G.InPlace)
                h = (H.IARITH if aug else H.ARITH) if token in {"+", "-", "*", "/", "//", "%", "**"} else (
                    H.INPLACE if aug else H.BINARY)
                return row(h, (a(x), a(y)), _BINARY[token])
            case G.Unary(op, x):
                return row({"-": H.NEG, "+": H.POS, "~": H.INVERT}[op], (a(x),))
            case G.Not(x):
                native = isinstance(x, G.Temp) and x.n in layout.truths
                return row((H.NOT if native else H.NOT_OBJ) if machine else (H.BOX_NOT if native else H.BOX_NOT_OBJ), (a(x),))
            case G.Truth(x):
                if isinstance(x, G.Temp) and x.n in layout.truths:
                    return row(H.BOOL if machine else H.BOX, (a(x),))
                if machine and isinstance(x, G.Const) and type(x.value) is bool:
                    return row(H.BOOL, (Arg("true" if x.value else "false"),))
                return row(H.TEST if machine else H.TRUTH, (a(x),))
            case G.Compare(op, x, y):
                if self.ctx.identity and op in ("is", "is-not"):
                    return row(H.IS if op == "is" else H.IS_NOT, (a(x), a(y)))
                return row(H.ORDER if op in ("<", "<=", "==", "!=", ">", ">=") else H.COMPARE, (a(x), a(y)), COMPARE[op])
            case G.GetItem(x, y):
                entry = self.ctx.entry
                if entry and entry.end and path in entry.end.paths:
                    refs = tuple(layout.slots[n] for n in layout.steps[path].unwind)
                    exit_row = SlotExit(H.SLOT_EXIT, refs, layout.stack, not entry.marked)
                    return row(H.LIST_END, (a(x), a(y), Arg("output")), early=exit_row)
                return row(H.GETITEM, (a(x), a(y)))
            case G.SetItem(x, y, z) | G.MapAdd(x, y, z):
                return row(H.SETITEM, (a(x), a(y), a(z)))
            case G.DelItem(x, y):
                return row(H.DELITEM, (a(x), a(y)))
            case G.ForNext(x):
                return row(H.NEXT, (a(x),))
            case G.CallInlined(code, closure, it):
                return row(H.INLINED, (Arg("entry", id(code)), _MODULE, a(it, "move"), *map(a, closure)))
            case G.Iter(x):
                return row(H.ITER, (a(x),))
            case G.Call(f, args, kw, _, method):
                moved = layout.moves[path]
                given = (*args, *(v for _, v in kw))
                values = tuple(a(v, "hand" if i in moved else "read") for i, v in enumerate(given))
                names = (tuple(Arg("intern", k) for k, _ in kw),) if kw else ()
                if method:
                    h = H.KW_METHOD if kw else H.METHOD_CALL
                elif moved:
                    h = H.KW_MOVING if kw else H.MOVING
                else:
                    h = H.KW if kw else H.INVOKE
                return row(h, (a(f, "hand" if -1 in moved else "read"), values, *names),
                           moves=moved, order=(1, 0, 2) if kw else (1, 0))
            case G.CallEx(f, star, kwargs):
                moved = layout.moves[path]
                return row(H.EX, (a(f), a(star, "hand" if 0 in moved else "read"),
                                  a(kwargs, "hand" if 1 in moved else "read")), moves=moved)
            case G.GetAttr(obj, name, _, method):
                field = name in self.ctx.state
                h = (H.STATE_METHOD if method else H.STATE_GET) if field else (H.METHOD if method else H.GETATTR)
                return row(h, (a(obj, "slot" if method else "read"), Arg("intern", name)), site=not field)
            case G.SetAttr(obj, name, value):
                field = name in self.ctx.state
                return row(H.STATE_SET if field else H.SETATTR, (a(obj), Arg("intern", name), a(value)), site=not field)
            case G.DelAttr(obj, name):
                return row(H.STATE_DEL if name in self.ctx.state else H.DELATTR, (a(obj), Arg("intern", name)))
            case G.BuildList(items) | G.BuildTuple(items) | G.BuildSet(items):
                h = H.LIST if isinstance(o, G.BuildList) else H.TUPLE if isinstance(o, G.BuildTuple) else (
                    H.FOLDED if o.folded else H.SET)
                return row(h, (tuple(map(a, items)),))
            case G.BuildMap(keys, vals):
                texts = {k.value for k in keys if isinstance(k, G.Const) and type(k.value) is str}
                shape = bool(keys) and len(texts) == len(keys)
                return row(H.MAP_AT if shape else H.MAP, (tuple(map(a, keys)), tuple(map(a, vals))), site=shape)
            case G.SetAdd(x, y) | G.SetUpdate(x, y) | G.ListAppend(x, y) | G.ListExtend(x, y) | G.DictUpdate(x, y):
                return row({G.SetAdd: H.SET_ADD, G.SetUpdate: H.SET_UPDATE, G.ListAppend: H.APPEND,
                            G.ListExtend: H.EXTEND, G.DictUpdate: H.UPDATE}[type(o)], (a(x), a(y)))
            case G.ListToTuple(x):
                return row(H.TO_TUPLE, (a(x),))
            case G.DictMerge(x, y, z):
                return row(H.MERGE, (a(x), a(y), a(z)))
            case G.Runtime("async_special", (x, y), ()):
                return row(H.ASYNC_SPECIAL, (a(x), a(y)))
            case G.Runtime("make_cell", (), ()):
                return row(H.MAKE_CELL)
            case G.Runtime("load_deref", (G.Temp() as cell, G.Const(str(name))), ()):
                return row(H.DEREF, (a(cell, "slot"), Arg("text", name), Arg("false")))
            case G.Runtime("async_iter", (x,), ()):
                return row(H.ASYNC_ITER, (a(x, "move"),))
            case G.Runtime("exception_traceback", (x,), ()):
                return row(H.TRACEBACK, (a(x),))
            case G.Runtime("slice", (x, y, z), ()):
                return row(H.SLICE, (a(x), a(y), a(z)))
            case G.Runtime("prep_reraise_star", (x, y), ()):
                return row(H.STAR, (Arg("handler"), a(x), a(y)))
            case G.Runtime(name, args, kw):
                groups: tuple[tuple[Arg, ...], ...] = (tuple(map(a, args)),)
                if kw:
                    groups += (tuple(Arg("intern", k) for k, _ in kw), tuple(a(v) for _, v in kw))
                if name in _NAMESPACE:
                    ns = _NS if self.ctx.code.kind in ("module", "classbody") else Arg("unset")
                    return row(H.RUNTIME, (Arg("text", name), ns, _MODULE, *groups),
                               order=(4, 5, 0, 1, 2, 3) if kw else ())
                return row(H.INTRINSIC, (Arg("text", name), *groups), site=True, order=(2, 3, 0, 1) if kw else ())
            case G.MakeFunction(code, defaults, kwdefaults, closure, annotate):
                return row(H.FUNCTION, (Arg("function", id(code)), _MODULE, a(defaults), a(kwdefaults),
                                        tuple(map(a, closure)), a(annotate)), order=(4, 0, 1, 2, 3, 5))
        return None


@register(PassSpec(
    name="operations", source=Level.L2, target=Level.L4,
    requires=frozenset({Fact.LAYOUT, Fact.JOINS, Fact.LIFETIMES_EXPLICIT}), produces=frozenset({Fact.OPERATIONS}),
    obligations=(
        Obligation("wf", "Every ordinary boxed helper receives its ordered inputs in the ABI modes it requires."),
        Obligation("semantics", "Preserve frame lines, result placement, calls and release order."),
        Obligation("fact_sound", "Require L2 moves and checked layout locations for all borrowed and transferred operands."),
        Obligation("terminates", "Finite traversal of statement lists and operands."),
    ), status="tested", discharge=Discharge.TESTED,
    evidence=("validation/tests/test_async_passes.py", "validation/tests/test_operations_plan.py", "refmodel/tests/test_operations.py",
              "pipeline/tests/test_operations_compiled.py", "make slice"),
))
def operations(ctx: Context) -> Table:
    plan = _Plan(ctx)
    rows: dict[Path, Row] = {}
    index: dict[int, Path] = {}
    for prefix, body, _ in blocks(ctx.code.body):
        line = None
        for i, s in enumerate(body):
            if isinstance(s, G.Line):
                line = s.n
            path = (*prefix, i)
            releases: list[int] = []
            if not isinstance(s, G.Release):
                j = i + 1
                while j < len(body) and isinstance(drop := body[j], G.Release):
                    releases.append(drop.t.n)
                    j += 1
            r = plan.select(s, path, line, tuple(releases))
            if r is not None:
                rows[path] = r
                index[id(s)] = path
            else:
                line = None
    return Table(ctx.layout.code_path, rows, index)
