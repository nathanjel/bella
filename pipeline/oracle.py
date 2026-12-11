"""The type oracle (phase 2's C1; the author's decisions of 2026-12-09, `docs/DECISIONS.md`): the pinned mypy, run in-process on a
program's own modules with `make lint`'s configuration for dialect programs (strict, `warn_unreachable`, `disallow_any_explicit`),
refuses a program it rejects, and gives each expression of those modules the type the L2 vocabulary has for mypy's.

* The modules it binds are the program's own: the main file and the modules found under its directory. A module found through
  PYTHONPATH (a vendored package, `targets/run_targets.py`) is a dependency: mypy reads it for its signatures, silently, as
  `make lint` reads the target drivers' imports (`--follow-imports=silent`), and it is neither checked nor typed.
* A type is an upper bound (`docs/l2.md` section 8, decision 3): `int` admits `bool` and a subclass of either, `float` an `int`
  too (PEP 484's numeric promotion, which mypy applies). The vocabulary is closed: `int`, `float`, `str`, `bytes`, `bool`,
  `NoneType`, and `list[T]`, `set[T]`, `dict[K, V]`, `tuple[T, ...]` and `tuple[A, B, ...]` over it; a Literal is its base type;
  a plain class of the program's own modules at a module's top level, `module.Class` (`__main__` for the main program's; the
  author's later, brought forward for the methods row by Question 87, 2026-12-11, in its thinnest form: `_program_class`);
  everything else is `object`.
* A type reaches an `ast` node by matching mypy's tree to the `ast` of the same text (`attach`): by the node's kind, its operator
  or name, its start, and the order of the ends among nodes that share all three. Spans alone do not match: mypy's end leaves
  out a closing parenthesis, and nested operators share a start. A node with no match keeps no type, which is `object`.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from mypy import build as mypy_build
from mypy import types as mt
from mypy.main import process_options
from mypy.modulefinder import BuildSource
from mypy.nodes import Expression, MemberExpr, NameExpr, OpExpr, TypeInfo, UnaryExpr
from mypy.server.subexpr import get_subexpressions

from pipeline.l1 import grammar as L
from pipeline.typevocab import OBJECT, Typed

if TYPE_CHECKING:
    from pipeline.closed_world import ProgramModule

# "off": no types, no refusal: the test suite's builds of its ad-hoc programs, which are no dialect programs (the author's answer
# of 2026-12-09, "Test-only switch"); the tests' package and conftest.py set it, a test of the oracle clears it
SWITCH = "BELLA_ORACLE"
FLAGS = ("--strict", "--warn-unreachable", "--disallow-any-explicit", "--follow-imports=silent", "--python-version", "3.15")
MAIN_PREFIX = "bella_main_"                      # main_name's: the main program's module, `__main__` to the vocabulary
SCALARS = {"builtins.int": "int", "builtins.float": "float", "builtins.str": "str", "builtins.bytes": "bytes", "builtins.bool": "bool"}


class CheckerRefusal(L.DialectError):
    """The checker rejects the program's own code: the input contract (design section 2) refuses the build."""


def _program_class(info: TypeInfo, own: Mapping[str, str]) -> str | None:
    """A class of the program's own modules as the vocabulary names it (`module.Class`, the main program's module `__main__`), or
    None: only a plain class at a module's top level whose MRO is such classes and `object` (no protocol, enum, named tuple,
    typed dict, NewType, type variable, declared metaclass or base mypy does not know: the thinnest form, phase 2's C1 brought
    forward for the methods row, Question 87)."""
    for c in info.mro:
        if c.fullname == "builtins.object":
            continue
        if (c.module_name not in own or c.fullname != f"{c.module_name}.{c.name}" or c.is_protocol or c.is_enum or c.is_newtype
                or c.is_named_tuple or c.tuple_type is not None or c.typeddict_type is not None or c.type_vars
                or c.declared_metaclass is not None or c.fallback_to_any):
            return None
    return f"{own[info.module_name]}.{info.name}"


def l2_type(t: mt.Type, own: Mapping[str, str] | None = None) -> str:
    """The vocabulary's type for mypy's: the nominal built-in types with their arguments, a Literal's base, a class of the
    program's own modules (`own`: mypy's names of the modules, each with the name the program knows it by), else `object`."""
    p = mt.get_proper_type(t)
    if isinstance(p, mt.LiteralType):
        p = p.fallback
    if isinstance(p, mt.NoneType):
        return "NoneType"
    if isinstance(p, mt.TupleType):
        if p.partial_fallback.type.fullname != "builtins.tuple":
            return OBJECT                        # a NamedTuple's class: a program's class
        return "tuple[" + (", ".join(l2_type(a, own) for a in p.items) if p.items else "()") + "]"
    if isinstance(p, mt.Instance):
        name = p.type.fullname
        if name in SCALARS:
            return SCALARS[name]
        if own and not p.args and name not in ("builtins.object",):
            named = _program_class(p.type, own)
            if named is not None:
                return named
        args = [l2_type(a, own) for a in p.args]
        if name in ("builtins.list", "builtins.set") and len(args) == 1:
            return f"{name.removeprefix('builtins.')}[{args[0]}]"
        if name == "builtins.dict" and len(args) == 2:
            return f"dict[{args[0]}, {args[1]}]"
        if name == "builtins.tuple" and len(args) == 1:
            return f"tuple[{args[0]}, ...]"
    return OBJECT


def _mypy_detail(e: Expression) -> str:
    if isinstance(e, NameExpr | MemberExpr):
        return e.name
    if isinstance(e, OpExpr | UnaryExpr):
        return e.op
    return ""


def typed_expressions(tree: object, types: dict[Expression, mt.Type], own: Mapping[str, str] | None = None) -> list[Typed]:
    """Every expression of a module's mypy tree that has a type, in the vocabulary (`own`: l2_type's)."""
    out: list[Typed] = []
    seen: set[int] = set()
    for e in get_subexpressions(tree):           # type: ignore[arg-type]
        t = types.get(e)
        if t is None or id(e) in seen or e.line < 0 or e.end_line is None or e.end_column is None:
            continue
        seen.add(id(e))
        out.append(Typed(type(e).__name__, _mypy_detail(e), e.line, e.column, e.end_line, e.end_column, l2_type(t, own)))
    return out


# ---- the run ----

def check(own: list[tuple[str, Path]], search: list[Path]) -> dict[Path, list[Typed]]:
    """mypy over the program's own modules (`own`: module name and file; the main program's, `main_name`), the dependencies
    found on `search` read silently. Refuses the program when mypy reports an error; else each own file's typed expressions.

    No incremental cache, so about a second for each build: a module mypy finds unchanged in its cache is not analysed again and
    has no types to give, and a verdict came to depend on what had passed through the cache before (C-7-32's ignore, accepted
    alone, refused after other programs; 2026-12-09). Each run is the same run."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        _, options = process_options([*FLAGS, "--config-file", "", "--no-incremental", "--cache-dir", os.devnull, "-c", "pass"])
    options.export_types = True
    options.preserve_asts = True
    options.mypy_path = [str(p) for p in search]
    sources = [BuildSource(str(path), name, None) for name, path in own]
    result = mypy_build.build(sources, options)
    if any(": error:" in line for line in result.errors):   # a note alone (an ignored error's) refuses nothing, as mypy's own exit
        raise CheckerRefusal("the type checker rejects the program (the input contract, design section 2):\n  " + "\n  ".join(result.errors))
    out: dict[Path, list[Typed]] = {}
    known = {name: "__main__" if name.startswith(MAIN_PREFIX) else name for name, _ in own}
    for name, path in own:
        state = result.graph.get(name)
        if state is not None and state.tree is not None:
            out[path] = typed_expressions(state.tree, result.types, known)
    return out


def main_name(program: Path) -> str:
    """The name mypy knows a main program by: one of its own per file, as a module of the program's may be called `__main__`
    nowhere else."""
    return MAIN_PREFIX + hashlib.sha256(str(program.resolve()).encode()).hexdigest()[:16]


def own_modules(program: Path, modules: Iterable[ProgramModule]) -> list[tuple[str, Path]]:
    """The program's own modules: the main file (`main_name`) and those of `modules` found under its directory, which are neither
    the standard library's nor frozen nor a shim's. A module found through PYTHONPATH is a dependency's."""
    from pipeline.closed_world import STDLIB
    where = program.resolve().parent
    own = [(main_name(program), program.resolve())]
    for m in modules:
        if m.path is not None and not m.frozen and m.origin is None and m.path.is_relative_to(where) and not m.path.is_relative_to(STDLIB):
            own.append((m.name, m.path))
    return own


def program_types(program: Path, modules: Iterable[ProgramModule]) -> dict[Path, list[Typed]]:
    """The oracle's run for a program: its own modules checked, refused on an error, and typed; none under the tests' switch."""
    if os.environ.get(SWITCH) == "off":
        return {}
    from pipeline.closed_world import search_roots
    return check(own_modules(program, modules), search_roots(program))


def main(argv: list[str]) -> int:
    """`python -m pipeline.oracle PROGRAM`: the program's types as JSON (pipeline/oracle_apart.py)."""
    import dataclasses
    import json
    from pipeline.closed_world import find_program_modules
    program = Path(argv[0])
    try:
        typed = program_types(program, find_program_modules(program))
    except CheckerRefusal as exc:
        print(json.dumps({"refused": str(exc)}))
        return 0
    print(json.dumps({"types": {str(p): [dataclasses.astuple(t) for t in rows] for p, rows in typed.items()}}))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
