"""The modules eval1 runs (Gate 0 task 4, step A4).

CPython's own import machinery stays in charge: sys.modules, packages, relative imports,
partially initialised modules, __spec__ and the import lock are the interpreter's. A meta-path
finder placed first hands eval1 the modules it should execute. A module's source is found as
CPython's path finder finds it, and lowered through the frontend; `exec_module` then runs its
L1 body with the module's own __dict__ as globals, as CPython's loader execs its code.

Which modules eval1 runs:
* "program" (the default): every module whose source is outside the standard library: the
  program's own modules, a conformance case's fixtures, vendored packages. The standard library
  and the core and mapped modules are the host's.
* "closure": the program's modules, and also every standard-library module the lock lists as
  compiled, plus the shims written in Python (runtime/shims), whose source replaces CPython's,
  and the program's own modules and vendored packages the lock lists (status "program").
  Every one of those is lowered before the program starts (decision P-1: a stage compiles its
  whole closure), so the frontend never runs while program code is running. (In "program" mode a program's module is
  lowered when it is first imported; nothing on that path imports, so an __import__ hook the
  program installed sees only the program's own imports.) Host modules of the
  same names are taken out of sys.modules first; the host's own code keeps the module objects
  it already holds.
"""
from __future__ import annotations

import builtins
import importlib.abc
import importlib.machinery
import importlib.util
import json
import os
import sys
import types
from collections.abc import Sequence
from typing import Any

from pipeline.host import Path, __builtins__ as __builtins__
from pipeline.l1 import coroutines, grammar as L
from pipeline.l1.frontend import lower
from pipeline.l1.grammar import DialectError, Refused, Unsupported
from pipeline.l1.wf import WellFormednessError, check
from pipeline.typevocab import Typed

ROOT = Path(__file__).resolve().parents[2]
STDLIB = Path(os.path.dirname(os.__file__)).resolve()
SHIMS = ROOT / "runtime" / "shims"
TOOLING = ("pipeline", "refmodel", "tools", "validation", "conformance/harness.py")
STARTUP_ROOTS = ("codecs", "encodings", "encodings.aliases", "encodings.utf_8", "os", "linecache")


def module_names(path: Path) -> frozenset[str]:
    """What the import system binds in a module's globals before its body runs, beyond builtins
    (whose dict also holds __name__, __doc__, __package__, __loader__ and __spec__): __file__,
    and __path__ in a package's __init__."""
    return frozenset({"__file__", "__path__"} if path.name == "__init__.py" else {"__file__"})


def lower_file(path: Path, library: bool, typed: list[Typed] | None = None) -> L.Module:
    """A module lowered and checked; a library module's names are held to CPython's runtime
    resolution, not the program's compile-time rule (decision P-3, wf.check). `typed`: the oracle's expressions of a module of
    the program's own (eval2's checking mode, phase 2's C1)."""
    module = lower(path.read_bytes(), str(path), typed=typed)
    check(module, module_names(path), strict=not library)
    return module


class _LowerSource(Exception):
    pass


class _ProgramLoader(importlib.machinery.SourceFileLoader):
    """Keep importlib's cache checks and the program's compile/exec hooks.

    On a cache miss the frontend does the normal source compilation itself.
    Letting importlib compile it too would double the parser's warnings.
    """
    custom_compile = False

    def source_to_code(self, *args: Any, **kwargs: Any) -> types.CodeType:  # type: ignore[override]  # instance method on 3.15
        self.custom_compile = vars(builtins).get("compile") is not compile
        if not self.custom_compile and vars(builtins).get("exec") is exec:
            raise _LowerSource
        return super().source_to_code(*args, **kwargs)


def eval1_loader(system: ModuleSystem, fullname: str, path: Path) -> importlib.machinery.SourceFileLoader:
    """CPython's own loader for a source file, as the path finder makes it (so the module's
    __loader__ and __spec__.loader are what a program sees under CPython: its type, name and
    path), with exec_module replaced on the instance: it runs the module's L1 body under eval1
    with the module's own __dict__ as globals, as CPython's loader execs its code."""
    loader = importlib.machinery.SourceFileLoader(fullname, str(path))

    def exec_module(module: types.ModuleType) -> None:
        lowered: L.Module | None = None
        if system.mode == "program":
            reader = _ProgramLoader(fullname, str(path))
            try:
                code = reader.get_code(fullname)
            except _LowerSource:
                pass
            else:
                if code is None:
                    raise ImportError(f"cannot load module {fullname!r} when get_code() returns None")
                if vars(builtins).get("exec") is not exec:
                    # _LoaderBasics.exec_module reads the program's exec.
                    if "exec" not in vars(builtins):
                        raise NameError("name 'exec' is not defined", name="exec")
                    builtins.exec(code, module.__dict__)  # noqa: S102
                    return
                if reader.custom_compile:
                    # A program's compiler can supply different code. Use
                    # exactly that staged body, as for an explicit exec.
                    if system.interp.staged is None:
                        raise Unsupported(f"unstaged replacement compiler result for import {fullname}")
                    lowered = system.interp.staged.code(code, "exec", f"import {fullname}")
        if lowered is None:
            lowered = system.lowered(path)
        if not coroutines.enabled and coroutines.needs_sites(lowered):
            # The first async definition can be in an imported module.
            coroutines.enabled = True
        # exec() of a module's code gives its globals __builtins__ (the builtins dict)
        module.__dict__.setdefault("__builtins__", vars(builtins))
        system.interp.run_in(lowered, module.__dict__)
    loader.exec_module = exec_module  # type: ignore[method-assign]  # this instance's only
    return loader


class ModuleSystem(importlib.abc.MetaPathFinder):
    def __init__(self, interp: Any, mode: str = "program", lock: Path | None = None) -> None:
        if mode not in ("program", "closure"):
            raise ValueError(mode)
        self.interp, self.mode = interp, mode
        self.cache: dict[Path, L.Module] = {}
        self.failures: dict[Path, str] = {}
        self.typed: dict[Path, list[Typed]] = {}            # the oracle's, by file (run.py, eval2's checking mode)
        self.closure: dict[str, Path] = {}
        self.library: set[Path] = set()     # held to CPython's runtime name resolution (P-3)
        if mode == "closure":
            data = json.loads((lock or ROOT / "closure.lock.json").read_text(encoding="utf-8"))
            roots = set(data.get("roots", ()))
            for name, m in data["modules"].items():
                path = m.get("path")
                if not path:
                    continue
                if m["status"] == "compiled":
                    self.closure[name] = (STDLIB / path).resolve()
                    self.library.add(self.closure[name])
                elif m["status"] == "shim" and path.startswith("runtime/"):
                    self.closure[name] = (ROOT / path).resolve()
                    self.library.add(self.closure[name])
                elif m["status"] == "program":
                    # the driver (a root) and the vendored packages targets.toml declares: all
                    # lowered ahead (P-1); the packages are library code, by the lock's word, not
                    # by their directory's name (review 2026-11-02, G6 2.7.4, A7)
                    self.closure[name] = (ROOT / path).resolve()
                    if name not in roots:
                        self.library.add(self.closure[name])

    # ---- lowering -------------------------------------------------------------------------
    def lowered(self, path: Path) -> L.Module:
        if path in self.failures:
            raise Refused(f"{path.name}: {self.failures[path]}")
        if path not in self.cache:
            try:
                # library code (P-3): the standard library, the shims, and vendored packages; a
                # module the lock does not list (program mode has none) by where it lives
                library = path in self.library or path.is_relative_to(STDLIB) or \
                    (path not in self.closure.values() and "vendor" in path.parts)
                self.cache[path] = lower_file(path, library=library, typed=self.typed.get(path))
            except (Unsupported, DialectError, SyntaxError, WellFormednessError) as exc:
                # The bytes tokenizer raises before parsing, either in decoder setup (line
                # zero) or before the filename is attached (BOM conflict, invalid UTF-8).
                # A NUL fails before tokenization with no location tuple at all.
                # An import can catch this error. Keep its original fields and allow a retry.
                if isinstance(exc, SyntaxError) and (exc.lineno == 0 or
                        exc.args == ("source code string cannot contain null bytes",) or
                        (len(exc.args) == 2 and exc.args[1][0] is None)):
                    raise
                self.failures[path] = f"{type(exc).__name__}: {exc}"
                raise Refused(f"{path.name}: {self.failures[path]}") from None
        return self.cache[path]

    def prelower(self) -> dict[str, str]:
        """Lower the whole closure now (P-1); returns the modules that do not lower, and why."""
        failed: dict[str, str] = {}
        for name, path in sorted(self.closure.items()):
            try:
                self.lowered(path)
            except Refused:
                failed[name] = self.failures[path]
        return failed

    # ---- finding --------------------------------------------------------------------------
    def find_spec(self, fullname: str, path: Sequence[str] | None = None,
                  target: types.ModuleType | None = None) -> importlib.machinery.ModuleSpec | None:
        if fullname in self.closure:
            source = self.closure[fullname]
            is_package = source.name == "__init__.py"
            spec = importlib.util.spec_from_file_location(
                fullname, source, loader=eval1_loader(self, fullname, source),  # type: ignore[arg-type]  # CPython's own loader
                submodule_search_locations=[str(source.parent)] if is_package else None)
            return spec
        found = importlib.machinery.PathFinder.find_spec(fullname, path)
        if found is None or not found.origin or not found.origin.endswith(".py"):
            return None
        origin = Path(found.origin).resolve()
        if origin.is_relative_to(STDLIB):
            return None                               # the host's (or, in closure mode, not in the lock)
        if any(origin.is_relative_to(ROOT / own) for own in TOOLING):
            return None                               # Bella's own code, which runs eval1, stays the host's
        found.loader = eval1_loader(self, fullname, origin)
        return found

    # ---- activation -----------------------------------------------------------------------
    def activate(self, startup: list[str] | None = None) -> None:
        """Hand eval1 the imports. In closure mode the host's copies of closure modules leave
        sys.modules, and the modules CPython has imported before a program's first line
        (`startup`, in that order) are imported again, run by eval1, as the compiled runtime
        initialises them at start-up: host code that reads sys.modules (warnings, traceback)
        then finds the program's, as under CPython."""
        self.interp.load_runtime()          # the prelude, lowered and run before any program code
        self.saved: dict[str, Any] = {}
        if self.mode == "closure":
            for name in list(sys.modules):
                if name in self.closure:
                    self.saved[name] = sys.modules.pop(name)   # the program gets its own, run by eval1
        sys.meta_path.insert(0, self)
        # sys.modules lists them in no dependency order (genericpath before os); start-up itself
        # imports the codec registry's modules, then site imports os and linecache, and the
        # rest follow as their imports
        for name in STARTUP_ROOTS:
            if name in (startup or []) and name in self.closure and name not in sys.modules:
                importlib.import_module(name)

    def deactivate(self) -> None:
        """The host's modules back (to print a traceback with the host's own code)."""
        if self in sys.meta_path:
            sys.meta_path.remove(self)
        sys.modules.update(getattr(self, "saved", {}))
