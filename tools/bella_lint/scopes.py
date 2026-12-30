"""D-67 (yielding lambdas), D-68 and D-71 (captured comprehension targets).

On CPython 3.15.2 disassembly and symtable show list, set and dict
comprehensions inlined in the evaluating code, including def, async def,
lambda, generator expression, class body and module. An async clause, await
or a walrus does not prevent inlining. A generator expression keeps its own
code. Class-visible annotation scopes also keep a separate comprehension
table. A class body's inlined target can change the lookup in subsequent
class-visible annotation scopes, including reads of type parameters.
A captured target can also introduce a class cell seen by methods defined
on either side of the comprehension.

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
type Sites = dict[symtable.SymbolTable, Comprehension]
type Reason = Literal["capture", "reader", "other", "annotation", "class_reader", "class_write", "type_parameter"]
type ClassFinding = tuple[Inlined | ast.Name, str, Reason]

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


def _readbacks(tree: ast.Module) -> set[ast.Name]:
    """Reads following a store in the same straight-line block.

    Diagnose the redirected store itself. A subsequent read of the value
    just stored gives the same answer. Don't carry this fact into deferred
    scopes, across calls, or out of a conditional.
    """
    known: set[ast.Name] = set()

    def value(expr: ast.AST, written: set[str]) -> None:
        if isinstance(expr, _SCOPES) or not written:
            return
        if isinstance(expr, ast.Name) and isinstance(expr.ctx, ast.Load) and expr.id in written:
            known.add(expr)
        # A call may change the cell, but its arguments are read first.
        for child in ast.iter_child_nodes(expr):
            value(child, written)
        if isinstance(expr, (ast.Call, ast.Yield, ast.YieldFrom, ast.Await)):
            written.clear()

    for node in ast.walk(tree):
        for _, block in ast.iter_fields(node):
            if not isinstance(block, list) or not block or not isinstance(block[0], ast.stmt):
                continue
            written: set[str] = set()
            for stmt in block:
                if isinstance(stmt, (ast.Assign, ast.AugAssign, ast.Return, ast.Expr)):
                    if stmt.value is not None:
                        value(stmt.value, written)
                else:
                    written.clear()
                if isinstance(stmt, ast.Assign):
                    written.update(t.id for target in stmt.targets for t in _stores(target) if isinstance(t, ast.Name))
                elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
                    written.add(stmt.target.id)
    return known


def _read_sites(source: str, prefix: str, root: symtable.SymbolTable,
                wanted: dict[symtable.SymbolTable, dict[str, Reason]]) -> Iterator[ClassFinding]:
    """Locate individual reads in affected scopes, including same-line lambdas.

    In a separate copy give each load a unique spelling. Renaming a load
    preserves the scope tree, so match children in symbol analysis order.
    Use this copy for locations only. All bindings come from the other two.
    """
    tree = _SeparateScopes().visit(ast.parse(source))
    nodes = list(ast.walk(tree))
    has_nonlocal = any(isinstance(n, ast.Nonlocal) for n in nodes)
    readbacks = _readbacks(tree) if has_nonlocal else set()
    reads: dict[str, ast.Name] = {}
    writes: dict[str, ast.Name] = {}
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node not in readbacks:
            tag = f"{prefix}read_{len(reads)}"
            reads[tag] = ast.copy_location(ast.Name(id=node.id, ctx=node.ctx), node)
            node.id = tag
        elif has_nonlocal and isinstance(node, (ast.Assign, ast.AugAssign)):
            # Keep the original binding intact for nonlocal declarations.
            # Mark its table on the RHS. Augmented assignment reads first.
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            markers: list[ast.expr] = []
            for target in targets:
                for store in _stores(target):
                    if isinstance(store, ast.Name):
                        sites = reads if isinstance(node, ast.AugAssign) else writes
                        tag = f"{prefix}store_{len(reads) + len(writes)}"
                        sites[tag] = store
                        markers.append(ast.Name(id=tag, ctx=ast.Load()))
            if markers:
                node.value = ast.Tuple(elts=[*markers, node.value], ctx=ast.Load())

    def visit(scope: symtable.SymbolTable, marked: symtable.SymbolTable, cls: str | None,
              parameters: set[str] | None = None) -> Iterator[ClassFinding]:
        if isinstance(scope, symtable.Class):
            cls = scope.get_name()
            parameters = None
        elif scope.get_type() == symtable.SymbolTableType.TYPE_PARAMETERS:
            # Generic classes mangle only their own parameter names in
            # this scope and its bounds and defaults (_Py_MaybeMangle).
            if any(isinstance(c, symtable.Class) for c in scope.get_children()):
                cls = scope.get_name()
                parameters = {s.get_name() for s in scope.get_symbols() if s.is_type_parameter()}
        if scope in wanted:
            for tag in marked.get_identifiers():
                site = reads.get(tag) or writes.get(tag)
                if site is None:
                    continue
                name = mangle(cls, site.id)
                if parameters is not None and name not in parameters:
                    name = site.id
                if name in wanted[scope]:
                    reason = wanted[scope][name]
                    if tag in writes:
                        reason = "class_write"
                    yield site, name, reason
        for child, other in zip(scope.get_children(), marked.get_children(), strict=True):
            yield from visit(child, other, cls, parameters)

    yield from visit(root, symtable.symtable(ast.unparse(tree), "<lint>", "exec"), None)


def _tables(source: str, nodes: Sequence[ast.expr]) -> tuple[
    Tables, dict[ast.expr, str | None], Tables, Sites, list[ClassFinding]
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
    comprehensions: Sites = {}
    class_owners: dict[symtable.SymbolTable, symtable.Class] = {}
    findings: list[ClassFinding] = []
    wanted: dict[symtable.SymbolTable, dict[str, Reason]] = {}
    parents: list[symtable.SymbolTable] = []

    def separate(table: symtable.SymbolTable, owner: symtable.SymbolTable) -> None:
        # Step through the scopes removed by inlining to the same owner.
        for key in table.get_identifiers():
            node = tags.get(key)
            if isinstance(node, (*_INLINED, ast.GeneratorExp)):
                comprehensions[table] = node
                if isinstance(node, _INLINED):
                    reference[node] = owner
                    actual = tables.get(node)
                    if isinstance(actual, symtable.Class):
                        class_owners[owner] = actual
                    break
        else:
            owner = table
        parents.append(table)
        for child in table.get_children():
            separate(child, owner)
        parents.pop()
        if table in class_owners:
            for site, name, reason in _class_targets(class_owners[table], table, comprehensions, parents):
                if isinstance(site, symtable.SymbolTable):
                    wanted.setdefault(site, {})[name] = reason
                else:
                    findings.append((site, name, reason))

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)  # already reported on the original source
        tagged = b"\n".join(lines).decode()
        index(symtable.symtable(tagged, "<lint>", "exec"), None)
        if any(isinstance(node, _INLINED) and isinstance(table, (symtable.Function, symtable.Class))
               for node, table in tables.items()):
            separate_source = ast.unparse(_SeparateScopes().visit(ast.parse(tagged)))
            root = symtable.symtable(separate_source, "<lint>", "exec")
            separate(root, root)
            if wanted:
                findings.extend(_read_sites(source, prefix, root, wanted))
    return tables, private, reference, comprehensions, findings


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


def _uses(scope: symtable.SymbolTable, name: str, comprehensions: Sites) -> Iterator[Reason]:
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


def _annotations(scope: symtable.SymbolTable) -> Iterator[symtable.SymbolTable]:
    # Type parameter lists can contain bounds, defaults and further annotation
    # scopes. A method body or lambda cannot see the class namespace.
    for child in scope.get_children():
        if not isinstance(child, (symtable.Function, symtable.Class)):
            yield child
            yield from _annotations(child)


def _class_targets(owner: symtable.Class, lexical: symtable.SymbolTable, sites: Sites,
                   parents: Sequence[symtable.SymbolTable]) -> Iterator[tuple[Inlined | symtable.SymbolTable, str, Reason]]:
    """Compare corresponding class-visible tables in symbol analysis order.

    Inlining removes comprehension tables but leaves annotation tables in order.
    One table can cover several class fields, even on opposite sides of the
    comprehension. Its position, not the line of each read, decides lookup.
    """
    def inlined(scope: symtable.SymbolTable) -> Iterator[Inlined]:
        node = sites.get(scope)
        if isinstance(node, _INLINED):
            yield node
            for child in scope.get_children():
                yield from inlined(child)

    def from_function(name: str) -> bool:
        # The existing class-annotation warning is for function variables.
        for parent in reversed(parents):
            if isinstance(parent, symtable.Class):
                continue
            if name in parent.get_identifiers() and parent.lookup(name).is_local():
                return isinstance(parent, symtable.Function)
        return False

    def readers(scope: symtable.SymbolTable, name: str) -> Iterator[symtable.SymbolTable]:
        if name not in scope.get_identifiers():
            return
        symbol = scope.lookup(name)
        if symbol.is_free():
            # A class-visible annotation may have switched to global
            # lookup instead. The comprehension gets that diagnostic.
            if (symbol.is_referenced() or symbol.is_assigned()) and (scope, name) not in globals_after:
                yield scope
        elif not symbol.is_free_class():
            return
        for nested in scope.get_children():
            yield from readers(nested, name)

    # A class cell affects every method, even one defined before the
    # comprehension. is_comp_cell alone also holds when another use kept
    # the class binding local or free. Only CELL hides the enclosing cell.
    # The free binding in the separate scopes can be a type parameter.
    cells = [s.get_name() for s in owner.get_symbols()
             if s.is_cell() and s.is_comp_cell() and s.get_name() in lexical.get_identifiers()
             and lexical.lookup(s.get_name()).is_free()]
    actual = iter(_annotations(owner))
    globals_after: set[tuple[symtable.SymbolTable, str]] = set()
    pending: dict[str, list[Inlined]] = {}
    for child in lexical.get_children():
        if isinstance(sites.get(child), _INLINED):
            for comp in inlined(child):
                for name in {mangle(owner.get_name(), t.id) for t in _targets(comp)}:
                    pending.setdefault(name, []).append(comp)
            continue
        if isinstance(child, (symtable.Function, symtable.Class)):
            continue
        for expected in (child, *_annotations(child)):
            observed = next(actual)
            for name in sorted(pending.keys() & expected.get_identifiers()):
                symbol = expected.lookup(name)
                if not (symbol.is_referenced() and symbol.is_free() and observed.lookup(name).is_global()):
                    continue
                binding = child.lookup(name)
                if binding.is_type_parameter():
                    # For a generic class only bounds and defaults can
                    # pass this test. Bases see a local type parameter,
                    # and _annotations stops at the class body.
                    yield expected, name, "type_parameter"
                elif binding.is_free():
                    globals_after.add((expected, name))
                    if from_function(name):
                        for comp in pending[name]:
                            yield comp, name, "annotation"
                        pending[name].clear()

    for child in lexical.get_children():
        if isinstance(sites.get(child), _INLINED):
            continue
        for name in cells:
            for reader in readers(child, name):
                yield reader, name, "class_reader"


def captured_targets(tree: ast.Module, source: str) -> Iterator[tuple[Inlined | ast.Name, str, Reason, list[ast.Name]]]:
    """D-68 at a comprehension or an affected class read, plus D-71's individual reads."""
    nodes = [n for n in ast.walk(tree) if isinstance(n, (*_INLINED, ast.Lambda, ast.GeneratorExp))]
    comps = [node for node in nodes if isinstance(node, _INLINED)]
    if not comps:
        return
    tables, private, reference, comprehensions, findings = _tables(source, nodes)
    for site, name, reason in findings:
        yield site, name, reason, []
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
