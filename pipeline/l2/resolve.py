"""resolve-names: CPython's symbol-table rules over L1 (Python/symtable.c, Python/compile.c).

For every scope of an L1 module (the module body, each function, lambda and class body) this
computes what CPython's compiler computes: each name's scope (LOCAL, CELL, FREE,
GLOBAL_EXPLICIT, GLOBAL_IMPLICIT), the implicit `__class__` and `__classdict__` cells of a class
body, and the slot tables of the code object in CPython's order: `co_varnames` (parameters, then
the other locals in the order the code generator first emits a load, store or delete of them;
an annotation alone makes a name local without a slot), `co_cellvars` (sorted, then the implicit
class cells), `co_freevars` (sorted). `NameRef`s are then read off with `Scopes.ref`.

The frontend's synthetic names (decorator values, a match statement's subject, comprehension
helpers, ...) are hidden locals of the scope that binds them, in a module or class body too, so
that they never reach a namespace the program can see (eval1 keeps them apart the same way). A
chained comparison's `_cmp` names are not variables at all: `to-anf` makes them temporaries.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from pipeline.host import __builtins__ as __builtins__
from pipeline.l1 import grammar as L
from pipeline.l2.name_ref import NameRef

LOCAL, CELL, FREE, GLOBAL_EXPLICIT, GLOBAL_IMPLICIT = "LOCAL", "CELL", "FREE", "GLOBAL_EXPLICIT", "GLOBAL_IMPLICIT"
_CLASS_IMPLICIT = ("__class__", "__classdict__", "__conditional_annotations__")


@dataclass(eq=False)
class Scope:
    kind: str                         # module | function | lambda | class
    node: object
    qualname: str
    params: list[str] = field(default_factory=list)
    bound: set[str] = field(default_factory=set)
    globals: set[str] = field(default_factory=set)
    nonlocals: set[str] = field(default_factory=set)
    order: list[str] = field(default_factory=list)       # every name, in order of first appearance
    children: list[Scope] = field(default_factory=list)
    parent: Scope | None = None
    can_see_class: bool = False       # an annotation or type-parameter scope in a class
    module_frame: bool = False        # a comprehension inlined into the module's own code: its free names are LOAD_NAME there
    synthetic: frozenset[str] = frozenset()
    # Hoisted code declarations. Their names denote MAKE_FUNCTION at use and need no slot.
    genexprs: dict[str, L.FunctionDef] = field(default_factory=dict)
    # results
    scopes: dict[str, str] = field(default_factory=dict)
    needs_class_cell: bool = False
    needs_classdict: bool = False
    varnames: tuple[str, ...] = ()
    cellvars: tuple[str, ...] = ()
    freevars: tuple[str, ...] = ()
    # the inlined comprehensions (PEP 709) this scope holds, each with the length of `order` when it was met: CPython's
    # co_varnames has their variables where the comprehension stands
    inlined_at: list[tuple[int, Scope]] = field(default_factory=list)

    @property
    def function_like(self) -> bool:
        return self.kind in ("function", "lambda")

    def see(self, name: str) -> None:
        if name not in self.scopes and name not in self.order:
            self.order.append(name)

    def bind(self, name: str) -> None:
        self.see(name)
        self.bound.add(name)


class _Collector:
    """Builds the scope tree: who binds, declares and uses which name."""

    def __init__(self, synthetic: frozenset[str]) -> None:
        self.synthetic = synthetic
        self.by_node: dict[int, Scope] = {}
        # the inlined comprehensions' helpers defined in a scope and not called yet: scope id -> helper name -> (scope, its scope, its def)
        self.waiting: dict[int, dict[str, tuple[Scope, Scope, L.FunctionDef]]] = {}

    def new(self, kind: str, node: object, qualname: str, parent: Scope | None) -> Scope:
        s = Scope(kind, node, qualname, synthetic=self.synthetic, parent=parent)
        self.by_node[id(node)] = s
        if parent is not None:
            parent.children.append(s)
        return s

    def module(self, m: L.Module) -> Scope:
        s = self.new("module", m, "<module>", None)
        s.globals |= m.globals
        self.block(m.body, s)
        self.stand(s)
        return s

    def function(self, f: L.FunctionDef, parent: Scope, bind: bool = True) -> None:
        for d in f.decorators:
            self.expr(d, parent)
        for p in f.params:
            if p.default is not None:
                self.expr(p.default, parent)
        if f.annotate is not None:
            self.function(f.annotate, parent, bind=False)     # attached to f, bound to no name
        s = self.new("function", f, f.qualname or f.name, parent)
        s.can_see_class = f.classdict
        s.module_frame = f.module_frame
        s.params += _param_order(f.params)
        for p in f.params:
            s.bind(p.name)
        s.globals |= f.globals
        s.nonlocals |= f.nonlocals
        # An inlined helper's directives are synthetic. Its := targets
        # first occur at the actual load or store, after evaluating the RHS.
        if not f.inlined:
            for n in [*sorted(f.globals), *sorted(f.nonlocals)]:
                s.see(n)
        else:
            # Keep the existing cells for synthetic comparison operands.
            # Their actual binds are skipped as expression temporaries.
            for n in sorted(f.nonlocals):
                if expression_temporary(n, s.synthetic):
                    s.see(n)
        if f.classdict:
            s.see("__classdict__")
        self.block(f.body, s)
        self.stand(s)
        if f.name == "<genexpr>":
            parent.genexprs[f.store] = f
        elif bind:
            parent.bind(f.store or f.name)
        if f.inlined and parent is not None:
            # An inlined comprehension (PEP 709) stands where its helper is called, which is where CPython's symbol table
            # meets it: the helper is defined before the outermost statement around the comprehension (once, also for a
            # comprehension in a loop's body), so its own place says nothing inside a nested block (RL-487)
            self.waiting.setdefault(id(parent), {})[f.store or f.name] = (parent, s, f)
        else:
            self.binds_outward(f, parent)

    def binds_outward(self, f: L.FunctionDef, parent: Scope) -> None:
        for n in f.enclosing_binds:                           # in the comprehension's order: CPython's co_varnames
            if f.binds_through and parent.parent is not None:   # an annotation scope between: the function around it binds, it sees
                parent.parent.bind(n)
                parent.see(n)
            else:
                parent.bind(n)

    def arrive(self, name: str, s: Scope) -> None:
        """The helper `name` of an inlined comprehension is called here: the comprehension's variables, and the names it
        assigns outward, take their place among this scope's names."""
        found = self.waiting.get(id(s), {}).pop(name, None)
        if found is not None:
            parent, scope, f = found
            parent.inlined_at.append((len(parent.order), scope))
            self.binds_outward(f, parent)

    def stand(self, s: Scope) -> None:
        """The end of a scope: a helper that was never called (none is) stands at the end."""
        for name in list(self.waiting.get(id(s), {})):
            self.arrive(name, s)

    def lambda_(self, e: L.Lambda, parent: Scope) -> None:
        for p in e.params:
            if p.default is not None:
                self.expr(p.default, parent)
        s = self.new("lambda", e, e.qualname, parent)
        s.params += _param_order(e.params)
        for p in e.params:
            s.bind(p.name)
        self.block(e.prelude, s)
        self.expr(e.body, s)
        self.stand(s)

    def class_body(self, e: L.ClassBody, parent: Scope) -> None:
        s = self.new("class", e, e.qualname, parent)
        s.globals |= e.globals
        s.nonlocals |= e.nonlocals
        # symtable_visit_stmt (Global_kind, Nonlocal_kind): a directive itself
        # enters the symbol. Even an otherwise unused nonlocal needs a cell.
        for name in sorted(e.globals | e.nonlocals):
            s.see(name)
        s.needs_class_cell = e.classcell
        s.needs_classdict = e.classdict
        self.block(e.body, s)
        self.stand(s)

    # ---- statements ----------------------------------------------------------------------------

    def block(self, body: tuple[L.Stmt, ...], s: Scope) -> None:
        for st in body:
            self.stmt(st, s)

    def stmt(self, st: L.Stmt, s: Scope) -> None:
        match st:
            case L.FunctionDef():
                self.function(st, s)
            case L.Assign(target=target, value=value):
                self.expr(value, s)
                self.target(target, s)
            case L.AugAssign(target=target, value=value):
                if isinstance(target, L.NameTarget):
                    s.see(target.id)          # loaded before the value is evaluated
                else:
                    self.target_parts(target, s)
                self.expr(value, s)
                self.target(target, s)
            case L.ExprStmt(value=value):
                if (isinstance(value, L.Call) and isinstance(value.func, L.Intrinsic)
                        and value.func.name == "setup_annotations"):
                    s.bind("__annotations__")
                self.expr(value, s)
            case L.Return(value=value):
                if value is not None:
                    self.expr(value, s)
            case L.If(test=test, body=body, orelse=orelse) | L.While(test=test, body=body, orelse=orelse):
                self.expr(test, s)
                self.block(body, s)
                self.block(orelse, s)
            case L.For(target=target, iterable=iterable, body=body, orelse=orelse):
                self.expr(iterable, s)
                self.target(target, s)
                self.block(body, s)
                self.block(orelse, s)
            case L.Declare(names=names):
                # `x: T` makes x local, but the code generator emits nothing for it: the slot is
                # taken at the first load, store or delete (an annotated-only local has none)
                s.bound.update(names)
            case L.Raise(exc=exc, cause=cause):
                if exc is not None:
                    self.expr(exc, s)
                if cause is not None:
                    self.expr(cause, s)
            case L.Try(body=body, handlers=handlers, orelse=orelse, finalbody=finalbody):
                # codegen's order, which decides first appearance: the body, the else block, the
                # handlers, the finally block (compiler_try_except, compiler_try_finally)
                self.block(body, s)
                self.block(orelse, s)
                for h in handlers:
                    if h.type is not None:
                        self.expr(h.type, s)
                    if h.name is not None:
                        s.bind(h.name)
                    self.block(h.body, s)
                self.block(finalbody, s)
            case L.Delete(targets=targets):
                for t in targets:
                    self.target(t, s)
            case L.Assert(test=test, msg=msg):
                self.expr(test, s)
                if msg is not None:
                    self.expr(msg, s)
            case L.Break() | L.Continue() | L.Pass():
                pass
            case _:
                raise TypeError(f"resolve-names: unknown L1 statement {type(st).__name__}")

    def target_parts(self, t: L.Target, s: Scope) -> None:
        if isinstance(t, L.AttrTarget):
            self.expr(t.obj, s)
        elif isinstance(t, L.ItemTarget):
            self.expr(t.obj, s)
            self.expr(t.key, s)

    def target(self, t: L.Target, s: Scope) -> None:
        match t:
            case L.NameTarget(id=name):
                s.bind(name)
            case L.AttrTarget() | L.ItemTarget():
                self.target_parts(t, s)
            case L.StarTarget(target=inner):
                self.target(inner, s)
            case L.TupleTarget(elts=elts):
                for e in elts:
                    self.target(e, s)

    # ---- expressions -------------------------------------------------------------------------

    def expr(self, e: L.Expr, s: Scope) -> None:
        match e:
            case L.Name(id=name):
                if name in s.genexprs:
                    return
                self.arrive(name, s)
                if name != "__bind__" and not expression_temporary(name, s.synthetic):
                    s.see(name)
                if name == "super" and s.function_like:
                    s.see("__class__")         # symtable: a function loading `super` uses __class__
                return
            case L.Lambda():
                self.lambda_(e, s)
                return
            case L.ClassBody():
                self.class_body(e, s)
                return
            case L.Intrinsic(name="classcell") if s.kind != "class":
                s.see("__class__")            # a method's __class__ cell
                return
            case L.Call(func=L.Name(id=name), args=args) if name in self.waiting.get(id(s), {}):
                # the call of an inlined comprehension's helper: its argument is the comprehension's first iterable, which
                # is evaluated in this scope before the comprehension is met (so a comprehension that feeds another one
                # comes first), and then the comprehension stands here
                for a in args:
                    self.expr(a, s)
                self.arrive(name, s)
                return
            case L.Call(func=L.Name(id="__bind__"), args=(L.Const(value=str() as name), value)):
                self.expr(value, s)
                if not expression_temporary(name, s.synthetic):
                    s.bind(name)               # a walrus the program wrote is a real binding
                return
        for child in _children(e):
            self.expr(child, s)


def expression_temporary(name: str, synthetic: frozenset[str]) -> bool:
    """A chained comparison's middle operand (`_cmp*`): a stack value in CPython, a temporary
    in L2, never a variable (review 2026-11-02, A8-4)."""
    return name in synthetic and name.startswith("_cmp")


def creation_order(name: str) -> int:
    """Synthetic names are numbered as the frontend makes them."""
    digits = len(name) - len(name.rstrip("0123456789"))
    return int(name[-digits:]) if digits else -1


def synthetic_unwind(names: set[str]) -> tuple[str, ...]:
    """Pop a region's hidden stack entries, newest first (including the with acquisition)."""
    return tuple(sorted(names, key=creation_order, reverse=True))


def moved_on_use(name: str, synthetic: frozenset[str]) -> bool:
    """A decorator's value (`_dec*`), evaluated before the definition and loaded exactly once,
    where it is applied: the load moves it into a temporary, so it dies after its call as the
    stack value does in CPython (review 2026-11-02, G7 2.3). And the iterator of a generator
    expression's outermost loop (`_loopit*`), which comes in as a parameter of the helper and is
    loaded once, by that loop: in CPython it is a value of the frame's stack, so it goes when the
    loop ends, before the frame's variables, and first of all when the frame is given up (RL-488). A list, set or dict
    comprehension's iterator too (`_compit*`), its one parameter: PEP 709 keeps it on the enclosing frame's stack, so it
    goes at the loop's end, before the comprehension's variables (RL-695's comprehension instance, 2026-12-06)."""
    # The async enter callable, its result and each turn's result likewise
    # leave the stack at their single load, before another suspension.
    return name in synthetic and name.startswith(("_dec", "_loopit", "_compit", "_aenter", "_aval", "_aitem"))


def _param_order(params: tuple[L.Param, ...]) -> list[str]:
    """co_varnames' order: positional parameters, keyword-only ones, then *args and **kwargs."""
    rank = {"positional-only": 0, "positional-or-keyword": 0, "keyword-only": 1, "*args": 2, "**kwargs": 3}
    return [p.name for p in sorted(params, key=lambda p: rank[p.kind])]


def _children(e: L.Expr) -> list[L.Expr]:
    out: list[L.Expr] = []
    for name in e.__dataclass_fields__:
        v = getattr(e, name)
        if isinstance(v, L.Expr):
            out.append(v)
        elif isinstance(v, tuple):
            for x in v:
                if isinstance(x, L.Expr):
                    out.append(x)
                elif isinstance(x, tuple) and len(x) == 2 and isinstance(x[1], L.Expr):
                    out.append(x[1])
    return out


# ---- analysis (symtable.c analyze_block, analyze_name, update_symbols) ------------------------

def _analyze(s: Scope, bound: set[str] | None, class_entry: Scope | None) -> set[str]:
    """Decides every name of `s` and its children; returns the names free in `s`."""
    local: set[str] = set()
    free: set[str] = set()
    # every name the scope uses, then the ones it only declares (`x: T` alone): those are
    # classified too, since a nested function may capture them, but get no slot
    names = list(s.order) + sorted(n for n in s.bound if n not in s.order)
    for name in names:
        if name in s.synthetic and name in s.bound:
            s.scopes[name] = LOCAL         # a hidden local, in any kind of scope
            local.add(name)
        elif name in s.globals:
            s.scopes[name] = GLOBAL_EXPLICIT
        elif name in s.nonlocals:
            if bound is None or name not in bound:
                raise SyntaxError(f"no binding for nonlocal '{name}' found")
            s.scopes[name] = FREE
            free.add(name)
        elif name in s.bound:
            s.scopes[name] = LOCAL
            local.add(name)
        elif class_entry is not None and name in class_entry.globals:
            s.scopes[name] = GLOBAL_EXPLICIT
        elif (class_entry is not None and name in class_entry.bound and name not in class_entry.nonlocals
              and name not in ("__classdict__", "__conditional_annotations__")):   # the class's own cells (RL-1142)
            s.scopes[name] = GLOBAL_IMPLICIT     # the class namespace or the globals, never the enclosing function
        elif bound is not None and name in bound:
            s.scopes[name] = FREE
            free.add(name)
        else:
            s.scopes[name] = GLOBAL_IMPLICIT
    # what the children see
    newbound: set[str] = set()
    if s.kind == "class":
        if bound is not None:
            newbound |= bound
        newbound |= set(_CLASS_IMPLICIT)
    else:
        if s.function_like:
            newbound |= local
        elif s.kind == "module":
            newbound |= {n for n in local if n in s.synthetic}
        if bound is not None:
            newbound |= bound
    # analyze_name discards a name the scope itself declares global from the bound set, used there or not: an
    # enclosing function's binding of it is invisible below this scope (review 2026-11-02, A8-6). A class body's
    # declaration does not reach what is nested in it: analyze_block hands the bound set down before it reads the
    # class's own names (C-3-137)
    if s.kind != "class":
        newbound -= s.globals
    allfree: set[str] = set()
    for child in s.children:
        # analyze_block carries the class entry through consecutive annotation
        # scopes (e.g. generic parameters, then a bound or an alias value).
        entry = (s if s.kind == "class" else class_entry) if child.can_see_class else None
        allfree |= _analyze(child, set(newbound), entry)
    if s.kind == "class":
        for implicit, flag in (("__class__", "needs_class_cell"), ("__classdict__", "needs_classdict")):
            if implicit in allfree:
                setattr(s, flag, True)
                allfree.discard(implicit)
        if "__conditional_annotations__" in allfree:   # the set of the annotations that ran: the body's cell (RL-1142)
            if s.scopes.get("__conditional_annotations__") == LOCAL:
                s.scopes["__conditional_annotations__"] = CELL
            allfree.discard("__conditional_annotations__")
    # update_symbols: a local some child captures is a cell; a name free in a child and bound
    # further out is free here too; in a class, a name it also uses itself is a free variable of
    # the class code as well (DEF_FREE_CLASS)
    class_free: set[str] = set()
    for name in sorted(allfree):
        sc = s.scopes.get(name)
        if sc == LOCAL and (s.function_like or name in s.synthetic):
            s.scopes[name] = CELL
            allfree.discard(name)
        elif sc is not None:
            # update_symbols sets classflag for annotation scopes too: their
            # own class lookup and a nested lambda's free variable can coexist.
            if (s.kind == "class" or s.can_see_class) and sc != FREE:
                class_free.add(name)
        elif bound is not None and name in bound:
            s.scopes[name] = FREE
            s.order.append(name)
        else:
            allfree.discard(name)          # global for the child: nothing to pass up
    _slots(s, class_free)
    return free | allfree


def co_varnames(s: Scope) -> tuple[str, ...]:
    """CPython's co_varnames: the parameters, then the other locals in order of first appearance, an inlined
    comprehension's variables (PEP 709) where the comprehension stands; the compiler's own names left out. A name an
    inlined comprehension assigns outward (`:=`) is a fast local of this code unless a nested function captures it
    (`comprehension_fast`)."""
    out: list[str] = [n for n in s.params if n not in s.synthetic]
    seen = set(out)
    fast = comprehension_fast(s)
    inlined = sorted(s.inlined_at, key=lambda pair: pair[0])
    at = 0

    def add(names: tuple[str, ...]) -> None:
        for n in names:
            if n not in seen:
                seen.add(n)
                out.append(n)

    for i, n in enumerate(s.order):
        while at < len(inlined) and inlined[at][0] <= i:
            add(_inlined_varnames(inlined[at][1], fast))
            at += 1
        if n in s.synthetic:
            continue
        if (s.scopes.get(n) == LOCAL and (s.function_like or n in s.params)) or (n in fast and s.function_like):
            add((n,))
    while at < len(inlined):
        add(_inlined_varnames(inlined[at][1], fast))
        at += 1
    return tuple(out)


def comprehension_fast(s: Scope) -> set[str]:
    """The names this scope holds as cells only because an inlined comprehension assigns them (`nonlocal` in the hoisted
    function): CPython stores them as fast locals, as no closure sees them. A nested function capturing one, through the
    comprehension or beside it, makes it a cell for both."""
    return {n for n, kind in s.scopes.items()
            if kind == CELL and n not in s.params and n not in s.synthetic and not _captured_by_a_closure(s, n)}


def _captured_by_a_closure(scope: Scope, name: str) -> bool:
    """Whether a scope with a frame of its own (a function, a lambda, a generator expression, a class body) below `scope`
    captures `name`, directly or through the comprehensions CPython inlines (PEP 709): those read and assign the enclosing
    code's fast locals, and make no cell."""
    for child in scope.children:
        if _is_inlined(scope, child):
            if _captured_by_a_closure(child, name):
                return True
        elif child.scopes.get(name) == FREE or name in child.freevars:
            return True                          # freevars: also what a class body binds itself and forwards to its methods (RL-460)
    return False


def _cpython_cells(s: Scope) -> set[str]:
    """The cells of this scope that are cells in CPython too: those a closure captures, and a class body's own two."""
    return {n for n in s.cellvars
            if n not in s.synthetic and (s.scopes.get(n) != CELL or _captured_by_a_closure(s, n))}


def _is_inlined(parent: Scope, child: Scope) -> bool:
    return any(c is child for _, c in parent.inlined_at)


def _inlined_fast_uses(s: Scope, fast: set[str]) -> Iterator[str]:
    """Fast locals of the containing frame first accessed in the inlined code.
    Visit nested comprehensions at the call, after their first iterable."""
    start = 0
    for end, child in s.inlined_at:
        yield from (n for n in s.order[start:end] if n in fast and s.scopes.get(n) == FREE)
        yield from _inlined_fast_uses(child, fast)
        start = end
    yield from (n for n in s.order[start:] if n in fast and s.scopes.get(n) == FREE)


def _inlined_varnames(s: Scope, fast: set[str]) -> tuple[str, ...]:
    """An inlined comprehension's variables as the enclosing code lists them: the names it isolates on entry, which are
    its locals and its cells (a cell of an inlined comprehension is a fast local of the enclosing code too), in order of
    first appearance, then those of its own inlined comprehensions, as the symbol table merged them after its own.
    Only after LOAD_FAST_AND_CLEAR for all those names do the body's own fast accesses take slots."""
    out: list[str] = []
    seen: set[str] = set()
    for n in s.order:
        # a global the comprehension assigns with := is isolated like its own variables (the symbol is bound in the
        # comprehension, so CPython gives it a fast local of the enclosing code that nothing ever stores to; RL-490)
        own = s.scopes.get(n) in (LOCAL, CELL) or (s.scopes.get(n) == GLOBAL_EXPLICIT and n in s.globals)
        if own and n not in s.synthetic and n not in seen:
            seen.add(n)
            out.append(n)
    for _, child in sorted(s.inlined_at, key=lambda pair: pair[0]):
        for m in _inlined_varnames(child, set()):
            if m not in seen:
                seen.add(m)
                out.append(m)
    if fast:
        out.extend(_inlined_fast_uses(s, fast))
    return tuple(out)


def _inlined_cells(s: Scope) -> set[str]:
    cells = _cpython_cells(s)
    for _, child in s.inlined_at:
        cells |= _inlined_cells(child)
    return cells


def co_cellvars(s: Scope) -> tuple[str, ...]:
    """CPython's co_cellvars: the cells that are fast locals too (parameters, an inlined comprehension's variables that a
    closure captures) in co_varnames' order, then the other cells sorted; a name only inlined comprehensions read or
    assign, this code's or a comprehension's own, is no cell (`_cpython_cells`; review log RL-445); the compiler's own
    names left out."""
    varnames = co_varnames(s)
    cells = _cpython_cells(s)
    for _, child in s.inlined_at:
        cells |= _inlined_cells(child)
    return tuple(n for n in varnames if n in cells) + tuple(sorted(cells - set(varnames)))


def _slots(s: Scope, class_free: set[str]) -> None:
    params = list(s.params)
    locals_ = [n for n in s.order if s.scopes.get(n) == LOCAL and n not in params]
    if s.function_like or s.kind in ("module", "class"):
        if not s.function_like:
            locals_ = [n for n in locals_ if n in s.synthetic]
        s.varnames = tuple(params + locals_)
    # parameters that are cells first, in parameter order, then the other cells sorted
    # (co_cellvars lists the localsplus entries marked CO_FAST_CELL)
    cells = [n for n in params if s.scopes.get(n) == CELL]
    cells += sorted(n for n, sc in s.scopes.items() if sc == CELL and n not in params)
    if s.kind == "class":                # a class body has no parameters: its cells are sorted together (dictbytype), the
        if s.needs_class_cell:           # implicit ones among them (__conditional_annotations__ sorts after __classdict__)
            cells.append("__class__")
        if s.needs_classdict:
            cells.append("__classdict__")
        cells.sort()
    s.cellvars = tuple(cells)
    s.freevars = tuple(sorted({n for n in s.order if s.scopes.get(n) == FREE} | class_free))


@dataclass
class Scopes:
    """The resolution of one module: the scope of each L1 scope node."""
    root: Scope
    by_node: dict[int, Scope]

    def of(self, node: object) -> Scope:
        return self.by_node[id(node)]

    def ref(self, s: Scope, name: str, ctx: str = "load") -> NameRef:
        """The NameRef CPython's compiler_nameop would emit for `name` in scope `s`."""
        sc = s.scopes.get(name)
        if sc is None:
            raise KeyError(f"resolve-names: {name!r} was never seen in {s.qualname}")
        if sc == LOCAL:
            if s.function_like or name in s.synthetic:
                return NameRef("local", name)
            return NameRef("name", name)
        if sc == CELL:
            return NameRef("cell", name)
        if sc == FREE:
            if name == "__conditional_annotations__":    # LOAD_DEREF, never the class namespace first (codegen_annotations)
                return NameRef("free", name)
            if ctx == "load" and s.kind == "class":
                return NameRef("classdict", name, then="free", mapping="locals")
            if ctx == "load" and s.can_see_class:
                return NameRef("classdict", name, then="free", mapping="__classdict__")
            return NameRef("free", name)
        if sc == GLOBAL_EXPLICIT:
            # codegen_nameop uses LOAD_FROM_DICT_OR_GLOBALS only for an implicit global.
            return NameRef("global", name)
        # GLOBAL_IMPLICIT
        if s.function_like:
            if ctx == "load" and s.can_see_class:
                return NameRef("classdict", name, then="global", mapping="__classdict__")
            if ctx == "load" and s.module_frame:      # inlined into module code, where an implicit global is OP_NAME (review F17 #2)
                return NameRef("name", name, mapping="module")
            return NameRef("global", name)
        return NameRef("name", name)


def resolve(m: L.Module) -> Scopes:
    c = _Collector(m.synthetic)
    root = c.module(m)
    _analyze(root, None, None)
    return Scopes(root, c.by_node)
