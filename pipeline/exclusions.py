"""The build's report of the excluded constructs it sees in the program's text (spec section 4; Question 79, B, 2026-11-30).

A use of a construct the dialect excludes is said by a build that only builds, at the file and line of the use and with the
exclusion's id, as the compiler's SyntaxWarnings are (`pipeline/build.py`, `_say_compiler_warnings`); the program still
builds, and it stops with a message that names the construct where it runs it. E-06 alone (a module's own binding of
`__builtins__`) is refused at compile time (`pipeline/l1/frontend.py`, `_BuiltinsBinding`).

What the build sees is a name the runtime refuses by an exclusion's id wherever the program reads it or calls it, or a
function of the library's whose calls reach such a refusal (`dis.dis`, which reads a code object's bytecode; `codeop`'s
compiling functions, Question 80), reached in one of three ways the compiler resolves:
* an attribute read of a module bound by an import, `sys._getframe`, where every binding the module makes of the name
  (`sys`) is an import of that module and no scope around the read binds it;
* `from sys import _getframe` (and, for a class whose instances only are refused, a call of the name it binds);
* an import of a module the build does not compile because section 4 excludes it whole (`import pdb`), or of
  `tracemalloc`, which E-03 excludes and the manifest omits: its import raises ModuleNotFoundError (D-20), as the report says.
The module must be the standard library's: the program's own `inspect.py` is not. The tables below are the runtime's
stops (`ABSENT_BY_ENTRY` in runtime/src/call.cpp, `EXCLUDED_MODULES` in runtime/src/imports.cpp, and the functions whose
every call reaches one of them); pipeline/tests/test_exclusion_report.py holds the three equal and runs every row compiled.
The modules reported are the program's own and its packages', not the standard library's, as for the compiler's warnings.
"""
from __future__ import annotations

import ast
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

# (module, name) -> id: read or called, the runtime stops with the id (absent from the module, or a function whose every call
# reaches such a stop: inspect.currentframe and inspect.stack call sys._getframe, threading's *_all_threads sys's own, dis's
# functions read the bytecode of the code object they are given or find, codeop's compile the text, a class's in its call)
NAMES: dict[tuple[str, str], str] = {
    ("builtins", "__build_class__"): "E-01",
    ("sys", "__interactivehook__"): "E-01",
    ("sys", "_baserepl"): "E-01",
    ("sys", "_current_frames"): "E-02",
    ("sys", "_getframe"): "E-02",
    ("inspect", "currentframe"): "E-02",
    ("inspect", "stack"): "E-02",
    **{("sys", name): "E-03" for name in (
        "settrace", "setprofile", "gettrace", "getprofile", "call_tracing", "monitoring", "_settraceallthreads",
        "_setprofileallthreads", "addaudithook", "activate_stack_trampoline", "deactivate_stack_trampoline",
        "is_stack_trampoline_active", "is_remote_debug_enabled", "remote_exec")},
    ("threading", "settrace_all_threads"): "E-03",
    ("threading", "setprofile_all_threads"): "E-03",
    ("sys", "path_hooks"): "E-04",
    ("sys", "set_lazy_imports"): "E-04",
    ("sys", "set_lazy_imports_filter"): "E-04",
    ("importlib", "reload"): "E-04",
    **{("sys", name): "E-05" for name in (
        "getrefcount", "getallocatedblocks", "getunicodeinternedsize", "_is_immortal", "_is_interned", "_clear_type_cache",
        "_clear_internal_caches", "_debugmallocstats", "_dump_tracelets", "setswitchinterval")},
    **{("gc", name): "E-05" for name in ("get_objects", "get_referrers", "get_referents")},
    **{("dis", name): "E-02" for name in (
        "Bytecode", "code_info", "dis", "disassemble", "disco", "distb", "findlinestarts", "get_instructions", "show_code")},
    **{("codeop", name): "E-08" for name in ("Compile", "CommandCompiler", "compile_command")},
}
# (module, name) -> id: a built-in class the program may read (isinstance) but not call: an instance is refused
CALLS: dict[tuple[str, str], str] = {
    ("types", "CodeType"): "E-02",
    ("types", "FunctionType"): "E-07",
}
# module -> id: section 4 excludes it whole, and the build does not compile it (manifest.toml's [excluded], but for
# `ctypes.pythonapi`, a name and not a module, and the modules of NOT_INSTALLED)
MODULES: dict[str, str] = {
    **{name: "E-03" for name in ("bdb", "cProfile", "pdb", "profile", "profiling")},
    **{name: "E-08" for name in ("code", "doctest", "pydoc", "timeit")},
}
# module -> id: section 4 excludes it, and the manifest omits it for the library's optional import of it (_py_warnings'), so
# that an import of it raises ModuleNotFoundError, the module not installed (D-20), where the program does not stop
NOT_INSTALLED: dict[str, str] = {"tracemalloc": "E-03"}
# what each id excludes, in the report's words (section 4's rows)
TITLES = {
    "E-01": "the interpreter at run time",
    "E-02": "frame and bytecode introspection",
    "E-03": "interpreter instrumentation",
    "E-04": "import-system customisation",
    "E-05": "CPython's internals",
    "E-07": "a function made from a code object",
    "E-08": "source text compiled at run time",
}
BUILT_IN = frozenset({"builtins", "gc", "sys"})   # found before any file of the program's (BuiltinImporter)


@dataclass(frozen=True, order=True)
class Use:
    line: int
    col: int
    id: str
    what: str                                    # `sys._getframe`, `import pdb`, `a call of types.CodeType`
    stops: bool = True                           # False: an import of a module not installed (NOT_INSTALLED)

    def message(self) -> str:
        then = ("the program stops here by name if it runs it" if self.stops
                else "it is not installed, and the import raises ModuleNotFoundError here (D-20)")
        return f"{self.what}: {TITLES[self.id]}, which the dialect excludes (section 4); {then}"


# what a name of the module's is bound to, where every binding of it is the same import: ("import", module) or
# ("from", module, name)
Binding = tuple[str, ...]
OTHER: Binding = ("other",)


def _walrus_targets(node: ast.AST) -> set[str]:
    """The names a comprehension's walruses bind in the scope around it (not those inside a lambda there)."""
    found: set[str] = set()
    stack: list[ast.AST] = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name):
            found.add(n.target.id)
        if not isinstance(n, ast.Lambda):
            stack.extend(ast.iter_child_nodes(n))
    return found


def _bindings(nodes: list[ast.AST]) -> Iterator[tuple[str, Binding]]:
    """What the statements bind in their own scope, the bodies of nested scopes left out: (name, what binds it)."""
    stack = list(reversed(nodes))
    while stack:
        n = stack.pop()
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            yield n.id, OTHER
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield n.name, OTHER
            stack.extend(reversed([*n.decorator_list, *getattr(n, "bases", []), *(k.value for k in getattr(n, "keywords", []))]))
            if not isinstance(n, ast.ClassDef):
                stack.extend(d for d in [*n.args.defaults, *n.args.kw_defaults] if d is not None)
            continue
        elif isinstance(n, ast.Lambda):
            stack.extend(d for d in [*n.args.defaults, *n.args.kw_defaults] if d is not None)
            continue
        elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            yield from ((name, OTHER) for name in _walrus_targets(n))
            stack.append(n.generators[0].iter)   # evaluated in this scope
            continue
        elif isinstance(n, ast.Import):
            for a in n.names:
                yield (a.asname, ("import", a.name)) if a.asname else (a.name.partition(".")[0], ("import", a.name.partition(".")[0]))
            continue
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                if a.name == "*":
                    yield "*", OTHER
                else:
                    yield a.asname or a.name, ("from", n.module or "", a.name) if n.level == 0 and n.module else OTHER
            continue
        elif isinstance(n, ast.ExceptHandler) and n.name:
            yield n.name, OTHER
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            yield n.name, OTHER
        elif isinstance(n, ast.MatchMapping) and n.rest:
            yield n.rest, OTHER
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            yield from ((name, ("global",) if isinstance(n, ast.Global) else OTHER) for name in n.names)
            continue
        elif isinstance(n, ast.TypeAlias):
            yield from ((x.id, OTHER) for x in [n.name] if isinstance(x, ast.Name))
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(n))))


@dataclass
class _Scope:
    kind: str                                    # "function" (a lambda, a comprehension, type parameters too) or "class"
    bound: dict[str, Binding | None]             # each name the scope binds: the one import that binds it, or None


def _scope(kind: str, bindings: Iterable[tuple[str, Binding]], also: Iterable[str] = ()) -> _Scope:
    """A scope from what binds its names: a name every binding of which is the same import is that import's; `global x`
    leaves x to the module; `also` (parameters, a comprehension's targets) are bound otherwise."""
    whats: dict[str, set[Binding]] = {name: {OTHER} for name in also}
    declared: set[str] = set()
    for name, what in bindings:
        if what == ("global",):
            declared.add(name)
        else:
            whats.setdefault(name, set()).add(what)
    return _Scope(kind, {name: next(iter(w)) if len(w) == 1 and next(iter(w))[0] in ("import", "from") else None
                         for name, w in whats.items() if name not in declared})


class _Finder(ast.NodeVisitor):
    def __init__(self, tree: ast.Module, library: Callable[[str], bool], absent: Callable[[str], bool]) -> None:
        self.library = library                   # the module of this name the program imports is the standard library's
        self.absent = absent                     # no module of this name is compiled into the program
        self.stack: list[_Scope] = []
        self.found: list[Use] = []
        everything: dict[str, set[Binding]] = {}
        for name, what in _bindings(list(tree.body)):
            everything.setdefault(name, set()).add(what)
        for node in ast.walk(tree):              # a function's `global x` makes its bindings of x the module's
            if isinstance(node, ast.Global):
                for name in node.names:
                    everything.setdefault(name, set()).add(OTHER)
        self.star = "*" in everything            # a star import may bind any name
        self.module = {name: next(iter(w)) if len(w) == 1 and next(iter(w))[0] in ("import", "from") else None
                       for name, w in everything.items()}

    # ---- what a name read here is: the import that binds it in the nearest scope that binds it, the builtins' where none does
    def resolve(self, name: str) -> Binding | None:
        for i, scope in enumerate(reversed(self.stack)):
            if scope.kind == "class" and i > 0:
                continue                         # a class body's names are not seen from the scopes inside it
            if name in scope.bound:
                return scope.bound[name]
        if self.star:
            return None
        if name not in self.module:
            return ("builtin", name)
        return self.module[name]

    def say(self, node: ast.expr | ast.stmt, id_: str, what: str, stops: bool = True) -> None:
        self.found.append(Use(node.lineno, node.col_offset, id_, what, stops))

    # ---- scopes
    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, body: list[ast.AST]) -> None:
        a = node.args
        params = {x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg] if x is not None}
        self.stack.append(_scope("function", _bindings(body), params))
        for stmt in body:
            self.visit(stmt)
        self.stack.pop()

    def _type_params(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> bool:
        if not getattr(node, "type_params", None):
            return False
        self.stack.append(_scope("function", (), {p.name for p in node.type_params
                                                  if isinstance(p, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple))}))
        return True

    def _def(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for d in node.decorator_list:
            self.visit(d)
        a = node.args
        for default in [*a.defaults, *a.kw_defaults]:
            if default is not None:
                self.visit(default)
        typed = self._type_params(node)
        for x in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg]:
            if x is not None and x.annotation is not None:
                self.visit(x.annotation)
        if node.returns is not None:
            self.visit(node.returns)
        self._function(node, list(node.body))
        if typed:
            self.stack.pop()

    visit_FunctionDef = _def
    visit_AsyncFunctionDef = _def

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for d in [*node.args.defaults, *node.args.kw_defaults]:
            if d is not None:
                self.visit(d)
        self._function(node, [node.body])

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for d in node.decorator_list:
            self.visit(d)
        typed = self._type_params(node)
        for b in [*node.bases, *(k.value for k in node.keywords)]:
            self.visit(b)
        self.stack.append(_scope("class", _bindings(list(node.body))))
        for stmt in node.body:
            self.visit(stmt)
        self.stack.pop()
        if typed:
            self.stack.pop()

    def _comprehension(self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp) -> None:
        self.visit(node.generators[0].iter)      # evaluated in the scope around it
        targets = {n.id for g in node.generators for n in ast.walk(g.target) if isinstance(n, ast.Name)}
        self.stack.append(_scope("function", (), targets))
        for i, g in enumerate(node.generators):
            self.visit(g.target)
            if i:
                self.visit(g.iter)
            for cond in g.ifs:
                self.visit(cond)
        for part in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]):
            if part is not None:                 # `{**d for d in ds}` has no key (PEP 798)
                self.visit(part)
        self.stack.pop()

    visit_ListComp = _comprehension
    visit_SetComp = _comprehension
    visit_DictComp = _comprehension
    visit_GeneratorExp = _comprehension

    # ---- the uses
    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            top = a.name.partition(".")[0]
            if top in MODULES and self.absent(top):
                self.say(node, MODULES[top], f"import {a.name}")
            elif top in NOT_INSTALLED and self.absent(top):
                self.say(node, NOT_INSTALLED[top], f"import {a.name}", stops=False)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level or not node.module:
            return
        top = node.module.partition(".")[0]
        if top in MODULES and self.absent(top):
            self.say(node, MODULES[top], f"from {node.module} import ...")
            return
        if top in NOT_INSTALLED and self.absent(top):
            self.say(node, NOT_INSTALLED[top], f"from {node.module} import ...", stops=False)
            return
        if node.module in BUILT_IN or self.library(node.module):
            for a in node.names:
                if (node.module, a.name) in NAMES:
                    self.say(node, NAMES[node.module, a.name], f"{node.module}.{a.name}")

    def _named(self, node: ast.expr) -> tuple[str, str] | None:
        """The (module, name) an expression reads, where the compiler resolves it."""
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and isinstance(node.ctx, ast.Load):
            what = self.resolve(node.value.id)
            if what is not None and what[0] == "import":
                return what[1], node.attr
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            what = self.resolve(node.id)
            if what is not None and what[0] == "from":
                return what[1], what[2]
            if what is not None and what[0] == "builtin":
                return "builtins", node.id
        return None

    def _standard(self, module: str) -> bool:
        return module in BUILT_IN or self.library(module)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        named = self._named(node)
        if named is not None and named in NAMES and self._standard(named[0]):
            self.say(node, NAMES[named], ".".join(named))
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        named = self._named(node)
        if named is not None and named[0] == "builtins" and named in NAMES:   # a from-import's name is said at the import
            self.say(node, NAMES[named], ".".join(named))

    def visit_Call(self, node: ast.Call) -> None:
        named = self._named(node.func)
        if named is not None and named in CALLS and self._standard(named[0]):
            self.say(node, CALLS[named], f"a call of {'.'.join(named)}")
        self.generic_visit(node)


def excluded_uses(source: str, filename: str, library: Callable[[str], bool], absent: Callable[[str], bool]) -> list[Use]:
    """The uses of excluded constructs the build sees in one text of the program's, in the order of the text. `library(m)`:
    the module m the program imports is the standard library's; `absent(m)`: no module m is compiled into the program."""
    tree = ast.parse(source, filename)
    finder = _Finder(tree, library, absent)
    finder.visit(tree)
    return sorted(set(finder.found))
