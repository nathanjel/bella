#!/usr/bin/env python3
"""bella closure -- compute the phase-1 import closure against the pinned standard library.

Why this exists
---------------
Dialect specification v0.3, section 7, promises a *dependency-closed* phase-1 manifest:
every module Bella claims to support must have every module it imports at runtime
supported too, or an adaptation named. Review rounds two and three showed that an
inventory made by reading source is not closed (logging -> threading, argparse -> gettext,
statistics -> bisect, collections -> keyword/reprlib, shutil -> optional bz2/lzma). This
tool computes the closure mechanically and fails the build when the manifest is open. A closed
manifest is an inventory -- every import accounted for -- not proof that those modules compile or
that their APIs are reproduced (review 2026-11-01, astra-low-01).

How it works
------------
1. Dynamic: import every root in a fresh `python -I` and diff sys.modules. This catches
   whatever really loads at import time, including through import hooks. Every module in
   `[omissions]` is blocked first (`sys.modules[name] = None`), so the importers take the
   fallback paths phase 1 takes. A module seen only here is scanned and followed like any other.
2. Static: for every reached source module, parse it with `ast` and collect every import
   *anywhere* in the file, plus `importlib.import_module("x")` and `__import__("x")` with
   literal names (dynamic). Relative imports are resolved against the module's package. Each
   import gets one class (review log D-3, 2026-11-01):
     dead      under a guard that is false on the target platform: `sys.platform`, `os.name`
               and `sys.builtin_module_names` come from [platform]; an explicit
               `sys.implementation.name` comparison must also agree for Bella (D-16).
               A reviewed omitted probe can rule out its success arm (D-20). `__name__` is the module's
               own name; module-level names bound once to such values count too. Never executed,
               never compiled, needs no manifest entry; recorded in the lock with its line.
     optional  inside `try: ... except ImportError` or `with suppress(ImportError)`.
     lazy      inside a function body, guarded or not (a guard the closed world cannot
               evaluate is just program logic there).
     guarded   at module level under a guard the closed world cannot evaluate, or in an
               exception handler: executed at import time on some runs, so required.
     eager     at module level, unconditional, or under a guard that is true on the target.
     first-use a PEP 810 `lazy import`, or a module-level import of a module listed in
               `__lazy_modules__` at that point (outside `try` and class bodies, checked per
               imported module, as CPython 3.15.2 does): the module is initialised when the bound
               name is first used. Followed like an eager edge (spec section 7: a module an
               import-time observation does not show can still be needed at first use). The lock
               is an inventory; the compiler takes laziness from each import statement itself.
               `__lazy_modules__` in any other form than a literal assigned at module level is an
               error, since the closure could not tell which imports are lazy.
   Every edge records the qualified name of the function it sits in ("" at module level).
3. Transitive closure. Eager, guarded, first-use and dynamic edges are always followed. A lazy edge is
   followed when its target is in the manifest; otherwise the importing function must be
   declared unsupported in `[lazy_unsupported]` -- the "support per API" the second review
   asked for (difflib._test imports doctest; that does not make doctest a phase-1 dependency,
   it makes difflib._test unsupported). An optional edge is followed when its target is in the
   manifest; otherwise it must appear in `[omissions]` (the import resolves to ImportError at
   runtime, as if not installed). The reviewed exception is ssl.py, which lets its missing
   _ssl propagate to its importers. Neither table may name a module the manifest provides.
   Modules with status `core` are provided by the runtime
   and are not scanned. A shim replaces the real module, so the real module's imports do not
   count; a shim written in Python (runtime/shims/<name>.py) is scanned instead, since its
   imports run (review 2026-11-01 gemini-4-argon-high-04, 3.2). Likewise a function listed in `[replaced]` is replaced by the
   adaptation its module has in `[adaptations]`, so its imports do not count either.
   An import with a computed name (`__import__(name)`) is a lookup in the closed world at
   runtime (spec section 3). Every such site is reviewed in `[dynamic.<module>]` under the key
   "<function>: <name expression>", with the modules the lookup must find in phase 1 (followed
   as dynamic edges, parent packages included) or `[]`; a new site and a stale entry are errors.
   No exemption exists for a module missing on this machine: an optional import of it needs an
   `[omissions]` entry, and an unguarded one in a function a `[lazy_unsupported]` entry, unless
   the guard analysis proves the import dead.
4. Compare with manifest.toml and write closure.lock.json. Exit 1 on any gap. The lock lists,
   per module, the functions that `[lazy_unsupported]` makes unsupported.

Target programs (`targets/targets.toml`, review log D-2 as refined on 2026-11-01): `--target NAME`
computes one program's closure. Its driver is the root, and the program's own code (the driver
and its vendored libraries) has status `program`: it is compiled with the program, not taken
from the manifest. `--all-targets` writes every target's lock under `targets/closure/` and
`targets/closure-summary.json`, which derives the phase-1 increments from each target's stage:
1a.1, 1a.2 and 1a.3 are what the easy programs reach, one after the other, and 1c is the rest of
the manifest. The tricky programs (stage "later") follow phase 1; what they add is reported.

Run it with the pinned interpreter (bella.toml: reference.python) on the target platform.
`--allow-unpinned` lets it run elsewhere for development, with a loud warning in the lock file.
"""
from __future__ import annotations

import argparse
import ast
import builtins
import importlib.util
import json
import os
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
from collections import Counter, deque
from collections.abc import Collection
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import NamedTuple, cast

EAGER = "eager"              # module level, unconditional (or under a guard true on the target)
GUARDED = "guarded"          # module level, under a guard the closed world cannot evaluate: required
LAZY = "lazy"                # inside a function body: executed when the function runs
OPTIONAL = "optional"        # under try/except ImportError or suppress(ImportError)
DEAD = "dead"                # under a guard false on the target platform: never executed
DYNAMIC = "dynamic"          # importlib.import_module / __import__ with a literal name
DYNAMIC_UNKNOWN = "dynamic-unknown"  # same, with a computed name: reported, not followed
FIRST_USE = "first-use"      # PEP 810 lazy import at module level: initialised at first use of the name
REPLACED = "replaced"        # inside a function an adaptation replaces ([replaced]): never executed
RUNTIME = "runtime"          # observed in sys.modules after importing the roots, not seen statically

FOLLOWED_CLASSES = {EAGER, GUARDED, FIRST_USE, DYNAMIC}   # required whatever the manifest says
PROGRAM = "program"          # status of a target program's own modules: compiled with the program
REPO = Path(__file__).resolve().parents[1]
TARGETS_FILE = REPO / "targets" / "targets.toml"
SHIM_SOURCES = REPO / "runtime" / "shims"
MANIFEST_STATUSES = ("compiled", "mapped", "core", "shim")
IMPORT_ERROR_NAMES = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


@dataclass(frozen=True)
class Edge:
    importer: str
    target: str
    cls: str
    line: int
    func: str = ""                  # qualified name of the enclosing function; "" at module level


@dataclass(frozen=True)
class Program:
    """A target program: the driver module is the root; `dirs` hold the program's own code (the
    driver and its vendored libraries), searched first and compiled with the program."""

    name: str
    level: str                # easy | tricky
    root: str                 # module name of the driver
    dirs: tuple[Path, ...]    # searched first: the driver's directory and the vendored libraries
    tables: dict[str, object] = field(default_factory=dict)   # [<target>.closure] in targets.toml
    owned: tuple[Path, ...] = ()   # the driver and its declared packages; () means everything under dirs
    argv: tuple[str, ...] = ()     # how the target is run (targets.toml), for the runtime observation
    cwd: Path | None = None
    stage: str = "later"           # 1a.1, 1a.2, 1a.3 (phase 1, in order) or "later" (review log D-7, D-10)

    @property
    def in_phase1(self) -> bool:
        return self.stage != "later"

    @classmethod
    def load(cls, name: str, targets_file: Path = TARGETS_FILE) -> Program:
        spec = tomllib.loads(targets_file.read_text(encoding="utf-8"))[name]
        here = targets_file.parent
        driver = here / spec["driver"]
        vendor = here / "vendor"
        # only the packages targets.toml declares belong to the program (review 2026-11-01, G3 3.2)
        owned = (driver, *(p for pkg in spec["packages"] for p in (vendor / pkg, vendor / f"{pkg}.py")))
        return cls(name, spec["level"], driver.stem, (driver.parent, vendor), dict(spec.get("closure", {})),
                   owned, tuple(spec["argv"]), here, str(spec["stage"]))

    @property
    def driver(self) -> Path:
        return self.dirs[0] / f"{self.root}.py"

    def manifest_for(self, manifest: Manifest) -> Manifest:
        """The manifest with this program's own declarations added: its `omissions`,
        `lazy_unsupported` and `dynamic` entries for the program's modules."""
        omissions = cast(dict[str, list[str]], self.tables.get("omissions", {}))
        lazy = cast(dict[str, list[str]], self.tables.get("lazy_unsupported", {}))
        dynamic = cast(dict[str, dict[str, list[str]]], self.tables.get("dynamic", {}))
        # the project's registry of computed imports (bella.toml [dynamic]), which the build reads for every program of the project
        start = self.dirs[0] if self.dirs else None   # a program with no directories (the tests' synthetic ones) has no policy file
        policy_file = next((d / "bella.toml" for d in (start, *start.parents) if (d / "bella.toml").is_file()), None) if start is not None else None
        policy = tomllib.loads(policy_file.read_text(encoding="utf-8")).get("dynamic", {}) if policy_file is not None else {}
        for module, sites in cast(dict[str, dict[str, list[str]]], policy).items():
            dynamic[module] = {**dynamic.get(module, {}), **{site: list(names) for site, names in sites.items()}}
        return replace(
            manifest,
            omissions=manifest.omissions | {k: manifest.omissions.get(k, set()) | set(v) for k, v in omissions.items()},
            lazy_unsupported=manifest.lazy_unsupported
            | {k: manifest.lazy_unsupported.get(k, set()) | set(v) for k, v in lazy.items()},
            dynamic=manifest.dynamic
            | {k: manifest.dynamic.get(k, {}) | {site: list(ts) for site, ts in v.items()} for k, v in dynamic.items()},
        )

    def includes(self) -> list[str]:
        """The modules the project's policy lists to include (bella.toml `[closure] include`; spec section 8, Question 78), which
        the build compiles into every program of the project as if its main program imported them: roots of the closure too."""
        start = self.dirs[0] if self.dirs else None
        policy_file = next((d / "bella.toml" for d in (start, *start.parents) if (d / "bella.toml").is_file()), None) if start is not None else None
        table = tomllib.loads(policy_file.read_text(encoding="utf-8")).get("closure", {}) if policy_file is not None else {}
        names = table.get("include", []) if isinstance(table, dict) else table
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError(f"{policy_file}: [closure] include must be a list of module names, not {names!r}")
        return list(names)

    def owns(self, path: str | None) -> bool:
        if path is None:
            return False
        p = Path(path).resolve()
        if not self.owned:
            return any(p.is_relative_to(d.resolve()) for d in self.dirs)
        return any(p == o.resolve() or p.is_relative_to(o.resolve()) for o in self.owned)


@dataclass
class ModuleInfo:
    name: str
    kind: str                       # source | extension | builtin | frozen | namespace | missing
    path: str | None
    status: str = "unknown"         # compiled | mapped | core | shim | excluded | missing-from-manifest
    reached_by: str | None = None   # first edge that reached it: "importer:cls:line"
    edges: list[Edge] = field(default_factory=list)
    dynamic_unknown_lines: list[int] = field(default_factory=list)


# ------------------------------------------------------------------------------------------
# Manifest
# ------------------------------------------------------------------------------------------

@dataclass
class Platform:
    """Facts about the target platform (manifest.toml [platform]) that import guards may test."""

    facts: dict[str, object] = field(default_factory=dict)   # "sys.platform" -> "linux", "os.name" -> "posix"
    builtin_present: frozenset[str] = frozenset()            # names known to be in sys.builtin_module_names
    builtin_absent: frozenset[str] = frozenset()             # names known not to be

    @classmethod
    def from_table(cls, table: dict[str, object]) -> Platform:
        facts = {k: v for k, v in table.items() if k not in ("builtin_modules_present", "builtin_modules_absent")}
        present = table.get("builtin_modules_present", [])
        absent = table.get("builtin_modules_absent", [])
        assert isinstance(present, list) and isinstance(absent, list)
        return cls(facts, frozenset(map(str, present)), frozenset(map(str, absent)))

    def mismatches(self) -> list[str]:
        """Facts the running interpreter contradicts: the dynamic observation would not match them."""
        actual: dict[str, object] = {"sys.platform": sys.platform, "os.name": os.name,
                                     "sys.implementation.name": sys.implementation.name}
        out = [f"{k} is {actual[k]!r} here, [platform] says {v!r}"
               for k, v in self.facts.items() if k in actual and actual[k] != v]
        out += [f"{k} is not in sys.builtin_module_names here" for k in sorted(self.builtin_present)
                if k not in sys.builtin_module_names]
        out += [f"{k} is in sys.builtin_module_names here" for k in sorted(self.builtin_absent)
                if k in sys.builtin_module_names]
        return out


@dataclass
class Manifest:
    python: str
    roots: list[str]
    compiled: set[str]
    mapped: set[str]
    core: set[str]
    shim: dict[str, str]
    excluded: set[str]
    omissions: dict[str, set[str]]
    lazy_unsupported: dict[str, set[str]]
    adaptations: dict[str, str]
    platform: Platform = field(default_factory=Platform)
    replaced: dict[str, set[str]] = field(default_factory=dict)    # module -> functions an adaptation replaces
    dynamic: dict[str, dict[str, list[str]]] = field(default_factory=dict)   # module -> site key -> modules it reaches

    @property
    def supported(self) -> set[str]:
        return self.compiled | self.mapped | self.core | set(self.shim)

    def status_of(self, name: str) -> str:
        if name in self.excluded:
            return "excluded"
        if name in self.compiled:
            return "compiled"
        if name in self.mapped:
            return "mapped"
        if name in self.core:
            return "core"
        if name in self.shim:
            return "shim"
        return "missing-from-manifest"

    @classmethod
    def load(cls, path: Path) -> Manifest:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        p1 = data.get("phase1", {})
        return cls(
            python=data["reference"]["python"],
            roots=list(p1.get("roots", [])),
            compiled=set(p1.get("compiled", [])),
            mapped=set(p1.get("mapped", [])),
            core=set(p1.get("core", [])),
            shim=dict(p1.get("shim", {})),
            excluded=set(data.get("excluded", {}).get("modules", [])),
            omissions={k: set(v) for k, v in data.get("omissions", {}).items()},
            lazy_unsupported={k: set(v) for k, v in data.get("lazy_unsupported", {}).items()},
            adaptations=dict(data.get("adaptations", {})),
            platform=Platform.from_table(data.get("platform", {})),
            replaced={k: set(v) for k, v in data.get("replaced", {}).items()},
            dynamic={k: {site: list(ts) for site, ts in v.items()} for k, v in data.get("dynamic", {}).items()},
        )


# ------------------------------------------------------------------------------------------
# Module classification
# ------------------------------------------------------------------------------------------

STDLIB_DIR = Path(sysconfig.get_paths()["stdlib"])


def classify(name: str) -> tuple[str, str | None]:
    """Return (kind, source path) for a module name without importing user code."""
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError, AttributeError):
        spec = None
    if spec is None:
        return "missing", None
    origin = spec.origin
    if origin == "built-in":
        return "builtin", None
    if origin == "frozen":
        src = _frozen_source(name)
        return "frozen", (str(src) if src else None)
    if origin is None:
        if spec.submodule_search_locations is not None:
            return "namespace", None
        return "missing", None
    if origin.endswith((".so", ".pyd", ".dylib")):
        return "extension", origin
    if origin.endswith(".py"):
        return "source", origin
    return "other", origin


def _frozen_source(name: str) -> Path | None:
    rel = name.replace(".", "/")
    for candidate in (STDLIB_DIR / f"{rel}.py", STDLIB_DIR / rel / "__init__.py"):
        if candidate.exists():
            return candidate
    return None


def _is_package_path(path: str | None) -> bool:
    return path is not None and Path(path).name == "__init__.py"


# ------------------------------------------------------------------------------------------
# Guards the closed world can evaluate (review log D-3)
# ------------------------------------------------------------------------------------------

class _Unknown:
    """A value the closed world does not know at build time."""

    def __repr__(self) -> str:
        return "UNKNOWN"


UNKNOWN = _Unknown()


@dataclass(frozen=True)
class _ModuleRef:
    """The value of a name bound by `import sys` or `import os as _os`."""

    name: str


class _BuiltinNames:
    """`sys.builtin_module_names`: membership is known only for the names [platform] lists."""


BUILTIN_NAMES = _BuiltinNames()
_IMPLEMENTATION_NAME = object()
_CONSTANT_TYPES = (str, int, float, bool, type(None), type(Ellipsis), tuple, frozenset)


class _Evaluator:
    """Evaluates a guard over constants, the [platform] facts, `__name__` and known module names.

    Anything else (a call other than str.startswith/endswith, a subscript, a name bound by a loop
    or inside a `try`) is UNKNOWN, and an UNKNOWN guard is one that may go either way.
    """

    def __init__(self, platform: Platform, module: str) -> None:
        self.platform = platform
        self.module = module
        self.reflective = False
        self.type_checking: object = False

    def value(self, node: ast.expr, env: dict[str, object]) -> object:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return env.get(node.id, UNKNOWN)
        if isinstance(node, ast.Attribute):
            base = self.value(node.value, env)
            if isinstance(base, _ModuleRef):
                key = f"{base.name}.{node.attr}"
                if key == "sys.builtin_module_names":
                    return BUILTIN_NAMES
                if key == "typing.TYPE_CHECKING":
                    return self.type_checking
                if key == "sys.implementation":
                    return _ModuleRef(key)
                if key == "sys.implementation.name":
                    return _IMPLEMENTATION_NAME if self.platform.facts.get(key) == "cpython" else UNKNOWN
                return self.platform.facts.get(key, UNKNOWN)
            return UNKNOWN
        if isinstance(node, ast.BoolOp):
            # A decisive later operand can settle truth without settling value.
            # New value deductions must not propagate a possibly stale name
            # through a reflective write. Literal operands still decide.
            if self.reflective:
                env = {}
            decisive = isinstance(node.op, ast.Or)
            for operand in node.values[:-1]:
                t = self.truth(operand, env)
                if t is UNKNOWN:
                    return UNKNOWN
                if t is decisive:
                    return self.value(operand, env)
            return self.value(node.values[-1], env)
        if isinstance(node, ast.Compare) or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)):
            return self.truth(node, env)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("startswith", "endswith") and len(node.args) == 1 and not node.keywords):
            base, arg = self.value(node.func.value, env), self.value(node.args[0], env)
            if isinstance(base, str) and isinstance(arg, (str, tuple)):
                return base.startswith(arg) if node.func.attr == "startswith" else base.endswith(arg)
        return UNKNOWN

    def truth(self, node: ast.expr, env: dict[str, object]) -> object:
        """True, False or UNKNOWN: the truth value of the guard on the target platform."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            t = self.truth(node.operand, env)
            return UNKNOWN if t is UNKNOWN else not t
        if isinstance(node, ast.BoolOp):
            ts = [self.truth(v, env) for v in node.values]
            decisive = isinstance(node.op, ast.Or)    # `or` is decided by a true operand, `and` by a false one
            if any(t is decisive for t in ts):
                return decisive
            return (not decisive) if all(t is (not decisive) for t in ts) else UNKNOWN
        if isinstance(node, ast.Compare):
            left = self.value(node.left, env)
            result: object = True
            for op, right_node in zip(node.ops, node.comparators, strict=True):
                right = self.value(right_node, env)
                if (self.reflective and (left is Ellipsis or right is Ellipsis)
                        and any(isinstance(n, ast.Name) for n in ast.walk(node))):
                    r: object = UNKNOWN
                else:
                    r = self._compare(op, left, right)
                if r is False:
                    return False
                if r is UNKNOWN:
                    result = UNKNOWN
                left = right
            return result
        v = self.value(node, env)
        if v is UNKNOWN or v is _IMPLEMENTATION_NAME or isinstance(v, (_ModuleRef, _BuiltinNames)):
            return UNKNOWN
        return bool(v)

    def _compare(self, op: ast.cmpop, left: object, right: object) -> object:
        if left is _IMPLEMENTATION_NAME or right is _IMPLEMENTATION_NAME:
            # D-16: a branch taken by either interpreter belongs to the closure.
            other = right if left is _IMPLEMENTATION_NAME else left
            if isinstance(other, str) and other not in ("cpython", "bella") and isinstance(op, (ast.Eq, ast.NotEq)):
                return isinstance(op, ast.NotEq)
            return UNKNOWN
        if right is BUILTIN_NAMES and isinstance(left, str) and isinstance(op, (ast.In, ast.NotIn)):
            if left in self.platform.builtin_present:
                found = True
            elif left in self.platform.builtin_absent:
                found = False
            else:
                return UNKNOWN
            return found if isinstance(op, ast.In) else not found
        if not (isinstance(left, _CONSTANT_TYPES) and isinstance(right, _CONSTANT_TYPES)):
            return UNKNOWN
        try:
            if isinstance(op, ast.Eq):
                return left == right
            if isinstance(op, ast.NotEq):
                return left != right
            if isinstance(op, (ast.In, ast.NotIn)):
                if isinstance(right, str):
                    if not isinstance(left, str):
                        return UNKNOWN
                    found = left in right
                elif isinstance(right, (tuple, frozenset)):
                    found = left in right
                else:
                    return UNKNOWN
                return found if isinstance(op, ast.In) else not found
            # The compiler can share equal constants. Only singletons have
            # identity independent of how the compiler built its constant pool.
            if not any(v is None or v is Ellipsis or isinstance(v, bool) for v in (left, right)):
                return UNKNOWN
            if isinstance(op, ast.Is):
                return left is right
            if isinstance(op, ast.IsNot):
                return left is not right
        except TypeError:
            return UNKNOWN
        return UNKNOWN


def walrus_targets(node: ast.AST) -> set[str]:
    """Walruses in this scope, including comprehension bodies and definition headers."""
    found: set[str] = set()
    stack: list[ast.AST] = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name):
            found.add(n.target.id)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            # Defaults, decorators and base expressions run in the enclosing scope.
            stack.extend(c for c in ast.iter_child_nodes(n)
                         if not isinstance(c, ast.stmt) and c is not n.body)
        else:
            stack.extend(ast.iter_child_nodes(n))
    return found


def _names_in(node: ast.AST) -> set[str]:
    """Names a statement binds in its own scope (the bodies of nested scopes excluded)."""
    out: set[str] = set()

    def walk(n: ast.AST) -> None:
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
            out.update(walrus_targets(n))
            return
        elif isinstance(n, ast.Lambda):
            out.update(walrus_targets(n))
            return
        elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # the iteration variables belong to the comprehension; a walrus inside binds outside,
            # unless it is inside a lambda there (review 2026-11-02 gemini-4-argon-high-05, 3.5)
            out.update(walrus_targets(n))
            return
        elif isinstance(n, ast.alias):
            out.add(n.asname or n.name.partition(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            out.add(n.name)
        elif isinstance(n, ast.MatchMapping) and n.rest:
            out.add(n.rest)
        for c in ast.iter_child_nodes(n):
            walk(c)

    walk(node)
    return out


def _type_param_names(params: list[ast.type_param]) -> set[str]:
    return {p.name for p in params if isinstance(p, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple))}


def _locals_of(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef) -> frozenset[str]:
    """Names bound in a function or class body: inside it they shadow the module's names."""
    names: set[str] = set()
    if not isinstance(node, ast.ClassDef):
        a = node.args
        names.update(arg.arg for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg] if arg)
    for stmt in node.body if isinstance(node.body, list) else [node.body]:
        names |= _names_in(stmt)
    return frozenset(names)


def _unwritten_facts(platform: Platform, tree: ast.Module, nodes: list[ast.AST]) -> Platform:
    """A module can change a platform attribute even through an alias or in a function.
    Invalidate the fact for the whole scan, including guards in deferred bodies."""
    writes: set[str] = set()
    modules = {alias.asname or alias.name for stmt in tree.body if isinstance(stmt, ast.Import)
               for alias in stmt.names if alias.name in ("os", "sys")}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Name) and stmt.value.id in modules:
            modules.update(t.id for t in stmt.targets if isinstance(t, ast.Name))
    for node in nodes:
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            writes.add(node.attr)
        if isinstance(node, ast.Call) and len(node.args) >= 2:
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if name not in ("setattr", "delattr"):
                continue
            key = node.args[1]
            # A computed key on an unrelated object (e.g. _colorize.NoColors)
            # is not evidence of a write to an imported platform module.
            if not isinstance(key, ast.Constant) and isinstance(node.args[0], ast.Name) and node.args[0].id not in modules:
                continue
        elif isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load) and (
            (isinstance(node.value, ast.Attribute) and node.value.attr == "__dict__")
            or (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "vars")
        ):
            key = node.slice
        else:
            continue
        if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
            return Platform()
        writes.add(key.value)
    if "builtin_module_names" in writes:
        platform = replace(platform, builtin_present=frozenset(), builtin_absent=frozenset())
    if not writes:
        return platform
    return replace(platform, facts={k: v for k, v in platform.facts.items()
                                    if writes.isdisjoint(k.split(".")[1:])})


_REFLECTIVE = {
    "setattr", "delattr", "__setattr__", "__delattr__", "vars", "globals", "locals",
    "__dict__", "__builtins__", "__import__", "modules", "attrgetter", "__getattribute__",
    "__globals__", "f_globals",
}


def _literal_string(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal_string(node.left), _literal_string(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _reflective(nodes: list[ast.AST], *, pinned_subprocess: bool = False) -> bool:
    """Veto extra deductions without trying to follow a mutable dictionary or an alias."""
    for node in nodes:
        if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.BitOr):
            # The pin has two integer flag updates inside the Windows implementation.
            if pinned_subprocess and ast.unparse(node) in (
                "startupinfo.dwFlags |= _winapi.STARTF_USESTDHANDLES",
                "startupinfo.dwFlags |= _winapi.STARTF_USESHOWWINDOW",
            ):
                continue
            return True
        if isinstance(node, ast.Attribute) and node.attr == "update" and not isinstance(node.value, ast.Dict):
            return True
        # A computed getter can hide even the spelling of the cache or setter.
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"
                and len(node.args) >= 2 and not isinstance(node.args[1], ast.Constant)
                and not pinned_subprocess):
            return True
        if isinstance(node, ast.BinOp) and _literal_string(node) in _REFLECTIVE:
            return True
        if isinstance(node, ast.alias) and node.name == "getattr":
            return True
        # Identifiers include aliases, parameters, captures and definition names.
        for _, field_value in ast.iter_fields(node):
            if isinstance(field_value, str) and field_value in _REFLECTIVE:
                return True
        if isinstance(node, (ast.Global, ast.Nonlocal)) and not _REFLECTIVE.isdisjoint(node.names):
            return True
        if isinstance(node, ast.MatchClass) and not _REFLECTIVE.isdisjoint(node.kwd_attrs):
            return True
        if isinstance(node, (ast.ImportFrom, ast.alias)):
            module = node.module if isinstance(node, ast.ImportFrom) else node.name
            if module and not _REFLECTIVE.isdisjoint(module.split(".")):
                return True
    return False


def _asyncio_exports(stmt: ast.ImportFrom) -> frozenset[str] | None:
    """Only for the pinned stdlib asyncio package's direct sibling stars. Its modules
    define literal tuple __all__s. streams adds another literal under hasattr. Take
    the union, and abandon the proof on any other binding or use of __all__."""
    if stmt.level != 1 or not stmt.module or not stmt.module.isidentifier():
        return None
    path = STDLIB_DIR / "asyncio" / (stmt.module + ".py")
    if not path.is_file():
        return None
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    targets: set[ast.Name] = set()
    for stmt_node in tree.body:
        if isinstance(stmt_node, ast.Assign) and len(stmt_node.targets) == 1:
            target = stmt_node.targets[0]
            if isinstance(target, ast.Name) and target.id == "__all__":
                if targets:
                    return None
                targets.add(target)
    if not targets:
        return None
    nodes = list(ast.walk(tree))
    if _reflective(nodes):
        return None
    for node in nodes:
        if isinstance(node, ast.ImportFrom) and any(a.name == "*" for a in node.names):
            return None
        if (isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load)
                and isinstance(node.slice, ast.Constant) and node.slice.value == "__all__"):
            return None
        if isinstance(node, ast.Attribute) and node.attr == "__all__" and not isinstance(node.ctx, ast.Load):
            return None
        if isinstance(node, ast.Global) and "__all__" in node.names:
            return None
        if isinstance(node, ast.alias) and (node.asname or node.name.partition(".")[0]) == "__all__":
            return None
        if getattr(node, "name", None) == "__all__" or (isinstance(node, ast.MatchMapping) and node.rest == "__all__"):
            return None
        if isinstance(node, ast.Name) and node.id == "__all__" and node not in targets:
            return None
        if isinstance(node, ast.Assign) and node.targets[0] in targets:
            value = node.value
        elif (isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add)
              and path == Path(sysconfig.get_paths()["stdlib"]) / "asyncio" / "streams.py"
              and isinstance(node.target, ast.Name) and node.target.id == "__all__"):
            # Pinned streams conditionally extends the immutable tuple. Both
            # paths export a subset of the union of the two literal tuples.
            targets.add(node.target)
            value = node.value
        else:
            continue
        if not isinstance(value, ast.Tuple):
            return None
        for item in value.elts:
            if not isinstance(item, ast.Constant) or not isinstance(item.value, str):
                return None
            names.add(item.value)
    return frozenset(names)


def _omitted_probe(s: ast.Try, omitted: Collection[str]) -> bool:
    """A single unconditional import blocked by this importer's reviewed D-20 policy."""
    return (len(s.body) == len(s.handlers) == 1 and isinstance(s.body[0], ast.Import)
            and len(s.body[0].names) == 1 and s.body[0].names[0].name in omitted
            and isinstance(s.handlers[0].type, ast.Name)
            and s.handlers[0].type.id in ("ImportError", "ModuleNotFoundError"))


class _ModuleEnv:
    """First pass over a module's top level: the names whose values the closed world knows.

    Module-level statements run in order, so the guard of a module-level `if` or `while` is
    evaluated with the names bound before it (`truth`). Function and class bodies run at a time
    the scan cannot know, so their guards see `final`: a name keeps its value there only if the
    module binds it exactly once and no function declares it `global`. Anything bound inside a
    loop, a `try`, a `with`, a `match` or a branch whose guard is UNKNOWN is UNKNOWN, and a star
    import may rebind even private names through __all__.
    """

    def __init__(self, ev: _Evaluator, tree: ast.Module, nodes: list[ast.AST], omitted: Collection[str],
                 asyncio_package: bool, source_dir: Path | None) -> None:
        self.source_dir = source_dir
        self.ev = ev
        self.omitted = omitted
        self.asyncio_package = asyncio_package
        self.truth: dict[ast.AST, object] = {}
        self.env: dict[str, object] = {"__name__": ev.module}
        self.bindings: Counter[str] = Counter({"__name__": 1})
        # A called function or executed class may rebind a global before
        # even the next module-level statement.
        self.mutable = {name for n in nodes if isinstance(n, ast.Global) for name in n.names}
        # A generator can run long after the statement that created it.
        for n in nodes:
            if isinstance(n, ast.GeneratorExp):
                self.mutable.update(walrus_targets(n))
        # A private global declaration in a method writes the mangled module name.
        private = {k for k in self.mutable if k.startswith("__") and not k.endswith("__")}
        if private:
            for n in nodes:
                if isinstance(n, ast.ClassDef) and (prefix := n.name.lstrip("_")):
                    self.mutable.update("_" + prefix + k for k in private)
        self.writes = {(n.value.id, n.attr) for n in nodes if isinstance(n, ast.Attribute)
                       and isinstance(n.value, ast.Name) and not isinstance(n.ctx, ast.Load)}
        if any(attr == "TYPE_CHECKING" for _, attr in self.writes):
            ev.type_checking = UNKNOWN
        self.star_names: set[str] | None = set()
        if "__name__" in self.mutable:
            self.env["__name__"] = UNKNOWN
        # PEP 810: the __lazy_modules__ in effect at each module-level import (a frozenset, or
        # UNKNOWN when the module binds it in a form the closure cannot follow)
        self.lazy_policy: dict[ast.AST, object] = {}
        self._lazy: object = frozenset()
        self._in_try = False
        nested = (n for d in nodes
                  if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef))
                  for n in ast.walk(d))
        if (any(isinstance(n, ast.Name) and n.id == "__lazy_modules__" for n in nodes)
                and any(isinstance(n, ast.Name) and n.id == "__lazy_modules__" for n in nested)):
            self._lazy = UNKNOWN          # a function or class body may change it while the module runs
        self._block(tree.body, certain=True)
        # Before the unique binding executes a lookup can still find a
        # builtin. __name__ already has its implicit module binding on entry.
        self.final = {k: v for k, v in self.env.items()
                      if self.bindings[k] == 1 and (k == "__name__" or (
                          k not in vars(builtins) and ("builtins", k) not in self.writes
                          and not (k.startswith("__") and k.endswith("__"))
                          and self.star_names is not None and k not in self.star_names))}

    def _bind(self, name: str, value: object, certain: bool) -> None:
        self.bindings[name] += 1
        self.env[name] = value if certain and name not in self.mutable else UNKNOWN

    def _forget_stores(self, s: ast.stmt) -> None:
        names = _names_in(s)
        # Only a loop can return to an earlier guard after the star.
        # In a try, use the actual export set when visiting the import.
        if "*" in names and isinstance(s, (ast.While, ast.For, ast.AsyncFor)):
            for n in ast.walk(s):
                if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names):
                    names.update(self._star_bindings(n))
        for name in names:
            self._bind(name, UNKNOWN, False)

    def _star_bindings(self, stmt: ast.ImportFrom) -> set[str]:
        exported = None
        if not stmt.level and stmt.module:
            exported = _star_exports(stmt.module)
            # Even a builtin can gain exports in the text being scanned.
            changed = {attr for base, attr in self.writes if base == stmt.module}
            if exported is not None and "__all__" not in changed:
                exported |= changed
            else:
                exported = None
        elif self.asyncio_package:
            exported = _asyncio_exports(stmt)
        if exported is not None:
            if self.star_names is not None:
                self.star_names.update(exported)
            return self.env.keys() & exported
        # Even a name assigned later could already be supplied by a star
        # when a deferred body runs. __name__ needs an explicit export.
        self.star_names = None
        # A pathless AST with an unresolved absolute import has no file
        # from which to read explicit private exports. Preserve the public
        # fallback here, but do not assume a later binding is the first.
        if (self.source_dir is None and not stmt.level and stmt.module
                and classify(stmt.module)[0] == "missing"):
            return {k for k in self.env if not k.startswith("_")}
        names = set(self.env)
        if (stmt.module, "__all__") not in self.writes and not _exports_name(stmt, self.source_dir):
            names.discard("__name__")
        return names

    def _block(self, stmts: list[ast.stmt], certain: bool) -> None:
        for s in stmts:
            self._stmt(s, certain)

    def _stmt(self, s: ast.stmt, certain: bool) -> None:
        if isinstance(s, (ast.Import, ast.ImportFrom)):
            self.lazy_policy[s] = frozenset() if self._in_try else self._lazy
        if not isinstance(s, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.Try,
                              ast.TryStar, ast.Match, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            literal = _literal_lazy_modules(s)
            if literal is not None:
                self._lazy = literal if certain else UNKNOWN
            elif _mentions(s, "__lazy_modules__"):
                self._lazy = UNKNOWN      # mutated, deleted or rebound to something not literal
        elif isinstance(s, (ast.If, ast.While)) and _mentions(s.test, "__lazy_modules__"):
            self._lazy = UNKNOWN
        # Invalidate before evaluating the statement itself. Even another
        # operand of the same expression can observe the assignment.
        if isinstance(s, (ast.If, ast.Assign, ast.AnnAssign)):
            for name in walrus_targets(s.test if isinstance(s, ast.If) else s):
                self._bind(name, UNKNOWN, False)
        if isinstance(s, ast.While):
            # The same guard can see different bindings on later iterations.
            self._forget_stores(s)
        if isinstance(s, ast.If):
            t = self.truth[s] = self.ev.truth(s.test, self.env)
            if t is not False:
                self._block(s.body, certain and t is True)
            if t is not True:
                self._block(s.orelse, certain and t is False)
        elif isinstance(s, ast.While):
            t = self.truth[s] = self.ev.truth(s.test, self.env)
            if t is not False:
                self._block(s.body, False)
            self._block(s.orelse, certain and t is False)
        elif isinstance(s, ast.Import):
            for a in s.names:
                bound = a.asname or a.name.partition(".")[0]
                self._bind(bound, _ModuleRef(a.name if a.asname else bound), certain)
        elif isinstance(s, ast.ImportFrom) and s.module == "typing" and s.level == 0 and \
                any(a.name == "TYPE_CHECKING" for a in s.names):
            for a in s.names:
                self._bind(a.asname or a.name, self.ev.type_checking if a.name == "TYPE_CHECKING" else UNKNOWN, certain)
        elif isinstance(s, ast.ImportFrom) and any(a.name == "*" for a in s.names):
            for k in self._star_bindings(s):
                self._bind(k, UNKNOWN, certain)
        elif isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
            self._bind(s.targets[0].id, self._assigned(s.value), certain)
        elif isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
            if s.value is not None:
                self._bind(s.target.id, self._assigned(s.value), certain)
        elif (isinstance(s, ast.Try) and _omitted_probe(s, self.omitted)
              and not s.finalbody and not s.handlers[0].name and len(s.handlers[0].body) == 1
              and isinstance(flag := s.handlers[0].body[0], ast.Assign)
              and len(flag.targets) == 1 and isinstance(flag.targets[0], ast.Name)
              and isinstance(flag.value, ast.Constant)
              and (flag.value.value is None or isinstance(flag.value.value, bool))):
            # subprocess's _mswindows or concurrent.futures' _interpreters.
            # The failed import binds nothing. Only a
            # simple handler with no other exits can establish a known flag.
            self.lazy_policy[s.body[0]] = frozenset()
            self._stmt(flag, certain)
        elif isinstance(s, (ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.Try, ast.TryStar, ast.Match)):
            self._forget_stores(s)
            outer, self._in_try = self._in_try, self._in_try or isinstance(s, (ast.Try, ast.TryStar))
            for block in _blocks(s):
                self._block(block, False)       # records the truth of nested guards
            self._in_try = outer
        else:
            for name in _names_in(s):
                self._bind(name, UNKNOWN, certain)

    def _assigned(self, value: ast.expr) -> object:
        # Even a constant Boolean expression can be saved and then replaced
        # through a namespace dictionary. Do not extend the new operand or
        # Ellipsis deductions across statements in that case.
        if self.ev.reflective and any(isinstance(n, ast.BoolOp) or (
                isinstance(n, ast.Constant) and n.value is Ellipsis) for n in ast.walk(value)):
            return UNKNOWN
        return self.ev.value(value, self.env)


def _literal_lazy_modules(s: ast.stmt) -> frozenset[str] | None:
    """`__lazy_modules__ = [...]` of string literals (PEP 810 compatibility form), else None."""
    if (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)
            and s.targets[0].id == "__lazy_modules__" and isinstance(s.value, (ast.List, ast.Tuple, ast.Set))
            and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in s.value.elts)):
        return frozenset(e.value for e in s.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str))
    return None


def _mentions(node: ast.AST, name: str) -> bool:
    return any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(node))


def _exports_name(stmt: ast.ImportFrom, source_dir: Path | None) -> bool:
    """Check for an explicit __name__ export without executing the imported module."""
    if not stmt.module or source_dir is None:
        return False
    root = source_dir
    for _ in range(max(0, stmt.level - 1)):
        root = root.parent
    base = root.joinpath(*stmt.module.split("."))
    paths = [base.with_suffix(".py"), base / "__init__.py"]
    if not stmt.level:
        _, origin = classify(stmt.module)
        if origin and origin.endswith(".py"):
            paths.append(Path(origin))
    for path in paths:
        if path.is_file():
            source = path.read_text(encoding="utf-8", errors="replace")
            if "__all__" not in source:
                return False
            try:
                return any(isinstance(n, ast.expr) and _literal_string(n) == "__name__"
                           for n in ast.walk(ast.parse(source)))
            except SyntaxError:
                return True
    return False


def _star_exports(module: str) -> frozenset[str] | None:
    """The names `from module import *` binds when the module is built in (importing it runs no
    Python code, and the tool runs on the target platform); None when the closure cannot know."""
    kind, _ = classify(module)
    if kind != "builtin":
        return None
    mod = importlib.import_module(module)
    names = getattr(mod, "__all__", None)
    return frozenset(names) if names is not None else frozenset(n for n in dir(mod) if not n.startswith("_"))


def _blocks(s: ast.stmt) -> list[list[ast.stmt]]:
    if isinstance(s, (ast.Try, ast.TryStar)):
        return [s.body, *(h.body for h in s.handlers), s.orelse, s.finalbody]
    if isinstance(s, ast.Match):
        return [c.body for c in s.cases]
    if isinstance(s, (ast.For, ast.AsyncFor)):
        return [s.body, s.orelse]
    if isinstance(s, (ast.With, ast.AsyncWith)):
        return [s.body]
    return []


# ------------------------------------------------------------------------------------------
# Static scan
# ------------------------------------------------------------------------------------------

class _Ctx(NamedTuple):
    lazy: bool = False                     # inside a function body
    guarded: bool = False                  # under a guard the closed world cannot evaluate, or in a handler
    optional: bool = False                 # under try/except ImportError or suppress(ImportError)
    dead: bool = False                     # under a guard that is false on the target platform
    first_use: bool = False                # a PEP 810 lazy import (module level only, by the grammar)
    in_try: bool = False                   # inside a try statement (__lazy_modules__ does not apply there)
    local: frozenset[str] = frozenset()    # names bound by the enclosing function and class bodies
    qual: str = ""                         # qualified name of the enclosing class or function
    func: str = ""                         # qualified name of the enclosing function ("" outside any)


class _Scanner:
    """Collect import edges from one module's AST with their execution class."""

    def __init__(self, module: str, is_package: bool, platform: Platform | None = None, as_main: bool = False,
                 *, omitted: Collection[str] = (), asyncio_package: bool = False,
                 source: Path | None = None) -> None:
        self.source = source
        self.future_annotations = False
        self.module = module
        self.omitted = omitted
        self.asyncio_package = asyncio_package
        self.package = module if is_package else module.rpartition(".")[0]
        # an entry script runs with __name__ == "__main__"; its identity (keys, relative imports) stays `module`
        self.ev = _Evaluator(platform or Platform(), "__main__" if as_main else module)
        self.menv: _ModuleEnv | None = None
        self.edges: list[tuple[str, str, int, str]] = []   # (target, cls, line, enclosing function)
        self.dynamic_unknown: list[tuple[int, str, str]] = []   # (line, enclosing function, name expression)
        self.functions: set[str] = set()                    # qualified names of every function defined
        self.site_only: set[int] = set()  # requests omitted from the dependency inventory
        self.typing_names: dict[str, str] = {}
        self.lazy_policy_unknown: list[int] = []            # imports whose laziness the closure cannot tell

    def scan(self, tree: ast.AST) -> None:
        if isinstance(tree, ast.Module):
            # Several whole-module checks share this traversal. Effects in
            # nested functions matter even for the first top-level guard.
            nodes = list(ast.walk(tree))
            self.future_annotations = any(isinstance(s, ast.ImportFrom) and not s.level and s.module == "__future__"
                                          and any(a.name == "annotations" for a in s.names) for s in tree.body)
            self.ev.platform = _unwritten_facts(self.ev.platform, tree, nodes)
            self.ev.reflective = _reflective(nodes)
            if self.ev.reflective:
                # The two reviewed Windows flag updates in the installed
                # subprocess.py cannot affect its earlier msvcrt probe.
                if (self.module != "subprocess" or self.source != Path(sysconfig.get_path("stdlib")) / "subprocess.py"
                        or _reflective(nodes, pinned_subprocess=True)):
                    self.omitted = ()
                self.asyncio_package = False
                facts = self.ev.platform.facts
                if "sys.implementation.name" in facts:
                    self.ev.platform = replace(self.ev.platform,
                                               facts={k: v for k, v in facts.items() if k != "sys.implementation.name"})
            source_dir = self.source.parent if self.source else None
            self.menv = _ModuleEnv(self.ev, tree, nodes, self.omitted, self.asyncio_package, source_dir)
            self.typing_names = {a.asname or a.name: a.name for s in tree.body
                                 if isinstance(s, ast.ImportFrom) and not s.level and s.module == "typing"
                                 for a in s.names if a.name in ("TypeVar", "Generic")
                                 and self.menv.bindings[a.asname or a.name] == 1}
        self._children(tree, _Ctx())

    # -- context tracking -----------------------------------------------------------------
    def _children(self, node: ast.AST, ctx: _Ctx) -> None:
        for child in ast.iter_child_nodes(node):
            self._visit(child, ctx)

    def _guard(self, node: ast.If | ast.IfExp | ast.While, ctx: _Ctx) -> object:
        if self.menv is not None and node in self.menv.truth:
            return self.menv.truth[node]          # module level: the names bound so far
        env: dict[str, object] = dict(self.menv.final) if self.menv is not None else {"__name__": self.ev.module}
        for name in ctx.local:
            env.pop(name, None)
        return self.ev.truth(node.test, env)

    @staticmethod
    def _branches(t: object, ctx: _Ctx) -> tuple[_Ctx, _Ctx]:
        """Contexts of the body and the else branch under a guard whose truth is t."""
        if t is True:
            return ctx, ctx._replace(dead=True)
        if t is False:
            return ctx._replace(dead=True), ctx
        return ctx._replace(guarded=True), ctx._replace(guarded=True)

    def _lazy_binding(self, node: ast.Import | ast.ImportFrom, module: str, ctx: _Ctx) -> _Ctx:
        """PEP 810, per imported module: `lazy import`, or a module-level import (outside `try`
        and class bodies) of a module in the __lazy_modules__ in effect at that statement."""
        if getattr(node, "is_lazy", 0):
            return ctx._replace(first_use=True)
        if ctx.lazy or ctx.qual or ctx.in_try or self.menv is None:
            return ctx
        policy = self.menv.lazy_policy.get(node, frozenset())
        if policy is UNKNOWN:
            self.lazy_policy_unknown.append(node.lineno)
            return ctx
        assert isinstance(policy, frozenset)
        return ctx._replace(first_use=True) if module in policy else ctx

    @staticmethod
    def _qual(ctx: _Ctx, name: str) -> str:
        if not ctx.qual:
            return name
        return f"{ctx.qual}.<locals>.{name}" if ctx.func == ctx.qual and ctx.func else f"{ctx.qual}.{name}"

    def _type_params(self, params: list[ast.type_param], ctx: _Ctx) -> _Ctx:
        if params:
            ctx = ctx._replace(local=ctx.local | _type_param_names(params))
            for param in params:
                self._visit(param, ctx)
        return ctx

    def _visit(self, node: ast.AST, ctx: _Ctx) -> None:
        if isinstance(node, ast.AnnAssign):
            self._visit(node.target, ctx)
            if node.value is not None:
                self._visit(node.value, ctx)
            # Only simple module and class annotations have an evaluator.
            if node.simple and not self.future_annotations and (not ctx.func or ctx.qual != ctx.func):
                self._visit(node.annotation, ctx)
            return
        if isinstance(node, ast.arg) and self.future_annotations:
            return
        if isinstance(node, ast.TypeAlias):
            self._visit(node.value, self._type_params(node.type_params, ctx))
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                self._add_dotted(alias.name, self._lazy_binding(node, alias.name, ctx), node.lineno)
            return
        if isinstance(node, ast.ImportFrom):
            self._add_from(node, ctx)
            return
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
            if node.value.id not in ctx.local and self.typing_names.get(node.value.id) == "Generic":
                self._typing_request(node, ctx)
        if isinstance(node, ast.Call):
            if (isinstance(node.func, ast.Name) and node.func.id not in ctx.local
                    and self.typing_names.get(node.func.id) == "TypeVar"
                    and any(k.arg == "bound" and not (isinstance(k.value, ast.Constant) and k.value.value is None)
                            for k in node.keywords)):
                self._typing_request(node, ctx)
            self._maybe_dynamic(node, ctx)
            self._children(node, ctx)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # The first iterable runs in the outer scope. All targets are
            # local throughout the rest, including later generator clauses.
            local = set(ctx.local)
            for gen in node.generators:
                local.update(_names_in(gen.target))
            comp = ctx._replace(local=frozenset(local))
            for i, gen in enumerate(node.generators):
                self._visit(gen.iter, comp if i else ctx)
                self._visit(gen.target, comp)
                for test in gen.ifs:
                    self._visit(test, comp)
            if isinstance(node, ast.DictComp):
                self._visit(node.key, comp)
                if node.value is not None:  # PEP 798 also allows {**d for d in ds}
                    self._visit(node.value, comp)
            else:
                self._visit(node.elt, comp)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            # decorators and defaults run at definition time; the body runs later
            for part in getattr(node, "decorator_list", []):
                self._visit(part, ctx)
            if not isinstance(node, ast.Lambda):
                ctx = self._type_params(node.type_params, ctx)
                if node.returns and not self.future_annotations:
                    self._visit(node.returns, ctx)
            self._visit(node.args, ctx)
            q = self._qual(ctx, node.name if not isinstance(node, ast.Lambda) else "<lambda>")
            self.functions.add(q)
            # the body runs when called: a handler around the definition does not cover the call
            inner = ctx._replace(lazy=True, optional=False, in_try=False, local=ctx.local | _locals_of(node),
                                 qual=q, func=q)
            for stmt in node.body if isinstance(node.body, list) else [node.body]:
                self._visit(stmt, inner)
            return
        if isinstance(node, ast.ClassDef):
            # the class body runs at definition time, with its own names shadowing the module's
            for part in node.decorator_list:
                self._visit(part, ctx)
            if node.type_params:
                # CPython asks typing for the implicit Generic base.
                self._typing_request(node, ctx)
                ctx = self._type_params(node.type_params, ctx)
            for part in [*node.bases, *(k.value for k in node.keywords)]:
                self._visit(part, ctx)
            class_names = ctx.local | _locals_of(node)
            if self.menv is not None:
                # Private names in this class and its methods are mangled.
                # A metaclass can also prepopulate the entire namespace.
                prefix = "_" + node.name.lstrip("_") + "__"
                custom = any(k.arg in ("metaclass", None) for k in node.keywords)
                class_names |= frozenset(k for k in self.menv.final if custom or k.startswith(("__", prefix)))
            inner = ctx._replace(local=class_names, qual=self._qual(ctx, node.name))
            for stmt in node.body:
                self._visit(stmt, inner)
            return
        if isinstance(node, (ast.If, ast.IfExp)):
            self._visit(node.test, ctx)
            body_ctx, else_ctx = self._branches(self._guard(node, ctx), ctx)
            for part in node.body if isinstance(node.body, list) else [node.body]:
                self._visit(part, body_ctx)
            for part in node.orelse if isinstance(node.orelse, list) else [node.orelse]:
                self._visit(part, else_ctx)
            return
        if isinstance(node, ast.While):
            self._visit(node.test, ctx)
            t = self._guard(node, ctx)
            body_ctx, else_ctx = self._branches(t, ctx)
            if t is True:
                else_ctx = ctx._replace(guarded=True)  # runs only if the loop ends normally
            for stmt in node.body:
                self._visit(stmt, body_ctx)
            for stmt in node.orelse:
                self._visit(stmt, else_ctx)
            return
        if isinstance(node, ast.Match):
            self._visit(node.subject, ctx)
            for case in node.cases:
                self._visit(case, ctx._replace(guarded=True))
            return
        if isinstance(node, (ast.Try, ast.TryStar)):
            optional = any(_handler_catches_import_error(h) for h in node.handlers)
            tctx = ctx._replace(in_try=True)
            for stmt in node.body:
                self._visit(stmt, tctx._replace(optional=True) if optional else tctx)
            for h in node.handlers:                  # a handler runs only when the body failed
                self._visit(h, tctx._replace(guarded=True))
            blocked = isinstance(node, ast.Try) and _omitted_probe(node, self.omitted)
            for stmt in node.orelse:
                self._visit(stmt, tctx._replace(dead=True) if blocked else tctx)
            for stmt in node.finalbody:
                self._visit(stmt, tctx)
            return
        if isinstance(node, (ast.With, ast.AsyncWith)):
            suppressing = any(_is_suppress_import_error(item.context_expr) for item in node.items)
            for item in node.items:
                self._visit(item, ctx)
            for stmt in node.body:
                self._visit(stmt, ctx._replace(optional=True) if suppressing else ctx)
            return
        self._children(node, ctx)

    # -- edge construction ----------------------------------------------------------------
    @staticmethod
    def _cls(ctx: _Ctx) -> str:
        if ctx.dead:
            return DEAD
        if ctx.first_use:
            return FIRST_USE
        if ctx.optional:
            return OPTIONAL
        if ctx.lazy:
            return LAZY
        return GUARDED if ctx.guarded else EAGER

    def _add_dotted(self, dotted: str, ctx: _Ctx, line: int) -> None:
        parts = dotted.split(".")
        for i in range(1, len(parts) + 1):
            self.edges.append((".".join(parts[:i]), self._cls(ctx), line, ctx.func))

    def _typing_request(self, node: ast.ClassDef | ast.Call | ast.Subscript, ctx: _Ctx) -> None:
        # A generic class adds a dependency unless it is in typing itself.
        # TypeVar and Generic uses already have an explicit from-import.
        if self.module == "typing" or not isinstance(node, ast.ClassDef):
            self.site_only.add(len(self.edges))
        self._add_dotted("typing", ctx, node.lineno)

    def _add_from(self, node: ast.ImportFrom, ctx: _Ctx) -> None:
        if node.level == 0:
            base = node.module or ""
        else:
            try:
                base = importlib.util.resolve_name("." * node.level + (node.module or ""), self.package)
            except (ImportError, ValueError):
                return
        if base == "__future__":
            # CPython still calls the importer for a compiler directive.
            # Preserve the closure's exclusion of directives as dependencies.
            self.site_only.add(len(self.edges))
            self._add_dotted(base, ctx, node.lineno)
            return
        ctx = self._lazy_binding(node, base, ctx)
        if base:
            self._add_dotted(base, ctx, node.lineno)
        for alias in node.names:
            if alias.name == "*":
                continue
            candidate = f"{base}.{alias.name}" if base else alias.name
            kind, _ = classify(candidate)
            if kind != "missing":
                self.edges.append((candidate, self._cls(ctx), node.lineno, ctx.func))

    def _maybe_dynamic(self, node: ast.Call, ctx: _Ctx) -> None:
        fn = node.func
        name = None
        if isinstance(fn, ast.Name) and fn.id in ("__import__", "import_module"):
            name = fn.id                  # also `from importlib import import_module; import_module(x)`
        elif isinstance(fn, ast.Attribute) and fn.attr == "import_module":
            name = "import_module"
        elif (isinstance(fn, ast.Attribute) and fn.attr == "__import__"
              and isinstance(fn.value, ast.Name) and fn.value.id == "builtins"):
            name = fn.attr
        if name is None:
            return
        first = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "name"), None)
        if first is None:
            return
        target = _literal_string(first)
        if target is not None:
            if target.startswith("."):
                try:
                    target = importlib.util.resolve_name(target, self.package)
                except (ImportError, ValueError):
                    return
            # inside a function the import runs when it is called, as an import statement there would
            cls = DEAD if ctx.dead else OPTIONAL if ctx.optional else LAZY if ctx.lazy else DYNAMIC
            for parent in _dotted(target):               # importing a.b imports a first
                self.edges.append((parent, cls, node.lineno, ctx.func))
        elif not ctx.dead:
            self.dynamic_unknown.append((node.lineno, ctx.func, ast.unparse(first)))


def _handler_catches_import_error(handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    names: list[str] = []
    for n in ast.walk(handler.type):
        if isinstance(n, ast.Name):
            names.append(n.id)
        elif isinstance(n, ast.Attribute):
            names.append(n.attr)
    return any(n in IMPORT_ERROR_NAMES for n in names)


def _is_suppress_import_error(expr: ast.AST) -> bool:
    if not isinstance(expr, ast.Call):
        return False
    fn = expr.func
    fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
    if fname != "suppress":
        return False
    for arg in expr.args:
        for n in ast.walk(arg):
            if isinstance(n, ast.Name) and n.id in IMPORT_ERROR_NAMES:
                return True
            if isinstance(n, ast.Attribute) and n.attr in IMPORT_ERROR_NAMES:
                return True
    return False


def _dotted(name: str) -> list[str]:
    """`a.b.c` -> a, a.b, a.b.c: importing a submodule imports every parent package first."""
    parts = name.split(".")
    return [".".join(parts[:i]) for i in range(1, len(parts) + 1)]


def site_key(func: str, expr: str) -> str:
    """The [dynamic] key of an import with a computed name: its function and name expression."""
    return f"{func or '<module>'}: {expr}"


@dataclass
class Scan:
    edges: list[Edge] = field(default_factory=list)
    dynamic_unknown: list[tuple[int, str, str]] = field(default_factory=list)   # (line, function, expression)
    functions: set[str] = field(default_factory=set)
    lazy_policy_unknown: list[int] = field(default_factory=list)
    site_only: set[int] = field(default_factory=set)


def _inside(func: str, replaced: Collection[str]) -> bool:
    return any(func == f or func.startswith(f + ".") for f in replaced)


def scan_module(name: str, path: str, platform: Platform, replaced: Collection[str] = (), as_main: bool = False,
                *, omitted: Collection[str] = ()) -> Scan:
    """Edges of one module. Imports inside a function in `replaced` become REPLACED edges.
    `as_main`: the module is a program's entry script, so `__name__ == "__main__"` (A4-1)."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8", errors="replace"), filename=path)
    except SyntaxError:
        return Scan()
    scanner = _Scanner(name, _is_package_path(path), platform, as_main, omitted=omitted, source=Path(path),
                       asyncio_package=name == "asyncio" and Path(path) == STDLIB_DIR / "asyncio" / "__init__.py")
    scanner.scan(tree)
    edges = [Edge(name, t, REPLACED if _inside(f, replaced) else c, line, f) for (t, c, line, f) in scanner.edges]
    unknown = [(line, f, x) for (line, f, x) in scanner.dynamic_unknown if not _inside(f, replaced)]
    return Scan(edges, unknown, scanner.functions, scanner.lazy_policy_unknown, scanner.site_only)


# ------------------------------------------------------------------------------------------
# Dynamic observation
# ------------------------------------------------------------------------------------------

def observe_runtime_imports(roots: list[str], blocked: list[str] | tuple[str, ...] = (),
                            search: list[str] | tuple[str, ...] = ()) -> dict[str, list[str]]:
    """Import every root in a fresh isolated interpreter, with the omitted modules blocked so that
    their importers take the fallback paths phase 1 takes; return what each root pulled in.
    `search` goes first on sys.path (a target program's own directories)."""
    code = r"""
import json, sys
roots = json.loads(sys.argv[1])
search = json.loads(sys.argv[3])
sys.path[0:0] = search
blocked = json.loads(sys.argv[2])
for name in blocked:
    sys.modules[name] = None      # an omission resolves to ImportError, as in phase 1
before = set(sys.modules)
result = {}
for r in roots:
    prior = set(sys.modules)
    try:
        __import__(r)
    except Exception as exc:
        # D-20. Lib/ssl.py propagates its missing extension. Count what stayed loaded.
        if not (r == "ssl" and not search and "_ssl" in blocked
                and isinstance(exc, ModuleNotFoundError) and exc.name == "_ssl"):
            result[r] = ["<import failed: %s: %s>" % (type(exc).__name__, exc)]
            continue
    result[r] = sorted(set(sys.modules) - prior)
print(json.dumps({"baseline": sorted(before), "per_root": result}))
"""
    proc = subprocess.run(
        [sys.executable, "-I", "-c", code, json.dumps(roots), json.dumps(list(blocked)), json.dumps(list(search))],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise SystemExit(f"runtime observation failed:\n{proc.stderr}")
    data = json.loads(proc.stdout)
    per_root: dict[str, list[str]] = data["per_root"]
    return per_root


def observe_program_run(program: Program, blocked: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Run a target program as its harness does (`__main__`, its arguments, its directory), with the
    omitted modules blocked; return every module it loaded. This covers execution, not just import
    (review 2026-11-01, A4-1); the static scan covers the paths this run does not take."""
    # The script runs in a fresh __main__ module with compile() and exec(), not runpy, which would
    # import modules of its own (pkgutil) after the snapshot and blame them on the program.
    code = r"""
import json, sys
driver, argv, search, blocked, out = json.loads(sys.argv[1])
sys.path[0:0] = search
for name in blocked:
    sys.modules[name] = None
with open(driver, encoding="utf-8") as f:
    source = f.read()
main = type(sys)("__main__")
main.__file__ = driver
before = set(sys.modules)
sys.modules["__main__"] = main
sys.argv = [driver, *argv]
failure = None
try:
    exec(compile(source, driver, "exec"), main.__dict__)
except SystemExit:
    pass
except BaseException as exc:  # report, never hide
    failure = "%s: %s" % (type(exc).__name__, exc)
loaded = sorted(set(sys.modules) - before)
with open(out, "w", encoding="utf-8") as f:
    json.dump({"loaded": loaded, "failure": failure}, f)
"""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp, "loaded.json")
        args = [str(program.driver), list(program.argv), [str(d) for d in program.dirs], list(blocked), str(out)]
        subprocess.run([sys.executable, "-I", "-c", code, json.dumps(args)], cwd=program.cwd or program.dirs[0],
                       capture_output=True, text=True, check=False, timeout=600)
        if not out.exists():
            return [f"<run failed: no result from {program.driver.name}>"]
        data = json.loads(out.read_text(encoding="utf-8"))
    loaded: list[str] = data["loaded"]
    return loaded + ([f"<run failed: {data['failure']}>"] if data["failure"] else [])


# ------------------------------------------------------------------------------------------
# Closure
# ------------------------------------------------------------------------------------------

def compute_closure(manifest: Manifest, program: Program | None = None) -> tuple[dict[str, ModuleInfo], list[str]]:
    """The closure of the manifest's roots, or of one target program."""
    if program is None:
        return _compute_closure(manifest, None)
    search = [str(d) for d in program.dirs]
    sys.path[0:0] = search
    importlib.invalidate_caches()
    try:
        return _compute_closure(program.manifest_for(manifest), program)
    finally:
        del sys.path[:len(search)]
        for name in [m for m, mod in sys.modules.items() if program.owns(getattr(mod, "__file__", None))]:
            del sys.modules[name]


def _ssl_extension(info: ModuleInfo, edge: Edge) -> bool:
    """D-20. Only the pinned ssl.py propagates an unguarded omission to its callers."""
    return (info.name == "ssl" and info.status == "compiled" and info.path == str(STDLIB_DIR / "ssl.py")
            and edge.cls == EAGER and edge.target == "_ssl")


def _compute_closure(manifest: Manifest, program: Program | None) -> tuple[dict[str, ModuleInfo], list[str]]:
    infos: dict[str, ModuleInfo] = {}
    problems: list[str] = []
    roots = [program.root, *program.includes()] if program else manifest.roots
    queue: deque[tuple[str, str | None]] = deque((r, None) for r in roots)

    def supported(name: str) -> bool:
        return name in manifest.supported or (program is not None and program.owns(classify(name)[1]))
    processed: set[str] = set()
    optional_outside: dict[str, set[str]] = {}
    lazy_outside: dict[str, set[tuple[str, int, str]]] = {}
    functions: dict[str, set[str]] = {}
    unknown_sites: dict[str, list[tuple[int, str, str]]] = {}
    lazy_policy_unknown: dict[str, list[int]] = {}

    def ensure(name: str, reached_by: str | None) -> ModuleInfo:
        info = infos.get(name)
        if info is None:
            kind, path = classify(name)
            status = PROGRAM if program is not None and program.owns(path) else manifest.status_of(name)
            info = ModuleInfo(name=name, kind=kind, path=path, reached_by=reached_by, status=status)
            infos[name] = info
            # core and shim modules are provided by the runtime: their real source is not scanned,
            # but a shim written in Python is (its imports run)
            shim_source = SHIM_SOURCES / f"{name}.py"
            if info.status == "shim" and shim_source.exists():
                kind, path = "source", str(shim_source)
                info.kind, info.path = kind, path     # the lock names the source that was scanned (A6)
            if (info.status not in ("core", "shim") or shim_source.exists()) and kind in ("source", "frozen") and path:
                scan = scan_module(name, path, manifest.platform, manifest.replaced.get(name, set()),
                                   as_main=program is not None and name == program.root,
                                   omitted=manifest.omissions.get(name, set()) - manifest.supported)
                info.edges = [e for i, e in enumerate(scan.edges) if i not in scan.site_only]
                info.dynamic_unknown_lines = [line for line, _, _ in scan.dynamic_unknown]
                functions[name] = scan.functions
                unknown_sites[name] = scan.dynamic_unknown
                if scan.lazy_policy_unknown:
                    lazy_policy_unknown[name] = scan.lazy_policy_unknown
                # the modules a reviewed computed import must reach in phase 1 ([dynamic])
                for key, targets in sorted(manifest.dynamic.get(name, {}).items()):
                    func = key.partition(": ")[0]
                    for t in targets:
                        info.edges += [Edge(name, p, DYNAMIC, 0, "" if func == "<module>" else func)
                                       for p in _dotted(t)]
        return info

    def drain() -> None:
        """Process the queue to a fixed point. Every edge is accounted for, whether or not its
        target was reached before (review 2026-11-01, G2 3.1)."""
        while queue:
            name, reached_by = queue.popleft()
            if name in processed:
                continue
            processed.add(name)
            info = ensure(name, reached_by)
            for e in info.edges:
                if _ssl_extension(info, e) and e.target in manifest.omissions.get(name, set()):
                    continue
                follow = e.cls in FOLLOWED_CLASSES
                if e.cls in (LAZY, OPTIONAL):
                    if supported(e.target):
                        follow = True
                    elif e.cls == LAZY:
                        lazy_outside.setdefault(e.importer, set()).add((e.target, e.line, e.func))
                    else:
                        optional_outside.setdefault(e.importer, set()).add(e.target)
                # DEAD: never executed on the target platform; REPLACED: inside a function an
                # adaptation replaces. Both kept in the lock, never followed
                if follow and e.target not in processed:
                    queue.append((e.target, f"{e.importer}:{e.cls}:{e.line}"))

    drain()
    # dynamic observation, the omitted modules blocked: anything that loads at import time and
    # was not seen statically is processed like any other module (review 2026-11-01, A3-1)
    blocked = sorted({t for ts in manifest.omissions.values() for t in ts})
    if program is not None:
        observed = {program.root: observe_program_run(program, blocked)}
    else:
        observed = observe_runtime_imports(roots, blocked)
    for root, loaded in observed.items():
        for mod in loaded:
            if mod.startswith("<import failed"):
                problems.append(f"root {root}: {mod}")
            elif mod not in processed:
                queue.append((mod, f"{root}:{RUNTIME}:0"))
    drain()

    # problems
    for name, info in sorted(infos.items()):
        if info.status == "excluded":
            problems.append(f"{name}: excluded module reached as required (via {info.reached_by})")
        elif info.status == "missing-from-manifest" and info.kind != "missing":
            problems.append(f"{name} [{info.kind}]: required but not in manifest (via {info.reached_by})")
        elif info.kind == "missing" and info.status == "missing-from-manifest":
            problems.append(f"{name}: not importable on this platform and not declared (via {info.reached_by})")
        # consistency: a source module listed as mapped, or an extension listed as compiled
        if info.status == "compiled" and info.kind not in ("source", "frozen", "namespace"):
            problems.append(f"{name}: listed as compiled but is {info.kind}")
        if info.status == "mapped" and info.kind in ("source", "frozen"):
            problems.append(f"{name}: listed as mapped but has Python source ({info.path})")
    for importer, targets in sorted(optional_outside.items()):
        declared = manifest.omissions.get(importer, set())
        for t in sorted(targets):
            if t not in declared:      # also when t is missing here: absence is not a decision (A3-2)
                problems.append(f"{importer}: optional import of {t} outside the manifest and not declared in [omissions]")
    # ImportError guards (review log D-3) and the missing extension ssl propagates.
    optional_edges = {(e.importer, e.target) for i in infos.values() for e in i.edges if e.cls == OPTIONAL or _ssl_extension(i, e)}
    for importer, omitted in sorted(manifest.omissions.items()):
        if importer not in infos:
            continue
        for t in sorted(omitted):
            if (importer, t) not in optional_edges:
                problems.append(f"{importer}: [omissions] lists {t}, which {importer} does not import under an "
                                f"ImportError guard (an import dead on the target needs no entry; a lazy one "
                                f"belongs in [lazy_unsupported])")
    for importer, lazy_targets in sorted(lazy_outside.items()):
        declared = manifest.lazy_unsupported.get(importer, set())
        for t, line, _func in sorted(lazy_targets):
            if t in declared:
                continue
            problems.append(f"{importer}:{line}: lazy import of {t} outside the manifest; add {t} to the manifest "
                            f"or declare the importing function unsupported in [lazy_unsupported]")
    # an omitted or lazily unsupported module must really be outside the manifest
    for table, entries in (("[omissions]", manifest.omissions), ("[lazy_unsupported]", manifest.lazy_unsupported)):
        for importer, targets in sorted(entries.items()):
            for t in sorted(targets & manifest.supported):
                problems.append(f"{table} lists {t} for {importer}, but the manifest provides {t} "
                                f"({manifest.status_of(t)}): remove one of the two")
    for importer, declared in sorted(manifest.lazy_unsupported.items()):
        if importer in infos:
            stale = declared - {t for t, _, _ in lazy_outside.get(importer, set())}
            for t in sorted(stale - manifest.supported):
                problems.append(f"[lazy_unsupported] lists {t} for {importer}, which {importer} does not import "
                                f"inside a function")
    # [replaced]: functions an adaptation replaces; they must exist, and the adaptation must be named
    for module, funcs in sorted(manifest.replaced.items()):
        if module not in infos:
            if program is None:                  # a program's closure need not reach every module phase 1 adapts
                problems.append(f"[replaced] names {module}, which the closure does not reach")
            continue
        if module not in manifest.adaptations:
            problems.append(f"[replaced] names functions of {module}, which has no entry in [adaptations]")
        for f in sorted(funcs - functions.get(module, set())):
            problems.append(f"[replaced] names {module}.{f}, which {module} does not define")
    # [dynamic]: every import with a computed name has been reviewed, site by site (A3-5)
    for module, sites in sorted(unknown_sites.items()):
        reviewed = manifest.dynamic.get(module, {})
        for line, func, expr in sites:
            key = site_key(func, expr)
            if key not in reviewed:
                problems.append(f"{module}:{line}: import with a computed name; review it and add {json.dumps(key)} = "
                                f"[the modules it must reach in phase 1] under [dynamic.{_toml_key(module)}]")
    for module, reviewed in sorted(manifest.dynamic.items()):
        if program is not None and module not in infos:
            continue                      # a program reaches part of the manifest by design
        present = {site_key(f, x) for _, f, x in unknown_sites.get(module, [])}
        for key in sorted(set(reviewed) - present):
            problems.append(f"[dynamic.{_toml_key(module)}] reviews {json.dumps(key)}, which "
                            f"{'is not a site in ' + module if module in infos else 'the closure does not reach'}")
    # a declaration for a module the closure does not reach is stale or misspelt (review 2026-11-01, G3 3.1)
    if program is None:
        for table, entries in (("[omissions]", manifest.omissions), ("[lazy_unsupported]", manifest.lazy_unsupported)):
            for importer in sorted(entries):
                if importer not in infos:
                    problems.append(f"{table} has an entry for {importer}, which the closure does not reach")
    else:
        for table in ("omissions", "lazy_unsupported", "dynamic"):
            for module in sorted(cast(dict[str, object], program.tables.get(table, {}))):
                if module not in infos:
                    problems.append(f"[{program.name}.closure.{table}] has an entry for {module}, which the closure "
                                    f"does not reach")
    for module, lines in sorted(lazy_policy_unknown.items()):
        problems.append(f"{module}: __lazy_modules__ is not a literal list assigned at module level, so the closure "
                        f"cannot tell whether the imports at lines {', '.join(map(str, lines))} are lazy (PEP 810)")
    statuses = {"compiled": manifest.compiled, "mapped": manifest.mapped, "core": manifest.core,
                "shim": set(manifest.shim), "excluded": manifest.excluded}
    for module in sorted(set().union(*statuses.values())):
        listed = [k for k, v in statuses.items() if module in v]
        if len(listed) > 1:
            problems.append(f"{module} is listed under {' and '.join(listed)}: a module has one status")
    unreached = sorted(m for m in manifest.supported - manifest.core if m not in infos)
    if unreached and program is None:     # a program reaches a part of the manifest by design
        problems.append(f"note: {len(unreached)} manifest entries never reached: "
                        f"{', '.join(unreached[:12])}{'...' if len(unreached) > 12 else ''}")
    return infos, problems


def unsupported_functions(infos: dict[str, ModuleInfo], manifest: Manifest) -> dict[str, list[str]]:
    """The functions [lazy_unsupported] refuses: calling one raises the milestone-naming error on
    every path through it (spec section 7). An import inside a nested helper refuses the outermost
    function that contains it, the one a program can name (review 2026-11-01, G2 3.4.3)."""
    out: dict[str, set[str]] = {}
    for name, info in infos.items():
        declared = manifest.lazy_unsupported.get(name, set())
        for e in info.edges:
            if e.cls == LAZY and e.target in declared and e.target not in manifest.supported:
                out.setdefault(name, set()).add(e.func.partition(".<locals>.")[0])
    return {k: sorted(v) for k, v in sorted(out.items())}


def _toml_key(name: str) -> str:
    return json.dumps(name) if "." in name else name


def _stdlib_relative(path: str | None) -> str | None:
    """Paths in the lock are relative to the standard library (or, for a target program's own
    code, to the repository), so the lock is the same on every machine that runs the pinned build."""
    if path is None:
        return None
    for base in (STDLIB_DIR, REPO):
        try:
            return str(Path(path).resolve().relative_to(base.resolve()))
        except ValueError:
            continue
    return path


def _source_lines(info: ModuleInfo) -> int:
    if info.path is None or info.kind not in ("source", "frozen"):
        return 0
    return len(Path(info.path).read_text(encoding="utf-8", errors="replace").splitlines())


def increments(results: dict[str, tuple[Program, dict[str, ModuleInfo]]],
               manifest: Manifest) -> dict[str, dict[str, object]]:
    """The phase-1 increments as closures of the target programs (review log D-2, D-7 and D-10):
    each phase-1 stage (1a.1, 1a.2, 1a.3) is what its program reaches in the manifest beyond the
    stages before it; "1a" is their sum, 1c the rest of the manifest. "later" reports what the
    programs after phase 1 reach beyond 1a. Each lists its modules with their status and lines."""
    def reached(program_infos: dict[str, ModuleInfo]) -> dict[str, ModuleInfo]:
        return {n: i for n, i in program_infos.items() if i.status in MANIFEST_STATUSES}
    stages = sorted({p.stage for p, _ in results.values() if p.in_phase1})
    out: dict[str, dict[str, object]] = {}
    phase1: dict[str, ModuleInfo] = {}
    def describe(mods: dict[str, ModuleInfo]) -> dict[str, object]:
        by_status: dict[str, int] = {}
        for i in mods.values():
            by_status[i.status] = by_status.get(i.status, 0) + 1
        return {"modules": len(mods), "by_status": dict(sorted(by_status.items())),
                "compiled_source_lines": sum(_source_lines(i) for i in mods.values() if i.status == "compiled"),
                "list": {n: mods[n].status for n in sorted(mods)}}
    for stage in stages:
        mods: dict[str, ModuleInfo] = {}
        for program, infos in results.values():
            if program.stage == stage:
                mods.update({n: i for n, i in reached(infos).items() if n not in phase1})
        out[stage] = describe(mods) | {"targets": sorted(n for n, (p, _) in results.items() if p.stage == stage)}
        phase1.update(mods)
    out["1a"] = describe(phase1)
    rest = {n: manifest.status_of(n) for n in sorted(manifest.supported) if n not in phase1}
    out["1c"] = {"modules": len(rest), "list": rest}
    later: dict[str, ModuleInfo] = {}
    for program, infos in results.values():
        if not program.in_phase1:
            later.update({n: i for n, i in reached(infos).items() if n not in phase1})
    out["later"] = describe(later) | {"targets": sorted(n for n, (p, _) in results.items() if not p.in_phase1)}
    return out


# ------------------------------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------------------------------

def _lock(manifest: Manifest, infos: dict[str, ModuleInfo], errors: list[str], notes: list[str], pinned: bool,
          roots: list[str]) -> dict[str, object]:
    running = ".".join(map(str, sys.version_info[:3]))
    return {
        "python": running,
        "pinned": pinned,
        "authoritative": pinned,
        "build": sys.version,
        "stdlib_dir": "lib/python" + ".".join(map(str, sys.version_info[:2])) + " (paths below are relative to it)",
        "roots": roots,
        "platform": manifest.platform.facts | {
            "builtin_modules_present": sorted(manifest.platform.builtin_present),
            "builtin_modules_absent": sorted(manifest.platform.builtin_absent),
        },
        "module_count": len(infos),
        "errors": errors,
        "notes": notes,
        "unsupported_functions": unsupported_functions(infos, manifest),
        "modules": {
            n: {k: v for k, v in asdict(i).items() if k not in ("edges", "path")} | {
                "path": _stdlib_relative(i.path),
                "edges": [asdict(e) for e in i.edges],
            }
            for n, i in sorted(infos.items())
        },
    }


def _targets_main(args: argparse.Namespace, manifest: Manifest, pinned: bool) -> int:
    names = list(tomllib.loads(TARGETS_FILE.read_text(encoding="utf-8"))) if args.all_targets else [args.target]
    out_dir = REPO / "targets" / "closure"
    out_dir.mkdir(exist_ok=True)
    results: dict[str, tuple[Program, dict[str, ModuleInfo]]] = {}
    summary: dict[str, object] = {}
    errors_of: dict[str, list[str]] = {}
    for name in names:
        program = Program.load(name)
        infos, problems = compute_closure(manifest, program)
        problems += [f"[platform]: {m}" if pinned else f"note: [platform]: {m} (unpinned run)"
                     for m in manifest.platform.mismatches()]
        notes = [p for p in problems if p.startswith("note:")]
        errors = [p for p in problems if not p.startswith("note:")]
        (out_dir / f"{name}.lock.json").write_text(
            json.dumps(_lock(program.manifest_for(manifest), infos, errors, notes, pinned, [program.root]), indent=1) + "\n",
            encoding="utf-8")
        results[name] = (program, infos)
        by_status: dict[str, int] = {}
        for i in infos.values():
            by_status[i.status] = by_status.get(i.status, 0) + 1
        summary[name] = {"level": program.level, "stage": program.stage, "by_status": dict(sorted(by_status.items())), "errors": errors}
        errors_of[name] = errors
        if not args.quiet:
            print(f"{name:24} {program.stage:6} {len(infos):4} modules  "
                  + "  ".join(f"{s} {c}" for s, c in sorted(by_status.items()))
                  + (f"\n{'':24} {len(errors)} problem(s): " + "; ".join(errors) if errors else ""))
    if args.all_targets:
        running = ".".join(map(str, sys.version_info[:3]))
        incs = increments(results, manifest)
        data = {"python": running, "authoritative": pinned, "targets": summary, "increments": incs}
        (REPO / "targets" / "closure-summary.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        if not args.quiet:
            for inc, d in incs.items():
                print(f"increment {inc}: {d['modules']} modules"
                      + (f", {d['compiled_source_lines']} compiled source lines, {d['by_status']}" if "by_status" in d else ""))
            print("wrote targets/closure/*.lock.json and targets/closure-summary.json")
    # phase 1 must be closed: a phase-1 target's problem fails the run; a later one's is reported
    open_phase1 = [n for n in names if results[n][0].in_phase1 and errors_of[n]]
    if open_phase1:
        print(f"open: {', '.join(open_phase1)}", file=sys.stderr)
    return 1 if open_phase1 else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--manifest", type=Path, default=Path("manifest.toml"))
    ap.add_argument("--out", type=Path, default=Path("closure.lock.json"))
    ap.add_argument("--allow-unpinned", action="store_true", help="run on a Python other than the pinned reference build")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--target", help="one target program of targets/targets.toml (its lock goes to targets/closure/)")
    ap.add_argument("--all-targets", action="store_true",
                    help="every target, then targets/closure-summary.json with the phase-1 increments")
    args = ap.parse_args(argv)

    manifest = Manifest.load(args.manifest)
    running = ".".join(map(str, sys.version_info[:3]))
    pinned = running == manifest.python
    if not pinned and not args.allow_unpinned:
        print(f"closure: refusing to run on Python {running}; the manifest is pinned to {manifest.python} "
              f"(use --allow-unpinned for a non-authoritative run)", file=sys.stderr)
        return 2

    if args.target or args.all_targets:
        return _targets_main(args, manifest, pinned)
    infos, problems = compute_closure(manifest)
    # the guards were evaluated with the [platform] facts and the observation ran here: they must agree
    for m in manifest.platform.mismatches():
        problems.append(f"[platform]: {m}" if pinned else f"note: [platform]: {m} (unpinned run)")
    notes = [p for p in problems if p.startswith("note:")]
    errors = [p for p in problems if not p.startswith("note:")]

    lock = _lock(manifest, infos, errors, notes, pinned, manifest.roots)
    args.out.write_text(json.dumps(lock, indent=1, sort_keys=False) + "\n", encoding="utf-8")

    if not args.quiet:
        by_status: dict[str, int] = {}
        for i in infos.values():
            by_status[i.status] = by_status.get(i.status, 0) + 1
        print(f"closure of {len(manifest.roots)} roots: {len(infos)} modules on Python {running}"
              f"{'' if pinned else '  [UNPINNED, non-authoritative]'}")
        for s, c in sorted(by_status.items()):
            print(f"  {s:24} {c}")
        for n in notes:
            print(f"  {n}")
        if errors:
            print(f"\n{len(errors)} problem(s):")
            for e in errors:
                print(f"  - {e}")
        print(f"\nwrote {args.out}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
