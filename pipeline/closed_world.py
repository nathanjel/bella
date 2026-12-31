"""The modules a program can import, found at build time (spec section 8: a closed world).

The build compiles the entry module and every module an import in it can reach, found as CPython
3.15.2's import system finds them for `python program.py`:
* sys.path[0] is the program's directory;
* a built-in or frozen module of the pinned interpreter comes first (BuiltinImporter and
  FrozenImporter precede the path finder), so a file of the program's with such a name is never
  imported;
* in a directory, a package (`name/__init__.py`) comes before a module (`name.py`), and a
  directory without `__init__.py` is a namespace package;
* a submodule is searched in its parent package's directory;
* after the program's directory comes the standard library, as `closure.lock.json` knows it: a
  module of status `compiled`, or a shim whose source is ours (decision P-1: a stage compiles its
  target's whole closure). What the runtime provides (`core`, `mapped`) is not compiled here, and a
  shim not written yet is refused by name when imported.

What an import can reach is read from each module's source: every import statement in it,
function-local and conditional ones included (an import that never runs costs only its
compilation), each `from` name that may be a submodule, what `from pkg import *` imports (the names
of the package's `__all__`, or every submodule when its `__all__` is computed), and `__import__`,
`import_module` or `find_spec` with literal arguments. A name found nowhere is the runtime's to refuse (a
standard-library module it does not have) or ModuleNotFoundError (one that is not installed), when
the import runs. The manifest's omissions behave as not installed (spec section 7).
"""
from __future__ import annotations

import _imp
import ast
import io
import json
import os
import pkgutil
import sys
import tokenize
import tomllib
from dataclasses import dataclass
from functools import cache
from importlib.machinery import PathFinder
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STDLIB = Path(os.path.dirname(os.__file__)).resolve()
FROZEN = frozenset(_imp._frozen_module_names())  # type: ignore[attr-defined]  # CPython's; no stub
FIRST = frozenset(sys.builtin_module_names) | FROZEN   # found before sys.path
# the library modules a C module of CPython's imports itself (PyImport_ImportModule), which no Python text shows the build: the
# runtime imports them as the C does, so a program that reaches the C module has them compiled even when no
# module of its own or the library's imports them (an `import _decimal` without `decimal`). _decimal.c: numbers, collections and
# collections.abc at its exec, _pydecimal for a format specification libmpdec does not take (dec_format)
C_IMPORTS: dict[str, tuple[str, ...]] = {
    "_decimal": ("numbers", "collections", "collections.abc", "_pydecimal"),
    # Modules/_asynciomodule.c, module_init. Also needed for a direct import of the accelerator.
    "_asyncio": ("asyncio", "asyncio.events", "asyncio.base_futures", "asyncio.exceptions", "asyncio.base_tasks",
                 "asyncio.coroutines", "traceback", "weakref"),
}


def read_source(path: Path) -> str:
    """A module's text as CPython reads it: its PEP 263 cookie or BOM, universal newlines. The cookie counts on the first two
    lines as the tokenizer counts lines, a carriage return alone ending one too. importlib.util.decode_source is these steps
    but for that: its tokenize.detect_encoding reads lines by the line feed alone, so a file whose lines end in carriage
    returns is one long first line to it, and a cookie anywhere in a file that begins with a comment decided the encoding
    (RL-610)."""
    data = path.read_bytes()
    try:
        encoding = tokenize.detect_encoding(io.BytesIO(data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")).readline)[0]
        return io.IncrementalNewlineDecoder(None, True).decode(data.decode(encoding))
    except (UnicodeDecodeError, LookupError) as exc:
        raise SyntaxError(f"{path}: {exc}") from exc


@dataclass(frozen=True)
class ProgramModule:
    name: str
    path: Path | None              # None: a namespace package (refused when imported, step 3b)
    package: bool                  # an __init__.py: its directory is __path__
    frozen: bool = False           # CPython finds it frozen: FrozenImporter's spec, `<frozen name>` frames
    origin: Path | None = None     # a shim's `__file__`: the standard library's file it stands for
    portions: tuple[Path, ...] = ()  # a namespace package's directories, in search order, for the refusal


@cache
def library_modules() -> dict[str, tuple[Path, Path]]:
    """The standard-library modules the build compiles: name -> (source, the file CPython has)."""
    data = json.loads((ROOT / "closure.lock.json").read_text(encoding="utf-8"))
    out: dict[str, tuple[Path, Path]] = {}
    for name, m in data["modules"].items():
        path = m.get("path")
        if not path:
            continue                   # an alias a module makes itself (os.path, collections.abc), or the runtime's
        if m["status"] == "compiled":
            out[name] = (STDLIB / path, STDLIB / path)
        elif m["status"] == "shim" and path.startswith("runtime/"):
            cpython = name.replace(".", "/") + ".py"
            out[name] = (ROOT / path, STDLIB / cpython)
    return out


def unbuilt_submodules(modules: list[ProgramModule]) -> list[str]:
    """RL-1143 (the author's decision of 2026-12-03, A): the submodules the pinned CPython has of each standard-library package
    the build compiles, where the build has none of them; importing one stops by name, as importing a module of the standard
    library the build lacks does, where it was a ModuleNotFoundError a program could take a fallback for. Not `encodings`,
    whose codecs outside phase 1 are not installed (D-20: the codec search takes their ModuleNotFoundError), nor a module the
    manifest omits (not installed either), nor a shim's package."""
    known = {m.name for m in modules}
    omitted = omitted_modules()
    library = library_modules()
    out: list[str] = []
    for m in modules:
        if not m.package or m.name == "encodings" or m.name not in library:
            continue
        source, cpython = library[m.name]
        if source != cpython:                    # a shim stands for this package
            continue
        for info in pkgutil.iter_modules([str(cpython.parent)]):
            name = f"{m.name}.{info.name}"
            if name not in known and name not in omitted:
                out.append(name)
    return sorted(out)


@cache
def startup_modules() -> tuple[str, ...]:
    """What the runtime imports before the program's first line, as CPython's start-up does (_PyCodec_InitRegistry): `encodings`, what
    its body imports, and the phase-1 codecs its search function finds by a computed name (the manifest's [dynamic.encodings])."""
    manifest = tomllib.loads((ROOT / "manifest.toml").read_text(encoding="utf-8"))
    found = ["encodings", "codecs", "encodings.aliases"]
    for names in manifest.get("dynamic", {}).get("encodings", {}).values():
        found.extend(names)
    return tuple(found)


@cache
def omitted_modules() -> frozenset[str]:
    """The manifest's omissions: not installed, as far as a program can tell (spec section 7)."""
    manifest = tomllib.loads((ROOT / "manifest.toml").read_text(encoding="utf-8"))
    return frozenset(t for targets in manifest.get("omissions", {}).values() for t in targets)


def _package_of(name: str, package: bool) -> str | None:
    """What __package__ is for a module the import system loaded (spec.parent)."""
    if name == "__main__":
        return None
    return name if package else name.rpartition(".")[0]


def _resolve(name: str, package: str | None, level: int) -> str | None:
    """importlib._bootstrap._resolve_name: None where the import raises ImportError."""
    if level == 0:
        return name or None
    if not package:
        return None
    bits = package.rsplit(".", level - 1)
    if len(bits) < level:
        return None
    return f"{bits[0]}.{name}" if name else bits[0]


def _argument(call: ast.Call, position: int, keyword: str) -> ast.expr | None:
    if len(call.args) > position:
        return call.args[position]
    return next((k.value for k in call.keywords if k.arg == keyword), None)


def _literal_str(node: ast.expr | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _literal_strs(node: ast.expr | None) -> tuple[str, ...] | None:
    """A list or tuple of string literals; None for anything else."""
    if not isinstance(node, (ast.List, ast.Tuple)):
        return None
    out = [_literal_str(e) for e in node.elts]
    return None if None in out else tuple(e for e in out if e is not None)


def _called_import(call: ast.Call, package: str | None) -> tuple[str, tuple[str, ...]] | None:
    """What `__import__`, `import_module` or `find_spec` with literal arguments needs, by whatever
    name it is reached (`builtins.__import__`, `il.import_module`, `from importlib import
    import_module`). A call of something else of that name only costs a compilation."""
    f = call.func
    called = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
    name = _literal_str(_argument(call, 0, "name"))
    if name is None:
        return None
    if called == "__import__":
        level = _argument(call, 4, "level")
        base = _resolve(name, package, level.value if isinstance(level, ast.Constant) and isinstance(level.value, int) else 0)
        return None if base is None else (base, _literal_strs(_argument(call, 3, "fromlist")) or ())
    if called in ("import_module", "find_spec"):
        dots = len(name) - len(name.lstrip("."))
        if not dots:
            return name, ()
        anchor = _argument(call, 1, "package")
        known = package if isinstance(anchor, ast.Name) and anchor.id == "__package__" else _literal_str(anchor)
        base = _resolve(name[dots:], known, dots)
        return None if base is None else (base, ())
    return None


def _imports(tree: ast.Module, package: str | None) -> list[tuple[str, tuple[str, ...]]]:
    """Each absolute name an import may load, with the names a `from` import asks of it (`*` too)."""
    out: list[tuple[str, tuple[str, ...]]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(alias.name, ()) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = _resolve(node.module or "", package, node.level)
            if base is not None:
                out.append((base, tuple(a.name for a in node.names)))
        elif isinstance(node, ast.ClassDef) and node.type_params:
            # _Py_subscript_generic asks typing for the implicit Generic base
            # (tools/closure.py, _typing_request). The class statement does the import.
            out.append(("typing", ()))
        elif isinstance(node, ast.Call):
            called = _called_import(node, package)
            if called is not None:
                out.append(called)
    return out


def _all_names(tree: ast.Module) -> tuple[str, ...] | None:
    """The names a package's `__all__` holds, as far as its source says: None when one of them is
    computed. A module without `__all__` has none: `import *` then loads no submodule."""
    names: list[str] = []
    for node in ast.walk(tree):
        values: list[ast.expr | None] = []
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            values.append(node.value)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)) and isinstance(node.target, ast.Name) and node.target.id == "__all__":
            values.append(node.value)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                and node.func.value.id == "__all__":
            if node.func.attr == "extend":
                values.append(_argument(node, 0, ""))
            elif node.func.attr in ("append", "insert"):
                item = node.args[-1] if node.args else None
                values.append(ast.List(elts=[item]) if item is not None else None)
        for value in values:
            literal = _literal_strs(value)
            if literal is None:
                return None
            names += literal
    return tuple(names)


def _submodules(m: ProgramModule) -> list[str]:
    """Every module a package has, by file or by the lock: what a computed `__all__` may name."""
    assert m.path is not None
    if m.origin is not None or m.path.is_relative_to(STDLIB):
        return [n for n in library_modules() if n.startswith(m.name + ".") and "." not in n[len(m.name) + 1:]]
    tails = [p.stem for p in m.path.parent.glob("*.py") if p.name != "__init__.py"]
    tails += [p.name for p in m.path.parent.iterdir() if p.is_dir() and p.name != "__pycache__"]
    return [f"{m.name}.{t}" for t in sorted(tails) if t.isidentifier()]


def _regular_in_stdlib(name: str) -> bool:
    """A top-level name the standard library has as a module or package: on a later sys.path entry,
    it wins over a directory without __init__.py (a namespace package needs no regular module of
    that name anywhere on the path)."""
    spec = PathFinder.find_spec(name, [str(STDLIB), str(STDLIB / "lib-dynload")])
    return spec is not None and spec.origin is not None


def search_roots(program: Path) -> list[Path]:
    """Where a top-level module of the program's own is looked for, in sys.path's order: the program's directory, then
    PYTHONPATH's entries as CPython reads them when the build runs (a vendored package's directory, targets/run_targets.py)."""
    roots = [program.resolve().parent]
    for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep):
        if entry:
            roots.append(Path(entry).resolve())
    return roots


@cache
def program_policy(directory: Path) -> dict[str, dict[str, list[str]]]:
    """The program's registry of computed imports (spec section 8): the `[dynamic]` table of the nearest `bella.toml` above the
    program, in the manifest's shape (module -> {"function: name expression" -> the modules the lookup must find}). The
    repository's own `bella.toml` serves its programs (the targets, the examples)."""
    for d in (directory, *directory.parents):
        policy = d / "bella.toml"
        if policy.is_file():
            table = tomllib.loads(policy.read_text(encoding="utf-8")).get("dynamic", {})
            return {module: {site: list(names) for site, names in sites.items()} for module, sites in table.items()}
    return {}


@cache
def program_includes(directory: Path) -> tuple[str, ...]:
    """The modules the program's policy lists to include (spec section 8; Question 78, 2026-11-30): `[closure] include` of the
    nearest `bella.toml` above the program, each compiled into the program with what it imports, as if the main program imported
    it. Compiled in is not imported: the module runs when the program first imports it, as in CPython (struct, which CPython
    imports to compare two views whose formats differ, is the case that asked for it), so the list changes only what an import
    can find. A value that is not a list of absolute module names is an error of the policy, said by the build."""
    for d in (directory, *directory.parents):
        policy = d / "bella.toml"
        if policy.is_file():
            table = tomllib.loads(policy.read_text(encoding="utf-8")).get("closure", {})
            names = table.get("include", []) if isinstance(table, dict) else table
            if not isinstance(names, list) or not all(isinstance(n, str) and all(p.isidentifier() for p in n.split(".")) for n in names):
                raise ValueError(f"{policy}: [closure] include must be a list of module names (\"struct\", \"email.mime.text\"), "
                                 f"not {names!r}")
            return tuple(names)
    return ()


# where a program's policy says nothing: 32 MiB of address space, memory only as the program uses it (the author, 2026-12-02:
# once a recursion of Python calls ran on segments of its own and the containers' repr was the runtime's C++, the final
# round's A1; 32 is the least on which the repr of nested lists, tuples, dicts and frozensets and == of nested lists reach
# CPython's depths on its 8 MiB, measured; a deque's repr, a prelude's, does not; 64 MiB from 2026-12-01, 256 before)
MAIN_STACK_MIB = 32
MAIN_STACK_MIB_MOST = 1 << 20   # 1 TiB: more is no stack a process could have, and a number the runtime need not hold (RL-885)


@cache
def program_main_stack(directory: Path) -> int:
    """The size of the stack the program runs on, in MiB: `[platform] main_stack_mib` of the nearest `bella.toml` above the
    program; 32 where there is no policy or it does not say (the runtime keeps to the process's hard limit and stays on the
    process's stack where that is no smaller: core.cpp)."""
    for d in (directory, *directory.parents):
        policy = d / "bella.toml"
        if policy.is_file():
            platform = tomllib.loads(policy.read_text(encoding="utf-8")).get("platform", {})
            if "main_stack_mib" not in platform:
                return MAIN_STACK_MIB                # the policy says nothing: the default
            value = platform["main_stack_mib"]
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAIN_STACK_MIB_MOST:
                raise ValueError(f"{policy}: [platform] main_stack_mib must be a whole number of MiB from 1 to {MAIN_STACK_MIB_MOST}, "
                                 f"not {value!r}")
            return value
    return MAIN_STACK_MIB


def find_program_modules(program: Path, also: tuple[str, ...] = ()) -> list[ProgramModule]:
    """Every module of the program's own an import can reach, in the order they were found, and the modules the program's policy
    says its computed imports must find (`program_policy`), reached from the modules whose sites they are. `also`: modules
    CPython imports for the main program without its text asking (`warnings`, when its compiler warns of that text at each
    start), found as if the main program imported them; and the modules the program's policy lists to include
    (`program_includes`), found so too, one the build cannot compile being an error of the policy."""
    roots = search_roots(program)
    dynamic = program_policy(program.resolve().parent)
    included = program_includes(program.resolve().parent)
    found: dict[str, ProgramModule] = {}
    absent: set[str] = set()
    queue: list[ProgramModule] = []

    def find(name: str) -> ProgramModule | None:
        if name in found:
            return found[name]
        if name in absent:
            return None
        if not name or name.startswith(".") or name.endswith(".") or ".." in name:
            absent.add(name)                   # no file has an empty name: ModuleNotFoundError when imported
            return None
        parent, _, tail = name.rpartition(".")
        wheres: list[Path] = []
        library_parent = False
        if parent:
            p = find(parent)
            library_parent = p is not None and p.path is not None and (p.origin is not None or p.path.is_relative_to(STDLIB))
            if p is not None and p.path is not None and p.package and not library_parent and name not in FIRST:
                wheres = [p.path.parent]       # FrozenImporter takes a dotted name whatever its parent's path says
        elif name not in FIRST:
            wheres = roots
        result: ProgramModule | None = None
        for where in wheres:
            if (where / tail / "__init__.py").is_file():
                result = ProgramModule(name, (where / tail / "__init__.py").resolve(), True)
            elif (where / f"{tail}.py").is_file():
                result = ProgramModule(name, (where / f"{tail}.py").resolve(), False)
            elif (where / tail).is_dir() and tail.isidentifier() and (parent or not _regular_in_stdlib(tail)):
                portions = dict.fromkeys((root / tail).resolve() for root in wheres if (root / tail).is_dir()
                                         and not (root / tail / "__init__.py").is_file())
                result = ProgramModule(name, None, True, portions=tuple(portions))
            if result is not None:
                break
        if result is None and (not parent or library_parent or name in FROZEN):
            library = library_modules().get(name)
            if library is not None:
                source, origin = library
                result = ProgramModule(name, source.resolve(), source.name == "__init__.py" or origin.name == "__init__.py",
                                       name in FROZEN, origin if source != origin else None)
        if result is None:
            absent.add(name)
            for target in C_IMPORTS.get(name, ()):
                parts = target.split(".")
                for i in range(1, len(parts) + 1):
                    find(".".join(parts[:i]))
            return None
        found[name] = result
        queue.append(result)
        return result

    def star(m: ProgramModule) -> None:
        """`from m import *` imports what m's __all__ names (_handle_fromlist)."""
        assert m.path is not None
        names = _all_names(ast.parse(read_source(m.path), str(m.path)))
        for full in (_submodules(m) if names is None else [f"{m.name}.{x}" for x in names]):
            parts = full.split(".")
            for i in range(1, len(parts) + 1):
                find(".".join(parts[:i]))

    def scan(source: Path, name: str, package: bool) -> None:
        tree = ast.parse(read_source(source), str(source))
        for target, fromlist in _imports(tree, _package_of(name, package)):
            parts = target.split(".")
            for i in range(1, len(parts) + 1):
                find(".".join(parts[:i]))
            m = found.get(target)
            if m is not None and m.package and m.path is not None:
                for x in fromlist:
                    if x == "*":
                        star(m)
                    else:
                        find(f"{target}.{x}")

    scan(program, "__main__", False)
    for target in also:
        parts = target.split(".")
        for i in range(1, len(parts) + 1):
            find(".".join(parts[:i]))
    for target in included:
        parts = target.split(".")
        for i in range(1, len(parts) + 1):
            if find(".".join(parts[:i])) is None:
                raise ValueError(f"bella.toml: [closure] include names {target!r}, which the build cannot compile into the program: "
                                 f"{'.'.join(parts[:i])!r} is neither a module of the program's own nor one of phase 1's library "
                                 f"(closure.lock.json)")
    done = 0
    while done < len(queue):
        m = queue[done]
        done += 1
        if m.path is not None:
            scan(m.path, m.name, m.package)
        for names in dynamic.get(m.name, {}).values():   # the computed imports of this module's reviewed sites
            for target in names:
                parts = target.split(".")
                for i in range(1, len(parts) + 1):
                    find(".".join(parts[:i]))
    # the start-up modules themselves, after the program's own closure is complete, so that what they would import later (codecs.open's
    # `warnings`, and the world behind it) is not compiled into every program: a lazy import of theirs the program does not reach otherwise
    # stops by name, as any uncompiled module does
    for name in startup_modules():
        find(name)
    return queue


def namespace_of(name: str) -> str:
    """The C++ namespace a module is emitted into: injective (`.` is `_0`, `_` is `_1`)."""
    if name == "__main__":
        return "bella::m_main"
    out = []
    for c in name:
        if c == ".":
            out.append("_0")
        elif c == "_":
            out.append("_1")
        elif c.isascii() and c.isalnum():
            out.append(c)
        else:
            out.append(f"_2{ord(c):06x}")
    return "bella::mod_" + "".join(out)
