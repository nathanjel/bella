"""Syntax and binding checks. Qualified names use the compiler's lexical scopes."""

import ast
import builtins
import encodings
import encodings.aliases
import tomllib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from types import BuiltinFunctionType
from typing import Protocol

from pipeline.exclusions import _bindings, _Finder, _scope

from .rules import ROOT, SIZE_RULE
from .scopes import captured_targets, yielding_lambdas

_PHASE = tomllib.loads((ROOT / "manifest.toml").read_text())["phase1"]
_RUNTIME = set(_PHASE["mapped"] + _PHASE["core"])
_CODECS = {m.removeprefix("encodings.") for m in _PHASE["compiled"] if m.startswith("encodings.")}
_OMITTED = {p.stem for p in Path(encodings.__file__).parent.glob("*.py")} - _CODECS - {"__init__"}
_IMMUTABLE = {"builtins." + t for t in ("int", "float", "complex", "str", "bytes", "tuple", "frozenset")}
_SETS = {"builtins.set", "builtins.frozenset"}
_SET_FACTS = _SETS | {"small set", "constant display"}
_CONSUMERS = {"builtins." + name for name in ("any", "all", "set", "list", "tuple")}
_BOOT = {"importlib._bootstrap", "_frozen_importlib"}
_EXTERNAL = {"importlib._bootstrap_external", "_frozen_importlib_external", "importlib.machinery"}
_LOCKS = set("""
    _ModuleLock _ModuleLockManager _DummyModuleLock _BlockingOnManager _DeadlockError
    _ImportLockContext _get_module_lock _has_deadlocked _module_locks _blocking_on
    _WeakValueDictionary _List _thread _weakref _lock_unlock_module
""".split())
# D-34. Keep in step with the REFUSED and PART rows of test_import_text.
_STOPPED = set("""
    FileFinder._find_children _install _compile_bytecode _code_to_timestamp_pyc _code_to_hash_pyc
    SourceLoader.path_mtime SourceLoader.path_stats SourceLoader._cache_bytecode SourceLoader.get_source
    SourceLoader.source_to_code SourceLoader.get_code FileLoader.get_data FileLoader.get_resource_reader
    SourceFileLoader.path_stats SourceFileLoader._cache_bytecode SourceFileLoader.set_data
    SourcelessFileLoader.get_code ExtensionFileLoader.create_module ExtensionFileLoader.exec_module
    NamespaceLoader.get_code NamespaceLoader.get_resource_reader PathFinder._path_hooks
    PathFinder._path_importer_cache PathFinder._get_spec PathFinder.find_spec PathFinder.find_distributions
    FileFinder.find_spec FileFinder._fill_cache AppleFrameworkLoader.create_module
""".split())
_READS = {
    "sys.executable": "D-21",
    "sys.implementation.name": "D-16", "sys.implementation.cache_tag": "D-16",
    "builtins.__spec__.cached": "D-16", "builtins.__file__": "D-12", "builtins.__debug__": "D-09",
    **{f"hashlib.{n}": "D-20" for n in ("pbkdf2_hmac", "scrypt", "algorithms_available")},
    **{f"{m}.{n}": "D-33" for m in _BOOT for n in _LOCKS},
    "ctypes.py_object": "E-05", "ctypes.pythonapi": "E-05",
}
_CALLS = {
    "sys.getsizeof": SIZE_RULE,
    "builtins.id": "D-01", "builtins.breakpoint": "D-11",
    "sys.breakpointhook": "D-11", "sys.__breakpointhook__": "D-11",
    "platform.python_implementation": "D-16", "importlib.util.cache_from_source": "D-16",
    "sys.setrecursionlimit": "D-17", "shutil.get_archive_formats": "D-20", "shutil.get_unpack_formats": "D-20",
    **{f"{m}.{n}": "D-34" for m in _EXTERNAL for n in _STOPPED},
    **{f"{m}._exec": "D-34" for m in _BOOT},
}
_LIST_WRITES = {"append", "clear", "extend", "insert", "pop", "remove", "reverse", "sort",
                "__setitem__", "__delitem__", "__iadd__", "__imul__"}
_BYTECODE = {"co_code", "co_consts", "co_names", "co_lines", "co_positions", "co_lnotab",
             "co_stacksize", "co_exceptiontable", "replace"}


_MANAGER_PAIRS = ({"__enter__", "__exit__"}, {"__aenter__", "__aexit__"})
_MANAGER_NAMES = set.union(*_MANAGER_PAIRS)
_WRAPPERS = {"builtins.staticmethod", "builtins.classmethod"}


def _manager_members(cls: ast.ClassDef, qual: Callable[[ast.expr], str]) -> tuple[set[str], bool]:
    """Collect bindings in this class, including conditional definitions.
    Only the outermost decorator determines the installed descriptor.
    """
    methods: set[str] = set()
    descriptors: set[str] = set()
    external: set[str] = set()
    pending: list[ast.AST] = list(cls.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            external.update(node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in _MANAGER_NAMES:
                methods.add(node.name)
                if node.decorator_list and qual(node.decorator_list[0]) not in _WRAPPERS:
                    descriptors.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            if value is None:  # an annotation alone does not install a member
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and target.id in _MANAGER_NAMES:
                    methods.add(target.id)
                    if not (isinstance(value, (ast.Lambda, ast.Constant))
                            or isinstance(value, ast.Call) and qual(value.func) in _WRAPPERS):
                        descriptors.add(target.id)
                else:
                    pending.append(target)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in _MANAGER_NAMES:
            descriptors.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            descriptors.update(name for name, _ in _bindings([node]) if name in _MANAGER_NAMES)
        elif not isinstance(node, (ast.ClassDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            pending.extend(ast.iter_child_nodes(node))
    return (methods | descriptors) - external, bool(descriptors - external)


def string(node: ast.expr | None) -> str:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def integer(node: ast.expr | None) -> int | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = integer(node.operand)
        if value is not None:
            return -value if isinstance(node.op, ast.USub) else value
    return None


def argument(call: ast.Call, pos: int, name: str) -> ast.expr | None:
    if pos < len(call.args):
        return call.args[pos]
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def constant(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) or isinstance(node, ast.Tuple) and all(map(constant, node.elts))


def value_constant(node: ast.expr) -> bool:
    if isinstance(node, ast.Tuple):
        return all(map(value_constant, node.elts))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        node = node.operand
    return isinstance(node, ast.Constant) and (node.value is None or isinstance(node.value, (int, float)))


def main_guard(test: ast.expr) -> bool:
    return (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
            and any(isinstance(v, ast.Name) and v.id == "__name__" for v in (test.left, *test.comparators))
            and any(string(v) == "__main__" for v in (test.left, *test.comparators)))


def possible_staging_references(tree: ast.Module) -> set[str]:
    # A helper reachable even indirectly from a decorator may have staged its text.
    # Err on the side of missing calls here. Only the main guard is known to be skipped.
    names = set()
    pending: list[ast.AST] = [tree]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
        if isinstance(node, ast.If) and main_guard(node.test):
            pending.extend(node.orelse)
        else:
            pending.extend(ast.iter_child_nodes(node))
    return names


class _Emit(Protocol):
    def __call__(self, node: ast.AST, code: str, message: str = "", target: str = "") -> None: ...


class Checks(_Finder):
    """Reuse the finder for imports and shadowing. excluded_uses supplies its findings separately."""

    def __init__(self, tree: ast.Module, library: Callable[[str], bool],
                 emit: _Emit, lean: bool) -> None:
        super().__init__(tree, library, library)
        self.emit = emit
        self.lean = lean
        self.bindings = Counter(name for name, _ in _bindings(list(tree.body)))
        self.in_index = False
        self.broad = False
        self.handlers: list[ast.Call] = []
        self.generators: list[ast.Call] = []
        self.imports: set[str] = set()
        self.guarded = False
        self.unstaged = False
        self.referenced = possible_staging_references(tree)
        self.removed: set[str] = set()
        self.explicit: set[ast.ExceptHandler] = set()
        # A fact is local to the scope that binds a spelling. A new binding hides it.
        self.facts: dict[tuple[int, str], str] = {}
        self.managers: dict[tuple[int, str], set[str]] = {}
        self.metaclasses = {kw.value.id for c in ast.walk(tree) if isinstance(c, ast.ClassDef)
                            for kw in c.keywords if kw.arg == "metaclass" and isinstance(kw.value, ast.Name)}

    def run(self, tree: ast.Module, source: str) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    parts = a.name.split(".")
                    self.imports.update(".".join(parts[:i + 1]) for i in range(len(parts)))
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                self.imports.add(node.module)
                self.imports.update(f"{node.module}.{a.name}" for a in node.names)
        for found in yielding_lambdas(tree):
            self.emit(found, "D-67")
        for site, target, reason, reads in captured_targets(tree, source):
            if reason == "class_reader":
                self.emit(site, "D-68", "CPython reads an initially empty class cell here. A read before a write raises "
                          "NameError. A compiled program reads the enclosing binding.", target)
            elif reason == "class_write":
                self.emit(site, "D-68", "CPython redirects this nonlocal assignment to an initially empty class cell. "
                          "A compiled program writes to the enclosing variable.", target)
            elif reason == "type_parameter":
                self.emit(site, "D-68", "After the class comprehension both programs look in the class namespace first. "
                          "If the name is absent there, CPython searches the module and then builtins (raising NameError "
                          "if neither defines it), while a compiled program reads the type parameter.", target)
            elif reason == "annotation":
                self.emit(site, "D-68", "In later annotation scopes of this class CPython looks for this name in the "
                          "class and module. A compiled program reads the enclosing function's variable.", target)
            elif reason == "reader":
                self.emit(site, "D-68", "A function nested beside this comprehension reads the name from an enclosing "
                          "function: CPython raises NameError at that read; a compiled program reads the enclosing "
                          "function's variable.", target)
            elif reason == "other":
                self.emit(site, "D-68", "Another use of this name in the function (a comprehension, a generator "
                          "expression or a nested function's assignment) is, under CPython, a use of the function's "
                          "own variable: a read can raise UnboundLocalError or NameError and a nonlocal assignment "
                          "does not reach the enclosing function's variable; a compiled program reads and writes "
                          "the enclosing function's variable.", target)
            else:
                self.emit(site, "D-68", target=target)
            for read in reads:
                self.emit(read, "D-71")
        self.visit(tree)
        if self.handlers:
            for call in self.handlers if self.lean else self.generators:
                self.emit(call, "D-24" if self.lean else "D-25")

    def qual(self, node: ast.expr) -> str:
        """Return the resolved dotted spelling, or an empty string on ambiguity."""
        if isinstance(node, ast.Attribute):
            if base := self.qual(node.value):
                return f"{base}.{node.attr}"
        if isinstance(node, ast.Name) and (binding := self.resolve(node.id)):
            if binding[0] == "builtin":
                return "builtins." + node.id
            if self.library(binding[1]):
                return ".".join(binding[1:])
        return ""

    def binding_depth(self, name: str) -> int:
        for depth in range(len(self.stack), 0, -1):
            scope = self.stack[depth - 1]
            if scope.kind == "class" and depth != len(self.stack):
                continue
            if name in scope.bound:
                return depth
        return 0

    def fact(self, node: ast.expr) -> str:
        if not isinstance(node, ast.Name):
            return ""
        return self.facts.get((self.binding_depth(node.id), node.id), "")

    def annotation(self, node: ast.expr) -> str:
        if isinstance(node, ast.Subscript):
            node = node.value
        return self.qual(node)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, body: list[ast.AST]) -> None:
        outer = self.facts.copy()
        managers = self.managers.copy()
        previous = self.unstaged
        if not isinstance(node, ast.Lambda) and node.name not in self.referenced and not self.stack:
            self.unstaged = True
        args = node.args
        for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
            if a.annotation:
                self.facts[len(self.stack) + 1, a.arg] = self.annotation(a.annotation)
        previous_bindings, previous_index, previous_broad = self.bindings, self.in_index, self.broad
        self.bindings = Counter(name for name, _ in _bindings(body))
        self.bindings.update(a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs])
        self.in_index = not isinstance(node, ast.Lambda) and node.name == "__index__"
        self.broad = False
        super()._function(node, body)
        self.bindings, self.in_index, self.broad = previous_bindings, previous_index, previous_broad
        self.facts = outer
        self.managers = managers
        self.unstaged = previous

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if isinstance(node.target, ast.Name):
            fact = self.annotation(node.annotation)
            if node.value and self.is_set(node.value):
                fact = self.set_fact(node.target, node.value)
            self.facts[len(self.stack), node.target.id] = fact
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        self.generic_visit(node)
        for t in node.targets:
            if (self.broad and isinstance(t, (ast.List, ast.Tuple)) and len(t.elts) == 3
                    and isinstance(t.elts[1], ast.Name) and isinstance(node.value, ast.Call)
                    and self.qual(node.value.func) == "sys.exc_info"):
                self.facts[len(self.stack), t.elts[1].id] = "broad"
            if isinstance(t, ast.Attribute) and t.attr == "__abstractmethods__":
                value = node.value
                if isinstance(value, ast.Call) and self.qual(value.func) in _SETS and value.args:
                    value = value.args[0]
                if isinstance(value, (ast.Set, ast.Tuple, ast.List)) and any(not isinstance(e, ast.Starred) for e in value.elts):
                    self.emit(t, "D-47")
            if isinstance(t, ast.Name):
                key = len(self.stack), t.id
                if isinstance(node.value, ast.Call) and self.qual(node.value.func) == "types.ModuleType":
                    self.facts[key] = "types.ModuleType"
                elif self.default_repr(node.value):
                    self.facts[key] = "default repr"
                elif self.is_set(node.value):
                    self.facts[key] = self.set_fact(t, node.value)
                elif self.current_exception(node.value):
                    self.facts[key] = "broad"
                elif self.is_gc(node.value):
                    self.facts[key] = "gc"
                elif self.facts.get(key) in _SET_FACTS | {"broad", "gc", "default repr", "plain class", "exception", "lookup", "types.ModuleType"}:
                    del self.facts[key]

    def visit_Import(self, node: ast.Import) -> None:
        if any(a.name in {"ssl", "_ssl"} and self.library(a.name) for a in node.names):
            self.emit(node, "D-20")
        if any(a.name == "traceback" for a in node.names) and self.library("traceback"):
            self.emit(node, "D-06")
        if not self.stack and any(a.name in self.removed for a in node.names):
            self.emit(node, "E-04")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if not node.module or node.level or not self.library(node.module):
            return
        if node.module in {"ssl", "_ssl"}:
            self.emit(node, "D-20")
        if node.module == "traceback":
            self.emit(node, "D-06")
        for a in node.names:
            if a.name == "__file__":
                self.emit(a, "D-12")
            elif code := _READS.get(f"{node.module}.{a.name}"):
                self.emit(a, code)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            binding = self.resolve(node.id)
            if binding and binding[0] == "builtin" and (code := _READS.get(self.qual(node))):
                self.emit(node, code)
        elif not self.stack and isinstance(node.ctx, ast.Store) and node.id in {"__class__", "__dict__"}:
            self.emit(node, "D-38")

    def visit_Attribute(self, node: ast.Attribute) -> None:
        base = self.qual(node.value)
        if isinstance(node.ctx, ast.Load):
            if code := _READS.get(self.qual(node)):
                self.emit(node, code)
            if node.attr in {"__code__", "__globals__"} and any(
                base.startswith(m + ".") for m in _BOOT | _EXTERNAL | {"importlib.util"}
            ):
                self.emit(node, "D-34")
            if (node.attr in _BYTECODE and isinstance(node.value, ast.Attribute)
                    and node.value.attr == "__code__"):
                self.emit(node, "E-02")
            if base in self.imports and node.attr == "__file__":
                self.emit(node, "D-12")
            if node.attr == "cached" and base.endswith(".__spec__") and base != "builtins.__spec__":
                self.emit(node, "D-16")
        else:
            self.write(node, base, node.attr, namespace=False)
        self.generic_visit(node)

    def write(self, node: ast.AST, module: str, name: str, *, namespace: bool) -> None:
        if self.in_index and name in {"__getitem__", "__setitem__", "__delitem__"}:
            self.emit(node, "D-59")
        if module == "builtins" and name == "__import__":
            self.emit(node, "D-35")
        if module == "sys" and name in {"path", "meta_path"}:
            self.emit(node, "D-18" if name == "path" else "E-04")
        if module in {"<globals>", "<module>"} or module in self.imports:
            if namespace and name in {"__class__", "__dict__"}:
                self.emit(node, "D-38")
            if name == "__builtins__":
                self.emit(node, "E-06")
        if not namespace and module.startswith("builtins.") and isinstance(getattr(builtins, module[9:], None), type):
            self.emit(node, "E-06")

    def module_name(self, node: ast.expr) -> str:
        return "<module>" if self.fact(node) == "types.ModuleType" else self.qual(node)

    def namespace(self, node: ast.expr) -> str:
        if isinstance(node, ast.Call):
            func = self.qual(node.func)
            if func == "builtins.globals" or (func in {"builtins.vars", "builtins.locals"} and not node.args and not self.stack):
                return "<globals>"
            if func == "builtins.vars" and node.args:
                return self.module_name(node.args[0])
        if isinstance(node, ast.Attribute) and node.attr == "__dict__":
            return self.module_name(node.value)
        return ""

    def module_read(self, node: ast.AST, key: ast.expr) -> None:
        # These entries are present in both starts. Importing os also installs os.path.
        name = string(key)
        if name in {"sys", "builtins", "__main__", "_frozen_importlib", "_frozen_importlib_external"}:
            return
        if name == "os.path" and "os" in self.imports:
            return
        if name and name not in self.imports:
            self.emit(node, "D-30")

    def visit_Subscript(self, node: ast.Subscript) -> None:
        base = self.qual(node.value)
        if isinstance(node.ctx, ast.Load):
            if base == "sys.modules":
                self.module_read(node, node.slice)
            if (integer(node.slice) == 0 and isinstance(node.value, ast.Attribute)
                    and node.value.attr == "args" and self.fact(node.value.value) in {"exception", "broad"}):
                self.emit(node, "D-08")
        elif base == "sys.modules" and not self.stack:
            name = string(node.slice)
            if isinstance(node.ctx, ast.Del) and name in _RUNTIME and name in self.imports and self.library(name):
                self.removed.add(name)
            else:
                self.removed.discard(name)
        elif base in {"sys.path", "sys.meta_path"}:
            self.emit(node, "D-18" if base == "sys.path" else "E-04")
        elif namespace := self.namespace(node.value):
            self.write(node, namespace, string(node.slice), namespace=True)
        self.generic_visit(node)

    def immutable(self, value: ast.expr) -> bool:
        if isinstance(value, ast.Constant):
            return type(value.value) in (str, bytes, int, float, complex)
        return constant(value) or self.fact(value) in _IMMUTABLE

    def visit_Compare(self, node: ast.Compare) -> None:
        left = node.left
        for op, right in zip(node.ops, node.comparators, strict=True):
            singleton = any(isinstance(x, ast.Constant) and (x.value is None or x.value is ... or type(x.value) is bool)
                            for x in (left, right))
            if isinstance(op, (ast.Is, ast.IsNot)) and not singleton and (self.immutable(left) or self.immutable(right)):
                self.emit(node, "D-03")
            if isinstance(op, (ast.In, ast.NotIn)) and self.qual(right) == "sys.modules":
                self.module_read(node, left)
            left = right
        self.generic_visit(node)

    def nan(self, node: ast.expr) -> bool:
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            node = node.operand
        return self.qual(node) == "math.nan" or (
            isinstance(node, ast.Call) and self.qual(node.func) == "builtins.float" and len(node.args) == 1
            and string(node.args[0]).strip().lower() in {"nan", "+nan", "-nan"}
        )

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)) and (
            self.nan(node.left) and self.nan(node.right)
        ):
            self.emit(node, "D-57")
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try) -> None:
        # An explicit constructor's payload is the program's, including inside a with statement.
        body = node.body
        while len(body) == 1 and isinstance(body[0], (ast.With, ast.AsyncWith)):
            body = body[0].body
        if len(body) == 1 and isinstance(body[0], ast.Raise) and isinstance(body[0].exc, ast.Call):
            raised = self.qual(body[0].exc.func)
            for h in node.handlers:
                if raised and (not h.type or self.qual(h.type) in {raised, "builtins.Exception", "builtins.BaseException"}):
                    self.explicit.add(h)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        outer = self.facts.copy()
        previous = self.broad
        self.broad = node.type is None and node not in self.explicit
        if node.type:
            types = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
            for t in types:
                name = self.qual(t)
                if name == "builtins.RecursionError":
                    self.emit(node, "D-17")
                if name in {"builtins.Exception", "builtins.BaseException"} and node not in self.explicit:
                    self.broad = True
                if node.name and name.startswith("builtins.") and node not in self.explicit:
                    cls = getattr(builtins, name[9:], None)
                    if isinstance(cls, type) and issubclass(cls, BaseException) and not issubclass(
                        cls, (KeyError, StopIteration, OSError, UnicodeError, SystemExit, Warning)
                    ):
                        self.facts[len(self.stack), node.name] = "exception" if cls is not LookupError else "lookup"
            if self.broad and node.name:
                self.facts[len(self.stack), node.name] = "broad"
        self.generic_visit(node)
        self.broad = previous
        self.facts = outer

    def current_exception(self, node: ast.expr) -> bool:
        if not self.broad:
            return False
        if isinstance(node, ast.Subscript) and integer(node.slice) == 1 and isinstance(node.value, ast.Call):
            return self.qual(node.value.func) == "sys.exc_info"
        return isinstance(node, ast.Call) and self.qual(node.func) == "sys.exception"

    def broad_exception(self, node: ast.expr) -> bool:
        return self.fact(node) == "broad" or self.current_exception(node)

    def visit_If(self, node: ast.If) -> None:
        test = node.test
        if main_guard(test):
            self.visit(test)
            old, self.guarded = self.guarded, True
            for st in node.body:
                self.visit(st)
            self.guarded = old
            for st in node.orelse:
                self.visit(st)
        else:
            self.generic_visit(node)

    def runtime(self) -> bool:
        return self.guarded or any(scope.kind == "function" for scope in self.stack)

    def manager(self, node: ast.ClassDef) -> None:
        scope = _scope("class", _bindings(list(node.body)))
        methods: set[str] = set()
        descriptor = False
        if _MANAGER_NAMES.intersection(scope.bound):
            self.stack.append(scope)
            methods, descriptor = _manager_members(node, self.qual)
            self.stack.pop()
            if descriptor:
                self.emit(node, "D-78")

        # An unknown ancestor may supply the other half. Remember even an
        # empty class so a later subclass can be checked for a missing mate.
        members = methods.copy()
        for base in node.bases:
            if self.qual(base) == "builtins.object":
                continue
            if not isinstance(base, ast.Name):
                return
            known = self.managers.get((self.binding_depth(base.id), base.id))
            if known is None:
                return
            members.update(known)
        if not descriptor and any(pair & methods and not pair <= members for pair in _MANAGER_PAIRS):
            self.emit(node, "D-78")
        if self.bindings[node.name] == 1:
            self.managers[len(self.stack), node.name] = members

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        meta = node.name in self.metaclasses or any(self.qual(b) in {"builtins.type", "abc.ABCMeta"} for b in node.bases)
        if self.runtime():
            for d in node.decorator_list:
                if self.qual(d.func if isinstance(d, ast.Call) else d) == "dataclasses.dataclass":
                    self.emit(d, "E-01")
        methods = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for method in methods:
            if meta and method.name == "mro":
                self.emit(method, "D-49")
            if method.name == "__del__" and any(
                isinstance(a, ast.Assign) and isinstance(a.value, ast.Name) and a.value.id == "self"
                and any(isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self"
                        for t in a.targets)
                for m in methods for a in m.body
            ):
                self.emit(method, "D-04")
        outer = self.facts.copy()
        self.manager(node)
        managers = self.managers.copy()
        bindings = self.bindings
        self.bindings = Counter(name for name, _ in _bindings(list(node.body)))
        super().visit_ClassDef(node)
        self.bindings = bindings
        self.managers = managers
        self.facts = outer
        if not (node.bases or node.decorator_list or node.keywords) and not any(
            name in {"__repr__", "__new__"} for name, _ in _bindings(list(node.body))
        ):
            self.facts[len(self.stack), node.name] = "plain class"

    def default_repr(self, node: ast.expr) -> bool:
        return self.fact(node) == "default repr" or isinstance(node, ast.Call) and (
            self.qual(node.func) == "builtins.object" or self.fact(node.func) == "plain class"
        )

    def is_set(self, node: ast.expr) -> bool:
        return (isinstance(node, (ast.Set, ast.SetComp)) or self.fact(node) in _SET_FACTS
                or isinstance(node, ast.Call) and self.qual(node.func) in _SETS)

    def constant_display(self, node: ast.expr) -> bool:
        """D-64: a set display of three or more constants, which CPython builds from a constant of the module's code."""
        def constant(e: ast.expr) -> bool:
            if isinstance(e, ast.UnaryOp) and isinstance(e.op, (ast.USub, ast.UAdd)):
                e = e.operand
            return isinstance(e, ast.Constant) or isinstance(e, ast.Tuple) and all(constant(x) for x in e.elts)
        return self.fact(node) == "constant display" or (
            isinstance(node, ast.Set) and len(node.elts) >= 3 and all(constant(e) for e in node.elts)
        )

    def small_set(self, node: ast.expr) -> bool:
        if self.fact(node) == "small set":
            return True
        if isinstance(node, ast.Set):
            return (len(node.elts) == 1 and not isinstance(node.elts[0], ast.Starred)
                    or len(node.elts) == 2 and all(map(value_constant, node.elts)))
        if isinstance(node, ast.Call) and self.qual(node.func) in _SETS:
            if not node.args:
                return True
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, (str, bytes)):
                return len(set(arg.value)) <= 1
            if isinstance(arg, (ast.List, ast.Tuple, ast.Set)):
                return not arg.elts or len(arg.elts) == 1 and not isinstance(arg.elts[0], ast.Starred)
            if isinstance(arg, ast.Dict):
                return not arg.keys or len(arg.keys) == 1 and arg.keys[0] is not None
        return False

    def set_fact(self, target: ast.Name, value: ast.expr) -> str:
        if self.bindings[target.id] == 1 and (not self.stack or self.stack[-1].kind == "function"):
            if isinstance(value, ast.Set) and self.constant_display(value):
                return "constant display"
            if self.small_set(value):
                return "small set"
        return "builtins.set"

    def is_gc(self, node: ast.expr) -> bool:
        return (self.qual(node) == "gc.garbage" or self.fact(node) == "gc"
                or isinstance(node, ast.Call) and self.qual(node.func) in {"gc.collect", "gc.get_stats", "gc.get_count"})

    def output(self, node: ast.expr) -> None:
        if self.small_set(node):
            return
        if isinstance(node, ast.Attribute) and node.attr == "args" and self.broad_exception(node.value):
            self.emit(node, "D-08")
        elif self.is_gc(node):
            self.emit(node, "D-04")
        elif self.constant_display(node) or self.fact(node) == "display item":
            self.emit(node, "D-64")
        elif self.is_set(node) or self.fact(node) == "set item":
            self.emit(node, "D-05")
        elif isinstance(node, ast.Call):
            func = self.qual(node.func)
            if func in {"builtins.str", "builtins.repr"} and node.args and self.broad_exception(node.args[0]):
                self.emit(node, "D-08")
            elif func == "builtins.object.__repr__" or (func == "builtins.repr" and node.args and self.default_repr(node.args[0])):
                self.emit(node, "D-02")
            elif func in {"builtins.list", "builtins.tuple", "builtins.str", "builtins.repr", "builtins.iter"}:
                for arg in node.args:
                    self.output(arg)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)) and self.broad:
            self.output(node.left)
            self.output(node.right)
        elif isinstance(node, ast.Subscript):
            self.output(node.value)
        elif isinstance(node, (ast.ListComp, ast.GeneratorExp)):
            for gen in node.generators:
                self.output(gen.iter)
            self.output(node.elt)
        elif isinstance(node, (ast.Tuple, ast.List, ast.JoinedStr, ast.FormattedValue, ast.Starred)):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.expr):
                    self.output(child)

    def visit_For(self, node: ast.For) -> None:
        if isinstance(node.target, ast.Name) and self.is_set(node.iter) and not self.small_set(node.iter):
            outer = self.facts.copy()
            self.facts[len(self.stack), node.target.id] = "display item" if self.constant_display(node.iter) else "set item"
            self.generic_visit(node)
            self.facts = outer
        else:
            self.generic_visit(node)

    def encoding(self, node: ast.Call, func: str) -> None:
        # Match literal names against the manifest, without loading an arbitrary codec.
        pos: int | None = None
        locale = False
        if func in {"builtins.open", "io.open", "_io.open"}:
            pos, locale = 3, True
        elif func in {"io.TextIOWrapper", "_io.TextIOWrapper"}:
            pos, locale = 1, True
        elif func in {"codecs.open"}:
            pos = 2
        elif func in {"codecs.lookup", "codecs.getencoder", "codecs.getdecoder", "codecs.getreader", "codecs.getwriter",
                      "codecs.getincrementaldecoder", "codecs.getincrementalencoder"}:
            pos = 0
        elif func in {"codecs.encode", "codecs.decode", "codecs.iterencode", "codecs.iterdecode",
                      "builtins.str", "builtins.bytes", "builtins.bytearray"}:
            pos = 1
        elif isinstance(node.func, ast.Attribute) and node.func.attr in {"encode", "decode"}:
            pos = 0
        if pos is None:
            return
        value = string(argument(node, pos, "encoding"))
        if value == "locale" and locale:
            self.emit(node, "D-15")
        elif value and value.isascii():
            key = encodings.normalize_encoding(value).lower()
            module = encodings.aliases.aliases.get(key, key)
            if module in _OMITTED:
                self.emit(node, "D-20")

    def visit_Call(self, node: ast.Call) -> None:
        func = self.qual(node.func)
        if code := _CALLS.get(func):
            self.emit(node, code)
        if func in {"builtins.eval", "builtins.exec", "builtins.compile"} and (self.guarded or self.unstaged):
            self.emit(node, "E-01")
        if func == "dataclasses.make_dataclass" and self.runtime():
            self.emit(node, "E-01")
        if (func in {"importlib.import_module", "builtins.__import__"} and not self.stack
                and node.args and string(node.args[0]) in self.removed):
            self.emit(node, "E-04")
        if (func in {"importlib.import_module", "builtins.__import__"} and node.args
                and string(node.args[0]) in {"ssl", "_ssl"} and self.library(str(string(node.args[0])))):
            self.emit(node, "D-20")   # the import statement's rule, for a name given as a literal
        if func == "builtins.print" or func in {"sys.stdout.write", "sys.stderr.write"}:
            for arg in node.args:
                self.output(arg)
        if func == "builtins.str" and node.args and self.fact(node.args[0]) in {"exception", "lookup", "broad"}:
            self.emit(node, "D-08")
        if func in {"signal.signal", "_signal.signal"} and len(node.args) >= 2:
            handler = node.args[1]
            if (self.qual(handler) not in {"signal.SIG_IGN", "signal.SIG_DFL", "_signal.SIG_IGN", "_signal.SIG_DFL"}
                    and not isinstance(handler, ast.Constant)):
                self.handlers.append(node)
        if (func in _CONSUMERS
                and len(node.args) == 1 and isinstance(node.args[0], ast.GeneratorExp) and not node.keywords):
            self.generators.append(node)
        if func == "sys.modules.get" and node.args:
            self.module_read(node, node.args[0])
        if func in {"marshal.dump", "marshal.dumps"}:
            version = integer(argument(node, 2 if func == "marshal.dump" else 1, "version"))
            if version is None or version > 2:
                self.emit(node, "D-31")
        if func in {"weakref.ref", "weakref.proxy", "_weakref.ref", "_weakref.proxy"} and node.args:
            target = node.args[0]
            name = self.qual(target)
            owner, _, member = name.rpartition(".")
            runtime_member = (isinstance(getattr(builtins, member, None), BuiltinFunctionType)
                              if owner == "builtins" else owner in _RUNTIME)
            if (name in _RUNTIME or runtime_member
                    or isinstance(target, ast.Attribute) and target.attr == "__code__"):
                self.emit(node, "D-19")
        if func in {"builtins.getattr", "builtins.hasattr"} and len(node.args) >= 2:
            if code := _READS.get(f"{self.qual(node.args[0])}.{string(node.args[1])}"):
                self.emit(node, code)
        if func in {"builtins.setattr", "builtins.delattr"} and len(node.args) >= 2:
            self.write(node, self.qual(node.args[0]), string(node.args[1]), namespace=False)
        if isinstance(node.func, ast.Attribute):
            receiver, method = node.func.value, node.func.attr
            if method == "__sizeof__":
                self.emit(node, SIZE_RULE)
            if isinstance(receiver, ast.Name) and method in {
                "add", "update", "symmetric_difference_update", "__init__", "__ior__", "__ixor__"
            } and self.fact(receiver) == "small set":
                self.facts[len(self.stack), receiver.id] = "builtins.set"
            if method in _LIST_WRITES and self.qual(receiver) in {"sys.path", "sys.meta_path"}:
                self.emit(node, "D-18" if self.qual(receiver) == "sys.path" else "E-04")
            if namespace := self.namespace(receiver):
                if method in {"__setitem__", "__delitem__", "pop", "setdefault"} and node.args:
                    self.write(node, namespace, string(node.args[0]), namespace=True)
                if method == "update":
                    for kw in node.keywords:
                        self.write(node, namespace, kw.arg or "", namespace=True)
                    if node.args and isinstance(node.args[0], ast.Dict):
                        for key in node.args[0].keys:
                            self.write(node, namespace, string(key), namespace=True)
        for kw in node.keywords:
            if kw.arg is None:
                if func == "string.templatelib.Template":
                    self.emit(node, "D-41")
                if isinstance(kw.value, ast.Dict) and any(
                    isinstance(k, ast.Tuple) or integer(k) is not None
                    or isinstance(k, ast.Constant) and not isinstance(k.value, str) for k in kw.value.keys
                ):
                    self.emit(kw, "D-39")
        if func in {"shutil.make_archive", "shutil.unpack_archive"}:
            fmt = argument(node, 1 if func == "shutil.make_archive" else 2, "format")
            if string(fmt) in {"bztar", "xztar", "zstdtar"}:
                self.emit(node, "D-20")
        self.encoding(node, func)
        self.generic_visit(node)
