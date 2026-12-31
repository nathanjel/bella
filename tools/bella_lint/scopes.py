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
    scopes, across operations that can call back, or out of a conditional.
    """
    known: set[ast.Name] = set()
    in_comp = False

    def store(target: ast.expr, written: set[str]) -> None:
        # Unpack before assigning each group left to right. A nested
        # unpack can iterate user code after an earlier name was stored.
        if isinstance(target, (ast.List, ast.Tuple)):
            written.clear()
            for part in target.elts:
                store(part, written)
        elif isinstance(target, ast.Starred):
            store(target.value, written)
        elif isinstance(target, ast.Name):
            written.add(target.id)
        else:
            written.clear()  # __setitem__ or __setattr__

    def result(expr: ast.expr) -> ast.expr:
        while isinstance(expr, ast.NamedExpr):
            expr = expr.value
        return expr

    containers = (ast.List, ast.Tuple, ast.Dict, ast.Set, *_INLINED)

    def truth(expr: ast.expr, written: set[str]) -> None:
        value(expr, written)
        # Earlier operands have already been truth tested. Comparisons
        # that could return a user value already invalidated the facts.
        expr = result(expr)
        while isinstance(expr, ast.BoolOp):
            expr = result(expr.values[-1])
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
            return
        if not isinstance(expr, (ast.Constant, ast.Compare, *containers, ast.GeneratorExp, ast.Lambda)):
            # A truth test can dispatch __bool__ or __len__.
            written.clear()

    def value(expr: ast.AST, written: set[str]) -> None:
        nonlocal in_comp
        if isinstance(expr, ast.Lambda):
            for default in (*expr.args.defaults, *expr.args.kw_defaults):
                if default is not None:
                    value(default, written)
            return
        if isinstance(expr, (*_INLINED, ast.GeneratorExp)):
            value(expr.generators[0].iter, written)
            if isinstance(expr, _INLINED) and written:
                # Advancing an arbitrary iterable can itself call back.
                if any(not isinstance(result(g.iter), (ast.Constant, *containers)) for g in expr.generators):
                    written.clear()
                    return
                # The body can invalidate an outer store. Its own stores
                # and reads belong to a separate, possibly repeated scope.
                outer = in_comp
                in_comp = True
                filters = {test for clause in expr.generators for test in clause.ifs}
                for part in _inside(expr):
                    if part in filters:
                        truth(part, written)
                    else:
                        value(part, written)
                in_comp = outer
            return
        if isinstance(expr, ast.NamedExpr):
            value(expr.value, written)
            if not in_comp:
                written.add(expr.target.id)
            return
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
            truth(expr.operand, written)
            return
        if isinstance(expr, ast.IfExp):
            truth(expr.test, written)
            alternate = written.copy()
            value(expr.body, written)
            value(expr.orelse, alternate)
            written.intersection_update(alternate)
            return
        if isinstance(expr, ast.BoolOp):
            truth(expr.values[0], written)
            branch = written.copy()
            for operand in expr.values[1:-1]:
                truth(operand, branch)
                written.intersection_update(branch)
            value(expr.values[-1], branch)
            written.intersection_update(branch)
            return
        if isinstance(expr, ast.Compare):
            # Compare after both operands, before the next operand in
            # a chain. Only the first comparison is unconditional.
            left = expr.left
            value(left, written)
            branch = written
            for op, right in zip(expr.ops, expr.comparators, strict=True):
                value(right, branch)
                if not isinstance(op, (ast.Is, ast.IsNot)) and not (
                    isinstance(result(left), ast.Constant) and isinstance(result(right), ast.Constant)
                ):
                    branch.clear()
                if branch is written:
                    branch = written.copy()
                else:
                    written.intersection_update(branch)
                left = right
            return
        if isinstance(expr, ast.Dict):
            for key, item in zip(expr.keys, expr.values, strict=True):
                if key is not None:
                    value(key, written)
                value(item, written)
            return
        if not in_comp and isinstance(expr, ast.Name) and isinstance(expr.ctx, ast.Load) and expr.id in written:
            known.add(expr)
        # A call may change the cell, but its arguments are read first.
        for child in ast.iter_child_nodes(expr):
            value(child, written)
        if isinstance(expr, (ast.Call, ast.Yield, ast.YieldFrom, ast.Await)):
            written.clear()
        if isinstance(expr, (ast.Attribute, ast.Subscript)) and isinstance(expr.ctx, ast.Store):
            written.clear()

    # ast.walk reaches a test in its containing block before either branch.
    entries: dict[ast.If | ast.While, set[str]] = {}
    for node in ast.walk(tree):
        for field, block in ast.iter_fields(node):
            if not isinstance(block, list) or not block or not isinstance(block[0], ast.stmt):
                continue
            written: set[str] = set()
            if isinstance(node, (ast.If, ast.While)):
                written.update(entries[node])
            elif isinstance(node, (ast.For, ast.AsyncFor)) and field == "body":
                # The target is assigned on entry to each iteration, but
                # there need not be an iteration before the else or exit.
                store(node.target, written)
            for stmt in block:
                if isinstance(stmt, (ast.Assign, ast.AugAssign, ast.Return, ast.Expr)):
                    if stmt.value is not None:
                        value(stmt.value, written)
                elif isinstance(stmt, (ast.If, ast.While)):
                    if isinstance(stmt, ast.While):
                        written.clear()  # a later iteration re-evaluates the test
                    truth(stmt.test, written)
                    entries[stmt] = written.copy()
                    written.clear()
                elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                    value(stmt.iter, written)
                    written.clear()
                else:
                    written.clear()
                if isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        store(target, written)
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
    tree = ast.parse(source)
    has_nonlocal = any(isinstance(n, ast.Nonlocal) for n in ast.walk(tree))
    # Keep eager bodies distinguishable until their effects have been
    # visited. The scope transformation reuses the original Name nodes.
    readbacks = _readbacks(tree) if has_nonlocal else set()
    _SeparateScopes().visit(tree)
    reads: dict[str, ast.Name] = {}
    writes: dict[str, ast.Name] = {}
    for node in list(ast.walk(tree)):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node not in readbacks:
            tag = f"{prefix}read_{len(reads)}"
            reads[tag] = ast.copy_location(ast.Name(id=node.id, ctx=node.ctx), node)
            node.id = tag
        elif has_nonlocal and isinstance(node, (ast.Assign, ast.AugAssign, ast.NamedExpr, ast.For, ast.AsyncFor)):
            # Keep the original binding intact for nonlocal declarations.
            # Mark its table on the RHS or iterable. Augmented assignment reads first.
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
                if isinstance(node, (ast.For, ast.AsyncFor)):
                    node.iter = ast.Tuple(elts=[*markers, node.iter], ctx=ast.Load())
                else:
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
    # Visit inner classes first. An annotation that now looks up a global
    # cannot also read an enclosing class's empty cell.
    globals_after: set[tuple[symtable.SymbolTable, str]] = set()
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
            owner_class = class_owners[table]
            has_doc = owner_class.get_lineno() in docstrings
            for site, name, reason in _class_targets(owner_class, table, comprehensions, parents, globals_after, has_doc):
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
            tree = ast.parse(tagged)
            # The tagged source retains the original class line numbers.
            docstrings = {n.lineno for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and ast.get_docstring(n) is not None}
            separate_source = ast.unparse(_SeparateScopes().visit(tree))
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
                   parents: Sequence[symtable.SymbolTable],
                   globals_after: set[tuple[symtable.SymbolTable, str]],
                   has_doc: bool) -> Iterator[tuple[Inlined | symtable.SymbolTable, str, Reason]]:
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

    def enclosing(name: str) -> symtable.Symbol | None:
        # A class namespace does not bind a free name. Its type parameters
        # live in a separate enclosing table, as do a generic function's.
        for parent in reversed(parents):
            if isinstance(parent, symtable.Class):
                continue
            if name in parent.get_identifiers() and parent.lookup(name).is_local():
                return parent.lookup(name)
        return None

    def readers(scope: symtable.SymbolTable, name: str) -> Iterator[symtable.SymbolTable]:
        if name not in scope.get_identifiers():
            return
        symbol = scope.lookup(name)
        if symbol.is_free():
            # A class-visible annotation may have switched to global lookup instead.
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
                globals_after.add((expected, name))
                # The declaration may introduce the parameter itself or
                # close over a parameter of an enclosing class or function.
                origin = enclosing(name) if binding.is_free() else binding
                if origin is not None and origin.is_type_parameter():
                    # Bella's class prologue binds both names. __module__
                    # survives in the class dict, while type creation removes
                    # __qualname__ and both lookups fall through to globals.
                    if name in {"__module__", "__qualname__"}:
                        continue
                    # type supplies None when the namespace lacks __doc__.
                    # Only a captured target redirects a real docstring to
                    # a cell on CPython, leaving Bella's dict entry different.
                    if name == "__doc__" and not (has_doc and owner.lookup(name).is_cell()):
                        continue
                    yield expected, name, "type_parameter"
                elif binding.is_free() and origin is not None:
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
