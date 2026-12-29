"""D-67 (yielding lambdas), D-68 and D-71 (captured comprehension targets).

On CPython 3.15.2 disassembly and symtable show list, set and dict
comprehensions inlined in the evaluating code, including def, async def,
lambda, generator expression, class body and module. An async clause, await
or a walrus does not prevent inlining. A generator expression keeps its own
code. Class-visible annotation scopes also keep a separate comprehension
table. Class and module code do not exhibit the function's D-68/D-71 mix-up.

Defaults (including keyword-only ones) of def and lambda, decorators, bases
and the first iterable of *any* comprehension or generator belong to the
surrounding evaluation scope. Generic class bases use the type parameter
scope. Later iterables, targets, filters and results are inside.

An inlined comprehension has no table to match, and two lambdas or two
generators can have the same table name and line. In a copy for symtable
only, give each lambda a fresh parameter and each comprehension or generator
a fresh name as a final filter. The identifier occurs in exactly the table
we need, even when inlining moves it to the containing function. These names
do not affect the bindings of any original spelling. All sites and read
order come from the original tree. No tagged code is executed.
"""

import ast
import symtable
import unicodedata
import warnings
from collections.abc import Iterator, Sequence
from typing import Literal

from pipeline.l1.frontend import mangle

type Inlined = ast.ListComp | ast.SetComp | ast.DictComp
type Comprehension = Inlined | ast.GeneratorExp
type Tables = dict[ast.expr, symtable.SymbolTable]
type Reason = Literal["capture", "reader", "other"]

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_INLINED = (ast.ListComp, ast.SetComp, ast.DictComp)          # the comprehensions CPython runs inside the function (PEP 709)
_SCOPES = (*_FUNCTIONS, ast.ClassDef, ast.GeneratorExp)


def _own(node: ast.AST) -> Iterator[ast.AST]:
    """The nodes of a function's own scope: what is below it, the bodies of nested functions, classes and generator
    expressions left out (their heads are given, since they are made in this scope)."""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, _SCOPES):
            stack.extend(ast.iter_child_nodes(n))


def yielding_lambdas(tree: ast.Module) -> Iterator[ast.Lambda]:
    """D-67: a lambda whose own body has a `yield`."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Lambda) and (isinstance(node.body, (ast.Yield, ast.YieldFrom))
                                             or any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in _own(node.body))):
            yield node


class _SeparateScopes(ast.NodeTransformer):
    """Ask symtable for reference bindings by keeping each comprehension in its own scope.

    A generator expression has the same scope rules (including first iterable and
    walruses), and CPython never inlines it. Only names and scope edges matter.
    """

    def visit_ListComp(self, node: Inlined) -> ast.GeneratorExp:
        self.generic_visit(node)
        if isinstance(node, ast.DictComp):
            result: ast.expr = node.key if node.value is None else ast.Tuple(elts=[node.key, node.value])
        else:
            result = node.elt.value if isinstance(node.elt, ast.Starred) else node.elt
        return ast.GeneratorExp(elt=result, generators=node.generators)

    visit_SetComp = visit_DictComp = visit_ListComp

    def visit_Interpolation(self, node: ast.Interpolation) -> ast.Interpolation:
        # Otherwise unparse reuses the template's original expression text.
        node.str = None  # type: ignore[assignment]  # 3.15 accepts None, the stub requires str
        self.generic_visit(node)
        return node


def _tables(source: str, nodes: Sequence[ast.expr]) -> tuple[
    Tables, dict[ast.expr, str | None], Tables, set[symtable.SymbolTable]
]:
    """Match each site to its evaluating code in the inlined and separate tables."""
    prefix = "_bella_scope_"
    normalized = unicodedata.normalize("NFKC", source)
    while prefix in normalized:
        prefix += "_"
    # AST offsets count UTF-8 bytes. Apply insertions right to left on each line.
    lines = source.replace("\r\n", "\n").replace("\r", "\n").encode().split(b"\n")
    tags = {f"{prefix}{i}": node for i, node in enumerate(nodes)}
    edits = []
    for tag, node in tags.items():
        if isinstance(node, ast.Lambda):
            edits.append((node.lineno, node.col_offset + len("lambda"), f" {tag},"))
        else:
            assert node.end_lineno is not None and node.end_col_offset is not None
            edits.append((node.end_lineno, node.end_col_offset - 1, f" if {tag}"))
    for line, col, text in sorted(edits, reverse=True):
        row = lines[line - 1]
        lines[line - 1] = row[:col] + text.encode() + row[col:]

    tables: Tables = {}
    private: dict[ast.expr, str | None] = {}

    def index(table: symtable.SymbolTable, cls: str | None) -> None:
        if isinstance(table, symtable.Class):
            cls = table.get_name()
        for key in table.get_identifiers():
            if key in tags:
                tables[tags[key]] = table
                private[tags[key]] = cls
        for child in table.get_children():
            index(child, cls)

    reference: Tables = {}
    comprehensions: set[symtable.SymbolTable] = set()

    def separate(table: symtable.SymbolTable, owner: symtable.SymbolTable) -> None:
        # Step through the scopes removed by inlining to the same owner.
        for key in table.get_identifiers():
            node = tags.get(key)
            if isinstance(node, (*_INLINED, ast.GeneratorExp)):
                comprehensions.add(table)
                if isinstance(node, _INLINED):
                    reference[node] = owner
                    break
        else:
            owner = table
        for child in table.get_children():
            separate(child, owner)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)  # already reported on the original source
        tagged = b"\n".join(lines).decode()
        index(symtable.symtable(tagged, "<lint>", "exec"), None)
        if any(isinstance(node, _INLINED) and isinstance(table, symtable.Function)
               for node, table in tables.items()):
            separate_source = ast.unparse(_SeparateScopes().visit(ast.parse(tagged)))
            root = symtable.symtable(separate_source, "<lint>", "exec")
            separate(root, root)
    return tables, private, reference, comprehensions


def _targets(comp: Comprehension) -> Iterator[ast.Name]:
    for clause in comp.generators:
        for node in _stores(clause.target):
            if isinstance(node, ast.Name):
                yield node


def _stores(target: ast.expr) -> Iterator[ast.expr]:
    """Unpacking assigns left to right. A subscript or attribute can itself read a target."""
    if isinstance(target, (ast.List, ast.Tuple)):
        for part in target.elts:
            yield from _stores(part)
    elif isinstance(target, ast.Starred):
        yield from _stores(target.value)
    else:
        yield target


def _inside(comp: Comprehension) -> Iterator[ast.expr]:
    """Execution order, excluding the first iterable."""
    for k, clause in enumerate(comp.generators):
        if k:
            yield clause.iter
        yield from _stores(clause.target)
        yield from clause.ifs
    if isinstance(comp, ast.DictComp):
        yield comp.key
        if comp.value is not None:
            yield comp.value
    else:
        yield comp.elt


def _early_reads(comp: Inlined, name: str, tables: Tables, cls: str | None) -> Iterator[ast.Name]:
    """Include a deferred read only as a potential read before the binding."""
    def reads(node: ast.AST) -> Iterator[ast.Name]:
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load) and mangle(cls, node.id) == name:
                yield node
        elif isinstance(node, ast.Lambda):
            for default in (*node.args.defaults, *node.args.kw_defaults):
                if default is not None:
                    yield from reads(default)
            scope = tables[node]
            if name in scope.get_identifiers() and scope.lookup(name).is_free():
                yield from reads(node.body)
        elif isinstance(node, (*_INLINED, ast.GeneratorExp)):
            yield from reads(node.generators[0].iter)
            if not any(mangle(cls, t.id) == name for t in _targets(node)):
                for part in _inside(node):
                    yield from reads(part)
        else:
            for child in ast.iter_child_nodes(node):
                yield from reads(child)

    for part in _inside(comp):
        if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store) and mangle(cls, part.id) == name:
            break
        yield from reads(part)


def _uses(scope: symtable.SymbolTable, name: str, comprehensions: set[symtable.SymbolTable]) -> Iterator[Reason]:
    """Follow all reference uses of a free name. A declaration alone does nothing."""
    for child in scope.get_children():
        if name not in child.get_identifiers():
            continue
        symbol = child.lookup(name)
        if symbol.is_free():
            # Includes del and augmented assignment, both stores in symtable.
            if symbol.is_assigned() or symbol.is_imported():
                yield "other"
            elif symbol.is_referenced():
                yield "reader" if isinstance(child, symtable.Function) and child not in comprehensions else "other"
        elif not symbol.is_free_class():
            continue  # includes the comprehension's own target and all its captures
        yield from _uses(child, name, comprehensions)


def _saved_cell(comp: Inlined, owner: symtable.Function, name: str, tables: Tables) -> bool:
    """The original D-68. The free binding is correct but the restored cell isn't.

    DEF_COMP_CELL is shared across the function. Require a capture inside
    this particular comprehension by an immediate child of the inlined code.
    """
    if not owner.lookup(name).is_comp_cell():
        return False
    children = set(owner.get_children())
    for part in _inside(comp):
        for node in ast.walk(part):
            if isinstance(node, (ast.Lambda, ast.GeneratorExp)):
                child = tables[node]
                if isinstance(child, symtable.Function) and child in children and name in child.get_frees():
                    return True
    return False


def captured_targets(tree: ast.Module, source: str) -> Iterator[tuple[Inlined, str, Reason, list[ast.Name]]]:
    """One finding for each (comprehension, name), plus D-71's individual reads."""
    nodes = [n for n in ast.walk(tree) if isinstance(n, (*_INLINED, ast.Lambda, ast.GeneratorExp))]
    comps = [node for node in nodes if isinstance(node, _INLINED)]
    if not comps:
        return
    tables, private, reference, comprehensions = _tables(source, nodes)
    for comp in comps:
        owner = tables.get(comp)
        if not isinstance(owner, symtable.Function):
            continue
        cls = private[comp]
        lexical = reference[comp]
        names = {mangle(cls, t.id) for t in _targets(comp)}
        for name in sorted(names & owner.get_identifiers() & lexical.get_identifiers()):
            expected = lexical.lookup(name)
            if not expected.is_free():
                continue
            actual = owner.lookup(name)
            saved = actual.is_free() and _saved_cell(comp, owner, name, tables)
            reads = list(_early_reads(comp, name, tables, cls)) if saved else []
            if expected.is_referenced() or expected.is_nonlocal():
                if saved:
                    yield comp, name, "capture", reads
                continue

            # All free links crossing this boundary should reach an enclosing
            # variable. Inlining can terminate the whole chain here instead.
            # When a reading comprehension gets in first, the table is still
            # FREE. Warn on the shape in both orders.
            rebound = actual.is_local() and actual.is_comp_iter()
            reading_first = actual.is_free()
            if rebound or reading_first:
                uses = set(_uses(lexical, name, comprehensions))
                if uses:
                    yield comp, name, "other" if "other" in uses else "reader", reads
