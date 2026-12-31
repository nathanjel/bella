"""Frontend: CPython ast (L0) -> L1 through registered desugaring passes.

Each desugaring is a pass on the L0 tree with a PassSpec (obligations stated, status tested
by pipeline/tests). The final pass lowers to L1 and raises ``Unsupported`` for every construct
it does not cover, naming it, so the gap is visible rather than approximated.
"""
from __future__ import annotations

import __future__
from builtins import compile, exec  # the host's own, whatever a program stores in builtins
import itertools
import sys
import tomllib
from types import CodeType
from collections.abc import Iterator, Sequence
from typing import Any

from pipeline.host import Path, __builtins__ as __builtins__, ast, dataclasses, dis
from pipeline.quiet import quiet_compile
from pipeline.l1 import grammar as L
from pipeline.l1.constants import constant_key
from pipeline.l1.captures import capture_plan
from pipeline.passes import manager
from pipeline.passes.spec import Discharge, Fact, Level, Obligation, PassSpec, register
from pipeline.typevocab import ATTRIBUTE as TYPE_ATTRIBUTE
from pipeline.typevocab import OBJECT, Typed, attach, type_of

_counter = itertools.count()
# Hygiene (review 2026-11-01, astra-low-01 #5): generated names never collide with an identifier
# of the program being lowered, and are recorded so that the module can hide them (Module.synthetic).
_TAKEN: set[str] = set()
_SYNTHETIC: set[str] = set()
_WALRUS_GLOBALS: set[str] = set()     # the walrus targets of the module's own comprehensions, of the module being lowered


def _tmp(prefix: str) -> str:
    while True:
        name = f"_{prefix}{next(_counter)}"
        if name not in _TAKEN:
            _SYNTHETIC.add(name)
            return name


def _stores_exchanged(s: ast.Assign) -> bool:
    """The shape of `a, b = x, y` whose stores CPython's optimizer exchanges (L.Assign.swapped): the compiler emits
    BUILD_TUPLE n and UNPACK_SEQUENCE n for a tuple display assigned to n targets, the optimizer makes SWAP n of the pair for
    n of 2 or 3, and apply_static_swaps then removes the SWAP by exchanging the first store with the last where the n
    instructions after it are stores of different names on one line. Measured on 3.15.2 for each shape
    (conformance/cases/C-3-79)."""
    target, value = s.targets[0], s.value
    if not isinstance(target, (ast.Tuple, ast.List)) or not isinstance(value, ast.Tuple):
        return False
    count = len(target.elts)
    if count not in (2, 3) or len(value.elts) != count or any(isinstance(e, ast.Starred) for e in value.elts):
        return False
    names = [e for e in target.elts if isinstance(e, ast.Name)]
    return (len(names) == count and len({e.id for e in names}) == count and len({e.lineno for e in names}) == 1
            and not any(e.id in _SYNTHETIC for e in names))


def _identifiers(tree: ast.AST) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            out.add(node.id)
        elif isinstance(node, ast.arg):
            out.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                               ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec)):
            out.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            out.update(node.names)
        elif isinstance(node, ast.alias):
            out.add((node.asname or node.name).split(".")[0])
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name is not None:
            out.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            out.add(node.rest)
        elif isinstance(node, ast.keyword) and node.arg:
            out.add(node.arg)
    return out


# ---------------------------------------------------------------------------------------------
# Dialect checks on L0 (compile-time errors with a register id)
# ---------------------------------------------------------------------------------------------

class _BuiltinsBinding(ast.NodeVisitor):
    """E-06 (the author's decision of 2026-11-25, Question 46): rebinding a module's `__builtins__` is excluded, and its
    direct forms are refused at compile time. CPython's functions made after the binding take it as their builtins
    (`_PyDict_LoadBuiltinsFromGlobals`), the runtime's never do, so a program with one would run on the wrong builtins.
    What binds the module's name: a store at module scope (an assignment, `for`, `with`, `except ... as`, an import, a
    `def` or `class`, a match capture, `type`), a walrus there (in a comprehension too, which binds in the enclosing
    scope), any `global __builtins__`, and an import of a submodule of that name, which CPython sets as its package's
    attribute. A deletion at module scope is refused too (review F48, RL-1019): CPython's C looks the namespace's
    `__builtins__` up again when it imports (`PyImport_Import`), so after `del __builtins__` a generic class statement,
    `time.strptime` and the like raise KeyError there. An annotation without a value binds nothing, but CPython evaluates
    what its target is made of (`box[(__builtins__ := 1)]: int`); a function's local or a class body's attribute of that
    name leaves the builtins alone, as in CPython. What reaches the name otherwise (`globals()`, `vars()`, `setattr`) is
    not detected: the write stays in the namespace and is not used (section 4 of the specification)."""

    NAME = "__builtins__"

    def __init__(self) -> None:
        self.scope = 0                           # functions, lambdas and class bodies around the node
        self.comprehensions = 0

    def refuse(self, node: ast.AST, how: str) -> None:
        raise L.DialectError(f"E-06: {how} `__builtins__` (rebinding a module's builtins is excluded) "
                             f"(line {getattr(node, 'lineno', '?')})")

    def binds_module(self) -> bool:
        return self.scope == 0 and self.comprehensions == 0

    def visit_Name(self, node: ast.Name) -> None:
        if node.id == self.NAME and self.binds_module():
            if isinstance(node.ctx, ast.Store):
                self.refuse(node, "assigning to")
            if isinstance(node.ctx, ast.Del):
                self.refuse(node, "deleting")

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is None:                   # `__builtins__: T` binds nothing; a subscript's or attribute's object is evaluated
            if not isinstance(node.target, ast.Name):
                self.visit(node.target)
            self.visit(node.annotation)
        else:
            self.generic_visit(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        if node.target.id == self.NAME and self.scope == 0:
            self.refuse(node, "assigning to")
        self.visit(node.value)

    def visit_Global(self, node: ast.Global) -> None:
        if self.NAME in node.names:
            self.refuse(node, "a global declaration of")

    def visit_alias(self, node: ast.alias) -> None:
        if (node.asname or node.name.split(".")[0]) == self.NAME and self.binds_module():
            self.refuse(node, "importing as")
        if self.NAME in node.name.split(".")[1:]:    # `import pkg.__builtins__`: the package's attribute, wherever the import is
            self.refuse(node, "importing a submodule named")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        # An absolute import's first component has no parent package to write to.
        # The alias visitor checks the name actually bound by the statement.
        if node.module is not None and self.NAME in node.module.split(".")[0 if node.level else 1:]:
            self.refuse(node, "importing a submodule named")
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name == self.NAME and self.binds_module():
            self.refuse(node, "binding an exception to")
        self.generic_visit(node)

    def _capture(self, node: ast.MatchAs | ast.MatchStar | ast.MatchMapping, name: str | None) -> None:
        if name == self.NAME and self.binds_module():
            self.refuse(node, "a match capture of")
        self.generic_visit(node)

    def visit_MatchAs(self, node: ast.MatchAs) -> None:
        self._capture(node, node.name)

    def visit_MatchStar(self, node: ast.MatchStar) -> None:
        self._capture(node, node.name)

    def visit_MatchMapping(self, node: ast.MatchMapping) -> None:
        self._capture(node, node.rest)

    def _enter(self, node: ast.AST, outside: list[ast.AST], inside: list[ast.AST]) -> None:
        for n in outside:                         # evaluated where the definition is: decorators, defaults, bases
            self.visit(n)
        self.scope += 1
        for n in inside:
            self.visit(n)
        self.scope -= 1

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if node.name == self.NAME and self.binds_module():
            self.refuse(node, "defining a function named")
        a = node.args
        self._enter(node, [*node.decorator_list, *a.defaults, *(d for d in a.kw_defaults if d is not None)], [*node.body])

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if node.name == self.NAME and self.binds_module():
            self.refuse(node, "defining a class named")
        self._enter(node, [*node.decorator_list, *node.bases, *(k.value for k in node.keywords)], [*node.body])

    def visit_Lambda(self, node: ast.Lambda) -> None:
        a = node.args
        self._enter(node, [*a.defaults, *(d for d in a.kw_defaults if d is not None)], [node.body])

    def _comprehension(self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp) -> None:
        self.comprehensions += 1
        self.generic_visit(node)
        self.comprehensions -= 1

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._comprehension(node)

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._comprehension(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._comprehension(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._comprehension(node)


def _imported_names(tree: ast.Module) -> frozenset[str]:
    """The names an import statement binds in the module's own scope, which CPython's symbol table marks DEF_IMPORT in its
    top scope (is_import_originated reads them: a method call on such a name is a plain call, codegen.c). A function's or a
    class's imports are their scopes' own."""
    out: set[str] = set()

    def walk(stmts: list[ast.stmt]) -> None:
        for st in stmts:
            if isinstance(st, ast.Import):
                out.update(a.asname or a.name.partition(".")[0] for a in st.names)
            elif isinstance(st, ast.ImportFrom):
                out.update(a.asname or a.name for a in st.names if a.name != "*")
            elif not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for name in ("body", "orelse", "finalbody"):
                    walk(getattr(st, name, []))
                for h in getattr(st, "handlers", []):
                    walk(h.body)
                for case in getattr(st, "cases", []):
                    walk(case.body)
    walk(tree.body)
    return frozenset(out)


def check_builtins_binding(tree: ast.AST) -> None:
    """E-06: a binding of a module's `__builtins__` is refused at compile time (_BuiltinsBinding)."""
    _BuiltinsBinding().visit(tree)


def check_finally(tree: ast.AST) -> None:
    """D-10: return, break or continue that would leave a finally block is a compile-time error
    (CPython 3.14+ warns, PEP 765). break/continue of a loop inside the finally block are fine."""
    def scan(stmts: list[ast.stmt], in_loop: bool) -> None:
        for st in stmts:
            if isinstance(st, ast.Return) or (isinstance(st, (ast.Break, ast.Continue)) and not in_loop):
                kind = type(st).__name__.lower()
                raise L.DialectError(f"D-10: '{kind}' leaving a finally block is a compile-time error (line {st.lineno})")
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            loops = isinstance(st, (ast.For, ast.AsyncFor, ast.While))
            for fld in ("body", "orelse", "finalbody"):
                inner = getattr(st, fld, None)
                if isinstance(inner, list):
                    scan(inner, in_loop or (loops and fld == "body"))
            for h in getattr(st, "handlers", []):
                scan(h.body, in_loop)
            for case in getattr(st, "cases", []):
                scan(case.body, in_loop)

    for node in ast.walk(tree):
        if isinstance(node, (ast.Try, ast.TryStar)):
            scan(node.finalbody, False)


# Builtins the desugarings call are intrinsics: a name no source can spell (a colon), lowered to
# L.Intrinsic, so a program binding `type`, `iter` or `format` cannot change what a `with`
# statement, a comprehension or an f-string does.
_INTRINSIC = "bella:"


def _intrinsic(name: str) -> ast.Name:
    return ast.Name(id=_INTRINSIC + name, ctx=ast.Load())


def _copy_loc[N: ast.AST](new: N, old: ast.AST) -> N:
    return ast.copy_location(new, old)


def _at_line[N: ast.AST](tree: N, line: int) -> N:
    """Every located node of `tree` on `line` (0: no line of its own, the line in force; RL-1222)."""
    for n in ast.walk(tree):
        if isinstance(n, (ast.stmt, ast.expr, ast.excepthandler, ast.arg, ast.keyword, ast.alias, ast.pattern)):
            n.lineno = n.end_lineno = line
    return tree


def _as_module(tree: object) -> ast.Module:
    assert isinstance(tree, ast.Module)
    return tree


# ---------------------------------------------------------------------------------------------
# L0 -> L0 desugarings
# ---------------------------------------------------------------------------------------------

def _annotate_function(entries: list[tuple[str, ast.expr, int | None]], condition: ast.expr | None,
                        future: bool, line: ast.AST) -> ast.FunctionDef:
    """PEP 649 as 3.15.2 compiles a module's or a class's annotations: __annotate__(format, /)
    raising NotImplementedError above VALUE_WITH_FAKE_GLOBALS, else a dict filled in order, a
    conditional annotation only if its index is in the conditional set (its statement ran);
    under PEP 563 the values are the annotations' source text."""
    fmt, d = _tmp("format"), _tmp("ann")
    body: list[ast.stmt] = [
        ast.If(test=ast.Compare(left=ast.Name(id=fmt, ctx=ast.Load()), ops=[ast.Gt()], comparators=[ast.Constant(2)]),
               body=[ast.Raise(exc=_intrinsic("NotImplementedError"), cause=None)], orelse=[]),
        ast.Assign(targets=[ast.Name(id=d, ctx=ast.Store())], value=ast.Dict(keys=[], values=[]))]
    for key, annotation, index in entries:
        value = ast.Constant(annotation_text(annotation)) if future else annotation
        store: ast.stmt = ast.Assign(targets=[ast.Subscript(value=ast.Name(id=d, ctx=ast.Load()), slice=ast.Constant(key),
                                                            ctx=ast.Store())], value=value)
        if index is not None:
            assert condition is not None
            store = ast.If(test=ast.Compare(left=ast.Constant(index), ops=[ast.In()], comparators=[condition]),
                           body=[store], orelse=[])
        body.append(store)
    body.append(ast.Return(ast.Name(id=d, ctx=ast.Load())))
    fn = ast.FunctionDef(name="__annotate__", args=ast.arguments(posonlyargs=[ast.arg(arg=fmt)], args=[], kwonlyargs=[],
                                                                 kw_defaults=[], defaults=[]),
                         body=body, decorator_list=[], returns=None, type_params=[])
    fn.bella_public = {fmt: "format"}  # type: ignore[attr-defined]
    fn.bella_annotation = True  # type: ignore[attr-defined]
    return ast.fix_missing_locations(_copy_loc(fn, line))


# ---- constants folded as CPython's compiler folds them (Question 37: B; RL-623, RL-972, RL-978) ----
_FOLD_UNARY = (ast.USub, ast.UAdd, ast.Invert, ast.Not)


def _constant_tree(e: ast.expr) -> bool:
    """Made of constants and of what CPython's optimiser folds over them (Python/flowgraph.c: fold_const_binop,
    fold_const_unaryop, fold_tuple_of_constants and the subscription among the binary operations, by a key or by a slice of
    constants). The name __debug__ and a literal f-string also load constants. A conditional
    or boolean operation has a join even if a later optimization removes the branch."""
    match e:
        case ast.Constant() | ast.Name(id="__debug__", ctx=ast.Load()) | ast.JoinedStr(values=[] | [ast.Constant()]):
            return True
        case ast.UnaryOp(op=op, operand=operand):
            return isinstance(op, _FOLD_UNARY) and _constant_tree(operand)
        case ast.BinOp(left=left, op=op, right=right):
            return not isinstance(op, ast.MatMult) and _constant_tree(left) and _constant_tree(right)
        case ast.Tuple(elts=items, ctx=ast.Load()):
            return all(not isinstance(x, ast.Starred) and _constant_tree(x) for x in items)
        case ast.Subscript(value=value, slice=ast.Slice(lower=lower, upper=upper, step=step), ctx=ast.Load()):
            # a slice of constants is a constant (BUILD_SLICE folded), and the subscription by it folds too
            return _constant_tree(value) and all(part is None or _constant_tree(part) for part in (lower, upper, step))
        case ast.Subscript(value=value, slice=key, ctx=ast.Load()):
            return _constant_tree(value) and _constant_tree(key)
    return False


def _folded(e: ast.expr) -> tuple[bool, object]:
    """What CPython 3.15.2's compiler makes of an expression of constants: one load of the constant it folded (LOAD_CONST,
    LOAD_SMALL_INT, or LOAD_COMMON_CONSTANT of a value), or operations left to run. The pinned compiler is asked, so the limits (MAX_INT_SIZE and the others), what it
    refuses because it raises, and the very object it makes (a NaN's sign) are its own."""
    if isinstance(e, ast.Constant) or not _constant_tree(e):
        return False, None
    return _constant_load(e)


def _constant_load(e: ast.expr) -> tuple[bool, object]:
    with quiet_compile():
        code = compile(ast.Expression(body=e), "<fold>", "eval")
    ops = [i for i in dis.get_instructions(code) if i.opname not in ("RESUME", "NOT_TAKEN", "NOP")]
    # 3.15 loads a folded None, '', True, False or -1 as one of its common constants (LOAD_COMMON_CONSTANT); the others in
    # that table are classes and functions, which no expression of constants gives
    if len(ops) == 2 and ops[1].opname == "RETURN_VALUE" and (
            ops[0].opname in ("LOAD_CONST", "LOAD_SMALL_INT")
            or (ops[0].opname == "LOAD_COMMON_CONSTANT" and not callable(ops[0].argval))):
        return True, ops[0].argval
    return False, None


def _stable_hash(value: object) -> bool:
    """String and bytes hashes use the process seed, NaNs use identity."""
    if type(value) is tuple:
        return all(_stable_hash(x) for x in value)
    return not isinstance(value, (str, bytes)) and value == value


class _FoldConstants(ast.NodeTransformer):
    """Folds what CPython's compiler folds, and gives the module's equal constants one object (the compiler's merge of
    constants, keyed by _PyCode_ConstantKey): a folded tuple, a float or a big int written in two functions is one."""

    def __init__(self, stringified: bool) -> None:
        self.merged: dict[tuple[object, ...], object] = {}
        self.sets: list[ast.Set] = []
        self.stringified = stringified           # `from __future__ import annotations`: annotations are their text, unfolded

    def one(self, value: object) -> object:
        return self.merged.setdefault(constant_key(value), value)

    @staticmethod
    def constants(items: list[ast.expr]) -> tuple[object, ...] | None:
        # get_const_loading_instrs walks back in one basic block. Use only items
        # already folded by the visit. Compiling a substitute tuple can hide a join
        # (e.g. 1 if __debug__ else 2) and make a runtime BUILD look constant.
        if all(isinstance(x, ast.Constant) for x in items):
            return tuple(x.value for x in items if isinstance(x, ast.Constant))
        return None

    def iterated(self, e: ast.expr) -> ast.expr:
        """flowgraph.c optimize_lists_and_sets and fold_constant_seq_into_load_const (RL-1370).
        Only a display immediately followed by GET_ITER or CONTAINS_OP. A star leaves an extend/update,
        and above _PY_STACK_USE_GUIDELINE only a complete run of constant appends folds."""
        if not isinstance(e, (ast.List, ast.Set)) or any(isinstance(x, ast.Starred) for x in e.elts):
            return e
        values = self.constants(e.elts)
        if values is not None:
            if isinstance(e, ast.Set):
                e.bella_frozen_items = values  # type: ignore[attr-defined]
                # the oracle's claim is about a set, and the value is a frozenset now: no claim is kept (attach-types'
                # fact_sound: where the correspondence does not hold the type is object)
                if hasattr(e, TYPE_ATTRIBUTE):
                    delattr(e, TYPE_ATTRIBUTE)
                return e
            made = ast.copy_location(ast.Constant(self.one(values)), e)  # type: ignore[arg-type]
            made.bella_folded = True  # type: ignore[attr-defined]
            return made
        if isinstance(e, ast.List) and len(e.elts) <= 30:
            return ast.copy_location(ast.Tuple(elts=e.elts, ctx=ast.Load()), e)
        return e

    def share_frozen(self, tree: ast.Module) -> None:
        """CPython merges equal frozensets across the module. Includes the SET_UPDATE of a
        mutable display (or the prefix before a star). Reuse the winning insertion order, since
        reinsertion in table order can change the table and the program chooses its hash seed."""
        groups: dict[tuple[object, ...], dict[ast.Set, tuple[object, ...]]] = {}
        for node in self.sets:
            if hasattr(node, "bella_frozen_items"):
                items = node.bella_frozen_items
            elif 3 <= len(node.elts) <= 30:
                n = next((i for i, x in enumerate(node.elts) if isinstance(x, ast.Starred)), len(node.elts))
                if n < 3 or (items := self.constants(node.elts[:n])) is None:
                    continue
                # SET_UPDATE of a leading star is the unpack itself, never a folded prefix.
                node.bella_folded_prefix = True  # type: ignore[attr-defined]
            else:
                continue
            groups.setdefault(constant_key(frozenset(items)), {})[node] = items
        for group in groups.values():
            if len(group) < 2 or len({constant_key(items) for items in group.values()}) < 2:
                continue
            # Mutable displays also share the SET_UPDATE input. Extend sharing to
            # mutable-only groups with run-independent hashes. Interning strings
            # can rebuild a frozen table, which replay of the source cannot model.
            if not any(hasattr(node, "bella_frozen_items") for node in group) and not _stable_hash(next(iter(group.values()))):
                continue
            # Compilation order isn't AST order (nested code objects, dead blocks). Ask CPython
            # which display wins. Substitute two colliding integers for the constant items only,
            # preserving BUILD_SET/SET_ADD and the prefix length. Their table order records one
            # bit of the winning display's index per compile, independently of the hash seed.
            a = 256
            while constant_key(frozenset((a, a + 8))) in groups:
                a += 16
            marker = constant_key(frozenset((a, a + 8)))
            winner = 0
            saved = {node: node.elts for node in group}
            try:
                for bit in range((len(group) - 1).bit_length()):
                    for i, (node, values) in enumerate(group.items()):
                        pair = (a + 8, a) if i & (1 << bit) else (a, a + 8)
                        node.elts = [ast.copy_location(ast.Constant(pair[j % 2]), x) if j < len(values) else x
                                     for j, x in enumerate(saved[node])]
                    code = check_compile(tree, "<set display>", "exec", getattr(tree, "bella_future", frozenset()))
                    todo = [code]
                    while todo:
                        for c in todo.pop().co_consts:
                            if isinstance(c, CodeType):
                                todo.append(c)
                            elif isinstance(c, frozenset) and constant_key(c) == marker and next(iter(c)) == a + 8:
                                winner |= 1 << bit
            finally:
                for node, elts in saved.items():
                    node.elts = elts
            chosen = list(group.values())[winner]
            for node, values in group.items():
                if hasattr(node, "bella_frozen_items"):
                    node.bella_frozen_items = chosen
                else:
                    # Keep the mutable display's original BUILD_SET size, even if a different
                    # number of duplicates went into the same constant in another display.
                    ordered = list(dict.fromkeys(chosen))
                    ordered.extend([ordered[-1]] * (len(values) - len(ordered)))
                    for i, value in enumerate(ordered):
                        made = ast.copy_location(ast.Constant(value), node.elts[i])  # type: ignore[arg-type]
                        made.bella_folded = True  # type: ignore[attr-defined]
                        node.elts[i] = made

    def visit(self, node: ast.AST) -> ast.AST:
        if self.stringified and isinstance(node, ast.arg):
            return node
        if self.stringified and isinstance(node, ast.AnnAssign):
            node.target = self.visit(node.target)  # type: ignore[assignment]
            if node.value is not None:
                node.value = self.visit(node.value)  # type: ignore[assignment]
            return node
        if self.stringified and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            returns, node.returns = node.returns, None
            self.generic_visit(node)
            node.returns = returns
            return node
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List))
                and not any(isinstance(t, ast.Starred) for t in node.targets[0].elts) and isinstance(node.value, ast.Tuple)
                and len(node.value.elts) == len(node.targets[0].elts)):
            # BUILD_TUPLE n then UNPACK_SEQUENCE n: the optimiser exchanges the stores (or drops both) instead of folding the
            # tuple (optimize_basic_block), which _stores_exchanged reads from the display; only its items are folded
            node.targets = [self.visit(node.targets[0])]  # type: ignore[list-item]
            node.value.elts = [self.visit(e) for e in node.value.elts]  # type: ignore[misc]
            return node
        if isinstance(node, ast.expr):
            done, value = _folded(node)
            if done:
                made = ast.copy_location(ast.Constant(self.one(value)), node)  # type: ignore[arg-type]   # a tuple too
                made.bella_folded = True  # type: ignore[attr-defined]
                return made
            if isinstance(node, ast.Constant) and not isinstance(node.value, (str, bool)) and node.value is not None \
                    and node.value is not Ellipsis:
                node.value = self.one(node.value)  # type: ignore[assignment]
                return node
        self.generic_visit(node)
        if isinstance(node, ast.Set):
            self.sets.append(node)
        elif isinstance(node, ast.For):
            node.iter = self.iterated(node.iter)
        elif isinstance(node, ast.YieldFrom):
            node.value = self.iterated(node.value)
        elif isinstance(node, ast.Compare) and isinstance(node.ops[-1], (ast.In, ast.NotIn)):
            # An earlier comparator is also the next left operand. SWAP/COPY precede CONTAINS_OP.
            node.comparators[-1] = self.iterated(node.comparators[-1])
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # Setup of an inlined comprehension or CALL of a genexpr intervenes after the outer iterable.
            for gen in node.generators[1:]:
                if not gen.is_async:
                    gen.iter = self.iterated(gen.iter)
        return node


@register(PassSpec(
    name="attach-types", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.TYPES}),
    obligations=(
        Obligation("wf", "every type attached is one of pipeline/typevocab.py's vocabulary (well_formed), on an ast expression"),
        Obligation("fact_sound", "for each typed L2 temporary, the attached type is the vocabulary translation of mypy's claim for "
                                 "the source expression whose value that temporary holds; where Bella cannot establish that "
                                 "correspondence it attaches object (the author, 2026-12-09). A claim, not a fact about every "
                                 "value: a pass that uses a type guards it with the exact class first; eval2's checking mode keeps "
                                 "the census of where claims fail (conformance/types-baseline.txt)"),
        Obligation("terminates", "one walk of the ast"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_oracle_types.py", "make eval2-corpus", "make targets-eval2", "make compiled-corpus"),
))
def attach_types(tree: ast.Module) -> ast.Module:
    """The oracle's types (pipeline/oracle.py; phase 2's C1), given to `lower` by the build for a module of the program's own, put on
    the ast's expressions before any other pass; a module with none (the standard library, a dependency, an untyped build) is
    left as it is, every expression `object`."""
    typed: list[Typed] | None = getattr(tree, "bella_typed", None)
    if typed:
        attach(tree, typed)
    return tree


@register(PassSpec(
    name="fold-constants", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.CONSTANTS_FOLDED}),
    obligations=(
        Obligation("wf", "a folded expression is an ast.Constant marked bella_folded, in the place of the expression"),
        Obligation("semantics", "exactly the expressions CPython 3.15.2's compiler makes one load of a constant of (LOAD_CONST, "
                                "LOAD_SMALL_INT, or LOAD_COMMON_CONSTANT of a value; the pinned compiler is asked of each), "
                                "the value its own object: a folded constant is the same object at every evaluation; equal "
                                "constants of one module are one (the emitter's keys, _PyCode_ConstantKey's)"),
        Obligation("terminates", "one probe a node, a folded node not entered"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("conformance/cases/C-3-93", "pipeline/tests/test_review_2026_11_26_f48.py", "pipeline/tests/test_l1_forms.py",
              "pipeline/tests/test_display_rewrites.py", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def fold_constants(tree: ast.Module) -> ast.Module:
    folder = _FoldConstants("annotations" in getattr(tree, "bella_future", frozenset()))
    folded = folder.visit(tree)
    folder.share_frozen(tree)
    assert isinstance(folded, ast.Module)
    return folded


class _Annotations:
    """Module and class annotations as 3.15.2 compiles them (PEP 649):

    * module: __annotate__ is made at the start of the body, then the set
      __conditional_annotations__ (both before the docstring's __doc__); every annotation
      statement, once it ran, adds its index to the set;
    * class: only annotations inside blocks are conditional, their set a hidden variable of the
      class; the function is stored as __annotate_func__ at the end of the body and reads names
      from the class's namespace first;
    * a non-simple target's annotation is never evaluated; `x: T` without a value makes x
      local (Declare), its name mangled as the symbol table mangles it; an attribute or
      subscript target without a value still has its object (and its index, each part of a
      slice) evaluated, in every scope. The module's docstring becomes an explicit __doc__ store.

    Under PEP 563 (`from __future__ import annotations`) a module or class whose own statements
    hold an annotation sets up a real __annotations__ mapping first (SETUP_ANNOTATIONS: before
    the docstring's __doc__, after the module's set of conditional annotations), and each simple
    annotation stores its source text in it as it runs; no __annotate__ is made."""

    def __init__(self, future: bool) -> None:
        self.future = future
        self.classes: list[str] = []

    @property
    def private(self) -> str | None:
        return self.classes[-1] if self.classes else None

    def run(self, tree: ast.Module) -> ast.Module:
        # an expression's text (eval, compile in mode "eval") has no docstring: a str literal is its value (review F17 #1)
        doc = None if getattr(tree, "bella_eval", False) else _docstring(tree.body)
        body = tree.body[1:] if doc is not None else tree.body
        annotated = self.has_annotations(tree.body)     # before block() rewrites nested statements in place
        entries: list[tuple[str, ast.expr, int | None]] = []
        body = self.block(body, entries, module=True, depth=0, condition=ast.Name(id="__conditional_annotations__", ctx=ast.Load()))
        prologue: list[ast.stmt] = []
        if entries:
            prologue.append(_annotate_function(entries, ast.Name(id="__conditional_annotations__", ctx=ast.Load()),
                                               self.future, tree))
        if annotated:
            prologue.append(ast.Assign(targets=[ast.Name(id="__conditional_annotations__", ctx=ast.Store())],
                                       value=ast.Call(func=_intrinsic("set"), args=[], keywords=[])))
        if annotated and self.future:
            prologue.append(_setup_annotations())
        if doc is not None:
            prologue.append(ast.Assign(targets=[ast.Name(id="__doc__", ctx=ast.Store())], value=ast.Constant(doc)))
        for st in prologue:
            ast.copy_location(st, tree.body[0] if tree.body else tree)
            ast.fix_missing_locations(st)
        tree.body = [*prologue, *body]
        return tree

    @staticmethod
    def has_annotations(stmts: list[ast.stmt]) -> bool:
        def walk(body: list[ast.stmt]) -> bool:
            for s in body:
                if isinstance(s, ast.AnnAssign):
                    return True
                if isinstance(s, _DEFS):
                    continue
                for fld in ("body", "orelse", "finalbody"):
                    inner = getattr(s, fld, None)
                    if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt) and walk(inner):
                        return True
                if any(walk(h.body) for h in getattr(s, "handlers", [])) or any(walk(c.body) for c in getattr(s, "cases", [])):
                    return True
            return False
        return walk(stmts)

    def block(self, stmts: list[ast.stmt], entries: list[tuple[str, ast.expr, int | None]], module: bool, depth: int,
              condition: ast.expr | None) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for s in stmts:
            if isinstance(s, ast.AnnAssign):
                out += self.annassign(s, entries, module, depth, condition)
            elif isinstance(s, ast.ClassDef):
                out.append(self.class_(s))
            elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
                s.body = self.function_body(s.body)
                out.append(s)
            else:
                for fld in ("body", "orelse", "finalbody"):
                    inner = getattr(s, fld, None)
                    if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                        setattr(s, fld, self.block(inner, entries, module, depth + 1, condition))
                for h in getattr(s, "handlers", []):
                    h.body = self.block(h.body, entries, module, depth + 1, condition)
                for case in getattr(s, "cases", []):
                    case.body = self.block(case.body, entries, module, depth + 1, condition)
                out.append(s)
        return out

    def function_body(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        """In a function an annotation is never evaluated: `x: T = v` assigns, `x: T` declares."""
        out: list[ast.stmt] = []
        for s in stmts:
            if isinstance(s, ast.AnnAssign):
                if s.value is not None:
                    out.append(_copy_loc(ast.Assign(targets=[s.target], value=s.value), s))
                elif s.simple and isinstance(s.target, ast.Name):
                    out.append(_declare(s, self.private))
                else:
                    out += _annotated_target_parts(s)
                continue
            if isinstance(s, ast.ClassDef):
                out.append(self.class_(s))
                continue
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
                s.body = self.function_body(s.body)
            else:
                for fld in ("body", "orelse", "finalbody"):
                    inner = getattr(s, fld, None)
                    if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                        setattr(s, fld, self.function_body(inner))
                for h in getattr(s, "handlers", []):
                    h.body = self.function_body(h.body)
                for case in getattr(s, "cases", []):
                    case.body = self.function_body(case.body)
            out.append(s)
        return out

    def annassign(self, s: ast.AnnAssign, entries: list[tuple[str, ast.expr, int | None]], module: bool, depth: int,
                  condition: ast.expr | None) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        if s.value is not None:
            out.append(_copy_loc(ast.Assign(targets=[s.target], value=s.value), s))
        elif s.simple and isinstance(s.target, ast.Name):
            out.append(_declare(s, self.private))
        else:
            out += _annotated_target_parts(s)
        if s.simple and isinstance(s.target, ast.Name) and self.future:
            # PEP 563: the text, then LOAD_NAME __annotations__, the mangled name, STORE_SUBSCR
            key = mangle(self.private, s.target.id)
            out.append(_copy_loc(ast.Assign(
                targets=[ast.Subscript(value=ast.Name(id="__annotations__", ctx=ast.Load()), slice=ast.Constant(key),
                                       ctx=ast.Store())],
                value=ast.Constant(annotation_text(s.annotation))), s))
        elif s.simple and isinstance(s.target, ast.Name):
            key = mangle(self.private, s.target.id)
            index: int | None = None
            if module or depth > 0:
                index = len([e for e in entries if e[2] is not None])
                assert condition is not None
                out.append(_copy_loc(ast.Expr(ast.Call(func=_intrinsic("set_add"), args=[condition, ast.Constant(index)],
                                                       keywords=[])), s))
            entries.append((key, s.annotation, index))
        # a non-simple target's annotation is never evaluated
        return [ast.fix_missing_locations(o) for o in out]

    def class_(self, c: ast.ClassDef) -> ast.ClassDef:
        self.classes.append(c.name)
        condition_name = "__conditional_annotations__"   # a cell of the class body, which __annotate__ reads (RL-1142)
        entries: list[tuple[str, ast.expr, int | None]] = []
        doc = _docstring(c.body)
        rest = c.body[1:] if doc is not None else c.body
        annotated = self.has_annotations(rest)          # before block() rewrites nested statements in place
        body = self.block(rest, entries, module=False, depth=0, condition=ast.Name(id=condition_name, ctx=ast.Load()))
        self.classes.pop()
        head = c.body[:1] if doc is not None else []
        if any(index is not None for _, _, index in entries):
            made = ast.fix_missing_locations(_copy_loc(ast.Assign(
                targets=[ast.Name(id=condition_name, ctx=ast.Store())],
                value=ast.Call(func=_intrinsic("set"), args=[], keywords=[])), c))
            if c.decorator_list:      # stored at the class body's first line, its first decorator's (RL-1222)
                _at_line(made, c.decorator_list[0].lineno)
            head.append(made)
        tail: list[ast.stmt] = []
        if entries:
            fn = _annotate_function(entries, ast.Name(id=condition_name, ctx=ast.Load()), self.future, c)
            if c.decorator_list:      # the class body's first line, its code's co_firstlineno: the first decorator's (compiler_class)
                fn.lineno = c.decorator_list[0].lineno
            fn.bella_store = "__annotate_func__"  # type: ignore[attr-defined]
            fn.bella_classdict = True  # type: ignore[attr-defined]
            tail.append(fn)
        c.body = [*head, *body, *tail] or [ast.Pass()]
        if annotated:
            c.bella_has_annotations = True  # type: ignore[attr-defined]
            if self.future:
                c.bella_setup_annotations = True  # type: ignore[attr-defined]  # desugar-class-body places it before __doc__
        return c


def _declare(s: ast.AnnAssign, private: str | None) -> ast.stmt:
    """`x: T` with no value: x is a local of a function (the symbol table binds it), mangled in a class."""
    assert isinstance(s.target, ast.Name)
    node = ast.Expr(ast.Call(func=_intrinsic("declare"), args=[ast.Constant(mangle(private, s.target.id))], keywords=[]))
    return ast.fix_missing_locations(_copy_loc(node, s))


def _annotated_target_parts(s: ast.AnnAssign) -> list[ast.stmt]:
    """codegen_check_ann_expr and codegen_check_ann_subscr (Python/codegen.c, 3.15.2): an
    annotated attribute or subscript with no value still evaluates the object and, for a
    subscript, the index (each bound of a slice, each element of an extended slice), and reads
    or stores nothing; a name target evaluates nothing."""
    parts: list[ast.expr] = []

    def index(e: ast.expr) -> None:
        if isinstance(e, ast.Slice):
            parts.extend(x for x in (e.lower, e.upper, e.step) if x is not None)
        elif isinstance(e, ast.Tuple):
            for x in e.elts:
                index(x)
        else:
            parts.append(e)
    if isinstance(s.target, ast.Attribute):
        parts.append(s.target.value)
    elif isinstance(s.target, ast.Subscript):
        parts.append(s.target.value)
        index(s.target.slice)
    return [ast.fix_missing_locations(_copy_loc(ast.Expr(p), p)) for p in parts]


def _setup_annotations() -> ast.stmt:
    """SETUP_ANNOTATIONS: the setup_annotations intrinsic makes __annotations__ in the running
    module's or class's namespace unless it holds one (PEP 563)."""
    return ast.Expr(ast.Call(func=_intrinsic("setup_annotations"), args=[], keywords=[]))


@register(PassSpec(
    name="desugar-annotations", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.ANNOTATIONS_EXPLICIT}),
    obligations=(
        Obligation("wf", "no AnnAssign remains; a module or class with simple annotations has its __annotate__ function"),
        Obligation("semantics", "PEP 649 as 3.15.2 compiles it: the module function first and every module annotation conditional on its statement having run, the class function stored last as __annotate__func__ reading the class namespace first, non-simple targets' annotations never evaluated, annotated names local, the module docstring stored as __doc__ after them"),
        Obligation("terminates", "one rewrite per annotated statement and per scope"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_annotations.py", "conformance/cases/C-3-21", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_annotations(tree: ast.Module) -> ast.Module:
    return _Annotations("annotations" in getattr(tree, "bella_future", ())).run(tree)


class _TypeParams:
    """PEP 695 as 3.15.2 compiles it: a generic function, class or alias runs in a hidden scope
    "<generic parameters of NAME>" that binds its type parameters, transparent to qualnames,
    able to see a class's namespace. Decorator expressions and then function defaults are
    evaluated outside it. Decorators are applied to what it returns, stored once. The parameters'
    bounds, constraints and defaults, and an alias's value, are lazy thunks (annotation scopes).
    The objects (TypeVar, TypeVarTuple, ParamSpec, Generic[...], TypeAliasType) are made by the type_params,
    generic_class and typealias intrinsics from a text that names the thunks; a generic
    class gets Generic[...] after its bases and __type_params__ in its namespace."""

    def __init__(self) -> None:
        self.scopes: list[str] = ["module"]

    def run(self, tree: ast.Module) -> ast.Module:
        tree.body = self.block(tree.body)
        return tree

    def block(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for s in stmts:
            out.extend(self.stmt(s))
        return out

    def stmt(self, s: ast.stmt) -> list[ast.stmt]:
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            self.scopes.append("class" if isinstance(s, ast.ClassDef) else "function")
            s.body = self.block(s.body)
            self.scopes.pop()
            if s.type_params:
                return self.generic(s)
            return [s]
        if isinstance(s, ast.TypeAlias):
            return self.alias(s)
        for fld in ("body", "orelse", "finalbody"):
            inner = getattr(s, fld, None)
            if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                setattr(s, fld, self.block(inner))
        for h in getattr(s, "handlers", []):
            h.body = self.block(h.body)
        for case in getattr(s, "cases", []):
            case.body = self.block(case.body)
        return [s]

    def thunk(self, expr: ast.expr, in_class: bool, shown: str = "", starred: bool = False, typescope: str = "TypeVar bound") -> tuple[str, ast.FunctionDef]:
        """A lazy expression's function as 3.15.2 compiles one (codegen_setup_annotations_scope for a type parameter's bound,
        constraints or default and an alias's value): one positional parameter, the format, 1 by default, refused above
        VALUE_WITH_FAKE_GLOBALS; it is what evaluate_bound, evaluate_default and evaluate_value hand out, named after the
        parameter or alias (`shown`) and stored under a name of its own. A TypeVarTuple's starred default (`*Ts = *expr`) is
        the one item the value unpacks to (UNPACK_SEQUENCE 1 in the lazy function: G13 #1)."""
        name, fmt = _tmp("lazy"), _tmp("format")
        body: list[ast.stmt] = [
            ast.If(test=ast.Compare(left=ast.Name(id=fmt, ctx=ast.Load()), ops=[ast.Gt()], comparators=[ast.Constant(2)]),
                   body=[ast.Raise(exc=_intrinsic("NotImplementedError"), cause=None)], orelse=[])]
        if starred:
            item = _tmp("item")
            body += [ast.Assign(targets=[ast.List(elts=[ast.Name(id=item, ctx=ast.Store())], ctx=ast.Store())], value=expr),
                     ast.Return(ast.Name(id=item, ctx=ast.Load()))]
        else:
            body.append(ast.Return(expr))
        fn = ast.FunctionDef(name=shown or name, args=ast.arguments(posonlyargs=[ast.arg(arg=fmt)], args=[], kwonlyargs=[], kw_defaults=[],
                                                                    defaults=[ast.Constant(1)]),
                             body=body, decorator_list=[], returns=None, type_params=[])
        if shown:
            fn.bella_store = name  # type: ignore[attr-defined]
        fn.bella_public = {fmt: ".format"}  # type: ignore[attr-defined]  # only __annotate__ renames its .format (codegen_setup_annotations_scope); the PEP 695 thunks keep it (G15 #17)
        fn.bella_annotation = True  # type: ignore[attr-defined]
        fn.bella_typescope = typescope  # type: ignore[attr-defined]  # a walrus in a comprehension here is a SyntaxError (symtable_extend_namedexpr_scope)
        fn.bella_classdict = in_class  # type: ignore[attr-defined]
        return name, ast.fix_missing_locations(_copy_loc(fn, expr))

    def params_text(self, params: list[ast.type_param], in_class: bool) -> tuple[str, list[ast.stmt], list[str]]:
        """The parameter list as text, each lazy expression a call of a thunk, the thunks'
        definitions, and their names in the order the text uses them."""
        parts: list[str] = []
        defs: list[ast.stmt] = []
        names: list[str] = []

        def call(e: ast.expr, shown: str, starred: bool = False) -> str:
            name, fn = self.thunk(e, in_class, shown, starred)
            defs.append(fn)
            names.append(name)
            return f"__bella_{len(names) - 1}__()"
        for tp in params:
            if isinstance(tp, ast.TypeVar):
                text = tp.name
                if isinstance(tp.bound, ast.Tuple):
                    # one lazy function for the whole tuple, as CPython compiles the constraints (evaluate_constraints is it);
                    # the text keeps the tuple display the grammar wants
                    text += ": (*" + call(tp.bound, tp.name) + ",)"
                elif tp.bound is not None:
                    text += ": " + call(tp.bound, tp.name)
            elif isinstance(tp, ast.TypeVarTuple):
                text = "*" + tp.name
            else:
                assert isinstance(tp, ast.ParamSpec)
                text = "**" + tp.name
            if tp.default_value is not None:
                # a starred default's unpacking happens in the lazy function, so the text's default is the function's value as is
                starred = isinstance(tp, ast.TypeVarTuple) and isinstance(tp.default_value, ast.Starred)
                text += " = " + call(tp.default_value.value if starred and isinstance(tp.default_value, ast.Starred) else tp.default_value,
                                     tp.name, starred)
            parts.append(text)
        return ", ".join(parts), defs, names

    def generic(self, s: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> list[ast.stmt]:
        in_class = self.scopes[-1] == "class"
        text, defs, thunks = self.params_text(s.type_params, in_class)
        names = [tp.name for tp in s.type_params]  # type: ignore[attr-defined]  # every type_param kind has one
        decorators, s.decorator_list = s.decorator_list, []
        params = _tmp("params")
        body: list[ast.stmt] = [*defs]
        thunk_loads = [ast.Name(id=t, ctx=ast.Load()) for t in thunks]
        if isinstance(s, ast.ClassDef):
            base = _tmp("generic_base")
            body.append(_assign_tuple([params, base], ast.Call(func=_intrinsic("generic_class"),
                                                                args=[ast.Constant(f"class __bella_tp__[{text}]: pass"),
                                                                      *thunk_loads], keywords=[])))
            body.append(_assign_tuple(names, ast.Name(id=params, ctx=ast.Load())))
            s.bases = [*s.bases, ast.Name(id=base, ctx=ast.Load())]
            s.bella_type_params = params  # type: ignore[attr-defined]
            s.type_params = []
            body += [s, ast.Return(ast.Name(id=s.name, ctx=ast.Load()))]
            return self.scope(s.name, body, decorators, s, in_class, mangle_only=(s.name, frozenset(names)))
        else:
            body.append(ast.Assign(targets=[ast.Name(id=params, ctx=ast.Store())],
                                   value=ast.Call(func=_intrinsic("type_params"),
                                                  args=[ast.Constant(f"def __bella_tp__[{text}](): pass"), *thunk_loads],
                                                  keywords=[])))
            body.append(_assign_tuple(names, ast.Name(id=params, ctx=ast.Load())))
            s.type_params = []
            body += [s, ast.Return(ast.Call(func=_intrinsic("set_type_params"),
                                            args=[ast.Name(id=s.name, ctx=ast.Load()), ast.Name(id=params, ctx=ast.Load())],
                                            keywords=[]))]
        return self.scope(s.name, body, decorators, s, in_class)

    def alias(self, s: ast.TypeAlias) -> list[ast.stmt]:
        in_class = self.scopes[-1] == "class"
        assert isinstance(s.name, ast.Name)
        name = s.name.id
        # the value's function is named after the alias, as CPython's is: the alias takes its
        # __qualname__ from it (_Py_make_typealias; review 2026-11-02, G6 2.3.3)
        value_name, value_fn = self.thunk(s.value, in_class, name, typescope="TypeAlias")
        text, defs, thunks = self.params_text(s.type_params, in_class)
        made = ast.Call(func=_intrinsic("typealias"),
                        args=[ast.Constant(f"type {name}[{text}] = __bella_v__()" if s.type_params else f"type {name} = __bella_v__()"),
                              ast.Name(id=value_name, ctx=ast.Load()), *(ast.Name(id=t, ctx=ast.Load()) for t in thunks)],
                        keywords=[])
        if not s.type_params:
            out = [value_fn, ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=made)]
            return [ast.fix_missing_locations(_copy_loc(o, s)) for o in out]
        alias = _tmp("alias")
        body: list[ast.stmt] = [*defs, value_fn, ast.Assign(targets=[ast.Name(id=alias, ctx=ast.Store())], value=made),
                                _assign_tuple([tp.name for tp in s.type_params],  # type: ignore[attr-defined]
                                              ast.Attribute(value=ast.Name(id=alias, ctx=ast.Load()), attr="__type_params__",
                                                            ctx=ast.Load())),
                                ast.Return(ast.Name(id=alias, ctx=ast.Load()))]
        return self.scope(name, body, [], s, in_class)

    def scope(self, name: str, body: list[ast.stmt], decorators: list[ast.expr], node: ast.AST, in_class: bool,
              mangle_only: tuple[str, frozenset[str]] | None = None) -> list[ast.stmt]:
        # codegen_function evaluates defaults before entering the annotation scope.
        # Pass each value as a hidden argument, leaving the inner definition to build
        # its defaults from those values. A required keyword-only slot stays empty.
        defaults: list[ast.expr] = []
        arguments: list[ast.arg] = []

        def capture(expr: ast.expr) -> ast.Name:
            name = _tmp("default")
            arguments.append(ast.arg(arg=name))
            defaults.append(expr)
            return _copy_loc(ast.Name(id=name, ctx=ast.Load()), expr)

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            node.args.defaults = [capture(d) for d in node.args.defaults]
            node.args.kw_defaults = [capture(d) if d is not None else None for d in node.args.kw_defaults]

        helper = ast.FunctionDef(name=f"<generic parameters of {name}>",
                                 args=ast.arguments(posonlyargs=arguments, args=[], kwonlyargs=[], kw_defaults=[], defaults=[]),
                                 body=body, decorator_list=[], returns=None, type_params=[])
        if mangle_only is not None:
            helper.bella_mangle_only = mangle_only  # type: ignore[attr-defined]  # a generic class (desugar-private-names)
        store = _tmp("generic")
        helper.bella_store = store  # type: ignore[attr-defined]
        helper.bella_transparent = True  # type: ignore[attr-defined]
        helper.bella_classdict = in_class  # type: ignore[attr-defined]
        value: ast.expr = ast.Call(func=ast.Name(id=store, ctx=ast.Load()), args=defaults, keywords=[])
        for d in reversed(decorators):
            value = ast.copy_location(ast.Call(func=d, args=[value], keywords=[]), d)   # CALL at the decorator's line (E1)
        out: list[ast.stmt] = [helper, ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=value),
                               ast.Delete(targets=[ast.Name(id=store, ctx=ast.Del())])]
        return [ast.fix_missing_locations(_copy_loc(o, node)) for o in out]


def _assign_tuple(names: list[str], value: ast.expr) -> ast.stmt:
    return ast.Assign(targets=[ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Store()) for n in names], ctx=ast.Store())], value=value)


@register(PassSpec(
    name="desugar-type-params", source=Level.L0, target=Level.L0,
    requires=frozenset({Fact.ANNOTATIONS_EXPLICIT}),
    produces=frozenset({Fact.NO_TYPE_PARAMS}),
    obligations=(
        Obligation("wf", "no type parameter list or type alias statement remains"),
        Obligation("semantics", "the generic scope as 3.15.2 compiles it: decorators then function defaults outside, type parameters with lazy bounds, constraints and defaults, Generic[...] after a class's bases, __type_params__ set, an alias's value lazy"),
        Obligation("terminates", "one rewrite per generic definition or alias"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_annotations.py", "conformance/cases/C-3-24", "conformance/cases/C-3-25", "conformance/cases/C-3-142", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_type_params(tree: ast.Module) -> ast.Module:
    return ast.fix_missing_locations(_TypeParams().run(tree))


class _FunctionAnnotations:
    """A function's annotations as 3.15.2 compiles them (PEP 649): its __annotate__(format, /),
    defined where the function is defined (inside a generic function's type-parameter scope, so
    it sees the type parameters; reading the class namespace first in a class), raising
    NotImplementedError above VALUE_WITH_FAKE_GLOBALS (2), else returning the dict in CPython's
    order: positional-only, positional, *args, keyword-only, **kwargs, return, each name mangled
    in a class. A starred annotation (`*args: *Ts`) is unpacked to its one item (UNPACK_SEQUENCE 1).
    Under PEP 563 the values are the annotations' source text, taken here, before any other
    pass rewrites an expression (review 2026-11-02, G6 2.1).

    The function is an ordinary definition placed just before the one it annotates, so every
    later pass lowers it as what it is (comprehensions, f-strings, private names); to-l1 attaches
    it to that function (L1 FunctionDef.annotate) instead of binding it."""

    def __init__(self, future: bool) -> None:
        self.future = future
        self.scopes: list[tuple[str, str | None]] = [("module", None)]   # (kind, the class that mangles)

    def run(self, tree: ast.Module) -> ast.Module:
        tree.body = self.block(tree.body)
        return tree

    def block(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for s in stmts:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
                annotate = self.annotate(s)
                if getattr(s, "bella_transparent", False):
                    kind = "generic in class" if getattr(s, "bella_classdict", False) else "generic"
                else:
                    kind = "function"
                self.scopes.append((kind, self.scopes[-1][1]))
                s.body = self.block(s.body)
                self.scopes.pop()
                out += [annotate, s] if annotate is not None else [s]
                continue
            if isinstance(s, ast.ClassDef):
                self.scopes.append(("class", s.name))
                s.body = self.block(s.body)
                self.scopes.pop()
                out.append(s)
                continue
            for fld in ("body", "orelse", "finalbody"):
                inner = getattr(s, fld, None)
                if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                    setattr(s, fld, self.block(inner))
            for h in getattr(s, "handlers", []):
                h.body = self.block(h.body)
            for case in getattr(s, "cases", []):
                case.body = self.block(case.body)
            out.append(s)
        return out

    def annotate(self, f: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.FunctionDef | None:
        a = f.args
        params = [*a.posonlyargs, *a.args, *([a.vararg] if a.vararg else []), *a.kwonlyargs, *([a.kwarg] if a.kwarg else [])]
        items: list[tuple[str, ast.expr]] = [(p.arg, p.annotation) for p in params if p.annotation is not None]
        if f.returns is not None:
            items.append(("return", f.returns))
        if not items:
            return None
        kind, private = self.scopes[-1]
        fmt, d = _tmp("format"), _tmp("ann")
        body: list[ast.stmt] = [
            ast.If(test=ast.Compare(left=ast.Name(id=fmt, ctx=ast.Load()), ops=[ast.Gt()], comparators=[ast.Constant(2)]),
                   body=[ast.Raise(exc=_intrinsic("NotImplementedError"), cause=None)], orelse=[]),
            ast.Assign(targets=[ast.Name(id=d, ctx=ast.Store())], value=ast.Dict(keys=[], values=[]))]
        for key, e in items:
            value: ast.expr
            if self.future:
                value = ast.Constant(annotation_text(e))
            elif isinstance(e, ast.Starred):
                one = _tmp("unpacked")
                body.append(_copy_loc(ast.Assign(targets=[ast.Tuple(elts=[ast.Name(id=one, ctx=ast.Store())], ctx=ast.Store())],
                                                 value=e.value), e))
                value = ast.Name(id=one, ctx=ast.Load())
            else:
                value = e
            body.append(_copy_loc(ast.Assign(targets=[ast.Subscript(value=ast.Name(id=d, ctx=ast.Load()),
                                                                    slice=ast.Constant(mangle(private, key)), ctx=ast.Store())],
                                             value=value), e))
        body.append(ast.Return(ast.Name(id=d, ctx=ast.Load())))
        for p in params:
            p.annotation = None
        f.returns = None
        fn = ast.FunctionDef(name=_tmp("annotate"), args=ast.arguments(posonlyargs=[ast.arg(arg=fmt)], args=[], kwonlyargs=[],
                                                                       kw_defaults=[], defaults=[]),
                             body=body, decorator_list=[], returns=None, type_params=[])
        fn.bella_public = {fmt: "format"}  # type: ignore[attr-defined]
        fn.bella_annotation = True  # type: ignore[attr-defined]
        # under PEP 563 the values are strings and CPython makes no annotation scope, so nothing
        # reads the class namespace (no __classdict__ cell; measured against co_freevars)
        fn.bella_classdict = not self.future and kind in ("class", "generic in class")  # type: ignore[attr-defined]
        fn.bella_annotate_for = f.name  # type: ignore[attr-defined]
        f.bella_annotate = fn.name  # type: ignore[union-attr]
        return ast.fix_missing_locations(_copy_loc(fn, f))


@register(PassSpec(
    name="desugar-function-annotations", source=Level.L0, target=Level.L0,
    requires=frozenset({Fact.NO_TYPE_PARAMS}),
    produces=frozenset({Fact.FUNCTION_ANNOTATIONS_EXPLICIT}),
    obligations=(
        Obligation("wf", "no function parameter or return annotation remains; each annotated function is preceded by its __annotate__ definition, marked for it"),
        Obligation("semantics", "PEP 649 as 3.15.2 compiles a function's annotations: evaluated only when __annotate__ is called, in the scope that defines the function, in CPython's order with mangled names; under PEP 563 their source text as written"),
        Obligation("terminates", "one rewrite per annotated function"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_functions.py", "conformance/cases/C-3-26", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_function_annotations(tree: ast.Module) -> ast.Module:
    return ast.fix_missing_locations(_FunctionAnnotations("annotations" in getattr(tree, "bella_future", ())).run(tree))


_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _own_scope(stmts: list[ast.stmt]) -> Iterator[ast.AST]:
    """The nodes of these statements that belong to their scope: a nested scope's body is its own."""
    todo: list[ast.AST] = list(stmts)
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))


def annotation_text(annotation: ast.expr) -> str:
    """An annotation's text under PEP 563, from the compiler that makes it (Python/ast_unparse.c): ast.unparse, the library's, writes
    a call's lone generator argument, a lambda's starred first parameter, an f-string holding both quotes and an attribute of True
    otherwise (review F17 #10). The annotation is compiled as a parameter's, in a function of its own, and read back."""
    starred = isinstance(annotation, ast.Starred)          # `*args: *Ts`
    arg = ast.arg("a", annotation)
    fn = ast.FunctionDef("f", ast.arguments([], [] if starred else [arg], arg if starred else None, [], [], None, []), [ast.Pass()], [], None, None, [])
    module = ast.Module([ast.ImportFrom("__future__", [ast.alias("annotations")], 0), fn], [])
    namespace: dict[str, Any] = {}
    with quiet_compile():
        code = compile(ast.fix_missing_locations(module), "<annotation>", "exec", dont_inherit=True)
    exec(code, namespace)  # noqa: S102
    text: str = namespace["f"].__annotations__["a"]
    return text


def declarations(stmts: list[ast.stmt]) -> tuple[set[str], set[str]]:
    """The names a scope declares global and nonlocal: a declaration applies to the whole scope
    wherever it stands, but not to nested functions or classes (review 2026-11-01, gemini
    2.2.5.1)."""
    globals_: set[str] = set()
    nonlocals: set[str] = set()

    def walk(body: list[ast.stmt]) -> None:
        for s in body:
            if isinstance(s, ast.Global):
                globals_.update(s.names)
            elif isinstance(s, ast.Nonlocal):
                nonlocals.update(s.names)
            elif isinstance(s, _DEFS):
                continue
            for fld in ("body", "orelse", "finalbody"):
                inner = getattr(s, fld, None)
                if isinstance(inner, list):
                    walk(inner)
            for h in getattr(s, "handlers", []):
                walk(h.body)
            for case in getattr(s, "cases", []):
                walk(case.body)
    walk(stmts)
    return globals_, nonlocals


def _own_nodes(node: ast.AST) -> list[ast.AST]:
    """Every node of a scope's own code: nested functions and lambdas included (they belong to
    the class for these purposes), nested class bodies not (only their header)."""
    out: list[ast.AST] = []

    def walk(n: ast.AST) -> None:
        out.append(n)
        if isinstance(n, ast.ClassDef):
            for e in [*n.decorator_list, *n.bases, *(k.value for k in n.keywords)]:
                walk(e)
            return
        for child in ast.iter_child_nodes(n):
            walk(child)
    for child in ast.iter_child_nodes(node):
        if isinstance(node, ast.ClassDef) and child in (*node.decorator_list, *node.bases, *(k.value for k in node.keywords)):
            continue
        walk(child)
    return out


def _static_attributes(cls: ast.ClassDef) -> tuple[str, ...]:
    """CPython 3.13+ __static_attributes__: the names X of every `self.X` stored inside a
    function of the class (the object literally named self; nested classes record their own),
    as an annotated or plain target, a for/with/comprehension target; not an augmented
    assignment's, not a `del`; sorted, unmangled."""
    found: set[str] = set()

    def walk(n: ast.AST, in_function: bool, skip: ast.AST | None) -> None:
        if isinstance(n, ast.ClassDef):
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            in_function = True
        if isinstance(n, ast.AugAssign):
            skip = n.target
        if (in_function and n is not skip and isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
                and isinstance(n.value, ast.Name) and n.value.id == "self"):
            found.add(n.attr)
        for child in ast.iter_child_nodes(n):
            walk(child, in_function, skip)
    for s in cls.body:
        walk(s, False, None)
    return tuple(sorted(found))


def _uses_class_cell(cls: ast.ClassDef) -> bool:
    """symtable: a function of the class that loads `super` or `__class__` makes the class
    create the __class__ cell (nested classes make their own). A generator expression is such a
    function but for its first iterable, which the class body evaluates (RL-1439)."""
    def walk(n: ast.AST, in_function: bool) -> bool:
        if isinstance(n, ast.ClassDef):
            return False
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            in_function = True
        if isinstance(n, ast.GeneratorExp) and not in_function:
            rest = [n.elt, *(x for g in n.generators for x in (g.target, *g.ifs)), *(g.iter for g in n.generators[1:])]
            return walk(n.generators[0].iter, False) or any(walk(c, True) for c in rest)
        if in_function and isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in ("super", "__class__"):
            return True
        return any(walk(c, in_function) for c in ast.iter_child_nodes(n))
    return any(walk(s, False) for s in cls.body)


def _needs_classdict(cls: ast.ClassDef, future: bool) -> bool:
    """symtable 3.14+: a class whose own body defines a function (anywhere in its statements,
    not inside a nested function or class) or has an annotation gets the __classdict__ cell,
    which holds the namespace while the body runs and is stored as __classdictcell__ (measured
    on 3.15.2). Under PEP 563 no annotation scope reads the class, so only a generic definition
    or a type alias makes the cell: its type-parameter scope or its value's (measured on 3.15.2,
    review 2026-11-02)."""
    if not future and getattr(cls, "bella_has_annotations", False):
        return True

    def makes_cell(f: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        if not future:
            return True
        # a generic definition's scope, or a type alias's value (desugar-type-params)
        return bool(getattr(f, "bella_transparent", False)) or \
            (bool(getattr(f, "bella_annotation", False)) and not getattr(f, "bella_annotate_for", None))

    def walk(stmts: list[ast.stmt]) -> bool:
        for s in stmts:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and makes_cell(s):
                return True
            if isinstance(s, ast.ClassDef):
                continue
            for fld in ("body", "orelse", "finalbody"):
                inner = getattr(s, fld, None)
                if isinstance(inner, list) and walk(inner):
                    return True
            if any(walk(h.body) for h in getattr(s, "handlers", [])):
                return True
            if any(walk(case.body) for case in getattr(s, "cases", [])):
                return True
        return False
    return walk(cls.body)


_DELETED_SUPER = "super() after deletion of the first argument"


def _nested_deletes_cell(code: CodeType, name: str) -> bool:
    """Follow only scopes closing over this cell. A nested parameter of the same
    name starts a different binding, even if it too is captured and deleted."""
    for child in code.co_consts:
        if isinstance(child, CodeType) and name in child.co_freevars:
            if any(i.opname == "DELETE_DEREF" and i.argval == name for i in dis.get_instructions(child)):
                return True
            if _nested_deletes_cell(child, name):
                return True
    return False


def _mark_deleted_super(tree: ast.AST, code: CodeType) -> None:
    """RL-319 concerns a bare call. CPython's LOAD_SUPER_ATTR already loads the
    argument itself and raises the same UnboundLocalError as our explicit load.
    Follow the pin's branches to each actual CALL, including copies in finally.
    Slot zero can also be deleted through a nested function's nonlocal."""
    todo = [code]
    while todo:
        c = todo.pop()
        todo.extend(k for k in c.co_consts if isinstance(k, CodeType))
        if not c.co_argcount or "super" not in (*c.co_names, *c.co_freevars, *c.co_cellvars, *c.co_varnames):
            continue
        first = c.co_varnames[0]
        listing = dis.Bytecode(c)
        ops = {i.offset: i for i in listing}
        deletes = {i.offset for i in ops.values() if i.opname in ("DELETE_FAST", "DELETE_DEREF") and i.argval == first}
        nested_delete = first in c.co_cellvars and _nested_deletes_cell(c, first)
        if not deletes and not nested_delete:
            continue
        stores = {i.offset for i in ops.values()
                  if (i.opname in ("STORE_FAST", "STORE_DEREF") and i.argval == first)
                  or (i.opname == "STORE_FAST_LOAD_FAST" and i.argval[0] == first)
                  or (i.opname == "STORE_FAST_STORE_FAST" and first in i.argval)}
        calls: dict[object, set[bool]] = {}
        pending = [(0, False)]
        seen: set[tuple[int, bool]] = set()
        while pending:
            offset, deleted = pending.pop()
            if (offset, deleted) in seen or offset not in ops:
                continue
            seen.add((offset, deleted))
            op = ops[offset]
            if op.opname == "CALL" and op.arg == 0:
                calls.setdefault(op.positions, set()).add(deleted)
            for entry in listing.exception_entries:  # type: ignore[attr-defined]  # dis has it, typeshed not
                if entry.start <= offset < entry.end:
                    pending.append((entry.target, deleted))
            if offset in deletes:
                deleted = True
            elif offset in stores:
                deleted = False
            if op.jump_target is not None:
                pending.append((op.jump_target, deleted))
            if op.opname not in _STRAIGHT_LINE_ENDS:
                pending.append((op.end_offset, deleted))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super"
                    and not node.args and not node.keywords):
                continue
            states = calls.get((node.lineno, node.end_lineno, node.col_offset, node.end_col_offset))
            # Local control flow cannot prove the cell live across calls to a
            # nested eraser. Keep RL-319 for bare calls in that scope.
            if states and (nested_delete or True in states):
                # A definite deletion is still a build stop. For a conditional deletion
                # of a plain local with no other writes we can guard just this call.
                if False not in states or first in c.co_cellvars or stores:
                    raise L.Unsupported(_DELETED_SUPER)
                node.bella_check_first = {ops[d].positions for d in deletes}  # type: ignore[attr-defined]


class _ClassBodies:
    """Records CPython's qualname on every definition and lambda (compiler_set_qualname), and
    makes each class body explicit, as CPython's compiler does: it starts by storing
    __module__ (from __name__), __qualname__ and __firstlineno__, its docstring becomes a
    store of the cleaned __doc__, and it ends by storing __static_attributes__ and, when a
    function of the class uses super or __class__, __classcell__, which it returns; before
    them, __classdictcell__ when the body defines a function or has an annotation.
    Zero-argument super() in a function becomes an explicit call of the `super` intrinsic
    with what CPython's super() reads: the function's __class__ cell and its first argument."""

    def __init__(self, future: bool = False) -> None:
        self.future = future                 # PEP 563
        # (kind, qualname, names declared global there, first positional parameter, in a class)
        self.stack: list[tuple[str, str, frozenset[str], str | None, bool]] = [("module", "", frozenset(), None, False)]
        self.deleted: dict[int, tuple[str, set[object]]] = {}  # function depth -> flag and deletion positions
        self.module_generic = 0              # inside a module-level generic scope, at this depth of the stack (0: not)

    def qualname(self, name: str) -> str:
        kind, qual, globals_, _, _ = self.stack[-1]
        if kind == "module" or name in globals_:
            return name
        # compiler_set_qualname adds `.<locals>` under a function, an async function or a lambda only: what is made inside
        # a generator expression is `<genexpr>.<lambda>` (RL-1053)
        return f"{qual}.<locals>.{name}" if kind == "function" else f"{qual}.{name}"

    def run(self, tree: ast.Module) -> ast.Module:
        tree.body = self.block(tree.body)
        return tree

    def block(self, body: list[ast.stmt]) -> list[ast.stmt]:
        return [self.node(s) for s in body]  # type: ignore[misc]

    def node(self, n: ast.AST) -> ast.AST:
        if isinstance(n, ast.ClassDef):
            return self.class_(n)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return self.function(n)
        if isinstance(n, ast.Lambda):
            n.args = self.node(n.args)  # type: ignore[assignment]
            n.bella_qualname = self.qualname("<lambda>")  # type: ignore[attr-defined]
            params = [*n.args.posonlyargs, *n.args.args]
            in_class = self.stack[-1][4] or self.stack[-1][0] == "class"
            self.stack.append(("function", n.bella_qualname, frozenset(), params[0].arg if params else None, in_class))  # type: ignore[attr-defined]
            n.body = self.node(n.body)  # type: ignore[assignment]
            self.stack.pop()
            return n
        if isinstance(n, ast.GeneratorExp):
            n.generators[0].iter = self.node(n.generators[0].iter)  # type: ignore[assignment]  # evaluated in the enclosing scope
            n.bella_qualname = self.qualname("<genexpr>")  # type: ignore[attr-defined]
            in_class = self.stack[-1][4] or self.stack[-1][0] == "class"
            # the code of a generator expression has a first argument, its `.0` (the iterable since 3.15), and that is
            # what a zero-argument super() inside it takes, as in any function (review A39, RL-881). The name is the one
            # the helper's first parameter will have (_Comprehensions)
            n.bella_first = _tmp("it")  # type: ignore[attr-defined]
            self.stack.append(("genexpr", n.bella_qualname, frozenset(), n.bella_first, in_class))  # type: ignore[attr-defined]
            n.elt = self.node(n.elt)  # type: ignore[assignment]
            for i, g in enumerate(n.generators):
                g.target = self.node(g.target)  # type: ignore[assignment]
                if i:
                    g.iter = self.node(g.iter)  # type: ignore[assignment]
                g.ifs = [self.node(c) for c in g.ifs]  # type: ignore[misc]
            self.stack.pop()
            return n
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "super" and not n.args
                and not n.keywords and self.stack[-1][0] in ("function", "genexpr")):
            _, _, _, first, in_class = self.stack[-1]
            ln = n
            cell: ast.expr = _intrinsic("classcell") if in_class else _intrinsic("missing")
            arg: ast.expr = ast.Name(id=first, ctx=ast.Load()) if first else _intrinsic("missing")
            if positions := getattr(n, "bella_check_first", None):
                depth = len(self.stack)
                if depth not in self.deleted:
                    self.deleted[depth] = _tmp("deleted"), positions.copy()
                flag, _ = self.deleted[depth]
                # The existing P-1 refusal intrinsic stops without raising a catchable exception.
                arg = ast.IfExp(ast.Name(flag, ast.Load()), _call("refuse_async", ast.Constant(_DELETED_SUPER)), arg)
            return ast.fix_missing_locations(_copy_loc(ast.Call(func=_intrinsic("super"), args=[
                _copy_loc(ast.Name(id="super", ctx=ast.Load()), ln), _copy_loc(cell, ln), _copy_loc(arg, ln)],
                keywords=[]), ln))
        for fld, value in ast.iter_fields(n):
            if isinstance(value, list):
                setattr(n, fld, [self.node(v) if isinstance(v, ast.AST) else v for v in value])
            elif isinstance(value, ast.AST):
                setattr(n, fld, self.node(value))
        return n

    def function(self, f: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        f.decorator_list = [self.node(d) for d in f.decorator_list]  # type: ignore[misc]
        f.args = self.node(f.args)  # type: ignore[assignment]
        if f.returns is not None:
            f.returns = self.node(f.returns)  # type: ignore[assignment]
        if getattr(f, "bella_transparent", False):
            # a generic scope: its own qualname, and none in what it defines (an annotation scope)
            f.bella_qualname = self.qualname(f.name)  # type: ignore[union-attr]
            outer, self.module_generic = self.module_generic, len(self.stack) if self.stack[-1][0] == "module" else 0
            f.body = self.block(f.body)
            self.module_generic = outer
            return f
        annotated = getattr(f, "bella_annotate_for", None)
        # _PyCompile_SetQualname: a unit whose parent is an annotation scope right under the module is named by its name
        # alone, before the function's name would be added: a module-level generic function's annotate is __annotate__
        f.bella_qualname = ("__annotate__" if annotated and self.module_generic == len(self.stack)  # type: ignore[union-attr]
                            else f"{self.qualname(annotated)}.__annotate__" if annotated else self.qualname(f.name))
        globals_, _ = declarations(f.body)
        params = [*f.args.posonlyargs, *f.args.args]
        own = list(_own_scope(f.body))
        # a function binding __class__ itself has no such free variable: super() finds no cell
        binds_class = any(a.arg == "__class__" for a in (*params, *f.args.kwonlyargs, f.args.vararg, f.args.kwarg) if a is not None) or \
            any(isinstance(n, ast.Name) and n.id == "__class__" and not isinstance(n.ctx, ast.Load) for n in own)
        in_class = (self.stack[-1][4] or self.stack[-1][0] == "class") and not binds_class
        self.stack.append(("function", f.bella_qualname, frozenset(globals_), params[0].arg if params else None, in_class))  # type: ignore[union-attr]
        f.body = self.block(f.body)
        conditional = self.deleted.pop(len(self.stack), None)
        if conditional is not None:
            flag, targets = conditional

            # Only simple deletions have one point at which the flag can be set.
            def mark(value: bool, at: ast.stmt) -> ast.stmt:
                return ast.fix_missing_locations(_copy_loc(ast.Assign([ast.Name(flag, ast.Store())], ast.Constant(value)), at))

            class MarkDeletes(ast.NodeTransformer):
                def visit_Delete(self, node: ast.Delete) -> ast.stmt | list[ast.stmt]:
                    target = node.targets[0]
                    at = (target.lineno, target.end_lineno, target.col_offset, target.end_col_offset)
                    if len(node.targets) == 1 and isinstance(target, ast.Name) and at in targets:
                        targets.remove(at)
                        return [node, mark(True, node)]
                    return node

            MarkDeletes().visit(f)
            if targets:
                raise L.Unsupported(_DELETED_SUPER)
            f.body.insert(int(_docstring(f.body) is not None), mark(False, f))
        self.stack.pop()
        return f

    def class_(self, c: ast.ClassDef) -> ast.AST:
        c.decorator_list = [self.node(d) for d in c.decorator_list]  # type: ignore[misc]
        c.bases = [self.node(b) for b in c.bases]  # type: ignore[misc]
        for k in c.keywords:
            k.value = self.node(k.value)  # type: ignore[assignment]
        qual = self.qualname(c.name)
        c.bella_qualname = qual  # type: ignore[attr-defined]
        attributes = _static_attributes(c)
        classcell = _uses_class_cell(c)
        c.bella_classcell = classcell  # type: ignore[attr-defined]
        globals_, _ = declarations(c.body)
        self.stack.append(("class", qual, frozenset(globals_), None, True))
        body = self.block(c.body)
        self.stack.pop()
        first = c.decorator_list[0].lineno if c.decorator_list else c.lineno
        first = getattr(c, "bella_cpython_firstlineno", first)   # an import system class's: CPython's line (RL-1092)

        def store(name: str, value: ast.expr) -> ast.stmt:
            return ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=value)
        # compiler_class_body: LOAD_NAME __name__ outside the symbol table, which an enclosing function's __name__ does not
        # reach (the class namespace, the globals, the builtins; RL-1130)
        prologue = [store("__module__", ast.Call(func=_intrinsic("class_module"), args=[], keywords=[])),
                    store("__qualname__", ast.Constant(qual)), store("__firstlineno__", ast.Constant(first))]
        if getattr(c, "bella_type_params", None):
            prologue.append(store("__type_params__", ast.Name(id=c.bella_type_params, ctx=ast.Load())))  # type: ignore[attr-defined]
        if getattr(c, "bella_setup_annotations", False):
            prologue.append(_setup_annotations())      # PEP 563: codegen_body, before the docstring
        doc = _docstring(c.body)
        if doc is not None:
            docstore = store("__doc__", ast.Constant(doc))
            ast.copy_location(docstore, body[0])     # STORE_NAME __doc__ at the docstring's line (RL-1222)
            ast.fix_missing_locations(docstore)
            body = [docstore, *body[1:]]
        epilogue = [store("__static_attributes__", ast.Tuple(elts=[ast.Constant(a) for a in attributes], ctx=ast.Load()))]
        classdict = _needs_classdict(c, self.future)
        c.bella_classdict = classdict  # type: ignore[attr-defined]
        if classdict:
            epilogue.append(store("__classdictcell__", _intrinsic("classdictcell")))
        if classcell:
            epilogue += [store("__classcell__", _intrinsic("classcell")), ast.Return(_intrinsic("classcell"))]
        for s in prologue:                           # at the class code's first line: a decorator's when there is one
            _at_line(_copy_loc(s, c), first)
        for s in epilogue:                           # no location of their own in CPython (the codegen's
            _at_line(_copy_loc(s, c), 0)             # NO_LOCATION): line 0, so they say no line and keep the
                                                     # body's last one (RL-1222)
        for s in [*prologue, *epilogue]:
            ast.fix_missing_locations(s)
        c.body = [*prologue, *body, *epilogue]
        return c


@register(PassSpec(
    name="desugar-class-body", source=Level.L0, target=Level.L0,
    requires=frozenset({Fact.FUNCTION_ANNOTATIONS_EXPLICIT}),
    produces=frozenset({Fact.CLASS_BODIES_EXPLICIT}),
    obligations=(
        Obligation("wf", "every class body starts with the __module__, __qualname__ and __firstlineno__ stores and ends with __static_attributes__ (and __classcell__ when needed); no zero-argument super() call remains in a function"),
        Obligation("semantics", "the namespace a class body leaves is CPython's (names, values, order of stores); super() reads the __class__ cell and the first argument as CPython's does"),
        Obligation("terminates", "one rewrite per class and per super() call"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_classes.py", "pipeline/tests/test_small_stops_frontend.py", "conformance/cases/C-3-27", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_class_body(tree: ast.Module) -> ast.Module:
    return ast.fix_missing_locations(_ClassBodies("annotations" in getattr(tree, "bella_future", ())).run(tree))


def mangle(private: str | None, name: str) -> str:
    """_Py_Mangle: __name inside class C is _C__name, unless it ends with __ or holds a dot, or
    the class name is only underscores."""
    if private is None or not name.startswith("__") or name.endswith("__") or "." in name:
        return name
    stripped = private.lstrip("_")
    return f"_{stripped}{name}" if stripped else name


class _PrivateNames:
    """Private-name mangling over a class's own code (its functions and lambdas included; a
    nested class mangles with its own name): names, attributes, parameters, global and
    nonlocal declarations, except-clause names, imported names, and the names definitions
    are stored under. A definition keeps its unmangled __name__ and __qualname__, and keyword
    arguments in calls are not mangled (measured on 3.15.2).

    The type-parameter scope of a generic class (and the scopes inside it, up to the class body)
    mangles only the type parameters' names, with the class's own name: _Py_MaybeMangle and
    ste_mangled_names (Python/symtable.c, 3.15.2), so `class Box[__T]: v = __T` binds and reads
    _Box__T while any other private name there stays as written (review 2026-11-02, G6 2.3.2)."""

    def __init__(self) -> None:
        self.private: str | None = None
        self.only: frozenset[str] | None = None      # ste_mangled_names, when set

    def mangle(self, name: str) -> str:
        if self.only is not None and name not in self.only:
            return name
        return mangle(self.private, name)

    def visit(self, n: ast.AST) -> None:
        p, only = self.private, self.only
        if isinstance(n, ast.ClassDef):
            for e in [*n.decorator_list, *n.bases, *(k.value for k in n.keywords)]:
                self.visit(e)
            n.bella_store = self.mangle(n.name)  # type: ignore[attr-defined]
            self.private, self.only = n.name, None
            for s in n.body:
                self.visit(s)
            self.private, self.only = p, only
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            n.bella_store = self.mangle(getattr(n, "bella_store", n.name))  # type: ignore[union-attr]
            scoped = getattr(n, "bella_mangle_only", None)
            if scoped is not None:
                self.private, self.only = scoped
                for child in ast.iter_child_nodes(n):
                    self.visit(child)
                self.private, self.only = p, only
                return
        if isinstance(n, ast.arg):
            n.arg = self.mangle(n.arg)
        elif isinstance(n, ast.Name):
            n.id = self.mangle(n.id)
        elif isinstance(n, ast.Attribute):
            n.attr = self.mangle(n.attr)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            n.names = [self.mangle(x) for x in n.names]
        elif isinstance(n, ast.ExceptHandler) and n.name:
            n.name = self.mangle(n.name)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            n.name = self.mangle(n.name)
        elif isinstance(n, ast.MatchMapping) and n.rest:
            n.rest = self.mangle(n.rest)
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                a.bella_raw = a.name  # type: ignore[attr-defined]  # the fromlist keeps it unmangled (codegen)
                if a.name != "*":
                    a.name = self.mangle(a.name)
                if a.asname:
                    a.asname = self.mangle(a.asname)
        elif isinstance(n, ast.Import):
            for a in n.names:
                a.bella_store = self.mangle(a.asname or a.name.partition(".")[0])  # type: ignore[attr-defined]
        for child in ast.iter_child_nodes(n):
            self.visit(child)


@register(PassSpec(
    name="desugar-private-names", source=Level.L0, target=Level.L0,
    requires=frozenset({Fact.CLASS_BODIES_EXPLICIT}),
    produces=frozenset({Fact.PRIVATE_NAMES_MANGLED}),
    obligations=(
        Obligation("wf", "no identifier of a class's code is a private name of that class"),
        Obligation("semantics", "every identifier CPython's compiler mangles is mangled as _Py_Mangle does; __name__, __qualname__, __static_attributes__ and call keywords are not"),
        Obligation("terminates", "one visit per node"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_classes.py", "conformance/cases/C-3-20", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_private_names(tree: ast.Module) -> ast.Module:
    _PrivateNames().visit(tree)
    return tree


class _Imports:
    """Import statements as CPython 3.15.2's codegen compiles them (Python/codegen.c), in
    intrinsic calls and ordinary stores:

        import a.b.c          a = import_name("a.b.c", None, 0, mode)
        import a.b.c as d     d = import_from(import_from(import_name("a.b.c", None, 0, mode), "b"), "c")
        from m import x as y  t = import_name("m", ("x",), level, mode); y = import_from(t, "x")
        from m import *       import_star(import_name("m", ("*",), level, "eager"))

    The mode is decided where codegen decides it, on the original structure: "lazy" for
    `lazy import` (module scope only), "eager" in a function or class, in a try body, an except
    handler, a finally block or anything a finally guards, and for `import *`; otherwise
    "default", which __lazy_modules__ can make lazy at runtime."""

    def __init__(self) -> None:
        self.scope = "module"
        self.guarded = 0

    def run(self, tree: ast.Module) -> ast.Module:
        tree.body = self.block(tree.body)
        return tree

    def block(self, body: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for s in body:
            out.extend(self.stmt(s))
        return out

    def mode(self, lazy: bool, line: int) -> str:
        if lazy:
            if self.scope != "module":
                raise SyntaxError(f"lazy imports only allowed in module scope (line {line})")
            return "lazy"
        return "eager" if self.scope != "module" or self.guarded else "default"

    def stmt(self, s: ast.stmt) -> list[ast.stmt]:
        if isinstance(s, ast.Import):
            return self.import_(s)
        if isinstance(s, ast.ImportFrom):
            return self.import_from(s)
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            saved, saved_guard = self.scope, self.guarded
            self.scope, self.guarded = ("class" if isinstance(s, ast.ClassDef) else "function"), 0
            s.body = self.block(s.body)
            self.scope, self.guarded = saved, saved_guard
            return [s]
        if isinstance(s, (ast.Try, ast.TryStar)):
            finally_ = bool(s.finalbody)
            self.guarded += 1
            s.body = self.block(s.body)
            for h in s.handlers:
                h.body = self.block(h.body)
            self.guarded -= 1
            # a try's else is outside its handlers; a finally guards everything in the statement
            self.guarded += finally_
            s.orelse = self.block(s.orelse)
            s.finalbody = self.block(s.finalbody)
            self.guarded -= finally_
            return [s]
        for fld in ("body", "orelse"):
            inner = getattr(s, fld, None)
            if isinstance(inner, list) and inner and isinstance(inner[0], ast.stmt):
                setattr(s, fld, self.block(inner))
        for case in getattr(s, "cases", []):
            case.body = self.block(case.body)
        return [s]

    def import_(self, s: ast.Import) -> list[ast.stmt]:
        mode = self.mode(bool(getattr(s, "is_lazy", False)), s.lineno)
        out: list[ast.stmt] = []
        for a in s.names:
            value: ast.expr = _call("import_name", ast.Constant(a.name), ast.Constant(None), ast.Constant(0), ast.Constant(mode))
            if a.asname:
                for part in a.name.split(".")[1:]:
                    value = _call("import_from", value, ast.Constant(part))
            store = getattr(a, "bella_store", a.asname or a.name.partition(".")[0])
            out.append(ast.Assign(targets=[ast.Name(id=store, ctx=ast.Store())], value=value))
        return [ast.fix_missing_locations(_copy_loc(o, s)) for o in out]

    def import_from(self, s: ast.ImportFrom) -> list[ast.stmt]:
        lazy = bool(getattr(s, "is_lazy", False))
        star = s.names[0].name == "*"
        if star and lazy:
            raise SyntaxError(f"cannot lazy import * (line {s.lineno})")
        if star and self.scope == "function":
            raise SyntaxError(f"import * only allowed at module level (line {s.lineno})")
        mode = "eager" if star and not lazy else self.mode(lazy, s.lineno)
        fromlist = ast.Constant(tuple(getattr(a, "bella_raw", a.name) for a in s.names))  # type: ignore[arg-type]  # codegen's tuple constant
        imported = _call("import_name", ast.Constant(s.module or ""), fromlist, ast.Constant(s.level), ast.Constant(mode))
        if star:
            return [ast.fix_missing_locations(_copy_loc(ast.Expr(_call("import_star", imported)), s))]
        module = _tmp("mod")
        out: list[ast.stmt] = [ast.Assign(targets=[ast.Name(id=module, ctx=ast.Store())], value=imported)]
        for a in s.names:
            value = _call("import_from", ast.Name(id=module, ctx=ast.Load()), ast.Constant(a.name))
            out.append(ast.Assign(targets=[ast.Name(id=a.asname or a.name, ctx=ast.Store())], value=value))
        out.append(ast.Delete(targets=[ast.Name(id=module, ctx=ast.Del())]))
        return [ast.fix_missing_locations(_copy_loc(o, s)) for o in out]


def _call(intrinsic: str, *args: ast.expr) -> ast.Call:
    return ast.Call(func=_intrinsic(intrinsic), args=list(args), keywords=[])


@register(PassSpec(
    name="desugar-imports", source=Level.L0, target=Level.L0,
    requires=frozenset({Fact.PRIVATE_NAMES_MANGLED}),
    produces=frozenset({Fact.NO_IMPORTS}),
    obligations=(
        Obligation("wf", "no Import or ImportFrom node remains; lazy imports only at module scope, import * not in a function"),
        Obligation("semantics", "each import runs IMPORT_NAME, IMPORT_FROM and the stores in codegen's order, with the mode codegen gives it (lazy, eager in functions, classes and try/except/finally, default elsewhere), the fromlist unmangled"),
        Obligation("terminates", "one rewrite per import statement"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_imports.py", "conformance/cases/C-8-01", "conformance/cases/C-8-02", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_imports(tree: ast.Module) -> ast.Module:
    return ast.fix_missing_locations(_Imports().run(tree))


class _SeveralTargets(ast.NodeTransformer):
    """`a = b[i] = v`: v once, then stored to each target left to right, as CPython's COPY and
    stores do; the temporary is deleted afterwards so that it holds the value no longer."""

    def visit_Assign(self, node: ast.Assign) -> Any:
        self.generic_visit(node)
        if len(node.targets) == 1:
            return node
        t = _tmp("val")
        out: list[ast.stmt] = [ast.Assign(targets=[ast.Name(id=t, ctx=ast.Store())], value=node.value)]
        out += [ast.Assign(targets=[target], value=ast.Name(id=t, ctx=ast.Load())) for target in node.targets]
        out.append(ast.Delete(targets=[ast.Name(id=t, ctx=ast.Del())]))
        return [ast.fix_missing_locations(_copy_loc(s, node)) for s in out]


@register(PassSpec(
    name="desugar-several-targets", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.SINGLE_TARGETS}),
    obligations=(
        Obligation("wf", "every Assign has one target"),
        Obligation("semantics", "the value is evaluated once, then stored to the targets left to right, each target's own expressions evaluated when it is stored to"),
        Obligation("terminates", "one rewrite per assignment"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_forms.py", "conformance/cases/C-3-28", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_several_targets(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_SeveralTargets().visit(tree)))


def _is_wildcard(p: ast.pattern) -> bool:
    return isinstance(p, ast.MatchAs) and p.pattern is None and p.name is None


def _irrefutable(p: ast.pattern) -> bool:
    if isinstance(p, ast.MatchAs):
        return p.pattern is None or _irrefutable(p.pattern)
    if isinstance(p, ast.MatchOr):
        return any(_irrefutable(alt) for alt in p.patterns)
    return False


def _pattern_names(p: ast.pattern) -> list[str]:
    """The names a pattern binds, in the order CPython stores them (codegen's pc->stores):
    depth first, left to right, an `as` name after its pattern, an or-pattern's in its first
    alternative's order; with its compile-time errors."""
    out: list[str] = []

    def add(name: str | None, line: int) -> None:
        if name is None:
            return
        if name in out:
            raise SyntaxError(f"multiple assignments to name {name!r} in pattern (line {line})")
        out.append(name)

    def walk(q: ast.pattern) -> None:
        if isinstance(q, ast.MatchAs):
            if q.pattern is not None:
                walk(q.pattern)
            add(q.name, q.lineno)
        elif isinstance(q, ast.MatchStar):
            add(q.name, q.lineno)
        elif isinstance(q, ast.MatchSequence):
            if sum(isinstance(x, ast.MatchStar) for x in q.patterns) > 1:
                raise SyntaxError(f"multiple starred names in sequence pattern (line {q.lineno})")
            for x in q.patterns:
                walk(x)
        elif isinstance(q, ast.MatchMapping):
            seen: list[object] = []
            for k in q.keys:
                if isinstance(k, (ast.Constant, ast.UnaryOp, ast.BinOp)):
                    # CPython checks the key after its AST optimiser folded a signed or complex
                    # literal (-1, 1+2j) into a constant (review 2026-11-02, G6 2.6.1)
                    value = ast.literal_eval(k)
                    if value in seen:
                        raise SyntaxError(f"mapping pattern checks duplicate key ({value!r}) (line {q.lineno})")
                    seen.append(value)
                elif not isinstance(k, ast.Attribute):
                    raise SyntaxError(f"mapping pattern keys may only match literals and attribute lookups (line {q.lineno})")
            for x in q.patterns:
                walk(x)
            add(q.rest, q.lineno)
        elif isinstance(q, ast.MatchClass):
            for x in [*q.patterns, *q.kwd_patterns]:
                walk(x)
        elif isinstance(q, ast.MatchOr):
            first = _pattern_names(q.patterns[0])
            for i, alt in enumerate(q.patterns):
                if i < len(q.patterns) - 1 and _irrefutable(alt):
                    raise SyntaxError(f"wildcard makes remaining patterns unreachable (line {alt.lineno})"
                                      if not isinstance(alt, ast.MatchAs) or alt.name is None else
                                      f"name capture {alt.name!r} makes remaining patterns unreachable (line {alt.lineno})")
                if set(_pattern_names(alt)) != set(first):
                    raise SyntaxError(f"alternative patterns bind different names (line {q.lineno})")
            for name in first:
                add(name, q.lineno)
    walk(p)
    return out


class _Match(ast.NodeTransformer):
    """`match`, as CPython 3.15.2's codegen compiles it (Python/codegen.c), in ordinary checks and
    the helpers of runtime/prelude/match.py (MATCH_SEQUENCE, MATCH_MAPPING, MATCH_KEYS,
    MATCH_CLASS): the subject once; the cases in order; a pattern's captures stored, in
    codegen's order, once the whole pattern has matched and before the guard; an or-pattern
    committed to the first alternative that matches; sequence items unpacked (UNPACK_SEQUENCE
    or UNPACK_EX), or taken by subscript, len() at each access, when the star is a wildcard;
    mapping values by the subject's get(); class attributes by __match_args__ and getattr.
    A case's pattern temporaries stand for CPython's stack slots and are released where those
    are popped, newest first: once a pattern has matched and stored its captures (before the
    guard), and right after the case on the paths where it failed (review 2026-11-02)."""

    def tmp(self, prefix: str) -> str:
        name = _tmp(prefix)
        self.case_temps.append(name)
        return name

    def visit_Match(self, node: ast.Match) -> Any:
        """The statement's own work runs at no line of its own (0: the line in force), as CPython's runs nothing after a case
        body and its tests are the patterns' (RL-1224, RL-1234). The subject is CPython's stack value: every case before the
        last one that tests a pattern (a trailing `case _` is the default, codegen's has_default) works on a copy, and its
        success pops the subject at the next instruction, the body's first line; that last case consumes it in its pattern,
        so it dies there, at the pattern's line, whether the case matched or not."""
        self.generic_visit(node)
        subj, done = _tmp("subj"), _tmp("done")

        def unless_done(body: list[ast.stmt]) -> ast.If:   # its test at the line in force, its body at its own
            test = _at_line(ast.UnaryOp(op=ast.Not(), operand=ast.Name(id=done, ctx=ast.Load())), 0)
            return ast.If(test=test, body=body, orelse=[], lineno=0, end_lineno=0, col_offset=0, end_col_offset=0)

        def let_go(line: int) -> ast.stmt:
            return _at_line(ast.Delete(targets=[ast.Name(id=subj, ctx=ast.Del())]), line)

        cases = node.cases
        last = len(cases) - 1 - (1 if len(cases) > 1 and _is_wildcard(cases[-1].pattern) else 0)
        out: list[ast.stmt] = [_copy_loc(_assign(subj, node.subject), node), _at_line(_assign(done, ast.Constant(False)), 0)]
        for i, case in enumerate(cases):
            if i < len(cases) - 1 and case.guard is None and _irrefutable(case.pattern):
                p = case.pattern
                name = p.name if isinstance(p, ast.MatchAs) and p.pattern is None else None
                raise SyntaxError(f"name capture {name!r} makes remaining patterns unreachable (line {p.lineno})"
                                  if name else f"wildcard makes remaining patterns unreachable (line {p.lineno})")
            names = _pattern_names(case.pattern)
            self.case_temps: list[str] = []
            self.captures = {n: self.tmp("cap") for n in names}
            success: list[ast.stmt] = [_at_line(_assign(done, ast.Constant(True)), 0)]
            if i < last:                         # the copy's success: the subject popped at the body's first line
                success.append(let_go(case.body[0].lineno))
            success += case.body
            then: list[ast.stmt] = self._stores(case.pattern, names)
            before, after = ast.Pass(), ast.Pass()
            self.mapping_temps: set[str] = set()
            consume = None
            if i == last:
                drop = _at_line(_assign(subj, ast.Constant(None)), case.pattern.lineno)
                if isinstance(case.pattern, ast.MatchClass):
                    consume = drop                 # MATCH_CLASS pops before trying its subpatterns
                else:
                    then[:0] = [before, drop]
            then.append(after)
            then += [ast.If(test=case.guard, body=success, orelse=[])] if case.guard is not None else success
            self.subject = ast.Name(id=subj, ctx=ast.Load())
            tested = self.pattern(case.pattern, self.subject, then, consume)
            # MATCH_KEYS' results and keys are above the subject. Captures stay for
            # their stores. Earlier cases work on a copy and retain the subject.
            early = self.mapping_temps if i == last else set()
            clear: dict[ast.stmt, list[str]] = {before: [], after: []}
            for t in reversed(self.case_temps):
                clear[before if t in early else after].append(t)
            for st in tested:
                ast.fix_missing_locations(_copy_loc(st, case.pattern))
            out.append(unless_done(self._place(tested, clear)))
            out += [_at_line(_assign(t, ast.Constant(None)), 0) for t in reversed(self.case_temps)]   # the failed paths
            if i == last and consume is None:    # where it failed: consumed in its pattern (its guard's line if that failed)
                out.append(unless_done([let_go(case.pattern.lineno if case.guard is None else 0)]))
        out.append(_at_line(ast.Delete(targets=[ast.Name(id=done, ctx=ast.Del())]), 0))
        return [ast.fix_missing_locations(o) for o in out]

    def _stores(self, pattern: ast.pattern, names: list[str]) -> list[ast.stmt]:
        """The stores of a case's captures. One name is an assignment. Two or more are one statement, a tuple of the
        names from a display of the temporaries, with what CPython's code has before the stores (L.Assign.captures): the
        order of the stores is the optimizer's, and depends on which names are fast locals, which the next level knows
        (pipeline/l1/captures.py)."""
        if len(names) < 2:
            one = [_assign(n, ast.Name(id=self.captures[n], ctx=ast.Load())) for n in names]
            for st in one:                       # stored at the case's pattern, as CPython's STORE (RL-1222)
                assert isinstance(st, ast.Assign)
                ast.copy_location(st, pattern)
                ast.copy_location(st.targets[0], pattern)
            return one
        captured, plan = capture_plan(pattern)
        assert captured == names, (captured, names)
        stores = ast.Assign(targets=[ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Store()) for n in names], ctx=ast.Store())],
                            value=ast.Tuple(elts=[ast.Name(id=self.captures[n], ctx=ast.Load()) for n in names], ctx=ast.Load()))
        stores.bella_captures = plan  # type: ignore[attr-defined]
        return [stores]

    def _place(self, stmts: list[ast.stmt], clear: dict[ast.stmt, list[str]]) -> list[ast.stmt]:
        """Replace the two markers on success with the clears at each point."""
        out: list[ast.stmt] = []
        for st in stmts:
            if st in clear:
                out += [_assign(t, ast.Constant(None)) for t in clear[st]]
                continue
            for fld in ("body", "orelse"):
                if isinstance(getattr(st, fld, None), list):
                    setattr(st, fld, self._place(getattr(st, fld), clear))
            out.append(st)
        return out

    def capture(self, name: str | None, value: ast.expr) -> list[ast.stmt]:
        return [] if name is None else [_assign(self.captures[name], value)]

    def pattern(self, p: ast.pattern, subj: ast.expr, then: list[ast.stmt],
                consume: ast.stmt | None = None) -> list[ast.stmt]:
        if isinstance(p, ast.MatchValue):
            return [ast.If(test=ast.Compare(left=subj, ops=[ast.Eq()], comparators=[p.value]), body=then, orelse=[])]
        if isinstance(p, ast.MatchSingleton):
            return [ast.If(test=ast.Compare(left=subj, ops=[ast.Is()], comparators=[ast.Constant(p.value)]),
                           body=then, orelse=[])]
        if isinstance(p, ast.MatchAs):
            if p.pattern is None:
                return [*self.capture(p.name, subj), *then]
            return self.pattern(p.pattern, subj, [*self.capture(p.name, subj), *then])
        if isinstance(p, ast.MatchOr):
            ok = self.tmp("alt")
            out: list[ast.stmt] = [_assign(ok, ast.Constant(False))]
            for i, alt in enumerate(p.patterns):
                code = self.pattern(alt, subj, [_assign(ok, ast.Constant(True))])
                out += code if i == 0 else [ast.If(test=ast.UnaryOp(op=ast.Not(), operand=ast.Name(id=ok, ctx=ast.Load())),
                                                   body=code, orelse=[])]
            return [*out, ast.If(test=ast.Name(id=ok, ctx=ast.Load()), body=then, orelse=[])]
        if isinstance(p, ast.MatchSequence):
            return self.sequence(p, subj, then)
        if isinstance(p, ast.MatchMapping):
            return self.mapping(p, subj, then)
        if isinstance(p, ast.MatchClass):
            cls, attrs = self.tmp("cls"), self.tmp("attrs")
            subs = [*p.patterns, *p.kwd_patterns]
            inner = self.chain([(sub, _item(attrs, i)) for i, sub in enumerate(subs) if not _is_wildcard(sub)], then)
            return [_assign(cls, p.cls),
                    _assign(attrs, _call("match_class", ast.Name(id=cls, ctx=ast.Load()), subj, ast.Constant(len(p.patterns)),
                                         ast.Constant(tuple(p.kwd_attrs)))),  # type: ignore[arg-type]  # a tuple constant
                    *([consume] if consume is not None else []),
                    ast.If(test=_is_not_none(attrs), body=inner, orelse=[])]
        raise L.Unsupported(f"pattern {type(p).__name__} (line {p.lineno})")

    def chain(self, steps: list[tuple[ast.pattern, ast.expr]], then: list[ast.stmt]) -> list[ast.stmt]:
        """Each sub-pattern on its value, in order, the next only if the previous matched."""
        code = then
        for sub, value in reversed(steps):
            code = self.pattern(sub, value, code)
        return code

    def sequence(self, p: ast.MatchSequence, subj: ast.expr, then: list[ast.stmt]) -> list[ast.stmt]:
        size = len(p.patterns)
        star = next((i for i, x in enumerate(p.patterns) if isinstance(x, ast.MatchStar)), -1)
        star_wildcard = star >= 0 and p.patterns[star].name is None  # type: ignore[attr-defined]
        only_wildcard = all(_is_wildcard(x) or (isinstance(x, ast.MatchStar) and x.name is None) for x in p.patterns)
        length = ast.Call(func=_intrinsic("len"), args=[subj], keywords=[])
        if only_wildcard:
            body = then
        elif star_wildcard:
            body = then
            for i in reversed(range(size)):
                sub = p.patterns[i]
                if i == star or _is_wildcard(sub):
                    continue
                index: ast.expr = ast.Constant(i) if i < star else ast.BinOp(
                    left=ast.Call(func=_intrinsic("len"), args=[subj], keywords=[]), op=ast.Sub(), right=ast.Constant(size - i))
                item = self.tmp("item")
                body = [_assign(item, ast.Subscript(value=subj, slice=index, ctx=ast.Load())),
                        *self.pattern(sub, ast.Name(id=item, ctx=ast.Load()), body)]
        else:
            items = self.tmp("items")
            before, after = (size, -1) if star < 0 else (star, size - star - 1)
            steps = [(sub, _item(items, i)) for i, sub in enumerate(p.patterns)]
            body = [_assign(items, _call("unpack", subj, ast.Constant(before), ast.Constant(after))),
                    *self.chain([(sub if not isinstance(sub, ast.MatchStar) else
                                  ast.MatchAs(pattern=None, name=sub.name), value) for sub, value in steps], then)]
        if star < 0:
            body = [ast.If(test=ast.Compare(left=length, ops=[ast.Eq()], comparators=[ast.Constant(size)]), body=body, orelse=[])]
        elif size > 1:
            body = [ast.If(test=ast.Compare(left=length, ops=[ast.GtE()], comparators=[ast.Constant(size - 1)]),
                           body=body, orelse=[])]
        return [ast.If(test=_call("match_is_sequence", subj), body=body, orelse=[])]

    def mapping(self, p: ast.MatchMapping, subj: ast.expr, then: list[ast.stmt]) -> list[ast.stmt]:
        size = len(p.keys)
        if not size and p.rest is None:
            body = then
        else:
            start = len(self.case_temps)
            keys, values = self.tmp("keys"), self.tmp("values")
            rest = self.capture(p.rest, _call("mapping_rest", subj, ast.Name(id=keys, ctx=ast.Load()))) if p.rest else []
            inner = self.chain([(sub, _item(values, i)) for i, sub in enumerate(p.patterns)], [*rest, *then])
            if subj is self.subject:  # including alternatives of an OR, excluding nested subjects
                self.mapping_temps.update(self.case_temps[start:])
            body = [_assign(keys, ast.Tuple(elts=list(p.keys), ctx=ast.Load())),
                    _assign(values, _call("match_keys", subj, ast.Name(id=keys, ctx=ast.Load()))),
                    ast.If(test=_is_not_none(values), body=inner, orelse=[])]
            if size:
                body = [ast.If(test=ast.Compare(left=ast.Call(func=_intrinsic("len"), args=[subj], keywords=[]),
                                                ops=[ast.GtE()], comparators=[ast.Constant(size)]), body=body, orelse=[])]
        return [ast.If(test=_call("match_is_mapping", subj), body=body, orelse=[])]


def _assign(name: str, value: ast.expr) -> ast.stmt:
    return ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=value)


def _item(name: str, i: int) -> ast.expr:
    return ast.Subscript(value=ast.Name(id=name, ctx=ast.Load()), slice=ast.Constant(i), ctx=ast.Load())


def _is_not_none(name: str) -> ast.expr:
    return ast.Compare(left=ast.Name(id=name, ctx=ast.Load()), ops=[ast.IsNot()], comparators=[ast.Constant(None)])


@register(PassSpec(
    name="desugar-match", source=Level.L0, target=Level.L0,
    requires=frozenset({Fact.PRIVATE_NAMES_MANGLED}),
    produces=frozenset({Fact.NO_MATCH}),
    obligations=(
        Obligation("wf", "no Match node remains; codegen's compile-time pattern errors are raised"),
        Obligation("semantics", "the subject once, cases in order, captures stored after a whole pattern matches and before the guard, in the order of CPython's stores (codegen's, as its optimizer exchanges them: pipeline/l1/captures.py), or-patterns committed to their first matching alternative, and the MATCH_* instructions' order of effects (runtime/prelude/match.py)"),
        Obligation("terminates", "one rewrite per match statement and per pattern node"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_review_2026_12_23_a100.py", "pipeline/tests/test_l1_match.py", "pipeline/tests/test_match_stores.py", "conformance/cases/C-3-66", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_match(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_Match().visit(tree)))


class _ChainedCompare(ast.NodeTransformer):
    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        if len(node.ops) == 1:
            return node
        # a OP1 b OP2 c  ->  (a OP1 (_t := b)) and (_t OP2 c)   -- b evaluated once, c only if needed
        parts: list[ast.expr] = []
        left: ast.expr = node.left
        for i, (op, right) in enumerate(zip(node.ops, node.comparators, strict=True)):
            last = i == len(node.ops) - 1
            if last:
                parts.append(_copy_loc(ast.Compare(left=left, ops=[op], comparators=[right]), node))
            else:
                name = _tmp("cmp")
                bound = _copy_loc(ast.NamedExpr(target=ast.Name(id=name, ctx=ast.Store()), value=right), node)
                parts.append(_copy_loc(ast.Compare(left=left, ops=[op], comparators=[bound]), node))
                left = ast.Name(id=name, ctx=ast.Load())
        chain = ast.BoolOp(op=ast.And(), values=parts)
        chain.bella_chain = True                 # type: ignore[attr-defined]   # no `and` of the program's: L.BoolOp.chain
        return ast.fix_missing_locations(_copy_loc(chain, node))


@register(PassSpec(
    name="desugar-chained-compare", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.NO_CHAINED_COMPARE}),
    obligations=(
        Obligation("wf", "output contains no Compare with more than one operator"),
        Obligation("semantics", "a OP1 b OP2 c == (a OP1 b) and (b OP2 c) with b evaluated exactly once and c only if the first comparison is true (C-2-01)"),
        Obligation("terminates", "one rewrite per Compare node"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_review_2026_11_01.py", "conformance/cases/C-2-01", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_chained_compare(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_ChainedCompare().visit(tree)))


def _suspends(part: ast.AST) -> bool:
    if isinstance(part, ast.Await) or isinstance(part, ast.comprehension) and part.is_async:
        return True
    if isinstance(part, ast.GeneratorExp):
        return _suspends(part.generators[0].iter)
    if isinstance(part, ast.Lambda):
        return _suspends(part.args)
    return any(_suspends(child) for child in ast.iter_child_nodes(part))


def async_comprehension(node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp) -> bool:
    first, *rest = node.generators
    # symtable_handle_comprehension visits the first iterable in the parent.
    return (bool(first.is_async) or _suspends(first.target) or any(map(_suspends, first.ifs))
            or any(map(_suspends, rest)) or any(_suspends(child) for child in ast.iter_child_nodes(node)
                                               if isinstance(child, ast.expr)))


def _async_stop(what: str, line: int, operand: ast.expr) -> ast.expr:
    """P-1. Retain the operand for scope analysis, including any walrus bindings.
    The intrinsic never returns, so even the operand cannot run past the refusal."""
    message = ast.Constant(f"{what} (line {line}) is [P2+]")
    stop = ast.Call(func=_intrinsic("refuse_async"), args=[message], keywords=[])
    return ast.fix_missing_locations(_copy_loc(ast.IfExp(stop, operand, ast.Constant(None)), operand))


class _With(ast.NodeTransformer):
    """PEP 343 expansion with the _exc flag (CPython's documented semantics)."""

    def visit_AsyncWith(self, node: ast.AsyncWith) -> Any:
        return self._with(node, True)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.For:
        self.generic_visit(node)
        return self.async_loop(node, acquired=False)

    @staticmethod
    def async_loop(node: ast.AsyncFor, *, acquired: bool) -> ast.For:
        # Only the turn lies inside END_ASYNC_FOR. Move the result into the
        # user's target outside that region, even if the target is an unpack.
        item = _tmp("aitem")
        target = _copy_loc(ast.Name(item, ast.Store()), node)
        bind = _copy_loc(ast.Assign([node.target], ast.Name(item, ast.Load())), node.target)
        start = node.iter if acquired else _copy_loc(ast.Call(_intrinsic("async_iter"), [node.iter], []), node.iter)
        loop = _copy_loc(ast.For(target, start, [bind, *node.body], node.orelse), node)
        loop.bella_async = True  # type: ignore[attr-defined]
        return loop

    def visit_With(self, node: ast.With) -> Any:
        return self._with(node, False)

    def _with(self, node: ast.With | ast.AsyncWith, asynchronous: bool) -> list[ast.stmt]:
        self.generic_visit(node)
        body: list[ast.stmt] = list(node.body)
        for item in reversed(node.items):
            body = self._expand(item, body, asynchronous)
        return body

    def _expand(self, item: ast.withitem, body: list[ast.stmt], asynchronous: bool) -> list[ast.stmt]:
        # %special is CPython's special-method lookup (_PyObject_LookupSpecial): the type's MRO,
        # bound through the descriptor protocol, TypeError when missing. Both forms follow
        # the Language Reference here. CPython 3.15.2 loads the exit method first.
        # Number the hidden names in reverse cleanup order. If the second lookup fails,
        # release the manager before the saved enter. If calling enter fails, the manager
        # is already gone and enter must go before exit. Async enter and its result move on use.
        exit_ = _tmp("exit")
        enter = _tmp("aenter" if asynchronous else "enter")
        mgr = _tmp("mgr")
        value = _tmp("aval" if asynchronous else "val")
        exc, err = _tmp("exc"), _tmp("err")
        enter_name, exit_name = ("__aenter__", "__aexit__") if asynchronous else ("__enter__", "__exit__")
        wait = "await " if asynchronous else ""
        # The references die where CPython's stack drops them (measured on 3.15.2 with __del__
        # probes): the manager is held only through the bound __exit__ once both methods are looked
        # up, the bound __enter__ dies after its call, the value once the target holds it (at once
        # with no target, and before __exit__ when assigning the target fails), and __exit__ when
        # the statement ends, on every path. A failed lookup or __enter__ releases them all before
        # the exception goes on (review 2026-11-02, A8-3). The names are set to None rather than
        # deleted, so that each path can release them whether or not it had bound them. The
        # handler's BaseException is the builtin, whatever the program binds to the name (A8-8).
        # Normal CALL takes the saved callable: clear its slot after loading it, as we give
        # the last None. WITH_EXCEPT_START instead retains it through the truth test.
        src = f"""
{mgr} = None
{exit_} = None
{enter} = None
try:
    {enter} = __special__({mgr}, "{enter_name}")
    {exit_} = __special__({mgr}, "{exit_name}")
    {mgr} = None
    {value} = {wait}{enter}()
    {enter} = None
except BaseException:
    {mgr} = None
    {enter} = None
    {exit_} = None
    raise
{exc} = True
try:
    try:
        pass
    except BaseException as {err}:
        {value} = None
        {exc} = False
        if not {wait}{exit_}(type({err}), {err}, exception_traceback({err})):
            raise
finally:
    if {exc}:
        {wait}{exit_}(None, None, ({exit_} := None))
    else:
        {exit_} = None
"""
        with quiet_compile():
            stmts = ast.parse(src).body
        for n in ast.walk(ast.Module(stmts, [])):
            if isinstance(n, ast.Name) and n.id in ("type", "BaseException", "exception_traceback"):
                n.id = _INTRINSIC + n.id
            elif isinstance(n, ast.Name) and n.id == "__special__":
                n.id = _INTRINSIC + ("async_special" if asynchronous else "special")
            elif isinstance(n, ast.Await):
                assert isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)
                n.bella_mode = "enter" if n.value.func.id == enter else "exit"  # type: ignore[attr-defined]
            # what the statement does itself (the lookups, __enter__, __exit__ on every way out) is at the item's expression,
            # as codegen_with_inner's locations are: the with's line, an item's own line, an expression's first line (C-3-61).
            # Before the program's nodes go in, so that they keep theirs
            if "lineno" in n._attributes:
                ast.copy_location(n, item.context_expr)
        assign = stmts[0]
        assert isinstance(assign, ast.Assign)
        assign.value = item.context_expr
        try_outer = stmts[5]
        assert isinstance(try_outer, ast.Try)
        try_inner = try_outer.body[0]
        assert isinstance(try_inner, ast.Try)
        inner_body: list[ast.stmt] = []
        if item.optional_vars is not None:          # the target's store is at the target
            bind = ast.Assign(targets=[item.optional_vars], value=ast.Name(id=value, ctx=ast.Load()))
            inner_body.append(ast.fix_missing_locations(ast.copy_location(bind, item.optional_vars)))
        inner_body.append(ast.fix_missing_locations(ast.copy_location(_assign(value, ast.Constant(None)), item.context_expr)))
        inner_body.extend(body)
        try_inner.body = inner_body
        return stmts


@register(PassSpec(
    name="desugar-with", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.NO_WITH}),
    obligations=(
        Obligation("semantics", "Preserve bindings and evaluation order through await, async generator yields and P-1 async refusals."),
        Obligation("wf", "output contains no With, AsyncWith or AsyncFor node"),
        Obligation("semantics", "Await both async manager calls and protect only the turn of an asynchronous loop."),
        Obligation("semantics", "Language Reference, reference/compound_stmts.rst, The with statement (steps 1-4) and "
                   "The async with statement (expansion): evaluate the manager, load enter then exit on its type "
                   "through the descriptor protocol (TypeError if missing), then invoke enter. After successful entry, "
                   "exit runs once on every path, receives the exception triple and suppresses on a true result."),
        Obligation("terminates", "one expansion per with-item"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_with_lookup_order.py", "pipeline/tests/test_async_with.py", "pipeline/tests/test_async_for.py",
              "pipeline/tests/test_async_define.py", "pipeline/tests/test_review_2026_12_23_a100.py", "pipeline/tests/test_frontend_eval1.py", "conformance/cases/C-3-13", "conformance/cases/C-3-41", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_with(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_With().visit(tree)))


class _TryStar(ast.NodeTransformer):
    """try/except* as CPython compiles it (codegen_try_star_except, CPython 3.15.2), over an ordinary try whose one
    handler catches everything (PUSH_EXC_INFO) and runs each except* clause in order on what the previous ones left:

        orig = <the exception>; rest = orig; raised = []
        rest, match = %eg_match(rest, T)       CHECK_EG_MATCH: the type checked, the exception split or wrapped; the
                                               match becomes the exception being handled (PyErr_SetHandledException)
        if match is not None:                  the clause, with the match handled (a bare raise re-raises it, a new
            ...                                exception takes it as its context); what it raises is appended to raised
        raised.append(rest)
        res = %prep_reraise_star(orig, raised) _PyExc_PrepReraiseStar
        if res is not None: %reraise_star(res) RERAISE: the frame adds no traceback entry for it

    The clause runs inside `try: %raise_handled(match) except: ...`, which is how an evaluator running on CPython makes
    the match the exception being handled (it cannot set it); compiled, %eg_match has already set it, and the raise adds
    nothing. The match and its name are at the except* line (LOC(handler)); the name's clean-up and the append of what is left
    at the line in force (NO_LOCATION: the body's last line, the clause's where nothing matched, none after the body raised);
    what the body raises joins the list at no line, and so does the statement's own work from the reraise's preparation on
    (CPython's blocks with no location of their own: the frame says -1 there, RL-1222). The else and finally blocks
    are the statement's own; a return, break or continue in a clause is CPython's SyntaxError before this runs."""

    def visit_TryStar(self, node: ast.TryStar) -> Any:
        self.generic_visit(node)
        orig, rest, raised, pair, match, res = (_tmp("eg"), _tmp("rest"), _tmp("raised"), _tmp("pair"), _tmp("match"), _tmp("res"))

        def name(n: str) -> ast.Name:
            return ast.Name(id=n, ctx=ast.Load())

        def call(intrinsic: str, *args: ast.expr) -> ast.Call:
            return ast.Call(func=_intrinsic(intrinsic), args=list(args), keywords=[])

        def at[N: ast.AST](where: ast.AST, *stmts: N) -> list[N]:
            out: list[N] = []
            for s in stmts:
                for n in ast.walk(s):
                    if "lineno" in n._attributes and not hasattr(n, "lineno"):
                        ast.copy_location(n, where)
                out.append(s)
            return out

        first = node.handlers[0]
        handler_body: list[ast.stmt] = at(first,
                                          _assign(orig, call("exception")),
                                          _assign(rest, name(orig)),
                                          _assign(raised, ast.List(elts=[], ctx=ast.Load())))
        for h in node.handlers:
            assert h.type is not None, "except* has a type (the grammar's)"
            handler_body += at(h, _assign(pair, call("eg_match", name(rest), h.type)),
                               _assign(rest, _item(pair, 0)), _assign(match, _item(pair, 1)), _assign(pair, ast.Constant(None)))
            clause: list[ast.stmt] = []
            if h.name is not None:
                clause += at(h, _assign(h.name, name(match)))
            clause += at(h, _assign(match, ast.Constant(None)))
            # what the clause's body raises joins the list at no line (CPython's cleanup_body handler: NO_LOCATION, a block
            # of its own, so the frame says none, -1; RL-1222)
            gather = ast.Try(body=list(h.body), handlers=[_at_line(_copy_loc(ast.ExceptHandler(type=None, name=None, body=[ast.Expr(
                ast.Call(func=ast.Attribute(value=name(raised), attr="append", ctx=ast.Load()), args=[call("exception")],
                         keywords=[]))]), h), -1)],
                orelse=[], finalbody=[])
            clause += at(h, gather)
            if h.name is not None:                   # name = None; del name, on both ways out of the clause, at the line in
                clause += [_at_line(_copy_loc(st, h), 0) for st in (  # force (NO_LOCATION: the body's last, or none)
                    _assign(h.name, ast.Constant(None)), ast.Delete(targets=[ast.Name(id=h.name, ctx=ast.Del())]))]
            handled = ast.Try(body=at(h, ast.Expr(call("raise_handled", name(match)))),
                              handlers=at(h, ast.ExceptHandler(type=None, name=None, body=clause)), orelse=[], finalbody=[])
            handler_body += at(h, ast.If(test=ast.Compare(left=name(match), ops=[ast.IsNot()], comparators=[ast.Constant(None)]),
                                         body=[handled], orelse=[]))
        last = node.handlers[-1]
        # what is left joins the list at the line in force (the last clause's line where it matched nothing, else its body's
        # last or none: NO_LOCATION), and the rest is the statement's own, at no line (CPython: from PREP_RERAISE_STAR to
        # POP_EXCEPT, a block of its own; what dies there says -1; RL-1222)
        handler_body.append(_at_line(_copy_loc(ast.Expr(ast.Call(func=ast.Attribute(value=name(raised), attr="append", ctx=ast.Load()),
                                                                    args=[name(rest)], keywords=[])), last), 0))
        handler_body += [_at_line(_copy_loc(st, last), -1) for st in (
                         _assign(rest, ast.Constant(None)),
                         _assign(res, call("prep_reraise_star", name(orig), name(raised))),
                         _assign(orig, ast.Constant(None)), _assign(raised, ast.Constant(None)),
                         ast.If(test=ast.Compare(left=name(res), ops=[ast.IsNot()], comparators=[ast.Constant(None)]),
                                body=[ast.Expr(call("reraise_star", name(res)))], orelse=[]))]
        out = ast.Try(body=node.body, handlers=at(first, ast.ExceptHandler(type=None, name=None, body=handler_body)),
                      orelse=node.orelse, finalbody=node.finalbody)
        return ast.copy_location(out, node)


@register(PassSpec(
    name="desugar-try-star", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.NO_TRY_STAR}),
    obligations=(
        Obligation("wf", "output contains no TryStar node"),
        Obligation("semantics", "codegen_try_star_except: each clause in order on what the previous left (CHECK_EG_MATCH: the type checked, "
                                "a group split, a bare exception wrapped, the match handled), what the clauses raise gathered, "
                                "_PyExc_PrepReraiseStar's result re-raised with no entry for this frame; else and finally the statement's own"),
        Obligation("terminates", "one expansion per try statement"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_frontend_eval1.py", "conformance/cases/C-3-49", "conformance/cases/C-3-62", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_try_star(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_TryStar().visit(tree)))


def _walrus_targets(nodes: Sequence[ast.AST]) -> list[str]:
    """PEP 572: the names a comprehension's walrus expressions bind (nested comprehensions
    included, lambdas not: they are scopes of their own), in the order the loop binds them."""
    out: list[str] = []

    def walk(n: ast.AST) -> None:
        if isinstance(n, ast.Lambda):
            return
        if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.target.id not in out:
            out.append(n.target.id)
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            # a comprehension inside: the symbol table's order, which is co_varnames' (measured on 3.15.2): the generators,
            # then a dict's key and its value, or the element (review log RL-447)
            for generator in n.generators:
                walk(generator)
            if isinstance(n, ast.DictComp):
                for part in (n.key, n.value):    # one of them is None only for ** in the comprehension (PEP 798), which is refused
                    if part is not None:
                        walk(part)
            else:
                walk(n.elt)
            return
        for child in ast.iter_child_nodes(n):
            walk(child)
    for n in nodes:
        walk(n)
    return out


class _Comprehensions(ast.NodeTransformer):
    """Each comprehension becomes a helper taking iter(<outermost iterable>), defined just before
    the statement in the scope that contains the comprehension, so that it closes over that
    scope as a comprehension does; the outermost iterable is evaluated in that scope, the rest
    inside the helper, and the loop variables do not leak (PEP 709's observable behaviour;
    review 2026-11-01, astra-low-01 #5, gemini 2.2.2).

    * list, set, dict: the helper builds the container (dict items with the key evaluated
      before the value, as MAP_ADD) and returns it;
    * generator expression: only the code is hoisted. Its synthetic name stands for making
      the function at the expression, before evaluating the iterable (RL-1433). A while test
      can reach it many times, a short-circuited operand never. The function is named
      <genexpr>, with CPython's qualname. CPython 3.15 calls it with the iterable, which stays the code's
      local `.0` for the generator's life, and the code calls GET_ITER or GET_AITER itself before the
      generator is made: the iterator is on the frame's stack, never a variable. So the helper
      takes the iterable and, as a second parameter of the compiler's own, the iterator, which
      the loop takes out of its variable when it starts (resolve.moved_on_use); the factory
      acquires the iterator and calls the helper (RL-488);
    * a walrus target binds in the containing scope (PEP 572): the helper declares it nonlocal
      (global at module level) and the containing function binds it; in a class body it is a
      SyntaxError, as in CPython.

    Comprehensions in a lambda's body are hoisted into the lambda itself (its prelude). The
    transformer does not enter nested function bodies: ``_hoist`` lowers each body in its own
    scope."""

    def __init__(self, scope: str, globals_: frozenset[str] = frozenset(), through: str = "", module_frame: bool = False) -> None:
        self.hoisted: list[ast.stmt] = []
        self.module_frame = module_frame         # the code runs in the module's own frame: a comprehension there is inlined into it
        self.scope = scope                       # "module", "function" or "class": the scope a walrus target binds in
        self.globals_ = globals_                 # the names the containing function declares global
        # the statements are an annotation scope's: symtable_extend_namedexpr_scope skips it, so a walrus target binds in the scope
        # around it ("annotation"), or they are a type parameter's or alias's (its words), where such a walrus is a SyntaxError
        self.through = through

    def generic_visit(self, node: ast.AST) -> ast.AST:
        """A compound statement's own expressions and not the statements inside it, which _hoist lifts where they stand:
        a helper made before an `if` for a comprehension in its body would be made whether the branch runs or not, and
        would hold the cells it closes over from there on (review A39, RL-882)."""
        if not isinstance(node, ast.stmt):
            return super().generic_visit(node)
        for fld, value in ast.iter_fields(node):
            if fld in ("body", "orelse", "finalbody"):
                continue
            if fld == "handlers":                # an except clause's class is the statement's; its body is _hoist's
                for h in value:
                    if h.type is not None:
                        h.type = self.visit(h.type)
            elif fld == "cases":                 # a case's guard is the statement's; its body is _hoist's
                for case in value:
                    if case.guard is not None:
                        case.guard = self.visit(case.guard)
            elif isinstance(value, list):
                setattr(node, fld, [self.visit(v) if isinstance(v, ast.AST) else v for v in value])
            elif isinstance(value, ast.AST):
                setattr(node, fld, self.visit(value))
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        # decorators and defaults run in the enclosing scope; the body is lowered by _hoist
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.args.defaults = [self.visit(d) for d in node.args.defaults]
        node.args.kw_defaults = [self.visit(d) if d is not None else None for d in node.args.kw_defaults]
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.visit_FunctionDef(node)  # type: ignore[arg-type]

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        # the header runs in this scope; the body is lowered by _hoist
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.bases = [self.visit(b) for b in node.bases]
        for k in node.keywords:
            k.value = self.visit(k.value)
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.AST:
        node.args.defaults = [self.visit(d) for d in node.args.defaults]
        node.args.kw_defaults = [self.visit(d) if d is not None else None for d in node.args.kw_defaults]
        inner = _Comprehensions("function")
        node.body = inner.visit(node.body)
        # helpers, made at each call; what an earlier visit of this node lifted is kept (a second
        # visit finds no comprehension left)
        node.bella_prelude = [*getattr(node, "bella_prelude", []), *inner.hoisted]  # type: ignore[attr-defined]
        return node

    def visit_ListComp(self, node: ast.ListComp) -> ast.AST:
        return self.comprehension(node, "list")

    def visit_SetComp(self, node: ast.SetComp) -> ast.AST:
        return self.comprehension(node, "set")

    def visit_DictComp(self, node: ast.DictComp) -> ast.AST:
        return self.comprehension(node, "dict")

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> ast.AST:
        return self.comprehension(node, "genexp")

    def comprehension(self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp, kind: str) -> ast.AST:
        # `[*r for r in rows]` has a starred element; `{**d for d in ds}` a dict comprehension without a value
        if node.value is None if isinstance(node, ast.DictComp) else isinstance(node.elt, ast.Starred):
            raise L.Unsupported("unpacking in a comprehension (PEP 798, new in 3.15) is [P2+]")
        # An await inside the helper also makes the comprehension asynchronous.
        # The outer iterator expression alone executes in the enclosing frame.
        asynchronous = async_comprehension(node)
        first = node.generators[0]
        suspend_call = asynchronous or _suspends(first.iter)
        # The outermost loop's iterator comes in as a parameter. A generator expression has a parameter before it, the
        # iterable (its `.0`). Each loop takes the iterator out of its variable when it starts (resolve.moved_on_use): in
        # CPython the iterator is a value of the frame's stack, so it goes when the loop ends, before the variables (RL-488;
        # a list, set or dict comprehension's since the call hands it over, RL-695)
        fname, res = _tmp("gen" if kind == "genexp" else "comp"), _tmp("res")
        # a generator expression's was named for its super() calls; a list, set or dict comprehension's is the iterator, which
        # its loop takes out of the variable when it starts (resolve.moved_on_use)
        arg = getattr(node, "bella_first", None) or _tmp("it" if kind == "genexp" else "compit")
        held = _tmp("loopit") if kind == "genexp" else arg
        outer_iter = self.visit(node.generators[0].iter)      # evaluated in this scope
        res_load = ast.Name(id=res, ctx=ast.Load())
        action: ast.stmt
        # The item is added by an intrinsic, as CPython's LIST_APPEND, SET_ADD and MAP_ADD call the C (D7 of
        # docs/phase2-work-list.md): `res` is the comprehension's own new list, set or dict, so no lookup of `append` can be
        # seen. The add is at the item's position (codegen_comprehension_generator): the element's, and in a dict from the
        # key's start to the value's end, where an error it raises (an unhashable key, a __hash__ or __eq__ that raises) is
        # reported (C-3-100)
        if isinstance(node, ast.DictComp):
            assert node.key is not None and node.value is not None     # refused above when a ** leaves the value out
            add = ast.Call(func=_intrinsic("map_add"), args=[res_load, node.key, node.value], keywords=[])
            action = ast.Expr(add)
            for made in (add, action):
                made.lineno, made.col_offset = node.key.lineno, node.key.col_offset
                made.end_lineno, made.end_col_offset = node.value.end_lineno, node.value.end_col_offset
        elif kind == "genexp":
            # at the element's own position, which is where the frame is while it is suspended (a throw into it; RL-880)
            action = _copy_loc(ast.Expr(_copy_loc(ast.Yield(value=node.elt), node.elt)), node.elt)
        else:
            action = _copy_loc(ast.Expr(_copy_loc(ast.Call(func=_intrinsic("list_append" if kind == "list" else "set_add"),
                                                           args=[res_load, node.elt], keywords=[]), node.elt)), node.elt)
        inner: list[ast.stmt] = [action]
        for i, gen in enumerate(reversed(node.generators)):
            for cond in reversed(gen.ifs):
                inner = [_copy_loc(ast.If(test=cond, body=inner, orelse=[]), cond)]
            is_outer = i == len(node.generators) - 1
            iterable = _copy_loc(ast.Name(id=held, ctx=ast.Load()), gen.iter) if is_outer else gen.iter
            if gen.is_async:
                # The outer loop receives the iterator already on the stack. Inner
                # loops perform GET_AITER on each entry, even for a singleton.
                # GET_ANEXT, its await and END_ASYNC_FOR have the location of
                # the whole comprehension. GET_AITER keeps the iterable's.
                loop = _copy_loc(ast.AsyncFor(gen.target, iterable, inner, []), node)
                inner = [_With.async_loop(loop, acquired=is_outer)]
                continue
            # codegen_comprehension_generator assigns an inner singleton directly. In particular,
            # a setter that discards the item releases it before the filters or the body (RL-1370).
            if (isinstance(iterable, (ast.List, ast.Tuple)) and len(iterable.elts) == 1
                    and not isinstance(iterable.elts[0], ast.Starred)):
                inner.insert(0, _copy_loc(ast.Assign(targets=[gen.target], value=iterable.elts[0]), gen.target))
                continue
            # FOR_ITER has the position of the clause's iterable: a __next__ that raises is reported at that line of an
            # expression written over several (review A39, RL-880)
            inner = [_copy_loc(ast.For(target=gen.target, iter=iterable, body=inner, orelse=[]), gen.iter)]
            if is_outer:
                inner[0].bella_iterator = True  # type: ignore[attr-defined]  # the iterator GET_ITER made outside (A7-4)
        bound_outside = _walrus_targets(inner)   # the loop's order is the order the code binds them (co_varnames, G14 #2)
        body: list[ast.stmt] = []
        # PEP 572: a walrus target binds in the containing scope, honouring its global declaration
        # (review 2026-11-02, G6 2.4.2); the helper's own comprehensions see the same names global
        declared_global = [n for n in bound_outside if self.scope != "function" or n in self.globals_]
        declared_nonlocal = [n for n in bound_outside if n not in declared_global]
        if self.scope == "module":               # the symbol table declares them global in the module too (review F17 #2)
            _WALRUS_GLOBALS.update(declared_global)
        frame = self.module_frame and kind != "genexp"   # a generator expression is a function of its own
        if bound_outside:
            if self.through and self.through != "annotation":
                raise SyntaxError(f"assignment expression within a comprehension cannot be used in a {self.through} (line {node.lineno})")
            if self.scope == "class":
                raise SyntaxError("assignment expression within a comprehension cannot be used in a class body "
                                  f"(line {node.lineno})")
            if declared_global:
                body.append(ast.Global(names=declared_global))
            if declared_nonlocal:
                body.append(ast.Nonlocal(names=declared_nonlocal))
        if kind != "genexp":
            init: ast.expr = (ast.List(elts=[], ctx=ast.Load()) if kind == "list" else ast.Dict(keys=[], values=[])
                              if kind == "dict" else ast.Call(func=_intrinsic("set"), args=[], keywords=[]))
            body.append(ast.Assign(targets=[ast.Name(id=res, ctx=ast.Store())], value=init))
        body += inner
        if kind != "genexp":
            body.append(ast.Return(ast.Name(id=res, ctx=ast.Load())))
        for st in body:
            if not hasattr(st, "lineno"):        # the loop and what is in it have their own positions (RL-880)
                ast.copy_location(st, node)
            ast.fix_missing_locations(st)
        definition = ast.AsyncFunctionDef if asynchronous else ast.FunctionDef
        fn = definition(
            name="<genexpr>" if kind == "genexp" else fname,
            args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=arg), *([ast.arg(arg=held)] if kind == "genexp" else [])],
                               kwonlyargs=[], kw_defaults=[], defaults=[]),
            body=_hoist(body, "function", frozenset(declared_global), module_frame=frame),   # comprehensions in the element, conditions or inner loops
            decorator_list=[], returns=None, type_params=[])
        fn.bella_store = fname  # type: ignore[union-attr]
        if kind == "genexp":
            fn.bella_public = {arg: ".0"}  # type: ignore[union-attr]  # the name CPython's code object and locals() have for it
        fn.bella_inlined = kind != "genexp"  # type: ignore[union-attr]
        fn.bella_module_frame = frame  # type: ignore[union-attr]
        fn.bella_qualname = getattr(node, "bella_qualname", None)  # type: ignore[union-attr]
        if declared_nonlocal:
            fn.bella_enclosing_binds = declared_nonlocal  # type: ignore[union-attr]
            if self.through == "annotation":     # bound in the function around the annotation scope, free in the scope between
                fn.bella_binds_through = True  # type: ignore[union-attr]
        self.hoisted.append(ast.fix_missing_locations(_copy_loc(fn, node)))
        if kind == "genexp":
            # Only the first clause chooses the acquisition protocol. An await
            # or async for further in may still make the helper asynchronous.
            factory = "async_genexpr" if first.is_async else "genexpr"
            return ast.fix_missing_locations(_copy_loc(ast.Call(
                func=_intrinsic(factory), args=[ast.Name(id=fname, ctx=ast.Load()), outer_iter], keywords=[]), node))
        # Acquire before installing the comprehension's private bindings.
        acquire = _intrinsic("async_iter" if first.is_async else "iter")
        get_iter = _copy_loc(ast.Call(func=acquire, args=[outer_iter], keywords=[]), first.iter)
        call = ast.Call(func=ast.Name(id=fname, ctx=ast.Load()), args=[get_iter], keywords=[])
        call.bella_suspending = suspend_call  # type: ignore[attr-defined]
        return ast.fix_missing_locations(_copy_loc(call, node))


def _hoist(stmts: list[ast.stmt], scope: str = "module", globals_: frozenset[str] = frozenset(), through: str = "",
           module_frame: bool = False) -> list[ast.stmt]:
    """`globals_`: the names the function whose statements these are declares global; `through`: the statements are an annotation
    scope's ("annotation": a comprehension's walrus binds in `scope`, the scope around it) or a type scope's (its words);
    `module_frame`: they run in the module's own frame (its statements, and the comprehensions inlined into them)."""
    out: list[ast.stmt] = []
    for s in stmts:
        tr = _Comprehensions(scope, globals_, through, module_frame)
        s = tr.visit(s)
        inner, inner_globals, inner_through = scope, globals_, ""
        inner_frame = module_frame and not isinstance(s, _DEFS)   # a function's or a class's body is a frame of its own
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if getattr(s, "bella_annotation", False):   # an annotation or type scope: transparent to a walrus, or refusing it
                inner_through = getattr(s, "bella_typescope", "annotation")
                if inner_through == "annotation":
                    inner_globals = globals_ | frozenset(declarations(s.body)[0])
                else:
                    inner, inner_globals = "function", frozenset(declarations(s.body)[0])
            else:
                inner, inner_globals = "function", frozenset(declarations(s.body)[0])
        elif isinstance(s, ast.ClassDef):
            inner, inner_globals = "class", frozenset()
        for fld in ("body", "orelse", "finalbody"):
            if hasattr(s, fld) and isinstance(getattr(s, fld), list):
                setattr(s, fld, _hoist(getattr(s, fld), inner, inner_globals, inner_through, inner_frame))
        if isinstance(s, (ast.Try, ast.TryStar)):
            for h in s.handlers:
                h.body = _hoist(h.body, scope, globals_, through, module_frame)
        for case in getattr(s, "cases", []):
            case.body = _hoist(case.body, scope, globals_, through, module_frame)
        out.extend(tr.hoisted)
        out.append(s)
    return out


@register(PassSpec(
    name="desugar-listcomp", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.NO_COMPREHENSIONS}),
    obligations=(
        Obligation("semantics", "Preserve bindings and evaluation order through await, async generator yields and P-1 async refusals."),
        Obligation("wf", "output contains no ListComp, SetComp, DictComp or GeneratorExp node"),
        Obligation("semantics", "the outermost iterable is evaluated (and GET_ITER or GET_AITER performed) in the enclosing scope before the loop; the helper is defined in the comprehension's own scope so it sees that scope's names; loop variables do not leak (PEP 709 observable behaviour); elements added in order, a dict's key before its value; a generator expression is a synchronous or asynchronous generator named <genexpr> that holds its iterable as `.0` and whose iterator is the loop's alone (3.15); walrus targets bind in the containing scope (PEP 572)"),
        Obligation("terminates", "one helper per comprehension"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_async_comprehensions.py", "pipeline/tests/test_async_genexpr.py", "pipeline/tests/test_async_define.py", "pipeline/tests/test_l1_forms.py", "conformance/cases/C-3-14", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_listcomp(tree: ast.Module) -> ast.Module:
    tree.body = _hoist(tree.body, "module", module_frame=True)
    return ast.fix_missing_locations(tree)


def _simple_format_arg(fmt: str, pos: int, arg: ast.expr) -> tuple[ast.FormattedValue | None, int]:
    """simple_format_arg_parse and parse_format (Python/ast_preprocess.c): a conversion an f-string can say, or None."""
    def take(at: int) -> str | None:
        return fmt[at] if at < len(fmt) else None
    ljust = False
    ch = take(pos)
    while ch is not None and ch in "-+ #0":
        ljust = ljust or ch == "-"
        pos += 1
        ch = take(pos)
    width = prec = -1
    if ch is not None and ch in "123456789":
        width = int(ch)
        pos += 1
        ch = take(pos)
        for _ in range(2):
            if ch is None or not "0" <= ch <= "9":
                break
            width = width * 10 + int(ch)
            pos += 1
            ch = take(pos)
    if ch == ".":
        pos += 1
        ch = take(pos)
        prec = 0
        for _ in range(3):
            if ch is None or not "0" <= ch <= "9":
                break
            prec = prec * 10 + int(ch)
            pos += 1
            ch = take(pos)
    if ch not in ("s", "r", "a"):
        return None, pos
    spec = (">" if not ljust and width > 0 else "") + (str(width) if width >= 0 else "") + (f".{prec}" if prec >= 0 else "")
    return ast.FormattedValue(value=arg, conversion=ord(ch), format_spec=ast.Constant(spec) if spec else None), pos + 1


def _optimize_format(fmt: str, elts: list[ast.expr]) -> ast.JoinedStr | None:
    """optimize_format (Python/ast_preprocess.c): a constant format and a tuple display are compiled as the f-string they say."""
    pos = 0
    count = 0
    parts: list[ast.expr] = []
    while True:
        start = pos
        while pos < len(fmt):                    # parse_literal
            if fmt[pos] != "%":
                pos += 1
            elif pos + 1 < len(fmt) and fmt[pos + 1] == "%":
                pos += 2
            else:
                break
        if pos != start:
            parts.append(ast.Constant(fmt[start:pos].replace("%%", "%")))
        if pos >= len(fmt):
            break
        if count >= len(elts):                   # more format units than items
            return None
        field, pos = _simple_format_arg(fmt, pos + 1, elts[count])
        count += 1
        if field is None:
            return None
        parts.append(field)
    return None if count < len(elts) else ast.JoinedStr(values=parts)


class _FString(ast.NodeTransformer):
    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        if (isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)
                and isinstance(node.right, ast.Tuple) and not any(isinstance(e, ast.Starred) for e in node.right.elts)):
            joined = _optimize_format(node.left.value, node.right.elts)
            if joined is not None:
                return self.visit_JoinedStr(_copy_loc(joined, node))
        return node

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:
        self.generic_visit(node)
        parts: list[ast.expr] = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(v)
            elif isinstance(v, ast.FormattedValue):
                value: ast.expr = v.value
                if v.conversion == 115:
                    value = ast.Call(func=_intrinsic("str"), args=[value], keywords=[])
                elif v.conversion == 114:
                    value = ast.Call(func=_intrinsic("repr"), args=[value], keywords=[])
                elif v.conversion == 97:
                    value = ast.Call(func=_intrinsic("ascii"), args=[value], keywords=[])
                spec: ast.expr = v.format_spec if v.format_spec is not None else ast.Constant("")
                parts.append(ast.Call(func=_intrinsic("format"), args=[value, spec], keywords=[]))
            else:
                raise L.Unsupported(f"f-string part {type(v).__name__}")
        if len(parts) == 1:                      # codegen_joined_str: BUILD_STRING only for more than one, so a format's str subclass stays
            return ast.fix_missing_locations(_copy_loc(parts[0], node))
        joined = ast.Call(
            func=ast.Attribute(value=ast.Constant(""), attr="join", ctx=ast.Load()),
            args=[ast.Tuple(elts=parts, ctx=ast.Load())], keywords=[])
        return ast.fix_missing_locations(_copy_loc(joined, node))


class _TemplateStr(_FString):
    """PEP 750 t-strings: Template(*parts), each replacement field an Interpolation(value, its
    source text, its conversion, its format spec), evaluated in order as BUILD_INTERPOLATION and
    BUILD_TEMPLATE evaluate them; a format spec is an f-string, desugared as one."""

    def visit_TemplateStr(self, node: ast.TemplateStr) -> ast.AST:
        self.generic_visit(node)
        parts: list[ast.expr] = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(v)
            elif isinstance(v, ast.Interpolation):
                conversion = {-1: None, 115: "s", 114: "r", 97: "a"}[v.conversion]
                spec: ast.expr = v.format_spec if v.format_spec is not None else ast.Constant("")
                parts.append(ast.Call(func=_intrinsic("interpolation"),
                                      args=[v.value, ast.Constant(v.str), ast.Constant(conversion), spec], keywords=[]))
            else:
                raise L.Unsupported(f"t-string part {type(v).__name__}")
        return ast.fix_missing_locations(_copy_loc(ast.Call(func=_intrinsic("template"), args=parts, keywords=[]), node))


@register(PassSpec(
    name="desugar-fstring", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.NO_FSTRINGS}),
    obligations=(
        Obligation("wf", "output contains no JoinedStr or TemplateStr node, nor a % a constant format and a tuple display make into one (optimize_format)"),
        Obligation("semantics", "each replacement field is format(conversion(value), spec) evaluated left to right, joined in order"),
        Obligation("terminates", "one rewrite per JoinedStr"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("conformance/cases/C-3-26", "conformance/cases/C-3-45", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_fstring(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_TemplateStr().visit(tree)))


class _Decorators(ast.NodeTransformer):
    def visit_ClassDef(self, node: ast.ClassDef) -> Any:
        return self.visit_FunctionDef(node)  # type: ignore[arg-type]  # the same rewrite: temps before, applied once

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> Any:
        return self.visit_FunctionDef(node)  # type: ignore[arg-type]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
        self.generic_visit(node)
        if not node.decorator_list:
            return node
        # decorators are evaluated top-down before the def, applied bottom-up after it
        temps = [_tmp("dec") for _ in node.decorator_list]
        pre = [ast.Assign(targets=[ast.Name(id=t, ctx=ast.Store())], value=d)
               for t, d in zip(temps, node.decorator_list, strict=True)]
        node.bella_first_line = node.decorator_list[0].lineno  # type: ignore[attr-defined]  # co_firstlineno is the first decorator's
        # each applied at its own line, as codegen_apply_decorators calls each (LOC(decorator); E1)
        node.bella_decorator_lines = [d.lineno for d in node.decorator_list]  # type: ignore[attr-defined]
        node.decorator_list = []
        # the def applies them bottom-up to the new function and binds the name once, as CPython
        # does (a __prepare__ namespace sees one store)
        node.bella_decorators = temps  # type: ignore[attr-defined]
        out = [*pre, node]
        for s in out:
            ast.copy_location(s, node)
            ast.fix_missing_locations(s)
        return out


@register(PassSpec(
    name="desugar-decorators", source=Level.L0, target=Level.L0,
    produces=frozenset({Fact.NO_DECORATORS}),
    obligations=(
        Obligation("wf", "no FunctionDef or ClassDef has decorators"),
        Obligation("semantics", "decorator expressions are evaluated top-down before the defaults, and applied bottom-up to the new function before its name is bound, once"),
        Obligation("terminates", "one rewrite per decorated def"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_l1_functions.py", "conformance/cases/C-3-22", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def desugar_decorators(tree: ast.Module) -> ast.Module:
    return _as_module(ast.fix_missing_locations(_Decorators().visit(tree)))


# ---------------------------------------------------------------------------------------------
# L0 -> L1
# ---------------------------------------------------------------------------------------------

_BINOPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%",
           ast.Pow: "**", ast.LShift: "<<", ast.RShift: ">>", ast.BitAnd: "&", ast.BitOr: "|",
           ast.BitXor: "^", ast.MatMult: "@"}
_UNOPS = {ast.USub: "-", ast.UAdd: "+", ast.Invert: "~"}
_CMPOPS = {ast.Lt: "<", ast.LtE: "<=", ast.Eq: "==", ast.NotEq: "!=", ast.Gt: ">", ast.GtE: ">=",
           ast.In: "in", ast.NotIn: "not-in", ast.Is: "is", ast.IsNot: "is-not"}


def _yields(body: list[ast.stmt]) -> bool:
    """The code yields (a generator): a yield in it, not in a nested function, lambda or class."""
    def walk(n: ast.AST) -> bool:
        if isinstance(n, (ast.Yield, ast.YieldFrom)):
            return True
        # Only the body belongs to the new frame. Decorators have already been lifted into assignments.
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return any(walk(d) for d in (*n.args.defaults, *n.args.kw_defaults) if d is not None)
        if isinstance(n, ast.ClassDef):
            return any(walk(b) for b in n.bases) or any(walk(k.value) for k in n.keywords)
        return any(walk(c) for c in ast.iter_child_nodes(n))
    return any(walk(s) for s in body)


def clean_doc(doc: str) -> str:
    """A docstring as CPython 3.13+ stores it (``_PyCompile_CleanDoc``, Python/compile.c): tabs
    expanded, the first line's leading spaces removed, and from every later line the smallest
    indentation of the later non-blank lines. Nothing else is stripped."""
    doc = doc.expandtabs()
    lines = doc.split("\n")
    margins = [len(x) - len(x.lstrip(" ")) for x in lines[1:] if x.strip(" ")]
    margin = min(margins) if margins else 0
    out = [lines[0].lstrip(" ")]
    for line in lines[1:]:
        cut = 0
        while cut < margin and cut < len(line) and line[cut] == " ":
            cut += 1
        out.append(line[cut:])
    return "\n".join(out)


def _docstring(body: list[ast.stmt]) -> str | None:
    # what CPython's compiler takes for a docstring is decided by the text as written: a first statement the fold-constants
    # pass made a str of was none (`"a" + "b"`; Python/ast_preprocess.c keeps a body that had none without one; RL-1119)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str) and not getattr(body[0].value, "bella_folded", False):
        return clean_doc(body[0].value.value)
    return None


@dataclasses.dataclass
class _Unit:
    """A scope being lowered: its kind (module, function, class), CPython's qualname for it, and
    the names it declares global (a definition named global gets a bare qualname)."""
    kind: str
    qualname: str
    globals: frozenset[str] = frozenset()
    asynchronous: bool = False


class _ToL1:
    def __init__(self) -> None:
        self.units: list[_Unit] = []
        self.annotates: dict[str, L.FunctionDef] = {}   # desugar-function-annotations' functions, by marker

    imported: frozenset[str] = frozenset()       # names an import binds in the module's own scope (is_import_originated)

    def module(self, tree: ast.Module, source: str) -> L.Module:
        self.units = [_Unit("module", "")]
        self.imported = getattr(tree, "bella_imported", frozenset())
        return L.Module(line=1, body=self.block(tree.body), source=source)

    def call_line(self, e: ast.Call) -> int:
        """The CALL's line: a method call CPython makes as one (maybe_optimize_method_call) is at its name's line when the call
        ends on a later line than it starts (update_start_location_to_match_attr: `x.f(` ... `).g(` is at `.g`); any other call
        at its start (codegen_call). Not a method call: an object that is a name the module's scope imports
        (is_import_originated), a starred argument or `**`, or 30 items on the stack (_PY_STACK_USE_GUIDELINE). E1."""
        f = e.func
        if not isinstance(f, ast.Attribute):
            return e.lineno
        if isinstance(f.value, ast.Name) and f.value.id in self.imported:
            return e.lineno
        if any(isinstance(a, ast.Starred) for a in e.args) or any(k.arg is None for k in e.keywords):
            return e.lineno
        if len(e.args) + len(e.keywords) + (1 if e.keywords else 0) >= 30:
            return e.lineno
        return _attribute_line(f)

    def qualname(self, name: str) -> str:
        """compiler_set_qualname: <parent>.<locals>.name in a function, <parent>.name in a class,
        and the bare name at module level or when the parent declares the name global."""
        parent = self.units[-1]
        if parent.kind == "module" or name in parent.globals:
            return name
        return f"{parent.qualname}.<locals>.{name}" if parent.kind == "function" else f"{parent.qualname}.{name}"

    # ---- statements -------------------------------------------------------------------------
    def block(self, stmts: list[ast.stmt]) -> tuple[L.Stmt, ...]:
        out: list[L.Stmt] = []
        for s in stmts:
            if isinstance(s, ast.FunctionDef) and getattr(s, "bella_annotate_for", None):
                # a function's __annotate__ (desugar-function-annotations): made with it, never bound
                self.annotates[s.name] = dataclasses.replace(self.function(s), name="__annotate__")
                continue
            out.append(self.stmt(s))
        return tuple(out)

    def stmt(self, s: ast.stmt) -> L.Stmt:
        ln = s.lineno
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Name) \
                and s.value.func.id == _INTRINSIC + "declare":
            arg = s.value.args[0]
            assert isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            return L.Declare(ln, (arg.value,))
        if isinstance(s, ast.Expr):
            return L.ExprStmt(ln, self.expr(s.value))
        if isinstance(s, ast.Assign):
            if len(s.targets) != 1:
                raise L.Unsupported("several assignment targets must be desugared first")
            captures: L.Captures | None = getattr(s, "bella_captures", None)     # desugar-match's
            return L.Assign(ln, self.target(s.targets[0]), self.expr(s.value),
                            swapped=captures is None and _stores_exchanged(s), captures=captures)
        if isinstance(s, ast.AnnAssign):
            raise L.Unsupported(f"annotations must be desugared first (line {ln})")

        if isinstance(s, ast.AugAssign):
            return L.AugAssign(ln, self.target(s.target), _BINOPS[type(s.op)], self.expr(s.value))
        if isinstance(s, ast.Return):
            return L.Return(ln, self.expr(s.value) if s.value is not None else None)
        if isinstance(s, ast.If):
            return L.If(ln, self.condition(s.test), self.block(s.body), self.block(s.orelse))
        if isinstance(s, ast.While):
            return L.While(ln, self.condition(s.test), self.block(s.body), self.block(s.orelse))
        if isinstance(s, ast.For):
            asynchronous = bool(getattr(s, "bella_async", False))
            if asynchronous and not self.units[-1].asynchronous:
                return L.For(ln, self.target(s.target), self.expr(_async_stop("async for", ln, s.iter)),
                             self.block(s.body), self.block(s.orelse))
            iterable = self.expr(s.iter)
            if asynchronous:
                return L.For(ln, self.target(s.target), iterable, self.block(s.body), self.block(s.orelse), asynchronous=True)
            # GET_ITER and FOR_ITER at the iterable's position (codegen_for: LOC(s->v.For.iter); RL-1160)
            return L.For(s.iter.lineno, self.target(s.target), iterable, self.block(s.body), self.block(s.orelse),
                         iterator=bool(getattr(s, "bella_iterator", False)))
        if isinstance(s, ast.Break):
            return L.Break(ln, looks=bool(getattr(s, "bella_looks", False)))
        if isinstance(s, ast.Continue):
            return L.Continue(ln)
        if isinstance(s, ast.Pass):
            return L.Pass(ln)
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return self.function(s)
        if isinstance(s, ast.ClassDef):
            return self.class_(s)
        if isinstance(s, ast.Raise):
            return L.Raise(ln, self.expr(s.exc) if s.exc else None, self.expr(s.cause) if s.cause else None)
        if isinstance(s, ast.Try):
            handlers = tuple(L.Handler(self.expr(h.type) if h.type else None, h.name, self.block(h.body), h.lineno)
                             for h in s.handlers)
            return L.Try(ln, self.block(s.body), handlers, self.block(s.orelse), self.block(s.finalbody))
        if isinstance(s, ast.Delete):
            return L.Delete(ln, tuple(self.target(t) for t in s.targets))
        if isinstance(s, ast.Assert):
            return L.Assert(ln, self.condition(s.test), self.expr(s.msg) if s.msg else None)
        if isinstance(s, (ast.Global, ast.Nonlocal)):
            return L.Pass(ln)   # recorded on the enclosing FunctionDef
        if isinstance(s, (ast.Import, ast.ImportFrom)):
            raise L.Unsupported(f"imports must be desugared first (line {ln})")
        if isinstance(s, ast.TypeAlias):
            raise L.Unsupported(f"type aliases must be desugared first (line {ln})")
        raise L.Unsupported(f"statement {type(s).__name__} (line {ln})")

    def params(self, a: ast.arguments, owner: str, public: dict[str, str] | None = None) -> tuple[L.Param, ...]:
        positional = [*a.posonlyargs, *a.args]
        defaults: list[ast.expr | None] = [None] * (len(positional) - len(a.defaults)) + list(a.defaults)
        out = [L.Param(arg.arg, self.expr(d) if d is not None else None,
                       "positional-only" if i < len(a.posonlyargs) else "positional-or-keyword",
                       (public or {}).get(arg.arg))
               for i, (arg, d) in enumerate(zip(positional, defaults, strict=True))]
        if a.vararg:
            out.append(L.Param(a.vararg.arg, None, "*args"))
        out += [L.Param(arg.arg, self.expr(d) if d is not None else None, "keyword-only")
                for arg, d in zip(a.kwonlyargs, a.kw_defaults, strict=True)]
        if a.kwarg:
            out.append(L.Param(a.kwarg.arg, None, "**kwargs"))
        return tuple(out)

    def function(self, f: ast.FunctionDef | ast.AsyncFunctionDef) -> L.FunctionDef:
        if f.decorator_list:
            raise L.Unsupported("decorators must be desugared first")
        yields = _yields(f.body)
        if isinstance(f, ast.AsyncFunctionDef):
            kind = "async generator" if yields else "coroutine"
        else:
            kind = "generator" if yields else "function"
        if f.type_params:
            raise L.Unsupported(f"type parameters must be desugared first ({f.name}, line {f.lineno})")
        params = self.params(f.args, f.name, getattr(f, "bella_public", None))
        qualname = getattr(f, "bella_qualname", None) or self.qualname(f.name)
        globals_, nonlocals = declarations(f.body)
        annotate = self.annotates.pop(getattr(f, "bella_annotate", ""), None)
        in_class = bool(self.units) and (self.units[-1].kind == "class" or self.units[-1].kind == "generic in class")
        kind_of_unit = ("generic in class" if in_class else "generic") if getattr(f, "bella_transparent", False) else "function"
        self.units.append(_Unit(kind_of_unit, qualname, frozenset(globals_), isinstance(f, ast.AsyncFunctionDef)))
        try:
            body = self.block(f.body)
        finally:
            self.units.pop()
        decorators = tuple(L.Name(f.lineno, t) for t in getattr(f, "bella_decorators", []))
        return L.FunctionDef(f.lineno, f.name, params, body, frozenset(globals_), frozenset(nonlocals),
                             qualname=qualname, decorators=decorators, annotate=annotate, docstring=_docstring(f.body),
                             decorator_lines=tuple(getattr(f, "bella_decorator_lines", ())),
                             store=getattr(f, "bella_store", "") if getattr(f, "bella_store", f.name) != f.name else "",
                             kind=kind, enclosing_binds=tuple(getattr(f, "bella_enclosing_binds", ())),
                             binds_through=bool(getattr(f, "bella_binds_through", False)),
                             annotation=bool(getattr(f, "bella_annotation", False)),
                             classdict=bool(getattr(f, "bella_classdict", False)),
                             inlined=bool(getattr(f, "bella_inlined", False)),
                             module_frame=bool(getattr(f, "bella_module_frame", False)),
                             first_line=int(getattr(f, "bella_first_line", 0)) or f.lineno,
                             frame_file=str(getattr(f, "bella_frame_file", "")))

    def class_(self, c: ast.ClassDef) -> L.Assign:
        """``C = d1(d2(build_class(<body>, "C", *bases, **keywords)))``: the decorators (already
        evaluated into names) applied once to what build_class returns, then one store."""
        ln = c.lineno
        if c.type_params:
            raise L.Unsupported(f"type parameters must be desugared first (class {c.name}, line {ln})")
        if c.decorator_list:
            raise L.Unsupported("decorators must be desugared first")
        if not hasattr(c, "bella_qualname"):
            raise L.Unsupported("class bodies must be made explicit first (desugar-class-body)")
        qualname: str = c.bella_qualname
        bases = tuple(L.Starred(b.lineno, self.expr(b.value)) if isinstance(b, ast.Starred) else self.expr(b) for b in c.bases)
        keywords = tuple((k.arg, self.expr(k.value)) for k in c.keywords)
        globals_, nonlocals = declarations(c.body)
        self.units.append(_Unit("class", qualname, frozenset(globals_)))
        try:
            body = self.block(c.body)
        finally:
            self.units.pop()
        # LOAD_BUILD_CLASS first, before the body and the bases (RL-1167): the frame's builtins' __build_class__, which the
        # intrinsic checks and answers with the class statement's own
        made: L.Expr = L.Call(ln, L.Call(ln, L.Intrinsic(ln, "load_build_class"), ()),
                              (L.ClassBody(ln, qualname, body, frozenset(globals_), frozenset(nonlocals),
                                           bool(getattr(c, "bella_classcell", False)),
                                           bool(getattr(c, "bella_classdict", False))), L.Const(ln, c.name), *bases),
                              keywords)
        lines = getattr(c, "bella_decorator_lines", [])
        for k, t in reversed(list(enumerate(getattr(c, "bella_decorators", [])))):
            made = L.Call(lines[k] if k < len(lines) else ln, L.Name(ln, t), (made,))   # each at its decorator's line (E1)
        return L.Assign(ln, L.NameTarget(ln, getattr(c, "bella_store", c.name)), made)

    def lambda_(self, e: ast.Lambda) -> L.Lambda:
        params = self.params(e.args, "<lambda>")
        qualname = getattr(e, "bella_qualname", None) or self.qualname("<lambda>")
        self.units.append(_Unit("function", qualname))
        try:
            prelude = self.block(getattr(e, "bella_prelude", []))
            body = self.expr(e.body)
        finally:
            self.units.pop()
        return L.Lambda(e.lineno, params, body, qualname, "generator" if _yields([ast.Expr(e.body)]) else "function",
                        prelude)

    # ---- targets ----------------------------------------------------------------------------
    def target(self, t: ast.expr) -> L.Target:
        ln = t.lineno
        if isinstance(t, ast.Name):
            return L.NameTarget(ln, t.id)
        if isinstance(t, ast.Attribute):
            return L.AttrTarget(_attribute_line(t), self.expr(t.value), t.attr)
        if isinstance(t, ast.Subscript):
            return L.ItemTarget(ln, self.expr(t.value), self.expr(t.slice))
        if isinstance(t, (ast.Tuple, ast.List)):
            return L.TupleTarget(ln, tuple(L.StarTarget(e.lineno, self.target(e.value)) if isinstance(e, ast.Starred)
                                           else self.target(e) for e in t.elts))
        raise L.Unsupported(f"assignment target {type(t).__name__} (line {ln})")

    # ---- expressions ------------------------------------------------------------------------
    def truth(self, e: ast.expr) -> L.Truth:
        return L.Truth(e.lineno, self.expr(e))

    def condition(self, e: ast.expr) -> L.Truth:
        """An expression that is a condition: of `if`, `while`, a conditional expression, `assert`, and so of a comprehension's
        `if` and a `match` guard, which are `if` by now. CPython compiles one by jumps (codegen_jump_if): each operand of its
        `and`, `or`, `not` and conditional expression has its truth asked once and decides at once, and a chained comparison is
        an `and` here. The same expression as a value keeps the deciding operand, which a test of the value asks again (C-2-04;
        review A74, RL-1266). So a condition's operands are truths: the `and` of two truths is one of them, a bool, whose own
        truth runs nothing."""
        ln = e.lineno
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
            return L.Truth(ln, L.Not(ln, self.condition(e.operand)))
        if isinstance(e, ast.BoolOp):
            op = "and" if isinstance(e.op, ast.And) else "or"
            node: L.Expr = self.condition(e.values[-1])
            for v in reversed(e.values[:-1]):
                node = L.BoolOp(ln, op, self.condition(v), node, type="bool")
            return L.Truth(ln, node)
        if isinstance(e, ast.IfExp):
            return L.Truth(ln, L.IfExp(ln, self.condition(e.test), self.condition(e.body), self.condition(e.orelse), type="bool"))
        return self.truth(e)

    def expr(self, e: ast.expr) -> L.Expr:
        ln = e.lineno
        if isinstance(e, ast.Constant):
            value: object = e.value
            if getattr(e, "bella_folded", False):     # what CPython's compiler folds: one object, whatever its kind
                return L.Const(ln, value)  # type: ignore[arg-type]
            if isinstance(value, tuple) and all(isinstance(x, str) for x in value):
                return L.TupleLit(ln, tuple(L.Const(ln, x) for x in value))       # an import's fromlist
            if isinstance(e.value, (int, float, complex, str, bytes, bool)) or e.value is None or e.value is Ellipsis:
                return L.Const(ln, e.value)
            raise L.Unsupported(f"constant of type {type(e.value).__name__}")
        if isinstance(e, ast.Name):
            if e.id.startswith(_INTRINSIC):
                return L.Intrinsic(ln, e.id.removeprefix(_INTRINSIC))
            return L.Name(ln, e.id)
        if isinstance(e, ast.BinOp):
            return L.BinOp(ln, _BINOPS[type(e.op)], self.expr(e.left), self.expr(e.right))
        if isinstance(e, ast.UnaryOp):
            if isinstance(e.op, ast.Not):
                # as a value, the operand's truth is asked at the `not` (TO_BOOL and UNARY_NOT carry the expression's
                # location); as a condition it is asked at the operand, which is `condition`'s (review A82, RL-1283)
                return L.Not(ln, L.Truth(ln, self.expr(e.operand)))
            return L.UnaryOp(ln, _UNOPS[type(e.op)], self.expr(e.operand))
        if isinstance(e, ast.Compare):
            if len(e.ops) != 1:
                raise L.Unsupported("chained comparison must be desugared first")
            return L.Compare(ln, _CMPOPS[type(e.ops[0])], self.expr(e.left), self.expr(e.comparators[0]))
        if isinstance(e, ast.BoolOp):
            op = "and" if isinstance(e.op, ast.And) else "or"
            chain = getattr(e, "bella_chain", False)
            node = self.expr(e.values[-1])
            for v in reversed(e.values[:-1]):
                node = L.BoolOp(ln, op, self.expr(v), node, chain)
            return node
        if isinstance(e, ast.IfExp):
            return L.IfExp(ln, self.condition(e.test), self.expr(e.body), self.expr(e.orelse))
        if isinstance(e, ast.Call):
            args = tuple(L.Starred(a.lineno, self.expr(a.value)) if isinstance(a, ast.Starred) else self.expr(a)
                         for a in e.args)
            plain = isinstance(e.func, ast.Attribute) and isinstance(e.func.value, ast.Name) and e.func.value.id in self.imported
            return L.Call(self.call_line(e), self.expr(e.func), args, tuple((k.arg, self.expr(k.value)) for k in e.keywords),
                          plain=plain, suspending=bool(getattr(e, "bella_suspending", False)))
        if isinstance(e, ast.Lambda):
            return self.lambda_(e)
        if isinstance(e, ast.Await):
            if self.units[-1].asynchronous:
                return L.Await(ln, self.expr(e.value), getattr(e, "bella_mode", "await"))
            return self.expr(_async_stop("await", ln, e.value))
        if isinstance(e, ast.Yield):
            return L.Yield(ln, self.expr(e.value) if e.value is not None else None)
        if isinstance(e, ast.YieldFrom):
            return L.YieldFrom(ln, self.expr(e.value))
        if isinstance(e, ast.Attribute):
            return L.GetAttr(_attribute_line(e), self.expr(e.value), e.attr)
        if isinstance(e, ast.Subscript):
            return L.GetItem(ln, self.expr(e.value), self.expr(e.slice))
        if isinstance(e, ast.Slice):
            parts = [self.expr(p) if p is not None else L.Const(ln, None) for p in (e.lower, e.upper, e.step)]
            return L.Call(ln, L.Intrinsic(ln, "slice"), tuple(parts))      # BUILD_SLICE, whatever `slice` names
        if isinstance(e, ast.Set) and hasattr(e, "bella_frozen_items"):
            return L.Call(ln, L.Intrinsic(ln, "frozenset"), (L.Const(ln, e.bella_frozen_items),))
        if isinstance(e, (ast.List, ast.Tuple, ast.Set)):
            items = tuple(L.Starred(x.lineno, self.expr(x.value)) if isinstance(x, ast.Starred) else self.expr(x)
                          for x in e.elts)
            if isinstance(e, ast.Set):
                return L.SetLit(ln, items, getattr(e, "bella_folded_prefix", False))
            return (L.ListLit if isinstance(e, ast.List) else L.TupleLit)(ln, items)
        if isinstance(e, ast.Dict):
            return L.DictLit(ln, tuple(self.expr(k) if k is not None else None for k in e.keys),
                             tuple(self.expr(v) for v in e.values))
        if isinstance(e, ast.NamedExpr):
            raise L.Unsupported("walrus outside a desugared comparison")
        raise L.Unsupported(f"expression {type(e).__name__} (line {ln})")


def _attribute_line(e: ast.Attribute) -> int:
    """update_start_location_to_match_attr (codegen.c): an attribute's load, store, delete and method look-up are at the line
    of the name after the dot when the expression ends on another line than it starts (RL-1161)."""
    end = e.end_lineno
    return end if end is not None and end != e.lineno else e.lineno


class _ToL1WithWalrus(_ToL1):
    """The chained-comparison desugaring introduces NamedExpr; lower it as a binding expression. Every expression's L1 node has
    the value of the ast node it is made from, so it takes that node's type (attach-types; phase 2's C1)."""

    def expr(self, e: ast.expr) -> L.Expr:
        if isinstance(e, ast.NamedExpr):
            assert isinstance(e.target, ast.Name)
            out: L.Expr = L.Call(e.lineno, L.Name(e.lineno, "__bind__"), (L.Const(e.lineno, e.target.id), self.expr(e.value)))
        else:
            out = super().expr(e)
        t = type_of(e)
        return out if t == OBJECT else dataclasses.replace(out, type=t)

    def target(self, t: ast.expr) -> L.Target:
        out = super().target(t)
        kind = type_of(t)
        return dataclasses.replace(out, type=kind) if kind != OBJECT and isinstance(out, L.NameTarget) else out


@register(PassSpec(
    name="to-l1", source=Level.L0, target=Level.L1,
    requires=frozenset({Fact.NO_CHAINED_COMPARE, Fact.NO_WITH, Fact.NO_TRY_STAR, Fact.NO_COMPREHENSIONS, Fact.NO_FSTRINGS, Fact.NO_DECORATORS,
                        Fact.CLASS_BODIES_EXPLICIT, Fact.PRIVATE_NAMES_MANGLED, Fact.NO_IMPORTS, Fact.SINGLE_TARGETS, Fact.NO_MATCH,
                        Fact.ANNOTATIONS_EXPLICIT, Fact.NO_TYPE_PARAMS, Fact.FUNCTION_ANNOTATIONS_EXPLICIT}),
    produces=frozenset({Fact.EXPLICIT_TRUTH}),
    obligations=(
        Obligation("semantics", "Preserve bindings and evaluation order through await, async generator yields and P-1 async refusals."),
        Obligation("wf", "output satisfies wf1 (pipeline.l1.wf)"),
        Obligation("semantics", "eval1(to_l1(t)) == CPython(t) on the conformance corpus and generated programs"),
        Obligation("terminates", "structural recursion over the ast"),
    ),
    discharge=Discharge.TESTED, status="tested",
    evidence=("pipeline/tests/test_async_generator.py", "pipeline/tests/test_await_token.py", "pipeline/tests/test_async_define.py", "pipeline/tests/test_frontend_eval1.py", "pipeline/tests/test_l1_pretty.py", "make slice", "make eval1-corpus", "make targets-eval1", "make compiled-corpus"),
))
def to_l1(tree: ast.Module) -> L.Module:
    return _ToL1WithWalrus().module(tree, getattr(tree, "bella_source", "<module>"))


FRONTEND_PASSES = ["attach-types", "fold-constants", "desugar-annotations", "desugar-type-params", "desugar-function-annotations", "desugar-class-body", "desugar-private-names", "desugar-imports", "desugar-several-targets", "desugar-match",
                   "desugar-chained-compare", "desugar-try-star", "desugar-with",
                   "desugar-listcomp", "desugar-fstring", "desugar-decorators", "to-l1"]


def _future_flags(features: frozenset[str]) -> int:
    flags = 0
    for name in features:
        flags |= getattr(__future__, name).compiler_flag
    return flags


def _parse(source: str | bytes, filename: str, mode: str, inherit_future: frozenset[str]) -> ast.AST:
    """ast.parse, with the caller's __future__ features where a staged text inherits them: barry_as_FLUFL is the
    tokenizer's, so `<>` parses only under it (review G16 #1)."""
    tree: ast.AST = compile(source, filename, mode, ast.PyCF_ONLY_AST | _future_flags(inherit_future), dont_inherit=True)
    return tree


def check_compile(tree: ast.Module | ast.Expression | ast.Interactive, filename: str, mode: str, inherit_future: frozenset[str]) -> CodeType:
    """Every compile-time error of CPython 3.15.2, from its own compiler: the symbol table's and
    the code generator's (a nonlocal without a binding, a parameter declared global, `import *`
    outside a module, a lazy import in a try, `yield` in a comprehension, a repeated attribute in
    a class pattern, ...), raised as the SyntaxError CPython raises (review 2026-11-02, G6 2.4.3,
    2.6.2, 2.7.2, 2.7.3). The host is the pinned interpreter (check_host_grammar), so "what does
    CPython reject?" is answered by asking it. The parsed tree is compiled, before any pass
    rewrites it; the code is read for _mark_deleted_super and mark_looking_breaks and dropped; the parser's
    warnings were already given by ast.parse, and the compiler's are not repeated here."""
    flags = _future_flags(inherit_future)
    with quiet_compile():
        code: CodeType = compile(tree, filename, mode, flags=flags, dont_inherit=True)
    _mark_deleted_super(tree, code)
    return code


def mark_frames(tree: ast.Module, rows: dict[str, dict[str, Any]]) -> None:
    """The bootstrap preludes' functions of CPython's import system (tools/bootstrap_frames.py; Question 43, C-8-22): each has
    a frame named for CPython's file (`bella_frame_file`), and every node in it CPython's line, so its frame's line is the one
    CPython's frame is at. A function the table does not have is the runtime's own: it keeps its lines and has no frame."""
    def visit(node: ast.AST, prefix: str, lines: dict[int, int] | None) -> None:
        for child in ast.iter_child_nodes(node):
            inner, inner_prefix = lines, prefix
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualname = prefix + child.name
                row = rows.get(qualname)
                inner = {int(a): int(b) for a, b in row["lines"]} if row is not None else None
                if row is not None:
                    child.bella_frame_file = str(row["file"])  # type: ignore[union-attr]
                inner_prefix = qualname + ".<locals>."
            elif isinstance(child, ast.ClassDef):
                inner_prefix = prefix + child.name + "."
            if inner is not None and isinstance(getattr(child, "lineno", None), int):
                start: int = child.lineno  # type: ignore[attr-defined]
                child.lineno = inner.get(start, start)  # type: ignore[attr-defined]
                end = getattr(child, "end_lineno", None)
                if isinstance(end, int):
                    child.end_lineno = inner.get(end, end)  # type: ignore[attr-defined]
            visit(child, inner_prefix, inner)
    visit(tree, "", None)


def mark_class_lines(tree: ast.Module, lines: dict[str, int]) -> None:
    """The bootstrap preludes' classes of CPython's import system (tools/bootstrap_frames.py; review F48, RL-1092): each is
    marked with the first line CPython's text gives it (`bella_cpython_firstlineno`), its `__firstlineno__`, where its
    class statement in the prelude stands elsewhere. A class the table does not have is the runtime's own and keeps its
    line. No node's position changes: the class body has no frame."""
    def visit(body: list[ast.stmt], prefix: str) -> None:
        for n in body:
            if isinstance(n, ast.ClassDef):
                if (prefix + n.name) in lines:
                    n.bella_cpython_firstlineno = lines[prefix + n.name]  # type: ignore[attr-defined]
                visit(n.body, prefix + n.name + ".")
            elif isinstance(n, (ast.If, ast.Try)):
                for field in ("body", "orelse", "finalbody"):
                    visit(getattr(n, field, []), prefix)
                for h in getattr(n, "handlers", []):
                    visit(h.body, prefix)
    visit(tree.body, "")


def mark_looking_breaks(tree: ast.Module, code: CodeType) -> None:
    """The `break` statements CPython 3.15.2 compiles to JUMP_BACKWARD, marked `bella_looks`: its eval loop looks
    there (_CHECK_PERIODIC), so a compiled program looks too. A break is a plain JUMP to its loop's exit
    (codegen_break), backward only when the block layout puts the exit first: code only an exception reaches (an
    except clause, a finally block's exception copy, what follows only them) is laid out after the rest
    (push_cold_blocks_to_end), so a break there jumps back to an exit that the rest reaches, unless the exit is small
    enough to be copied in place of the jump (inline_small_or_no_lineno_blocks: `return x`, falling off the end).
    Which breaks those are is the layout's business, so the frontend asks CPython, as for a folded set display
    (Python/flowgraph.c 1231-1262, 3446-3550). Such a jump starts in the code after the first handler and lands
    before it. The break it belongs to is the nearest instruction before it, or the jump itself, at the break's own
    position (the four numbers tell two breaks on a line apart), with no other jump or exit between: the jump keeps
    the break's position, except after an unwinding finally block or `with`, whose copy sits between them."""
    breaks: dict[tuple[int | None, int | None, int | None, int | None], ast.Break] = {}
    others: set[tuple[int | None, int | None, int | None, int | None]] = set()     # a continue's: not a break's jump
    for n in ast.walk(tree):
        if isinstance(n, ast.Break):
            breaks[(n.lineno, n.end_lineno, n.col_offset, n.end_col_offset)] = n
        elif isinstance(n, ast.Continue):
            others.add((n.lineno, n.end_lineno, n.col_offset, n.end_col_offset))
    if not breaks:
        return
    todo = [code]
    while todo:
        c = todo.pop()
        todo += [k for k in c.co_consts if isinstance(k, CodeType)]
        listing = dis.Bytecode(c)
        handlers: list[int] = [e.target for e in listing.exception_entries]  # type: ignore[attr-defined]  # dis has it, typeshed not
        if not handlers:
            continue
        cold = min(handlers)
        ins = list(listing)
        for i, jump in enumerate(ins):
            if jump.opname != "JUMP_BACKWARD" or jump.offset < cold or jump.argval >= cold:
                continue
            for k in range(i, -1, -1):
                p = ins[k].positions
                at = (p.lineno, p.end_lineno, p.col_offset, p.end_col_offset) if p is not None else (None,) * 4
                if at in breaks:
                    breaks[at].bella_looks = True  # type: ignore[attr-defined]
                    break
                if at in others or (k < i and ins[k].opname in _STRAIGHT_LINE_ENDS):
                    break


_STRAIGHT_LINE_ENDS = frozenset({"JUMP_FORWARD", "JUMP_BACKWARD", "JUMP_BACKWARD_NO_INTERRUPT", "RETURN_VALUE", "RAISE_VARARGS",
                                 "RERAISE"})


_GRAMMAR = tomllib.loads((Path(__file__).resolve().parents[2] / "bella.toml").read_text(encoding="utf-8"))["reference"]["grammar"]


def check_host_grammar() -> None:
    """L0 is the host interpreter's own ast, so the host's minor version *is* the accepted grammar.
    The three settings stay distinct -- host interpreter (pyproject), semantic reference
    (bella.toml [reference].python), accepted grammar ([reference].grammar) -- and this is the one
    place their coupling is enforced (review 2026-11-01, astra-low-02, gate step 1)."""
    grammar = str(_GRAMMAR)
    host = f"{sys.version_info.major}.{sys.version_info.minor}"
    if host != grammar:
        raise RuntimeError(f"the frontend parses with the host ast: host Python {host} != bella.toml grammar {grammar}")


_FUTURE_FEATURES = frozenset({"nested_scopes", "generators", "division", "absolute_import", "with_statement",
                              "print_function", "unicode_literals", "barry_as_FLUFL", "generator_stop", "annotations"})


def future_features(tree: ast.Module) -> frozenset[str]:
    """The __future__ features a module enables (Python/future.c): `from __future__ import` at its
    beginning (after a docstring); one anywhere else, or an unknown feature, is a SyntaxError."""
    features: set[str] = set()
    leading = True
    for i, s in enumerate(tree.body):
        if i == 0 and isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str):
            continue
        if isinstance(s, ast.ImportFrom) and s.module == "__future__" and s.level == 0:
            if not leading:
                raise SyntaxError(f"from __future__ imports must occur at the beginning of the file (line {s.lineno})")
            for a in s.names:
                if a.name == "braces":
                    raise SyntaxError(f"not a chance (line {s.lineno})")
                if a.name not in _FUTURE_FEATURES:
                    raise SyntaxError(f"future feature {a.name} is not defined (line {s.lineno})")
                features.add(a.name)
            continue
        leading = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "__future__" and node.level == 0 \
                and not any(node is s for s in tree.body):
            raise SyntaxError(f"from __future__ imports must occur at the beginning of the file (line {node.lineno})")
    return frozenset(features)


_REPLACED = Path(__file__).resolve().parents[2] / "runtime" / "replaced"
_STDLIB = Path(__import__("os").path.dirname(__import__("os").__file__)).resolve()


# the names a replaced body may call, and the intrinsics they are: the call sites of the program's frames, and the code, the globals
# and the clearing of the frame a traceback's entry stands for (runtime/src/call.cpp, i_call_sites and the three i_traceback_*;
# eval1's _call_sites and _traceback_*)
_REPLACED_INTRINSICS = {"__bella_call_sites__": "call_sites", "__bella_traceback_frame__": "traceback_frame",
                        "__bella_frame_code__": "frame_code", "__bella_stack__": "stack",
                        "__bella_traceback_globals__": "traceback_globals", "__bella_traceback_clear__": "traceback_clear",
                        "__bella_traceback_names__": "traceback_names",
                        "__bella_type_name__": "tp_name_of"}


def replace_functions(tree: ast.Module, filename: str) -> None:
    """manifest.toml [replaced]: a standard-library module whose adaptation replaces functions of CPython's text gets their
    bodies from runtime/replaced/<module>.py, where each def repeats the signature of the one of the same qualified name
    (a class there is only the path to its methods). CPython's docstring stays, and the new statements are at the line of
    the body's first, so a code object keeps CPython's names and lines; the names of _REPLACED_INTRINSICS there are intrinsics. A
    replacement that finds no such function, or another signature, is refused."""
    try:
        rel = Path(filename).resolve().relative_to(_STDLIB)
    except ValueError:
        return
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    source = _REPLACED / (".".join(parts) + ".py")
    if not parts or not source.exists():
        return
    wanted: dict[str, ast.FunctionDef] = {}
    tp_names: dict[str, str] = {}                # a class of the module's top level given the C type's tp_name (RL-1168)

    def collect(body: list[ast.stmt], prefix: str) -> None:
        for n in body:
            if isinstance(n, ast.FunctionDef):
                wanted[prefix + n.name] = n
            elif isinstance(n, ast.ClassDef):
                for s in n.body:
                    if (not prefix and isinstance(s, ast.Assign) and [getattr(t, "id", None) for t in s.targets] == ["__bella_tp_name__"]
                            and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str)):
                        tp_names[n.name] = s.value.value
                collect(n.body, prefix + n.name + ".")
    with quiet_compile():
        replacements = ast.parse(source.read_text(encoding="utf-8"), str(source))
    collect(replacements.body, "")
    done: set[str] = set()

    def walk(body: list[ast.stmt], prefix: str) -> None:
        for n in body:
            qual = prefix + getattr(n, "name", "")
            if isinstance(n, ast.FunctionDef) and qual in wanted:
                new = wanted[qual]
                if ast.dump(new.args) != ast.dump(n.args):
                    raise L.Unsupported(f"{source.name}: {qual} does not repeat CPython's signature")
                doc = n.body[:1] if ast.get_docstring(n) is not None else []
                first = n.body[len(doc)] if len(n.body) > len(doc) else n.body[0]
                stmts = [s for s in new.body if not (s is new.body[0] and ast.get_docstring(new) is not None)]
                for s in stmts:
                    for node in ast.walk(s):
                        if "lineno" in node._attributes:
                            ast.copy_location(node, first)
                        if isinstance(node, ast.Name) and node.id in _REPLACED_INTRINSICS:
                            node.id = _INTRINSIC + _REPLACED_INTRINSICS[node.id]
                n.body = doc + stmts
                done.add(qual)
            elif isinstance(n, ast.ClassDef):
                walk(n.body, qual + ".")
    walk(tree.body, "")
    if done != set(wanted):
        raise L.Unsupported(f"{source.name}: no function of CPython's for {sorted(set(wanted) - done)}")
    # the C module's tp_name, right after the class statement: its messages name the class as the C type's do; __name__ stays
    for i in reversed(range(len(tree.body))):
        n = tree.body[i]
        if isinstance(n, ast.ClassDef) and n.name in tp_names:
            call = ast.Expr(ast.Call(func=ast.Name(id=_INTRINSIC + "set_tp_name", ctx=ast.Load()),
                                     args=[ast.Name(id=n.name, ctx=ast.Load()), ast.Constant(tp_names.pop(n.name))], keywords=[]))
            tree.body.insert(i + 1, ast.fix_missing_locations(ast.copy_location(call, n)))
    if tp_names:
        raise L.Unsupported(f"{source.name}: no class of CPython's for {sorted(tp_names)}")


class _Interactive(ast.NodeVisitor):
    """codegen_stmt_expr in single mode displays each expression statement in module scope, even under an if."""

    def visit_Expr(self, node: ast.Expr) -> None:
        node.value = ast.fix_missing_locations(_copy_loc(_call("displayhook", node.value), node))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        pass

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        pass

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        pass


def lower(source: str | bytes, filename: str = "<module>", mode: str = "exec",
          inherit_future: frozenset[str] = frozenset(), tree: ast.Module | None = None,
          frames: dict[str, dict[str, Any]] | None = None, class_lines: dict[str, int] | None = None,
          typed: list[Typed] | None = None) -> L.Module:
    """Parse and lower a program to L1 through the registered passes in fact order. File input stays
    in bytes for CPython to tokenize with its own encoding rules. Mode "eval"
    lowers an expression (a staged eval text): the module's last statement is its value.
    `inherit_future` are the caller's __future__ features (a staged exec text compiled in the
    context of the function that runs it). `tree`: a module the build made rather than parsed, whose
    positions are another text's (the S-1 entry points of a module's annotations, pipeline/build.py);
    `source` is then unused and no function of it is replaced. `frames`: a bootstrap prelude's table of the import system's
    functions, which have CPython's frames (mark_frames); `class_lines`, its classes of CPython's import system and the first
    line CPython's text gives each (mark_class_lines). `typed`: the oracle's expressions of this text (pipeline/oracle.py), for a
    module of the program's own; attach-types puts them on the parsed ast."""
    check_host_grammar()
    if mode == "eval":
        expression = _parse(source, filename, "eval", inherit_future)
        assert isinstance(expression, ast.Expression)
        check_compile(expression, filename, mode, inherit_future)
        tree = ast.Module([ast.fix_missing_locations(ast.copy_location(ast.Expr(expression.body), expression.body))], [])
        tree.bella_eval = True  # type: ignore[attr-defined]
    elif mode == "single":
        interactive = _parse(source, filename, mode, inherit_future)
        assert isinstance(interactive, ast.Interactive)
        code = check_compile(interactive, filename, mode, inherit_future)
        tree = ast.Module(interactive.body, [])
        mark_looking_breaks(tree, code)
        _Interactive().visit(tree)
    elif tree is not None:
        mark_looking_breaks(tree, check_compile(tree, filename, mode, inherit_future))
    else:
        parsed = _parse(source, filename, "exec", inherit_future)
        assert isinstance(parsed, ast.Module)
        tree = parsed
        replace_functions(tree, filename)
        mark_looking_breaks(tree, check_compile(tree, filename, mode, inherit_future))
    check_finally(tree)
    check_builtins_binding(tree)
    if frames:
        mark_frames(tree, frames)
    if class_lines:
        mark_class_lines(tree, class_lines)
    tree.bella_source = filename  # type: ignore[attr-defined]
    tree.bella_typed = typed if mode == "exec" else None  # type: ignore[attr-defined]
    tree.bella_future = future_features(tree) | inherit_future  # type: ignore[attr-defined]
    tree.bella_imported = _imported_names(tree)  # type: ignore[attr-defined]  # before desugar-imports takes the statements
    global _counter
    _counter = itertools.count()                 # a unit's generated names are its own: not numbered on from whatever this process
    _TAKEN.clear()                               # lowered before it (a cold cache gave `_format8601` where a warm one gave `_format3`)
    _TAKEN.update(_identifiers(tree))
    _SYNTHETIC.clear()
    _WALRUS_GLOBALS.clear()
    declared = frozenset(declarations(tree.body)[0])     # `global` among the module's own statements (review F17 #3)
    module = manager.run(tree, manager.pipeline(FRONTEND_PASSES))
    assert isinstance(module, L.Module)
    return dataclasses.replace(module, synthetic=frozenset(_SYNTHETIC), future=tree.bella_future, mode=mode,  # type: ignore[attr-defined]
                               globals=declared | frozenset(_WALRUS_GLOBALS))
