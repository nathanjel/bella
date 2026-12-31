"""to-anf: L1 to L2 (docs/l2.md sections 4 and 7), with resolve-names' decisions.

Every L1 expression becomes a sequence of `Let`s in Python's evaluation order, each one named
operation; every name access becomes the instruction CPython's compiler would emit for it. The
construction orders that CPython's code generator fixes, and that eval1 already follows, are kept
step for step: a call's arguments (codegen_call_helper_impl: a lone `*x` made a tuple only at the
call, runs of keywords built into a dict and merged), displays (starunpack_helper: built at the
first starred item, or empty above 30 items) and dict displays (runs of pairs as sub-dicts, a run
above 15 pairs built pair by pair).

The output has no `Release`s yet (that is the `lifetimes` pass): it satisfies `wf2` with
`lifetimes=False`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pipeline.host import __builtins__ as __builtins__, dataclasses
from pipeline.l1 import grammar as L
from pipeline.l1.captures import store_order
from pipeline.l2 import grammar as G
from pipeline.l2.resolve import Scope, Scopes, co_cellvars, co_varnames, expression_temporary, moved_on_use, resolve
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register
from pipeline.typevocab import admits as type_admits
from pipeline.typevocab import subtype

STACK_USE_GUIDELINE = 30        # _PY_STACK_USE_GUIDELINE (Include/internal/pycore_compile.h)

# intrinsics that eval1 serves with the running frame's context; the rest are plain values
FRAME_INTRINSICS = ("type_params", "generic_class", "typealias", "setup_annotations", "import_name", "import_star", "class_module")

# intrinsics lowered to their operation, with their operands' count: LIST_APPEND, SET_ADD, MAP_ADD (D7)
_ADDS = {"list_append": 2, "set_add": 2, "map_add": 3}


@dataclass
class _Block:
    stmts: list[G.Stmt] = field(default_factory=list)


class _Code:
    """Lowers one scope (module, function, lambda or class body) to one code object."""

    def __init__(self, scopes: Scopes, scope: Scope) -> None:
        self.scopes = scopes
        self.scope = scope
        self.n = 0
        self.blocks: list[_Block] = [_Block()]
        self.line = 0                            # last Line on every path here, or 0 if unknown
        self.closing = False                     # a fallthrough can supply the class epilogue's line
        self.break_closes = False                # a break can reach it through a finally
        self.expr_line = 0                       # the line of the expression being lowered: each operation says it (G15 #2)
        self.expression_temps: dict[str, G.Atom] = {}       # chained-comparison operands: temporaries
        # the temporaries of a chain's middle operands not yet evaluated, numbered when the chain is entered (number_chain)
        self.chain_temps: dict[str, G.Temp] = {}
        # an inlined comprehension's helper (PEP 709), by the name the frontend stores it under: its definition makes nothing,
        # and its one call runs its code directly (D12's B), so the name is no variable of this code
        self.inlined: dict[str, L.FunctionDef] = {}
        self.extra: list[str] = []
        self.frame_names = set(scope.scopes)
        self.shadows: list[tuple[str, str, str, bool]] = []
        self.private_cells: set[str] = set()
        self.bindings: dict[str, G.NameRef] = {}
        # the oracle's types (phase 2's C1): a temporary's, by its number, from the expression whose value it holds; written
        # on every occurrence of it when the code is built (_retyped)
        self.types: dict[int, str] = {}

    # ---- emission ------------------------------------------------------------------------------

    @property
    def out(self) -> list[G.Stmt]:
        return self.blocks[-1].stmts

    def emit(self, s: G.Stmt) -> None:
        self.out.append(s)

    def temp(self) -> G.Temp:
        self.n += 1
        return G.Temp(self.n)

    def let(self, op: G.Op, *, positioned: bool = True) -> G.Temp:
        # an operation's line is its expression's, as CPython's instruction carries its own location: a call on the second line of
        # a statement is charged to that line (a traceback, a warning's stacklevel); its operands may have said other lines first
        if positioned:
            self.at(self.expr_line)
        t = self.temp()
        self.emit(G.Let(t, op))
        return t

    def sub(self, stmts: tuple[L.Stmt, ...], *, closing: bool = False) -> tuple[G.Stmt, ...]:
        self.blocks.append(_Block())
        self.block(stmts, closing=closing)
        return tuple(self.blocks.pop().stmts)

    def capture(self) -> None:
        self.blocks.append(_Block())

    def captured(self) -> tuple[G.Stmt, ...]:
        return tuple(self.blocks.pop().stmts)

    def at(self, line: int) -> None:
        if line and line != self.line:
            self.line = line
            self.emit(G.Line(line))

    def again_at(self, line: int) -> None:
        """A point reached again from later lines: it says its line even if the code above did."""
        self.line = 0
        self.at(line)

    def join_line(self, other: int) -> None:
        """Only a line in force on both edges can suppress the next Line. In particular
        a constant arm emits no Line of its own and inherits the test's, not its sibling's."""
        if self.line != other:
            self.line = 0

    def loop(self, body: tuple[G.Stmt, ...], holds: tuple[G.Temp, ...], end_line: int, orelse: tuple[L.Stmt, ...]) -> None:
        # Only exhaustion reaches else. A break skips it, possibly through a finally.
        self.line = end_line
        self.emit(G.Loop(body, holds, self.sub(orelse, closing=self.closing)))
        if G.leaves_by(body, G.Break):
            self.line = 0

    def loop_body(self, body: tuple[L.Stmt, ...]) -> None:
        outer, self.break_closes = self.break_closes, self.closing
        self.block(body)
        self.break_closes = outer

    def ref(self, name: str, ctx: str = "load") -> G.NameRef:
        if name in self.bindings:
            return self.bindings[name]
        return self.scopes.ref(self.scope, name, ctx)

    def into(self, a: G.Atom, t: G.Temp) -> None:
        """Make `t` hold `a`: rename the Let that just produced it, or copy."""
        last = self.out[-1] if self.out else None
        if isinstance(a, G.Temp) and isinstance(last, G.Let) and last.t == a:
            self.out[-1] = G.Let(t, last.op)
        else:
            self.emit(G.Let(t, G.Copy(a)))

    # ---- code objects --------------------------------------------------------------------------

    def build(self, node: L.Module | L.FunctionDef | L.Lambda | L.ClassBody) -> G.Code:
        s = self.scope
        params: tuple[G.Param, ...] = ()
        doc: str | None = None
        kind = "module"
        if isinstance(node, L.Module):
            if node.mode == "eval" and node.body and isinstance(node.body[-1], L.ExprStmt):
                # a staged eval: the value is the last statement's (pipeline/l1/staged.py)
                *helpers, last = node.body
                self.block(tuple(helpers))
                assert isinstance(last, L.ExprStmt)
                self.at(last.line)
                self.emit(G.Return(self.expr(last.value)))
            else:
                self.block(node.body)
            name = "<module>"
        elif isinstance(node, L.ClassBody):
            kind = "classbody"
            if s.needs_classdict:
                # LOAD_LOCALS; STORE_DEREF __classdict__, before anything else the body does, at its first line
                first = next((st.line for st in node.body if st.line), 0)
                self.at(first)
                self.emit(G.Store(G.NameRef("cell", "__classdict__"), self.let(G.Locals())))
            self.block(node.body, closing=True)
            name = node.qualname.rsplit(".", 1)[-1]
        elif isinstance(node, L.Lambda):
            kind = "generator" if node.kind == "generator" else "lambda"
            params = tuple(G.Param(p.name, p.kind, p.public) for p in node.params)
            self.block(node.prelude)
            self.at(node.line)
            value = self.expr(node.body)
            self.emit(G.Return(value))
            name = "<lambda>"
        else:
            kind = node.kind
            params = tuple(G.Param(p.name, p.kind, p.public) for p in node.params)
            doc = node.docstring
            self.block(node.body)
            if G.falls_through(self.out):
                self.emit(G.Return(G.Const(None)))
            name = node.name
        slots = tuple(n for n in (*s.varnames, *self.extra) if n not in self.inlined)
        return G.Code(
            name=name, qualname=s.qualname, kind=kind, params=params,
            varnames=slots, cellvars=s.cellvars, freevars=s.freevars,
            body=_retyped(tuple(self.out), self.types) if self.types else tuple(self.out), first_line=getattr(node, "first_line", 0) or getattr(node, "line", 0), docstring=doc,
            classcell=isinstance(node, L.ClassBody) and s.needs_class_cell,
            annotation=isinstance(node, L.FunctionDef) and node.annotation,
            classdict=isinstance(node, L.FunctionDef) and node.classdict,
            meta=(("hidden", frozenset(n for n in slots if n in s.synthetic)),
                  ("needs_classdict", s.needs_classdict),
                  *((("shadows", tuple(self.shadows)),) if self.shadows else ()),
                  ("inlined", isinstance(node, L.FunctionDef) and node.inlined),
                  ("frame_file", node.frame_file if isinstance(node, L.FunctionDef) else ""),
                  ("co_varnames", co_varnames(s)), ("co_cellvars", co_cellvars(s))))

    def child(self, node: L.FunctionDef | L.Lambda | L.ClassBody) -> G.Code:
        return _Code(self.scopes, self.scopes.of(node)).build(node)

    def make_function(self, node: L.FunctionDef | L.Lambda | L.ClassBody) -> G.Temp:
        """MAKE_FUNCTION: defaults in parameter order (positional, then keyword-only), then the
        annotate function, then the function with its closure."""
        defaults: G.Atom | None = None
        kwdefaults: G.Atom | None = None
        annotate: G.Atom | None = None
        if not isinstance(node, L.ClassBody):
            pos = [p for p in node.params if p.default is not None and p.kind in ("positional-only", "positional-or-keyword")]
            kwo = [p for p in node.params if p.default is not None and p.kind == "keyword-only"]
            if pos:
                defaults = self.let(G.BuildTuple(tuple(self.expr(p.default) for p in pos if p.default is not None)))
            if kwo:
                values = [self.expr(p.default) for p in kwo if p.default is not None]
                kwdefaults = self.let(G.BuildMap(tuple(G.Const(p.name) for p in kwo), tuple(values)))
            if isinstance(node, L.FunctionDef) and node.annotate is not None:
                annotate = self.make_function(node.annotate)
        code = self.child(node)
        closure = tuple(self.closure_cell(n) for n in code.freevars)
        return self.let(G.MakeFunction(code, defaults, kwdefaults, closure, annotate))

    def closure_cell(self, name: str) -> G.Temp:
        ref = self.cell_ref(name)
        return self.let(G.Load(ref) if ref.id in self.private_cells else G.CellOf(ref))

    def cell_ref(self, name: str) -> G.NameRef:
        """The cell this scope holds for `name`, to pass to a closure (LOAD_CLOSURE)."""
        if name in self.bindings:
            return self.bindings[name]
        if name in self.scope.cellvars:
            return G.NameRef("cell", name)
        if name in self.scope.freevars:
            return G.NameRef("free", name)
        raise KeyError(f"to-anf: {self.scope.qualname} has no cell for {name!r} to pass on")

    # ---- statements ----------------------------------------------------------------------------

    def block(self, stmts: tuple[L.Stmt, ...], *, closing: bool = False) -> None:
        # The frontend gives the epilogue and synthetic cleanup line zero. Only
        # the last positioned statement (and its tails) can leave a line there.
        outer = self.closing
        last = max((i for i, st in enumerate(stmts) if st.line), default=0) if closing else len(stmts)
        for i, st in enumerate(stmts):
            if self.out and not G.falls_through(self.out):
                # unreachable: CPython compiles it and drops the code; its names were resolved
                # with the rest, so only the statements go (review 2026-11-02, A8-9)
                break
            self.closing = i >= last
            self.stmt(st)
        self.closing = outer

    def stmt(self, st: L.Stmt) -> None:
        if isinstance(st, L.FunctionDef) and st.name == "<genexpr>":
            return  # declaration only, even its line belongs at the expression (RL-1433)
        self.at(st.line)
        self.expr_line = st.line
        match st:
            case L.ExprStmt(value=value):
                a = self.expr(value, discard=self.closing)
                last = self.out[-1] if self.out else None
                if isinstance(a, G.Temp) and isinstance(last, G.Let) and last.t == a:
                    self.out[-1] = G.Do(last.op)              # POP_TOP at once
            case L.Assign(target=target, value=value, captures=L.Captures() as captures):
                self.capture_stores(target, value, captures)
            case L.Assign(target=target, value=value, swapped=swapped):
                self.assign(target, self.expr(value), swapped and self.fast_locals(target))
            case L.AugAssign(target=target, op=op, value=value):
                self.aug_assign(target, op, value)
            case L.Return(value=value):
                result = self.expr(value) if value is not None else G.Const(None)
                self.at(st.line)                 # the loops' iterators are let go of at the statement's line (LOC(s);
                self.emit(G.Return(result))      # review A82, RL-1283), which a value on later lines has left
            case L.If(test=test, body=body, orelse=orelse):
                t = self.test(test, closing=self.closing)
                entry = self.line
                taken = self.sub(body, closing=self.closing)
                left, self.line = self.line, entry
                other = self.sub(orelse, closing=self.closing)
                if not G.falls_through(other):
                    self.line = left
                elif G.falls_through(taken):
                    self.join_line(left)
                self.emit(G.If(t, taken, other))
            case L.While(test=test, body=body, orelse=orelse):
                self.capture()
                self.again_at(st.line)                    # each test runs at the `while` line
                t = self.test(test, closing=self.closing)
                end_line = self.line
                self.capture()
                self.loop_body(body)
                self.emit(G.If(t, self.captured(), (G.EndLoop(),)))
                self.loop(self.captured(), (), end_line, orelse)
            case L.For(target=target, iterable=iterable, body=body, orelse=orelse, asynchronous=True):
                it = self.expr(iterable)
                assert isinstance(it, G.Temp) and isinstance(target, L.NameTarget)
                self.capture()
                self.again_at(st.line)
                self.capture()
                # GET_ANEXT keeps the loop iterator below the delegate. Only
                # the copy is popped by the ordinary installation transfer.
                item = self.let(G.Await(self.let(G.Copy(it)), "anext"))
                awaiting = self.line
                self.assign(target, item)
                turn = self.captured()
                normal = self.line
                self.join_line(awaiting)
                self.capture()
                end = self.let(G.Builtin("StopAsyncIteration"))
                handler = G.Handler(self.captured(), end, None, (G.EndLoop(),))
                self.emit(G.Try(turn, (handler,), (), ()))
                end_line, self.line = self.line, normal
                self.loop_body(body)
                self.loop(self.captured(), (it,), end_line, orelse)
            case L.For(target=target, iterable=iterable, body=body, orelse=orelse, iterator=iterator):
                source = self.expr(iterable)
                it = source if iterator and isinstance(source, G.Temp) else self.let(G.Iter(source))
                self.capture()
                self.again_at(st.line)                    # each __next__ runs at the `for` line
                v = self.let(G.ForNext(it))
                end_line = self.line
                self.capture()
                self.assign(target, v)
                self.loop_body(body)
                step = self.captured()
                self.emit(G.IfEnd(v, (G.EndLoop(),), step))
                self.loop(self.captured(), (it,), end_line, orelse)
            case L.Break(looks=looks):
                self.emit(G.Break(looks))
            case L.Continue():
                self.emit(G.Continue())
            case L.Pass() | L.Declare():
                pass
            case L.FunctionDef(inlined=True) if not st.decorators:
                self.inlined[st.store or st.name] = st             # run where it is called (CallInlined)
            case L.FunctionDef():
                decorators = [self.expr(d) for d in st.decorators]   # top first, applied bottom-up
                fn: G.Atom = self.make_function(st)
                for k in reversed(range(len(decorators))):
                    # each called at its decorator's line (codegen_apply_decorators; E1), the name stored at the def's
                    self.expr_line = st.decorator_lines[k] if k < len(st.decorator_lines) else st.line
                    fn = self.let(G.Call(decorators[k], (fn,)))
                self.expr_line = st.line
                if decorators:
                    self.at(st.line)
                self.emit(G.Store(self.ref(st.store or st.name, "store"), fn))
            case L.Raise(exc=exc, cause=cause):
                e = self.expr(exc) if exc is not None else None
                c = self.expr(cause) if cause is not None else None
                self.at(st.line)                                    # RAISE_VARARGS at the statement's line (LOC(s); E1)
                self.emit(G.Raise(e, c, cause is not None))
            case L.Try(body=body, handlers=handlers, orelse=orelse, finalbody=finalbody):
                # A handler, the else block, the finally block and what follows the statement are reached from lines the
                # code lowered just before them did not run (the body's, another handler's): each says its first line again
                # (C-3-61: a with's __exit__ after its body)
                tried = self.sub(body, closing=self.closing and not (orelse or finalbody))
                lowered = []
                for h in handlers:
                    self.line = 0
                    self.capture()
                    if h.type is not None:       # the clause's type is evaluated and checked at its line (A10-1)
                        self.at(h.line)
                    ty = self.expr(h.type) if h.type is not None else None
                    if ty is not None and not isinstance(ty, G.Temp):
                        ty = self.let(G.Copy(ty))
                    if h.type is not None:       # CHECK_EXC_MATCH and the name's store at the clause's own line, after a
                        self.at(h.line)          # type on a later one (RL-1222)
                    match_ = self.captured()
                    name = self.ref(h.name, "store") if h.name is not None else None
                    handler_body = self.sub(h.body, closing=self.closing and not finalbody)
                    lowered.append(G.Handler(match_, ty if isinstance(ty, G.Temp) else None, name, handler_body))
                # a body that never completes never reaches its `else` (CPython compiles it and
                # drops the code, as for any statement after a return)
                self.line = 0
                otherwise = self.sub(orelse, closing=self.closing and not finalbody) if G.falls_through(tried) else ()
                self.line = 0
                breaks = self.break_closes and any(G.leaves_by(b, G.Break) for b in
                                                   (tried, otherwise, *(h.body for h in lowered)))
                final = self.sub(finalbody, closing=self.closing or breaks)
                self.line = 0
                self.emit(G.Try(tried, tuple(lowered), otherwise, final))
            case L.Delete(targets=targets):
                for tgt in targets:
                    self.delete(tgt)
            case L.Assert(test=test, msg=msg):
                t = self.test(test, closing=self.closing)
                passing = self.line                                 # the line where the test holds and the code goes on
                self.capture()
                cls = self.let(G.Builtin("AssertionError"))       # LOAD_ASSERTION_ERROR
                err = self.let(G.Call(cls, (self.expr(msg),))) if msg is not None else cls
                self.at(test.line)                                  # RAISE_VARARGS at the test's line (codegen_assert; E1)
                self.emit(G.Raise(err))
                self.line = passing
                self.emit(G.If(t, (), self.captured()))
            case _:
                raise TypeError(f"to-anf: unknown L1 statement {type(st).__name__}")

    def decided(self, e: L.Expr, result: G.Temp, truth: G.Temp, consumer: str, line: int) -> None:
        """An `and`'s or `or`'s left operand into `result` and its truth into `truth`, each operand asked once. Where the
        operand is itself an `and` or `or` (L.BoolOp, no chained comparison's), the one of its operands that decided it has
        been asked, and that answer is the truth: CPython's compiler threads the outer jump on it (Python/flowgraph.c,
        optimize_basic_block: JUMP_IF_FALSE to JUMP_IF_FALSE or JUMP_IF_TRUE). Its last operand, which nothing asked, is
        asked here, as the outer jump asks it (C-2-06; review A75)."""
        if not isinstance(e, L.BoolOp) or e.chain:
            self.into(self.expr(e), result)
            self.at(line)
            self.emit(G.Let(truth, G.Truth(result)))
            return
        self.number_chain(e)
        a, t = self.temp(), self.temp()
        # Adjacent decisions of the same kind fold into the consuming jump.
        # A mixed group keeps its own jumps; only its final value reaches the
        # consumer. The right spine can itself contain either kind of group.
        self.decided(e.left, a, t, e.op, line if e.op == consumer else e.line)
        short = self.line
        self.capture()
        self.decided(e.right, result, truth, consumer, line)
        evaluate_right = self.captured()
        self.join_line(short)
        keep_left = (G.Let(result, G.Copy(a)), G.Let(truth, G.Truth(G.Const(e.op == "or"))))
        self.emit(G.If(t, evaluate_right, keep_left) if e.op == "and" else G.If(t, keep_left, evaluate_right))

    def test(self, e: L.Expr, *, closing: bool = False) -> G.Temp:
        a = self.expr(e, jump=closing)
        return a if isinstance(a, G.Temp) else self.let(G.Truth(a))

    def fast_locals(self, t: L.Target) -> bool:
        """Whether every name of a target is a STORE_FAST in CPython: a variable of this function's code (co_varnames) that
        is no cell there (co_cellvars), so neither a global nor a name of an enclosing function either."""
        if not isinstance(t, L.TupleTarget) or not self.scope.function_like:
            return False
        fast = set(co_varnames(self.scope)) - set(co_cellvars(self.scope))
        return all(isinstance(x, L.NameTarget) and x.id in fast for x in t.elts)

    def capture_stores(self, t: L.Target, value: L.Expr, captures: L.Captures) -> None:
        """L.Assign.captures: the names a `match` case captured, each stored from the temporary that holds its value, in
        the order CPython stores them (pipeline/l1/captures.py). No tuple is made of them: CPython has the values on its
        stack."""
        assert isinstance(t, L.TupleTarget) and isinstance(value, L.TupleLit) and len(t.elts) == len(value.items)
        names = [x.id for x in t.elts if isinstance(x, L.NameTarget)]
        assert len(names) == len(t.elts)
        fast = set(co_varnames(self.scope)) - set(co_cellvars(self.scope)) if self.scope.function_like else set()
        values = [self.expr(item) for item in value.items]
        self.at(captures.line)                   # the stores at the case's pattern (RL-1222)
        for i in store_order(captures, [name in fast for name in names]):
            self.emit(G.Store(self.ref(names[i], "store"), values[i]))

    def assign(self, t: L.Target, v: G.Atom, last_first: bool = False) -> None:
        match t:
            case L.NameTarget(id=name):
                ref = self.ref(name, "store")
                if not expression_temporary(name, self.scope.synthetic) and name not in self.scope.synthetic:
                    self.at(t.line)              # STORE_FAST/NAME/GLOBAL/DEREF at the target's position (RL-1222)
                # the target's claimed type where the value is within it; a value outside it (a store a coded `# type: ignore`
                # lets through) is one whose correspondence Bella cannot establish, so the reference is object's (C1, the
                # author's words; RL-1206)
                if ref.id in self.private_cells:
                    self.emit(G.Do(G.SetAttr(self.let(G.Load(ref)), "cell_contents", v)))
                    return
                within = t.type != G.OBJECT and self.within(v, t.type)
                self.emit(G.Store(dataclasses.replace(ref, type=t.type) if within else ref, v))
            case L.AttrTarget(obj=obj, name=name):
                o = self.expr(obj)
                self.at(t.line)                  # STORE_ATTR at the target's position, its name's line (RL-1161)
                self.emit(G.Do(G.SetAttr(o, name, v)))
            case L.ItemTarget(obj=obj, key=key):
                o = self.expr(obj)
                k = self.expr(key)
                self.at(t.line)                  # STORE_SUBSCR at the target's position
                self.emit(G.Do(G.SetItem(o, k, v)))
            case L.TupleTarget(elts=elts):
                star = next((i for i, x in enumerate(elts) if isinstance(x, L.StarTarget)), -1)
                # UNPACK_SEQUENCE and UNPACK_EX leave the first item uppermost, so the first target's temporary is the
                # newest: when a later part of the assignment raises (a target's key, its object, a store), the exception
                # edge lets go of the values not yet stored from the first on (review A93, RL-1333)
                temps = tuple(reversed([self.temp() for _ in elts]))
                self.at(t.line)                  # UNPACK_SEQUENCE/UNPACK_EX at the target tuple's position (RL-1228)
                self.emit(G.Unpack(temps, v, star))
                pairs = list(zip(elts, temps, strict=True))
                if last_first:                   # L.Assign.swapped, for fast locals: CPython's order of the stores (RL-825)
                    pairs.reverse()
                for sub_t, value in pairs:
                    self.assign(sub_t.target if isinstance(sub_t, L.StarTarget) else sub_t, value)
            case _:
                raise TypeError(f"to-anf: illegal target {t}")

    def within(self, v: G.Atom, claimed: str) -> bool:
        """Whether a value stored is within a name's claimed type as far as the lowering knows: a constant the type admits, or a
        temporary whose own type is a subtype; a temporary of no type is taken as the claim says (wf2 asks the same)."""
        if isinstance(v, G.Const):
            return type_admits(claimed, v.value)
        own = self.types.get(v.n, G.OBJECT)
        return own == G.OBJECT or subtype(own, claimed)

    def aug_assign(self, t: L.Target, op: str, value: L.Expr) -> None:
        match t:
            case L.NameTarget(id=name):
                # the oracle's type of the variable (the target, C1): the value loaded is the target expression's, and the result
                # is the value then stored into it, whose type mypy claims for the variable
                load, store = self.ref(name), self.ref(name, "store")
                if t.type != G.OBJECT:
                    load, store = dataclasses.replace(load, type=t.type), dataclasses.replace(store, type=t.type)
                shown = not expression_temporary(name, self.scope.synthetic) and name not in self.scope.synthetic
                saved, self.expr_line = self.expr_line, (t.line or self.expr_line) if shown else self.expr_line
                cur = self.let(G.Load(load))                         # loaded before the value, at the target's position (RL-1226)
                self.expr_line = saved
                result = self.let(G.InPlace(op, cur, self.expr(value)))   # BINARY_OP at the statement's
                if t.type != G.OBJECT:
                    self.types.setdefault(cur.n, t.type)
                    self.types.setdefault(result.n, t.type)
                if shown:
                    self.at(t.line)              # STORE_FAST/NAME/GLOBAL/DEREF at the target's position (RL-1226)
                self.emit(G.Store(store, result))
            # STORE_ATTR and STORE_SUBSCR have the result below the owner and key (codegen's SWAPs).
            # Reserve that number now, leaving it empty until the in-place operation returns. On a
            # failing store the ordinary exception edge then agrees with the explicit releases.
            case L.AttrTarget(obj=obj, name=name):
                result = self.temp()
                o = self.expr(obj)
                saved, self.expr_line = self.expr_line, t.line   # LOAD_ATTR at the target's position (RL-1161)
                cur = self.let(G.GetAttr(o, name))
                self.expr_line = saved
                inplace = G.InPlace(op, cur, self.expr(value))
                self.at(self.expr_line)
                self.emit(G.Let(result, inplace))
                self.at(t.line)
                self.emit(G.Do(G.SetAttr(o, name, result)))
            case L.ItemTarget(obj=obj, key=key):
                result = self.temp()
                o = self.expr(obj)
                k = self.expr(key)
                saved, self.expr_line = self.expr_line, t.line
                cur = self.let(G.GetItem(o, k))
                self.expr_line = saved
                inplace = G.InPlace(op, cur, self.expr(value))
                self.at(self.expr_line)
                self.emit(G.Let(result, inplace))
                self.at(t.line)
                self.emit(G.Do(G.SetItem(o, k, result)))
            case _:
                raise TypeError("to-anf: illegal augmented assignment target")

    def delete(self, t: L.Target) -> None:
        match t:
            case L.NameTarget(id=name):
                if not expression_temporary(name, self.scope.synthetic) and name not in self.scope.synthetic:
                    self.at(t.line)              # DELETE_FAST/NAME/GLOBAL/DEREF at the name's position (RL-1230)
                self.emit(G.Delete(self.ref(name, "del")))
            case L.AttrTarget(obj=obj, name=name):
                o = self.expr(obj)
                self.at(t.line)                  # DELETE_ATTR at the target's position (RL-1161)
                self.emit(G.Do(G.DelAttr(o, name)))
            case L.ItemTarget(obj=obj, key=key):
                o = self.expr(obj)
                k = self.expr(key)
                self.at(t.line)
                self.emit(G.Do(G.DelItem(o, k)))
            case L.TupleTarget(elts=elts):
                for e in elts:
                    self.delete(e)
            case _:
                raise TypeError("to-anf: illegal delete target")

    # ---- expressions ---------------------------------------------------------------------------

    def expr(self, e: L.Expr, *, discard: bool = False, jump: bool = False) -> G.Atom:
        saved = self.expr_line
        self.expr_line = e.line or saved
        try:
            a = self._expr(e, discard, jump)
        finally:
            self.expr_line = saved
        if isinstance(a, G.Temp) and e.type != G.OBJECT and self.arms_within(e):
            self.types.setdefault(a.n, e.type)   # the innermost expression's when two hold one temporary: each bounds its value
        return a

    @staticmethod
    def arms_within(e: L.Expr) -> bool:
        """A conditional or boolean expression's value is one of its arms': its temporary has the expression's type only where
        each arm's is within it (an arm mypy finds unreachable keeps its own type), else it is object's, as C1's rule says of
        what Bella cannot establish (review A60). An arm of no type is taken as the claim says, as `within` takes one."""
        arms = (e.body, e.orelse) if isinstance(e, L.IfExp) else (e.left, e.right) if isinstance(e, L.BoolOp) else ()
        return all(x.type == G.OBJECT or subtype(x.type, e.type) for x in arms)

    def arm(self, e: L.Expr, result: G.Temp, discard: bool, jump: bool) -> bool:
        """Whether the arm produced a value. For a discarded constant, replace
        the dead copy by its missing line. A surrounding discarded choice
        then needs no result either. Only in this context, a nested choice
        returns an unused Const instead of a temporary defined on just some paths."""
        value = self.expr(e, discard=discard, jump=jump)
        if discard and isinstance(value, G.Const):
            if isinstance(e, (L.IfExp, L.BoolOp)):
                return False
            if e.line and e.line != self.line:
                self.at(e.line)
                return False
        self.into(value, result)
        return True

    def _expr(self, e: L.Expr, discard: bool, jump: bool) -> G.Atom:
        match e:
            case L.Const(value=value):
                return G.Const(value)
            case L.Name(id=name):
                if name in self.scope.genexprs:
                    return self.make_function(self.scope.genexprs[name])
                if name in self.expression_temps:
                    return self.expression_temps[name]
                ref = self.ref(name)
                if ref.id in self.private_cells:
                    # A fresh cell per execution, held in a private fast slot.
                    # This is LOAD_DEREF of a local, even under another inlined
                    # clause. Only the closure handoff wants the cell itself.
                    return self.let(G.Runtime("load_deref", (self.let(G.Load(ref)), G.Const(name))))
                t = self.let(G.Load(ref if e.type == G.OBJECT else dataclasses.replace(ref, type=e.type)))
                if moved_on_use(name, self.scope.synthetic):
                    self.emit(G.Delete(self.ref(name, "del")))      # the temporary owns it now
                return t
            case L.Intrinsic(name=name):
                return self.intrinsic(name)
            case L.BinOp(op=op, left=left, right=right):
                a = self.expr(left)
                return self.let(G.Binary(op, a, self.expr(right)))
            case L.UnaryOp(op=op, operand=operand):
                return self.let(G.Unary(op, self.expr(operand)))
            case L.Truth(operand=operand):
                # In a condition the frontend has already tested each arm.
                # codegen_jump_if branches straight from that test. The extra
                # bool operations of L1 have no position to give a class exit.
                synthetic = jump and isinstance(operand, (L.IfExp, L.BoolOp, L.Not))
                return self.let(G.Truth(self.expr(operand, jump=synthetic)), positioned=not synthetic)
            case L.Not(operand=operand):
                return self.let(G.Not(self.expr(operand, jump=jump)), positioned=not jump)
            case L.Compare(op=op, left=left, right=right):
                a = self.expr(left)
                return self.let(G.Compare(op, a, self.expr(right)))
            case L.BoolOp(op=op, left=left, right=right):
                self.number_chain(e)
                # COPY; TO_BOOL; POP_JUMP: the left operand decides, and is the value when it does
                result = self.temp()
                decider: G.Atom
                if isinstance(left, L.BoolOp) and not left.chain:
                    decider, t = self.temp(), self.temp()
                    self.decided(left, decider, t, op, self.expr_line)
                else:
                    decider = self.expr(left, jump=jump)
                    t = self.let(G.Truth(decider), positioned=not jump)
                short = self.line
                self.capture()
                produced = self.arm(right, result, discard, jump)
                evaluate_right = self.captured()
                self.join_line(short)
                keep_left = (G.Let(result, G.Copy(decider)),)
                self.emit(G.If(t, evaluate_right, keep_left) if op == "and" else G.If(t, keep_left, evaluate_right))
                return result if produced else G.Const(None)
            case L.IfExp(test=test, body=body, orelse=orelse):
                result = self.temp()
                t = self.test(test)
                entry = self.line
                self.capture()
                left_value = self.arm(body, result, discard, jump)
                then = self.captured()
                left_line, self.line = self.line, entry
                self.capture()
                right_value = self.arm(orelse, result, discard, jump)
                self.emit(G.If(t, then, self.captured()))
                self.join_line(left_line)
                return result if left_value and right_value else G.Const(None)
            case L.Call():
                return self.call(e)
            case L.Lambda():
                return self.make_function(e)
            case L.ClassBody():
                return self.make_function(e)
            case L.Yield(value=value):
                return self.let(G.Yield(self.expr(value) if value is not None else G.Const(None)))
            case L.Await(value=value, mode=mode):
                return self.let(G.Await(self.expr(value), mode))
            case L.YieldFrom(value=value):
                return self.let(G.YieldFrom(self.expr(value)))
            case L.GetAttr(obj=obj, name=name):
                return self.let(G.GetAttr(self.expr(obj), name))
            case L.GetItem(obj=obj, key=key):
                o = self.expr(obj)
                return self.let(G.GetItem(o, self.expr(key)))
            case L.ListLit() | L.TupleLit() | L.SetLit():
                return self.display(e)
            case L.DictLit():
                return self.dict_display(e)
            case L.Starred():
                raise TypeError("to-anf: a starred expression outside a call or display")
        raise TypeError(f"to-anf: unknown L1 expression {type(e).__name__}")

    def number_chain(self, e: L.BoolOp) -> None:
        """The temporaries of a chained comparison's middle operands, numbered before its first operand is evaluated, the
        last one first; nothing for an `and` or `or` that is no chain. CPython keeps a middle operand for the next
        comparison below the left operand of this one (codegen_compare: SWAP 2, COPY 2), so a comparison that raises lets
        go of its left operand and then of the middle one, and the same at every comparison but the last, whose left
        operand is the middle one before it: in `a < b < c < d` the values are held c below b below a. The exception edge
        lets go of the newest temporary first, so each middle operand's is numbered before the one of the operand to its
        left, though it is made after it; the emitter gives it the lower slot (`_temp_slots`), as for a method load's
        function (RL-1208). The last comparison holds its two operands as any comparison does. A chain is known by what
        its comparisons bind (`_cmp*`, desugar-chained-compare): as a value its `and` is marked (L.BoolOp.chain), as a
        condition it is an `and` of truths like any other (RL-1297; Question 103, the author's A)."""
        names: list[str] = []
        link: L.Expr = e
        while isinstance(link, L.BoolOp):
            name = self.chain_name(link.left)
            if name is None:
                break
            names.append(name)
            link = link.right
            while isinstance(link, L.Truth):
                link = link.operand
        for name in reversed(names):
            if name not in self.chain_temps and name not in self.expression_temps:
                self.chain_temps[name] = self.temp()

    def chain_name(self, link: L.Expr) -> str | None:
        """The name a chain's comparison binds its right operand to, or None for an operand that is no such comparison."""
        while isinstance(link, L.Truth):
            link = link.operand
        if isinstance(link, L.Compare) and isinstance(link.right, L.Call) and isinstance(link.right.func, L.Name) \
                and link.right.func.id == "__bind__":
            name = link.right.args[0]
            if isinstance(name, L.Const) and isinstance(name.value, str) and expression_temporary(name.value, self.scope.synthetic):
                return name.value
        return None

    def intrinsic(self, name: str) -> G.Temp:
        if name == "classcell":
            return self.let(G.CellOf(G.NameRef("cell" if self.scope.kind == "class" else "free", "__class__")))
        if name == "classdictcell":
            return self.let(G.CellOf(G.NameRef("cell", "__classdict__")))
        return self.let(G.Builtin(name))

    def comprehension(self, node: L.FunctionDef, iterator: G.Atom) -> G.Temp:
        """Splice a suspending helper into the caller, before lifetimes and layout.

        Only the binding environment changes. The acquired iterator and result
        have hidden stack slots. The target slots are private locals, cleared
        after both stack values on failure and after the iterator on success.
        """
        outer, bindings = self.scope, self.bindings
        inner = self.scopes.of(node)
        *steps, ret = node.body
        assert isinstance(ret, L.Return) and isinstance(ret.value, L.Name)
        refs = {n: self.ref(n) for n in inner.freevars}
        cells = set(inner.cellvars) & set(co_cellvars(inner))
        own = [n for n in inner.order if n in inner.varnames or n in inner.cellvars]
        for name in own:
            if name in inner.synthetic:
                refs[name] = G.NameRef("local", name)
            else:
                alias = f"{node.name}_{name}"
                while alias in self.frame_names:
                    alias += "_"
                self.shadows.append((alias, name, ret.value.id, name in cells))
                if name in cells:
                    self.private_cells.add(alias)
                refs[name] = G.NameRef("local", alias)
            self.extra.append(refs[name].id)
            self.frame_names.add(refs[name].id)
        self.scope, self.bindings = inner, refs
        self.emit(G.Store(self.ref(node.params[0].name), iterator))
        self.capture()
        for name in own:
            if name in cells:
                self.emit(G.Store(refs[name], self.let(G.Runtime("make_cell", ()))))
        self.block(tuple(steps))
        body = self.captured()
        cleanup: list[G.Stmt] = []
        for name in reversed(own):
            if name not in inner.synthetic:
                cleanup.extend((G.Store(refs[name], G.Const(None)), G.Delete(refs[name])))
        if cleanup:
            self.emit(G.Try(body, (), (), tuple(cleanup)))
        else:
            self.out.extend(body)
        result = self.ref(ret.value.id)
        self.scope, self.bindings = outer, bindings
        value = self.let(G.Load(result))
        self.emit(G.Delete(result))
        return value

    def call(self, e: L.Call) -> G.Atom:
        if isinstance(e.func, L.Name) and e.func.id == "__bind__":
            name = e.args[0]
            assert isinstance(name, L.Const) and isinstance(name.value, str)
            v = self.expr(e.args[1])
            if expression_temporary(name.value, self.scope.synthetic):
                if name.value not in self.chain_temps:
                    raise TypeError("to-anf: a chain's middle operand whose temporary was not numbered")
                numbered = self.chain_temps.pop(name.value)
                if isinstance(v, G.Temp):
                    # a chain's middle operand, in the temporary numbered for it before its comparison's left operand was
                    # evaluated (number_chain); a constant has no temporary and nothing to let go of
                    self.into(v, numbered)
                    if v.n in self.types:
                        self.types.setdefault(numbered.n, self.types[v.n])
                    v = numbered
                self.expression_temps[name.value] = v       # a stack value: no variable at all
                return v
            if isinstance(v, G.Const) and v.value is None and name.value in self.scope.synthetic:
                # The normal __exit__ call clears its saved callable while passing None.
                self.emit(G.Store(self.ref(name.value, "store"), v))
                return v
            stored = self.let(G.Copy(v))                    # COPY; STORE: the value stays the result
            self.emit(G.Store(self.ref(name.value, "store"), stored))
            return v
        if isinstance(e.func, L.Name) and e.func.id in self.inlined:
            # an inlined comprehension (PEP 709): its first iterable's iterator, made in this scope, and the cells of its
            # closure, given to its code with no function object made (CPython emits the code into the enclosing one)
            node = self.inlined[e.func.id]
            assert len(e.args) == 1 and not e.kwargs and not isinstance(e.args[0], L.Starred), "the helper's one argument"
            it = self.expr(e.args[0])
            if e.suspending or self.bindings:
                return self.comprehension(node, it)
            code = self.child(node)
            closure = tuple(self.closure_cell(n) for n in code.freevars)
            return self.let(G.CallInlined(code, closure, it))
        simple = not any(isinstance(a, L.Starred) for a in e.args) and all(k is not None for k, _ in e.kwargs)
        if isinstance(e.func, L.Intrinsic) and simple and not e.kwargs and e.func.name in _ADDS and len(e.args) == _ADDS[e.func.name]:
            # a comprehension's LIST_APPEND, SET_ADD and MAP_ADD (and a conditional annotation's SET_ADD): the operation
            # itself, with no call of an intrinsic by its name (D7); the statement's value is None, dropped
            operands = tuple(self.expr(a) for a in e.args)
            self.at(self.expr_line)              # the add's own line, which its operands may have left (the value's, below the key)
            match e.func.name, operands:
                case "list_append", (target, value):
                    self.emit(G.Do(G.ListAppend(target, value)))
                case "set_add", (target, value):
                    self.emit(G.Do(G.SetAdd(target, value)))
                case "map_add", (target, key, value):
                    self.emit(G.Do(G.MapAdd(target, key, value)))
            return G.Const(None)
        if isinstance(e.func, L.Intrinsic) and simple and e.func.name not in ("classcell", "classdictcell"):
            args = tuple(self.expr(a) for a in e.args)
            kw = tuple((k, self.expr(v)) for k, v in e.kwargs if k is not None)
            if e.func.name == "async_genexpr":
                # Keep the original iterable for .0 while GET_AITER consumes
                # its own reference. The helper is an ordinary factory call.
                helper, source = args
                iterator = self.let(G.Runtime("async_iter", (self.let(G.Copy(source)),)))
                return self.let(G.Call(helper, (source, iterator), ()))
            return self.let(G.Runtime(e.func.name, args, kw))
        if isinstance(e.func, L.GetAttr) and not e.plain and simple and len(e.args) + len(e.kwargs) + (1 if e.kwargs else 0) < 30:
            # maybe_optimize_method_call: LOAD_ATTR's method form, the object kept for the call as its first argument when the
            # class's function is found (GetAttr.method, Call.method). An attribute of a name the module's scope imports is read
            # and called the plain way (`plain`, is_import_originated), whatever the name holds there: the read's AttributeError
            # gets the name and the object, and an object whose dict was deleted gets an ordinary one (review A55, RL-1195)
            meth, owner = self.method_load(e.func)
            args = (owner, *(self.expr(a) for a in e.args))
            kw = tuple((k, self.expr(v)) for k, v in e.kwargs if k is not None)
            return self.let(G.Call(meth, args, kw, method=True))
        fn = self.expr(e.func)
        # codegen_call_helper_impl: past _PY_STACK_USE_GUIDELINE (30) the call is CALL_FUNCTION_EX, its arguments built into a
        # tuple and a dict even with no star (review A49, RL-1110)
        if simple and len(e.args) + 2 * len(e.kwargs) <= 30:
            args = tuple(self.expr(a) for a in e.args)
            kw = tuple((k, self.expr(v)) for k, v in e.kwargs if k is not None)
            return self.let(G.Call(fn, args, kw))
        # CALL_FUNCTION_EX (codegen_call_helper_impl)
        lone = len(e.args) == 1 and isinstance(e.args[0], L.Starred)
        positional: G.Atom
        star: G.Atom | None = None
        if lone:
            starred = e.args[0]
            assert isinstance(starred, L.Starred)
            star = self.expr(starred.value)          # made a tuple only at the call
            positional = star
        else:
            positional = self.display_items(e.args, "tuple")
        kwargs: G.Temp | None = None
        run: list[tuple[str, L.Expr]] = []

        def flush() -> None:
            nonlocal kwargs
            if not run:
                return
            values = tuple(self.expr(v) for _, v in run)          # BUILD_MAP: every value first
            sub = self.let(G.BuildMap(tuple(G.Const(k) for k, _ in run), values))
            run.clear()
            if kwargs is None:
                kwargs = sub
            else:
                self.at(self.expr_line)
                self.emit(G.Do(G.DictMerge(kwargs, sub, fn)))
        for kw_name, kw_value in e.kwargs:
            if kw_name is not None:
                run.append((kw_name, kw_value))
                continue
            flush()
            if kwargs is None:
                kwargs = self.let(G.BuildMap((), ()))
            merged = self.expr(kw_value)
            self.at(self.expr_line)                  # DICT_MERGE at the call's line, which the mapping's own may have left
            self.emit(G.Do(G.DictMerge(kwargs, merged, fn)))
        flush()
        if star is not None:
            positional = self.let(G.Runtime("call_args_tuple", (star,)))   # _MAKE_CALLARGS_A_TUPLE
        return self.let(G.CallEx(fn, positional, kwargs))

    def method_load(self, f: L.GetAttr) -> tuple[G.Temp, G.Temp]:
        """The callable and the object of a method call, at the attribute's line as expr() would put them: the object in a
        temporary of its own, which the load may empty (a constant, or a stack value another expression reads, is copied).
        The callable's temporary is numbered before the object's, though the object is made first: CPython's method form
        leaves the function where the object was and the object above it, so unwinding (newest first) lets go of the object
        first, and a call that hands neither over lets go of its arguments, the object among them, before its callable, as
        a plain call does (_Py_VectorCall_StackRefSteal; RL-1208)."""
        saved = self.expr_line
        self.expr_line = f.line or saved
        try:
            meth = self.temp()
            owner = self.expr(f.obj)
            if not isinstance(owner, G.Temp) or owner in self.expression_temps.values():
                owner = self.let(G.Copy(owner))
            self.at(self.expr_line)
            self.emit(G.Let(meth, G.GetAttr(owner, f.name, method=True)))
            return meth, owner
        finally:
            self.expr_line = saved

    def display(self, e: L.ListLit | L.TupleLit | L.SetLit) -> G.Temp:
        kind = "set" if isinstance(e, L.SetLit) else "tuple" if isinstance(e, L.TupleLit) else "list"
        return self.display_items(e.items, kind, isinstance(e, L.SetLit) and e.folded)

    def display_items(self, items: tuple[L.Expr, ...], kind: str, folded: bool = False) -> G.Temp:
        """starunpack_helper: with no starred item and at most 30 items, every item is evaluated
        before the container is built; otherwise it is built at the first starred item (or empty,
        when big) and each later item is added as it is evaluated; a tuple is made from the list."""
        big = len(items) > STACK_USE_GUIDELINE
        if not big and not any(isinstance(x, L.Starred) for x in items):
            values = tuple(self.expr(x) for x in items)
            op = G.BuildSet(values, folded) if kind == "set" else G.BuildTuple(values) if kind == "tuple" else G.BuildList(values)
            return self.let(op)
        pending: list[G.Atom] = []
        built: G.Temp | None = (self.let(G.BuildSet(()) if kind == "set" else G.BuildList(()))) if big else None
        for x in items:
            if isinstance(x, L.Starred):
                if built is None:
                    built = self.let(G.BuildSet(tuple(pending), folded) if kind == "set" else G.BuildList(tuple(pending)))
                value = self.expr(x.value)
                self.at(self.expr_line)          # LIST_EXTEND, SET_UPDATE at the display's line (starunpack_helper's loc;
                self.emit(G.Do(G.SetUpdate(built, value) if kind == "set" else G.ListExtend(built, value)))   # RL-1283)
            else:
                value = self.expr(x)
                if built is None:
                    pending.append(value)
                else:
                    self.at(self.expr_line)
                    self.emit(G.Do(G.SetAdd(built, value) if kind == "set" else G.ListAppend(built, value)))
        assert built is not None
        return self.let(G.ListToTuple(built)) if kind == "tuple" else built

    def dict_display(self, e: L.DictLit) -> G.Temp:
        """codegen_dict: runs of pairs become sub-dicts (evaluated, then built), a run longer than
        15 pairs is built pair by pair (MAP_ADD); `**m` is merged with DICT_UPDATE."""
        result: G.Temp | None = None
        run: list[tuple[L.Expr, L.Expr]] = []

        def flush() -> None:
            nonlocal result
            if not run:
                return
            if len(run) * 2 > STACK_USE_GUIDELINE:
                sub = self.let(G.BuildMap((), ()))
                for k, v in run:
                    key = self.expr(k)
                    added = self.expr(v)
                    self.at(self.expr_line)          # MAP_ADD at the display's line (the key's hash is asked there)
                    self.emit(G.Do(G.MapAdd(sub, key, added)))
            else:
                keys: list[G.Atom] = []
                values: list[G.Atom] = []
                for k, v in run:
                    keys.append(self.expr(k))
                    values.append(self.expr(v))
                sub = self.let(G.BuildMap(tuple(keys), tuple(values)))
            run.clear()
            if result is None:
                result = sub
            else:
                self.at(self.expr_line)
                self.emit(G.Do(G.DictUpdate(result, sub)))

        for k, v in zip(e.keys, e.values, strict=True):
            if k is None:
                flush()
                if result is None:
                    result = self.let(G.BuildMap((), ()))
                updating = self.expr(v)
                self.at(self.expr_line)              # DICT_UPDATE at the display's line (RL-1283)
                self.emit(G.Do(G.DictUpdate(result, updating)))
            else:
                run.append((k, v))
                if len(run) * 2 > STACK_USE_GUIDELINE + 2:
                    flush()
        flush()
        return result if result is not None else self.let(G.BuildMap((), ()))


def _retyped[X](x: X, types: dict[int, str]) -> X:
    """`x` with every temporary of this code given its type (`_Code.types`); a nested code object has its own temporaries and is
    left as it is. What does not change is the same object."""
    if isinstance(x, G.Temp):
        t = types.get(x.n)
        return x if t is None or t == x.type else G.Temp(x.n, t)  # type: ignore[return-value]
    if isinstance(x, G.Code) or isinstance(x, (str, int, float, complex, bytes, bool, type(None), frozenset)):
        return x
    if isinstance(x, tuple):
        new = tuple(_retyped(i, types) for i in x)
        return x if all(a is b for a, b in zip(new, x, strict=True)) else new  # type: ignore[return-value]
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        changes = {f.name: v for f in dataclasses.fields(x) if (v := _retyped(getattr(x, f.name), types)) is not getattr(x, f.name)}
        return dataclasses.replace(x, **changes) if changes else x
    return x


@register(PassSpec(
    name="to-anf", source=Level.L1, target=Level.L2,
    requires=frozenset({Fact.EXPLICIT_TRUTH}),
    produces=frozenset({Fact.NAMES_RESOLVED, Fact.ANF}),
    obligations=(
        Obligation("semantics", "Inline suspending eager comprehensions with scoped targets, iterator and partial result in the parent."),
        Obligation("semantics", "Acquire an async genexpr's outer iterator once before calling its factory, retaining .0."),
        Obligation("semantics", "Evaluate each await operand once and retain the completion result at the await line."),
        Obligation("wf", "output satisfies wf2 with lifetimes=False (pipeline.l2.wf)"),
        Obligation("semantics", "eval2(to_anf(m)) == eval1(m) == CPython on the conformance corpus "
                                "(make eval2-corpus) and the differential tests of pipeline/tests/test_l2.py"),
        Obligation("fact_sound", "resolve-names (an analysis of this pass) gives every code object CPython's slot "
                                 "tables: CPython's own code objects (test_l2_resolve) and the host's for the "
                                 "translated code (eval2's SlotMismatch)"),
        Obligation("fact_sound", "TYPES carried: the temporary that holds an L1 expression's value takes its type, a name "
                                 "reference loaded or stored its name's (wf2 checks the form; pipeline/tests/test_oracle_types.py)"),
        Obligation("terminates", "structural recursion over L1"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_async_comprehensions.py", "pipeline/tests/test_async_genexpr.py", "pipeline/tests/test_await_token.py", "pipeline/tests/test_l2.py", "pipeline/tests/test_l2_resolve.py", "pipeline/tests/test_comprehension_direct_call.py",
              "pipeline/tests/test_review_2026_12_23_a100.py", "pipeline/tests/test_chain_operands.py", "conformance/cases/C-2-08", "conformance/cases/C-2-09",
              "make eval2-corpus", "make targets-eval2", "make compiled-corpus"),
))
def to_l2(m: L.Module) -> G.Module:
    scopes = resolve(m)
    code = _Code(scopes, scopes.root).build(m)
    return G.Module(code, source=m.source, future=m.future)
