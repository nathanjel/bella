"""Two checks that read scopes off the syntax tree alone: D-67 (a lambda that yields) and D-68 (a comprehension's target
that is a variable of an enclosing function and is captured inside the comprehension)."""

import ast
from collections.abc import Iterator

from pipeline.exclusions import _bindings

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


def _body(f: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> list[ast.AST]:
    return [f.body] if isinstance(f, ast.Lambda) else list(f.body)


def _parameters(f: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> set[str]:
    a = f.args
    return {x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs, *([a.vararg] if a.vararg else []), *([a.kwarg] if a.kwarg else [])]}


def _bound(f: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> set[str]:
    """What the function binds itself: its parameters and its body's bindings, a comprehension's targets not among them."""
    return _parameters(f) | {name for name, _ in _bindings(_body(f))}


def yielding_lambdas(tree: ast.Module) -> Iterator[ast.Lambda]:
    """D-67: a lambda whose own body has a `yield`."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Lambda) and (isinstance(node.body, (ast.Yield, ast.YieldFrom))
                                             or any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in _own(node.body))):
            yield node


def captured_targets(tree: ast.Module) -> Iterator[ast.expr]:
    """D-68: in a function inside a function, a list, set or dict comprehension of the function's own scope whose target
    is a name the function reads from an enclosing function (or declares nonlocal) and does not bind itself, where a
    function made inside the comprehension reads the target. A read in the comprehension's first iterable counts as the
    function's, which is where it is evaluated."""
    def visit(node: ast.AST, chain: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda]) -> Iterator[ast.expr]:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, _FUNCTIONS):
                if chain:
                    yield from check(child, chain)
                yield from visit(child, [*chain, child])
            else:
                yield from visit(child, chain)

    def check(f: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
              chain: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda]) -> Iterator[ast.expr]:
        scope = list(_own(f))
        comps = [n for n in scope if isinstance(n, _INLINED)]
        if not comps:
            return
        nonlocals = {name for n in scope if isinstance(n, ast.Nonlocal) for name in n.names}
        globals_ = {name for n in scope if isinstance(n, ast.Global) for name in n.names}
        mine = (_bound(f) - nonlocals) | globals_
        outer: set[str] = set().union(*(_bound(g) for g in chain))
        for comp in comps:
            targets = {n.id for g in comp.generators for n in ast.walk(g.target) if isinstance(n, ast.Name)}
            inside = {id(n) for n in ast.walk(comp)} - {id(n) for n in ast.walk(comp.generators[0].iter)}
            made = [n for n in ast.walk(comp) if isinstance(n, (*_FUNCTIONS, ast.GeneratorExp)) and id(n) in inside]
            for name in sorted(targets - mine):
                if name not in outer:
                    continue
                read = name in nonlocals or any(isinstance(n, ast.Name) and n.id == name and id(n) not in inside for n in ast.walk(f))
                if read and any(isinstance(x, ast.Name) and x.id == name for n in made for x in ast.walk(n)):
                    yield comp
                    break

    yield from visit(tree, [])
