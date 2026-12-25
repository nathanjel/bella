#!/usr/bin/env python3
"""bella build: a program through L2 into C++26, compiled and linked against the runtime.

    python3 pipeline/build.py PROGRAM.py [-o BINARY]           build; print the binary's path
    python3 pipeline/build.py --run PROGRAM.py [ARGS...]        build, then run it as the program
    --fidelity=exact|lean  ahead of PROGRAM.py (anywhere without --run): which build; exact when not given
    --syntax-warnings=on|off  in the same places: whether the program gives the compiler's warnings of its own text at
                              each start, as CPython does; on when not given

The program is lowered (frontend, to-anf, lifetimes, wf2) and planned by pipeline/l4/unit.py and printed by pipeline/backend/cpp.py;
the runtime library is runtime/src/*.cpp and the prelude (runtime/prelude/*.py, compiled the
same way), built once per content hash under build/compiled/ and shared by every program. Each
module of the program's own that an import can reach (pipeline/closed_world.py) is a unit of its
own, compiled once per content hash; the main unit hands the runtime their registry (spec
section 8). A construct the pipeline refuses stops the build with exit 70, as the evaluators
refuse.

A build is exact or lean (its fidelity; docs/DECISIONS.md, 2026-11-11). Exact is the default and is
CPython's behaviour up to the registered deviations (docs/deviations.toml). Lean leaves out the looks
for a signal that the units of the program and of the standard library take at a function's entry
and at a loop's turn: those units are compiled with -DBELLA_LEAN, under which bella/runtime.hpp makes
BELLA_LOOK() nothing; the text, the runtime library and the prelude are the same in both, and one
program built both ways keeps both binaries. A lean program differs in two more things, and neither
waits for a signal from outside: it starts with SIGINT as it found it, default_int_handler not
installed (where that is the default action, Ctrl-C ends the program at once and
`_thread.interrupt_main()` does nothing), and a handler is given None for its frame. The looks the
runtime library takes itself, its prelude's among them, are in both builds. All of this is one
deviation. On the command line --fidelity says which, else the environment's BELLA_FIDELITY (for the
harnesses, whose runner is this command), else exact; build() takes it as an argument and reads no
environment.

CPython compiles a main program at each start, and its compiler warns each time of what it finds doubtful in the text
(`"\\d"`, `x is 1`, an assertion of a tuple): SyntaxWarnings, on standard error, before the first statement. A compiled
program gives the same ones at its start (compiler_warnings; docs/DECISIONS.md, 2026-11-21). --syntax-warnings=off, else the
environment's BELLA_SYNTAX_WARNINGS, builds one that never gives them, which is a registered deviation (D-29); nothing else
of the program changes. The build itself, when it only builds, says them once: the main program's, and those of the
program's other modules, which CPython gives when it first compiles a module and a compiled program never.

A build that only builds says too each use of a construct the dialect excludes that it sees in those texts (spec section 4,
Question 79): `prog.py:4: E-02: sys._getframe: ...`, the line under it (pipeline/exclusions.py says what it sees). The
program is built all the same, and stops with a message that names the construct where it runs it. E-06, a module's own
binding of `__builtins__`, is refused instead.
"""
from __future__ import annotations

import builtins
import fcntl
import functools
import io
import itertools
import ast
import hashlib
import importlib.metadata
import importlib.util
import json
import marshal
import os
import shlex
import re
import shutil
import subprocess
import sys
import tokenize
import typing
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.backend.cpp import c_bytes, c_string  # noqa: E402
from pipeline.l4.control import is_in_on, local_raise_on  # noqa: E402
from pipeline.l4.joins import check_layout_on, seq_end_on  # noqa: E402
from pipeline.l4.layout import truths_on  # noqa: E402
from pipeline.l4.unit import bound_on, counted_on, emit_module, entries_on, header_macros, typed_paths, views_on  # noqa: E402
from pipeline.closed_world import FROZEN, STDLIB, ProgramModule, find_program_modules, namespace_of, omitted_modules, program_main_stack, read_source, unbuilt_submodules  # noqa: E402
from pipeline.exclusions import excluded_uses  # noqa: E402
from pipeline.l1 import grammar as L  # noqa: E402
from pipeline.l1.frontend import async_comprehension, lower  # noqa: E402
from pipeline.l1.grammar import Unsupported  # noqa: E402
from pipeline.typevocab import Typed  # noqa: E402
from pipeline.l1.staged import features, source_text  # noqa: E402
from pipeline.l2 import grammar as G  # noqa: E402
from pipeline.l2 import wf as wf2  # noqa: E402
from pipeline.l2.lifetimes import lifetimes  # noqa: E402
from pipeline.l2.bound import bound  # noqa: E402
from pipeline.l2.views import views  # noqa: E402
from pipeline.l3.doubles import double_locals_on  # noqa: E402
from pipeline.l2.lower import to_l2  # noqa: E402
from pipeline.l2.pretty import type_facts  # noqa: E402
from pipeline.staging import annotations as annotation_entries  # noqa: E402
from pipeline.staging.diagnostics import Failure, Table  # noqa: E402

REFUSED = 70
BUILD = ROOT / "build" / "compiled"
INCLUDE = ROOT / "runtime" / "include"
SOURCES = sorted((ROOT / "runtime" / "src").glob("*.cpp"))
# what the sources include beside runtime/include: generated tables and the private headers (decimal_core.hpp, unicodectype.hpp),
# part of the runtime's key, so that an edit of one alone builds the library again
INCLUDED = sorted((ROOT / "runtime" / "src").glob("*.inc")) + sorted((ROOT / "runtime" / "src").glob("*.hpp"))
# vendored C libraries built into the runtime (docs/licences.md), each with the defines its own build gives it: zlib 1.3.2, the
# pin's, for the zlib module (runtime/src/zlib.cpp); libmpdec 4.0.0, the pin's, for _decimal (runtime/src/decimal.cpp), as its
# ./configure compiles it on x86-64 (MACHINE=x64: the 64-bit configuration and the gcc inline assembler)
VENDORED: dict[Path, list[str]] = {ROOT / "runtime" / "vendor" / "zlib-1.3.2": [],
                                   ROOT / "runtime" / "vendor" / "mpdecimal-4.0.0": ["-DCONFIG_64", "-DASM", "-DNDEBUG"]}
VENDORED_C = sorted(c for d in VENDORED for c in d.glob("*.c"))
VENDORED_H = sorted(h for d in VENDORED for h in d.glob("*.h"))
assert len({c.stem for c in VENDORED_C}) == len(VENDORED_C), "two vendored units would share an object file"
# the prelude's modules, in this order, each run as the module it names (runtime/src/call.cpp, run_main)
PRELUDE = [(ROOT / "runtime" / "prelude" / "build_class.py", "builtins"), (ROOT / "runtime" / "prelude" / "builtins.py", "builtins"),
           (ROOT / "runtime" / "prelude" / "memoryview.py", "builtins"),
           (ROOT / "runtime" / "prelude" / "templatelib.py", "builtins"),
           (ROOT / "runtime" / "prelude" / "bootstrap.py", "_frozen_importlib"),
           (ROOT / "runtime" / "prelude" / "bootstrap_c.py", "_frozen_importlib:c"),   # bootstrap.py's namespace, the start's builtins
           (ROOT / "runtime" / "prelude" / "bootstrap_external.py", "_frozen_importlib_external")]
# the import system's functions in the two bootstrap preludes that have CPython's frames, with CPython's files and lines
# (tools/bootstrap_frames.py writes it, make verify checks it; Question 43, C-8-22)
BOOTSTRAP_FRAMES = ROOT / "runtime" / "prelude" / "bootstrap_frames.json"


@cache
def bootstrap_frames() -> dict[str, dict[str, dict[str, typing.Any]]]:
    table: dict[str, dict[str, dict[str, typing.Any]]] = json.loads(BOOTSTRAP_FRAMES.read_text(encoding="utf-8"))["preludes"]
    return table


@cache
def bootstrap_class_lines() -> dict[str, dict[str, int]]:
    """Each bootstrap prelude's classes of CPython's import system and the first line CPython's text gives each, its
    `__firstlineno__` (tools/bootstrap_frames.py; review F48, RL-1092)."""
    table: dict[str, dict[str, int]] = json.loads(BOOTSTRAP_FRAMES.read_text(encoding="utf-8"))["classes"]
    return table


# built-in modules CPython writes in C and this runtime in Python: compiled with the prelude, run at the
# first import (runtime/src/imports.cpp)
NATIVE_IN_PYTHON = [ROOT / "runtime" / "prelude" / "itertools.py", ROOT / "runtime" / "prelude" / "_operator.py",
                    ROOT / "runtime" / "prelude" / "_weakref.py", ROOT / "runtime" / "prelude" / "_thread.py",
                    ROOT / "runtime" / "prelude" / "_collections.py", ROOT / "runtime" / "prelude" / "_string.py",
                    ROOT / "runtime" / "prelude" / "_stat.py", ROOT / "runtime" / "prelude" / "_functools.py", ROOT / "runtime" / "prelude" / "errno.py", ROOT / "runtime" / "prelude" / "posix.py", ROOT / "runtime" / "prelude" / "_sre.py",
                    ROOT / "runtime" / "prelude" / "_codecs.py", ROOT / "runtime" / "prelude" / "_io.py",
                    ROOT / "runtime" / "prelude" / "pwd.py", ROOT / "runtime" / "prelude" / "grp.py", ROOT / "runtime" / "prelude" / "_locale.py",
                    ROOT / "runtime" / "prelude" / "zlib.py", ROOT / "runtime" / "prelude" / "_ast.py", ROOT / "runtime" / "prelude" / "_typing.py",
                    ROOT / "runtime" / "prelude" / "_json.py", ROOT / "runtime" / "prelude" / "_decimal.py", ROOT / "runtime" / "prelude" / "binascii.py",
                    ROOT / "runtime" / "prelude" / "_struct.py", ROOT / "runtime" / "prelude" / "time.py",
                    ROOT / "runtime" / "prelude" / "_math_integer.py", ROOT / "runtime" / "prelude" / "math.py", ROOT / "runtime" / "prelude" / "cmath.py", ROOT / "runtime" / "prelude" / "unicodedata.py",
                    ROOT / "runtime" / "prelude" / "_md5.py", ROOT / "runtime" / "prelude" / "_sha1.py", ROOT / "runtime" / "prelude" / "_sha2.py",
                    ROOT / "runtime" / "prelude" / "_sha3.py", ROOT / "runtime" / "prelude" / "_blake2.py", ROOT / "runtime" / "prelude" / "_hmac.py",
                    ROOT / "runtime" / "prelude" / "_csv.py", ROOT / "runtime" / "prelude" / "_contextvars.py",
                    ROOT / "runtime" / "prelude" / "_bisect.py", ROOT / "runtime" / "prelude" / "_random.py",
                    ROOT / "runtime" / "prelude" / "_statistics.py", ROOT / "runtime" / "prelude" / "_heapq.py",
                    ROOT / "runtime" / "prelude" / "_opcode.py", ROOT / "runtime" / "prelude" / "_warnings.py",
                    ROOT / "runtime" / "prelude" / "_tokenize.py", ROOT / "runtime" / "prelude" / "_suggestions.py", ROOT / "runtime" / "prelude" / "_imp.py",
                    ROOT / "runtime" / "prelude" / "atexit.py", ROOT / "runtime" / "prelude" / "_signal.py",
                    ROOT / "runtime" / "prelude" / "gc.py"]
# the runtime's own modules written in Python, compiled with the prelude and in no sys.modules: the loads of the annotate
# functions' second entry points (decision S-1), the replay's file and the compiled program's one (runtime/src/imports.cpp),
# and match's MATCH_* instructions, which eval1 and eval2 run too (runtime/src/call.cpp, load_match)
RUNTIME_PYTHON = [ROOT / "pipeline" / "staging" / "annotate_rt.py", ROOT / "runtime" / "prelude" / "match.py"]
# standard-library modules that stand for a C accelerator CPython has and the closure omits (manifest.toml [adaptations],
# datetime): CPython's C looks for signals nowhere in them, so their units have no looks, and its C functions have no
# frames, so theirs are none a program sees: not in a traceback, not counted by the recursion limit (the author's decision
# of 2026-11-26, Question 50; pipeline/backend/cpp.py). _pydecimal left the set with phase 2's B1: decimal is the C module,
# which calls _pydecimal's text for the format specifications libmpdec does not take, and CPython shows those frames;
# _pydatetime left it with B3 (2026-12-09): datetime is the C module (runtime/src/datetime.cpp), and a program that imports
# _pydatetime itself has CPython's Python module, whose frames CPython shows. The set is empty until another such module
STAND_FOR_C: frozenset[str] = frozenset()
CXX = os.environ.get("CXX", "g++")
STD = os.environ.get("CXXSTD", "c++26")
# -ffp-contract=off: a*b + c is two operations with two roundings, as the reference computes it. A compiler that
# may fuse them gives -0.0 + 0.0 another sign and rounds a subnormal differently (the runner's g++ did, in complex
# division; -mfma reproduces it): the program's numbers must not depend on what the compiler's target has.
# An exact float of ordinary size is held in the value's word (phase 2.5; runtime/include/bella/object.hpp, Obj): the default
# since 2026-12-21 (the author, Question 97). BELLA_FLOAT_WORDS=off builds without it, every float an object as before, for
# comparison and for bisecting. BELLA_CHECK_WORDS=on: the checking mode, which stops where such a word is taken for an object, or
# what is no immediate for an int (a development build's, as the model's checking is). Both are part of every unit's key.
FP_FLAGS = ["-ffp-contract=off", "-DBELLA_FLOAT_WORDS=" + ("0" if os.environ.get("BELLA_FLOAT_WORDS") == "off" else "1"),
            *(["-DBELLA_CHECK_WORDS"] if os.environ.get("BELLA_CHECK_WORDS") == "on" else [])]
# -g: the runtime's and the prelude's debug information is for a debugger alone. A program's link drops it (--strip-debug,
# below), and GCC's -g changes no instruction, so a binary is the same without it; with it the library was 1.09 GB and each
# runtime directory 2.1 GB (review A59's panel). BELLA_KEEP_DEBUG keeps it, in the library and in the program.
DEBUG_FLAGS = ["-g"] if os.environ.get("BELLA_KEEP_DEBUG") else []
RUNTIME_FLAGS = ["-O2", *DEBUG_FLAGS, "-Wall", "-Wextra", *FP_FLAGS]
VENDORED_FLAGS = ["-O2", "-w", *FP_FLAGS]          # the vendored C, with its own warnings off
# The compiled program's allocator (Question 93, 2026-12-16; docs/licences.md L-12; runtime/vendor/mimalloc-3.7.2/README.bella):
# mimalloc's single-file unit compiled as C++, so that a failed `operator new` throws std::bad_alloc, which the runtime turns into
# MemoryError (compiled as C, mimalloc's `new` aborts); with its static override, a member of the runtime library, which every
# program links whole and first, so its malloc family and operator new and delete are the process's; MI_NO_GETENV: no MIMALLOC_*
# variable changes it or makes it print. Upstream's release defines and its flags for GCC with the override. Keyed by every
# file of its tree, since the unit includes them all.
ALLOCATOR = ROOT / "runtime" / "vendor" / "mimalloc-3.7.2"
ALLOCATOR_UNIT = ALLOCATOR / "src" / "static.c"
ALLOCATOR_FLAGS = [*VENDORED_FLAGS, "-DNDEBUG", "-DMI_MALLOC_OVERRIDE", "-DMI_NO_GETENV=1", "-fno-builtin-malloc",
                   "-ftls-model=initial-exec"]             # its include directories _compile gives (no path in a key)
ALLOCATOR_FILES = sorted(f for f in ALLOCATOR.rglob("*") if f.suffix in (".c", ".h"))
# -fno-tree-pta: GCC 16's -O1 is super-linear on a long function full of temporaries with destructors.
# A 3143-line module body took over 25 minutes and 24 MB; without the analysis, 15 seconds and 1.2 MB,
# with no measurable cost at run time (fib and an object, dict and exception workload, within noise).
# --param=min-size-for-stack-sharing=0: below -O2 GCC gives each object of a function's outermost scope smaller than the
# parameter (32 bytes) a stack slot of its own for the whole function, the result of every call a Ref (8 bytes) among them,
# so a frame grew about 170 bytes a statement; at 0 they share slots as at -O2, and a frame is the size of its deepest
# statement (Question 70's cost item; with the emitter's slots, _temp_slots, a function of 80 statements went from 20,240
# bytes to 320). Stack layout only: no instruction changes what it computes.
STACK_SHARING = ["--param=min-size-for-stack-sharing=0"]
# BELLA_PROGRAM_FLAGS, BELLA_PRELUDE_FLAGS, BELLA_LIBRARY_FLAGS: flags added after a kind of unit's own (a later -O wins), for
# measuring what a level or an option gives at run time (phase 2.5; the author, 2026-12-21: the execution speed decides the level,
# a unit being compiled once and cached). They are part of the unit's key, as every flag is.
def _more(name: str) -> list[str]:
    return shlex.split(os.environ.get(name, ""))


# -Wa,-mbranches-within-32B-boundaries: no jump crosses or ends at a 32-byte boundary. On Intel's Skylake family, since the
# microcode for its jump erratum (JCC, 2019), a 32-byte block with such a jump is not served from the decoded-instruction cache,
# so a tight loop's time depended on where the linker put it: the `loop` row took 10.4 to 15.3 ms across builds of the same
# instructions. Padded: fib 13.1 to 10.8 ms, loop 12.8 to 10.6, collatz 20.1 to 17.0, the other rows and the size unchanged; no
# effect on other processors (the author, 2026-12-21, Question 98).
BRANCH_PADDING = ["-Wa,-mbranches-within-32B-boundaries"]
# -DBELLA_COUNTS_HERE: in a program's own units a handle's counts, a local's load and a condition's test are in place
# (runtime/include/bella/object.hpp, Ref): 0.4 to 0.9 of the time of phase 2.5's int and float loops for 0.4 per cent more text; in the
# library's and the preludes' units, which hold a million handles, the same would nearly double the text for no more speed.
PROGRAM_FLAGS = ["-O1", "-w", "-fno-tree-pta", *STACK_SHARING, *BRANCH_PADDING, "-DBELLA_COUNTS_HERE", *FP_FLAGS,
                 *_more("BELLA_PROGRAM_FLAGS")]
PRELUDE_FLAGS = ["-O1", *DEBUG_FLAGS, "-fno-tree-pta", *STACK_SHARING, *BRANCH_PADDING, *FP_FLAGS, *_more("BELLA_PRELUDE_FLAGS")]     # the prelude's units are lowered Python, the program's kind of code: -O2 takes GCC 16
#                                                               nine minutes on _io.py's unit alone, -O1 under a minute
# The standard library's units at -O1, as a program's: the level is chosen by run time (the author, 2026-12-21: a unit is compiled
# once and cached, so "the execution speed should decide, not compilation speed"; Question 98). Against -O0, five of the six
# targets ran 6 to 17 per cent faster (service_tricky_markdown 178 to 147 ms) and the binary was smaller (72.7 to 66.8 MB); -O2
# was no faster and a third slower to build, the preludes at -O2 gained nothing.
LIBRARY_FLAGS = ["-O1", "-w", "-fno-tree-pta", *STACK_SHARING, *BRANCH_PADDING, *FP_FLAGS, *_more("BELLA_LIBRARY_FLAGS")]
# A build's fidelity. The whole difference is this define, and only build() gives it: to the units compiled from Python
# sources that are not the prelude's (the program's, the standard library's, the staged texts) and to the main unit, which
# hands the runtime BELLA_IS_LEAN. runtime_library() takes no fidelity: the library and the prelude are one for both, so
# nothing in the headers but the macros BELLA_LOOK and BELLA_IS_LEAN may depend on the define (an inline function that did
# would be two definitions of one name, and the linker keeps either). The emitted text is the same in both, so the lowered
# cache is shared, and the three names are escaped in a program's identifiers (pipeline/l4/unit.py, _KEYWORDS).
FIDELITIES = ("exact", "lean")
SYNTAX_WARNINGS = ("on", "off")                  # --syntax-warnings: the compiler's warnings of the main program's text at each start, or never
LEAN_DEFINE = "-DBELLA_LEAN"


def _constant_names(tree: ast.Module, expr: ast.expr) -> tuple[str, ...]:
    """A `__slots__` value as the prelude writes one: a literal, a module-level name bound to one, or a sum of those."""
    if isinstance(expr, ast.Name):
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == expr.id for t in node.targets):
                return _constant_names(tree, node.value)
        raise Unsupported(f"the prelude's __slots__: {expr.id} is no constant of its module")
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        return _constant_names(tree, expr.left) + _constant_names(tree, expr.right)
    value = ast.literal_eval(expr)
    return (value,) if isinstance(value, str) else tuple(value)


@functools.cache
def prelude_state() -> frozenset[str]:
    """The names the prelude's classes declare as `__slots__`. A built-in type CPython writes in C keeps its state in the
    fields of a struct, which have no names (RL-507; the author's decision of 2026-11-20): in a prelude unit an attribute of
    one of these names is the type's own field where the object's type keeps one, and the emitter says so
    (pipeline/l4/unit.py, Policy.state). The runtime library's key holds every file read here."""
    names: set[str] = set()
    for p in [*(p for p, _ in PRELUDE), *NATIVE_IN_PYTHON, *RUNTIME_PYTHON]:
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__slots__" for t in item.targets):
                        names.update(_constant_names(tree, item.value))
    return frozenset(names - {"__dict__", "__weakref__"})


def to_cpp(source: str, filename: str, namespace: str, prelude: bool = False, mode: str = "exec",
           future: frozenset[str] = frozenset(), looks: bool = True, tree: ast.Module | None = None,
           frames: dict[str, dict[str, typing.Any]] | None = None, unseen: bool = False,
           class_lines: dict[str, int] | None = None, refuse: tuple[tuple[str, str], ...] = (),
           typed: list[Typed] | None = None, facts: list[str] | None = None) -> str:
    """`typed`: the oracle's expressions of this text (pipeline/oracle.py), for a module of the program's own; `facts`: given,
    the types its L2 carries are added to it (pipeline/l2/pretty.py type_facts)."""
    # the passes walk the tree by recursion, and a chain of operators, calls or elif branches is as deep as it is long: the
    # limit eval1's run has (pipeline/l1/run.py), and past it a refusal by name, not a traceback (review F17 #14)
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(limit, 20000))
    try:
        module: G.Module = lifetimes(to_l2(lower(source, filename, mode=mode, inherit_future=future, tree=tree, frames=frames,
                                                 class_lines=class_lines, typed=typed)))
        if views_on():
            module = views(module)
        if bound_on():
            module = bound(module)
        wf2.check(module, lifetimes=True)
        if facts is not None:
            facts.extend(type_facts(module))
        return emit_module(module, namespace, filename, prelude, looks, prelude_state() if prelude else frozenset(), unseen, refuse)
    except RecursionError:
        raise Unsupported(f"{filename}: a chain of operators, calls or branches too long for the compiler's passes") from None
    finally:
        sys.setrecursionlimit(limit)


_LINE_AT_END = re.compile(r"\(line (\d+|\?)\)$")


def refused_in[T](shown: str, lowering: typing.Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """A text's lowering, its refusal naming the file as a SyntaxError's names it: by its base name, before the line (section
    4: an exclusion is reported at the file and line that uses it; in a module the program imports the line is that file's,
    review F48, RL-1023). The exception goes on as it was raised, its message so worded."""
    try:
        return lowering(*args, **kwargs)
    except (Unsupported, L.DialectError, wf2.WellFormednessError) as exc:
        base, text = os.path.basename(shown), str(exc)
        exc.args = (_LINE_AT_END.sub(lambda m: f"({base}, line {m.group(1)})", text) if _LINE_AT_END.search(text) else f"{text} ({base})",)
        raise


@cache
def _unsupported() -> dict[str, list[str]]:
    lock: dict[str, typing.Any] = json.loads((ROOT / "closure.lock.json").read_text(encoding="utf-8"))
    return dict(lock.get("unsupported_functions", {}))


def unsupported_functions(module: str) -> tuple[tuple[str, str], ...]:
    """Library entry stops. [refused] goes to the runtime's staged text table only."""
    refused = {site.partition(":")[2]: why for site, why in _stdlib_artefact()["entry_stops"].items()
               if site.partition(":")[0] == module}
    for qual in _unsupported().get(module, ()):
        refused.setdefault(qual, f"[P2+] {module}:{qual} is not supported in phase 1 (closure.lock.json unsupported_functions)")
    return tuple(refused.items())


def lowered_unit(source: str, filename: str, namespace: str, mode: str = "exec", future: frozenset[str] = frozenset(),
                 looks: bool = True, unseen: bool = False, refuse: tuple[tuple[str, str], ...] = (),
                 typed: list[Typed] | None = None, facts: list[str] | None = None) -> str:
    """to_cpp, kept under build/compiled/lowered by what decides its text, with the types its L2 carried beside it (`facts`, for
    a typed module: a warm build says what the unit was made from): a closure's modules are
    the same for every program that imports them, and lowering them takes seconds each time. The
    compiler's macros are part of it: they decide which names the emitter escapes; and the oracle's types of a module of the
    program's own (C1), which the passes check (wf2) and the emitter will read."""
    key = _key(source.encode(), filename.encode(), namespace.encode(), mode.encode(), " ".join(sorted(future)).encode(), *_pipeline_bytes(),
               " ".join(sorted(header_macros())).encode(), b"looks" if looks else b"no looks", b"unseen" if unseen else b"seen",
               repr(refuse).encode(), repr(typed or ()).encode(), _compiler_identity(CXX), b"typed" if typed_paths() else b"boxed",
               *_ways())
    kept = BUILD / "lowered" / f"{namespace.replace('::', '_')}-{key}.cpp"
    said = kept.with_suffix(".facts")
    if kept.exists() and (not typed or said.exists()):
        if facts is not None and typed:
            facts.extend(said.read_text(encoding="utf-8").splitlines())
        return kept.read_text(encoding="utf-8")
    kept.parent.mkdir(parents=True, exist_ok=True)
    with _UnitLock(kept):                        # another build lowering it: its text, when made
        if kept.exists() and (not typed or said.exists()):
            if facts is not None and typed:
                facts.extend(said.read_text(encoding="utf-8").splitlines())
            return kept.read_text(encoding="utf-8")
        return _lower_unit(kept, said, source, filename, namespace, mode, future, looks, unseen, refuse, typed, facts)


def _lower_unit(kept: Path, said: Path, source: str, filename: str, namespace: str, mode: str, future: frozenset[str], looks: bool,
                unseen: bool, refuse: tuple[tuple[str, str], ...], typed: list[Typed] | None, facts: list[str] | None) -> str:
    made: list[str] = []
    text = to_cpp(source, filename, namespace, mode=mode, future=future, looks=looks, unseen=unseen, refuse=refuse, typed=typed,
                  facts=made)
    kept.parent.mkdir(parents=True, exist_ok=True)
    if typed:                                    # the facts first: a unit kept is one whose facts are kept
        tmp_facts = said.with_name(said.name + f".{os.getpid()}.tmp")
        tmp_facts.write_text("".join(f"{line}\n" for line in made), encoding="utf-8")
        os.replace(tmp_facts, said)
    tmp = kept.with_name(kept.name + f".{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, kept)
    if facts is not None:
        facts.extend(made)
    return text


# ---- the second entry points of a module's annotate functions (decision S-1, docs/staging.md section 6) ----
@dataclass(frozen=True)
class EntryRow:
    filename: str
    qualname: str
    first_line: int
    freevars: tuple[str, ...]
    namespace: str | None                  # the unit that defines it; None: the build declined it
    index: int
    why: str


def annotate_entries(source: str, filename: str, namespace: str) -> tuple[list[EntryRow], str | None]:
    """The rows a module's compiler-generated annotate functions get in the main unit's table, and the unit of their entry
    points (none if no function has one). pipeline/staging/annotations.py writes and checks each evaluator from the source,
    against the code CPython compiles from it, as the replay's are; here they are lowered with the positions of the
    annotations they evaluate, so that a traceback through one has CPython's lines and columns. The unit defines each in turn
    and appends it to `_entries`; the runtime gives it `_rt`, annotate_rt.py compiled with the prelude. A compiled function
    finds its entry point by its code's file, qualified name and first line, which CPython's positions disambiguate and this
    key does not: an evaluator whose key another code object of the module has is declined. Kept under build/compiled/entries
    by what decides it, as a lowered unit is."""
    key = _key(source.encode(), filename.encode(), namespace.encode(), *_pipeline_bytes(), " ".join(sorted(header_macros())).encode(),
               b"typed" if typed_paths() else b"boxed", *_ways())      # the switches that decide a unit's text (review A82)
    kept = BUILD / "entries" / f"{namespace.replace('::', '_')}-{key}.json"
    if kept.exists():
        data = json.loads(kept.read_text(encoding="utf-8"))
        return [EntryRow(r[0], r[1], r[2], tuple(r[3]), r[4], r[5], r[6]) for r in data["rows"]], data["cpp"]
    found, declined = annotation_entries.evaluators_for_text(source, filename)
    counts: dict[tuple[str, int], int] = {}
    pending = [compile(source, filename, "exec", dont_inherit=True)]
    while pending:
        code = pending.pop()
        counts[(code.co_qualname, code.co_firstlineno)] = counts.get((code.co_qualname, code.co_firstlineno), 0) + 1
        pending += [c for c in code.co_consts if isinstance(c, type(code))]
    rows: list[EntryRow] = []
    body: list[ast.stmt] = []
    for evaluator in sorted(found.values(), key=lambda e: (e.firstlineno, e.qualname)):
        assert evaluator.tree is not None
        if counts.get((evaluator.qualname, evaluator.firstlineno), 0) != 1:
            rows.append(EntryRow(filename, evaluator.qualname, evaluator.firstlineno, evaluator.freevars, None, -1,
                                 "another function of the module has its qualified name and first line, by which a compiled program finds it"))
            continue
        rows.append(EntryRow(filename, evaluator.qualname, evaluator.firstlineno, evaluator.freevars, namespace, len(body) // 2, ""))
        keep = ast.Expr(ast.Call(ast.Attribute(ast.Name("_entries", ast.Load()), "append", ast.Load()), [ast.Name("__annotate__", ast.Load())], []))
        body += [evaluator.tree, ast.fix_missing_locations(ast.copy_location(keep, evaluator.tree))]
    # a compiler-generated function without one (a function named __annotate__ that matched no owner is the program's own)
    for line in declined:
        where, reason = line.split(": ", 1)
        if "matched to 0 annotation owners" not in reason:
            _, qualname, first, _ = where.rsplit("::", 3)
            rows.append(EntryRow(filename, qualname, int(first), (), None, -1, reason))
    cpp = to_cpp("", filename, namespace, tree=ast.Module(body, [])) if body else None
    kept.parent.mkdir(parents=True, exist_ok=True)
    tmp = kept.with_name(kept.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"rows": [[r.filename, r.qualname, r.first_line, list(r.freevars), r.namespace, r.index, r.why] for r in rows],
                               "cpp": cpp}), encoding="utf-8")
    os.replace(tmp, kept)
    return rows, cpp


def _entries_cpp(rows: list[EntryRow]) -> tuple[str, str]:
    """The table of entry points, and the line of main() that registers it."""
    if not rows:
        return "", ""
    decls = sorted({f"namespace {r.namespace} {{ ::bella::Ref module_body(::bella::Module* m); }}" for r in rows if r.namespace})
    items = ",\n".join(f"    {{{c_string(r.filename)}, {c_string(r.qualname)}, {r.first_line}, {{{', '.join(c_string(n) for n in r.freevars)}}}, "
                       f"{'::' + r.namespace + '::module_body' if r.namespace else 'nullptr'}, {r.index}, {c_string(r.why)}}}" for r in rows)
    table = f"static const ::bella::AnnotateEntry ANNOTATE_ENTRIES[] = {{\n{items}\n}};\n"
    return "\n".join(decls) + "\n" + table, f"    ::bella::register_annotate_entries(std::span<const ::bella::AnnotateEntry>(ANNOTATE_ENTRIES, {len(rows)}));\n"


@lru_cache(maxsize=4096)
def _digest(part: bytes) -> bytes:
    """Each of a build's few hundred keys takes in the same headers and the same compiler's sources: hashed once a process."""
    return hashlib.sha256(part).digest()


def _key(*parts: bytes) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(_digest(p))
    return h.hexdigest()[:16]


@cache
def _pipeline_bytes() -> tuple[bytes, ...]:
    """Everything that decides what a program compiles to: the compiler's own sources, and the bodies the adaptations give the
    functions they replace (runtime/replaced, manifest.toml [replaced])."""
    # validation/: the typed lowering asks its certificate checker whether a typed body is made, and z3, when installed,
    # decides what the intervals cannot (pipeline/l3/lower.py, proved): both decide the text (review A59, RL-1209)
    files = (sorted((ROOT / "pipeline").rglob("*.py")) + sorted((ROOT / "validation").rglob("*.py")) + sorted(INCLUDE.rglob("*.hpp"))
             + sorted((ROOT / "runtime" / "replaced").glob("*.py")))
    return (*(f.read_bytes() for f in files if "tests" not in f.relative_to(ROOT).parts), _z3_identity())


def _z3_identity() -> bytes:
    """z3's version where it is installed, else that it is not: the certificates it proves are those the intervals leave."""
    if importlib.util.find_spec("z3") is None:
        return b"no z3"
    try:
        return f"z3-solver {importlib.metadata.version('z3-solver')}".encode()
    except importlib.metadata.PackageNotFoundError:
        return b"z3, no distribution"


@cache
def _compiler_identity(cxx: str) -> bytes:
    """The compiler a key means, not its name: its version and target, asked once a process. The host's g++ and the
    image's are both GCC 16 but not the same build, and the host's is upgraded with it (review A59, RL-1210)."""
    if shutil.which(cxx) is None:
        return f"{cxx}: not found".encode()
    parts = [subprocess.run([cxx, flag], capture_output=True, text=True, check=True).stdout.strip() for flag in ("-dumpfullversion", "-dumpmachine")]
    return " ".join([cxx, *parts]).encode()


def _compile(src: Path, obj: Path, flags: list[str], cxx: str, std: str) -> None:
    if src.suffix == ".c" and src != ALLOCATOR_UNIT:   # a vendored C library: the compiler's C front end, its own standard
        proc = subprocess.run([cxx, *flags, "-x", "c", "-c", str(src), "-o", str(obj)], capture_output=True, text=True, check=False)
    else:
        own = [f"-I{ALLOCATOR / 'include'}", f"-I{ALLOCATOR / 'src'}"] if src == ALLOCATOR_UNIT else [f"-I{INCLUDE}"]
        proc = subprocess.run([cxx, f"-std={std}", *flags, *own, "-x", "c++", "-c", str(src), "-o", str(obj)],
                              capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"{cxx} failed on {src}:\n{proc.stderr[-4000:]}")


class _Lock:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "w")  # noqa: SIM115 -- held for the with-block

    def __enter__(self) -> None:
        fcntl.flock(self.f, fcntl.LOCK_EX)

    def __exit__(self, *exc: object) -> None:
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


class _UnitLock(_Lock):
    """A unit's own lock while it is made, under build/compiled/locks: builds run side by side (the corpus's prebuild) need
    many of the same units, and one makes each while the others wait, then find it made. The file goes when the holder lets
    go: whoever opens the name afresh then finds the unit made too (or, if the holder failed, makes it as the others may)."""

    def __init__(self, made: Path) -> None:
        self.path = BUILD / "locks" / f"{made.parent.name}-{made.name}.lock"
        super().__init__(self.path)

    def __exit__(self, *exc: object) -> None:
        self.path.unlink(missing_ok=True)
        super().__exit__(*exc)


def _runtime_headers() -> tuple[bytes, ...]:
    """What a unit of the runtime's own may include: runtime/include, the generated tables and private headers beside its
    sources (INCLUDED), and the vendored libraries' headers (zlib.cpp and decimal.cpp include them as the C does)."""
    return tuple(h.read_bytes() for h in [*sorted(INCLUDE.rglob("*.hpp")), *INCLUDED, *VENDORED_H])


def _member_key(text: bytes, headers: tuple[bytes, ...], flags: list[str], cxx: str, std: str) -> str:
    """A member of the runtime library: its text, what it may include, how it is compiled and by which compiler."""
    return _key(text, *headers, " ".join([cxx, std, *flags]).encode(), _compiler_identity(cxx))


def _prelude_key(p: Path) -> str:
    """What decides a prelude module's lowered text: its own, its name, its CPython frames and class lines (bootstrap's two),
    the names every prelude declares as `__slots__` (prelude_state, the set and not the files it is read from), the
    headers' macros, the pipeline, and the non-default internal switches (`_ways`: a prelude is lowered by the passes a
    program's module is, so a build with one off has preludes, and with them a library, of its own; review A77, RL-1274).
    Another prelude's edit that leaves the set as it was lowers none again."""
    return _key(p.read_bytes(), p.name.encode(), json.dumps(bootstrap_frames().get(p.name), sort_keys=True).encode(),
                json.dumps(bootstrap_class_lines().get(p.name), sort_keys=True).encode(), " ".join(sorted(prelude_state())).encode(),
                " ".join(sorted(header_macros())).encode(), *_pipeline_bytes(), *_ways())


def _kept_prelude(p: Path) -> Path:
    """Where a prelude module's C++ is kept: a directory of its key's, the file named as the module alone, so that the
    object compiled from it names no key (an object kept from before a pipeline edit that left its text as it was is the
    object a cold build makes, byte for byte), and a build with BELLA_KEEP_DEBUG finds its source."""
    return BUILD / "preludes" / f"{p.stem}-{_prelude_key(p)}" / f"prelude_{p.stem}.cpp"


def _lower_prelude(p: Path) -> Path:
    """A prelude module's C++, lowered once per key under build/compiled/preludes. Run in a worker process of its own: the
    preludes lower in parallel, each in seconds to a minute."""
    kept = _kept_prelude(p)
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        text = to_cpp(p.read_text(encoding="utf-8"), f"<bella prelude {p.name}>", f"bella::prelude_{p.stem.lstrip('_')}", prelude=True,
                      frames=bootstrap_frames().get(p.name), class_lines=bootstrap_class_lines().get(p.name))
        tmp = kept.with_name(f"{kept.name}.{os.getpid()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, kept)
    return kept


def _prelude_modules() -> list[Path]:
    return [*(p for p, _ in PRELUDE), *NATIVE_IN_PYTHON, *RUNTIME_PYTHON]


def _library_members(cxx: str, std: str) -> list[tuple[Path, Path, list[str]]]:
    """The runtime library's members in D5's order, the runtime's sources, the vendored C, the allocator, then the prelude's modules: each
    as (source, object, flags), the object under build/compiled/members by the member's key. A member is compiled again
    only when what it is made from changed: an edit of one source compiles that one, and a pipeline edit lowers the
    preludes again but compiles only those whose text it changed."""
    jobs = max(1, int(os.environ.get("BELLA_JOBS") or os.cpu_count() or 1))
    preludes = _prelude_modules()
    unlowered = [p for p in preludes if not _kept_prelude(p).exists()]
    if len(unlowered) > 1 and jobs > 1:
        with ProcessPoolExecutor(min(jobs, len(unlowered))) as pool:
            list(pool.map(_lower_prelude, unlowered))
    lowered = [_lower_prelude(p) for p in preludes]
    headers = _runtime_headers()
    members: list[tuple[Path, Path, list[str]]] = []
    for src, flags, own in ([(u, RUNTIME_FLAGS, headers) for u in SOURCES]
                            + [(u, [*VENDORED_FLAGS, *VENDORED[u.parent]], tuple(h.read_bytes() for h in VENDORED_H)) for u in VENDORED_C]
                            + [(ALLOCATOR_UNIT, ALLOCATOR_FLAGS, tuple(f.read_bytes() for f in ALLOCATOR_FILES))]
                            + [(cpp, PRELUDE_FLAGS, headers) for cpp in lowered]):
        stem = "mimalloc" if src == ALLOCATOR_UNIT else f"{src.stem}{'.c' if src.suffix == '.c' else ''}"
        members.append((src, BUILD / "members" / f"{stem}-{_member_key(src.read_bytes(), own, flags, cxx, std)}.o", flags))
    return members


def _library_path(members: list[tuple[Path, Path, list[str]]]) -> Path:
    return BUILD / f"runtime-{_key(*(o.name.encode() for _, o, _ in members), b'ar rcsD')}" / "libbella.a"


def runtime_library(cxx: str = CXX, std: str = STD) -> Path:
    """The runtime library, keyed by its members' keys in their order: the same members make the same archive (`ar D`, no
    dates), whether each was compiled now or kept. One that is there is found without the lock: it comes to its name whole, and
    the corpus's many builds at once, each with nothing to make, do not wait for one another."""
    if all(_kept_prelude(p).exists() for p in _prelude_modules()) and (lib := _library_path(_library_members(cxx, std))).exists():
        return lib
    with _Lock(BUILD / "runtime.lock"):
        members = _library_members(cxx, std)
        lib = _library_path(members)
        if lib.exists():
            return lib
        (BUILD / "members").mkdir(parents=True, exist_ok=True)
        missing = [(src, obj, flags) for src, obj, flags in members if not obj.exists()]

        def made(member: tuple[Path, Path, list[str]]) -> None:
            src, obj, flags = member
            tmp = obj.with_name(f"{obj.name}.{os.getpid()}.tmp")
            _compile(src, tmp, flags, cxx, std)
            os.replace(tmp, obj)

        with ThreadPoolExecutor(max(1, int(os.environ.get("BELLA_JOBS") or os.cpu_count() or 1))) as pool:
            list(pool.map(made, missing))
        lib.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ar", "rcsD", str(lib) + ".tmp", *(str(o) for _, o, _ in members)], check=True)
        os.replace(str(lib) + ".tmp", lib)
    return lib


# ---- staged texts (docs/staging.md): what the dry runs recorded, compiled into the program ----
# A program's own text runs only if the dry run saw it, and the dry run runs its module body: a program that cannot
# have one is spared that. What a dry run of it fails on is the program's own to say, when it runs. typing compiles a
# string forward reference when it makes one (a TypeVar's bound, Optional["Node"], types.UnionType[int, "Node"], a TypedDict's
# fields): a name typing exports, or UnionType, subscripted with a string, may stage a compile.
_MAY_STAGE = re.compile(r"\b(?:exec|eval|compile|namedtuple|NamedTuple|dataclass|make_dataclass|TypeVar|ForwardRef|TypedDict)\b"
                        r"|\b(?:" + "|".join(sorted({"UnionType", *(n for n in typing.__all__ if n[0].isupper())})) + r")\[[^\]]*[\"']")   # across lines: a subscription may span several (G16 #2)
_FUTURE_MASK = 0x3FE0000                 # every CO_FUTURE_* flag, as the dry run keys a compile


@dataclass(frozen=True)
class StagedRow:
    site: str
    kind: str
    source: bytes
    is_bytes: bool
    namespace: str | None                # None: it does not lower yet, and `why` says so
    why: str
    text: str
    future: frozenset[str]
    warnings: Table
    failure: Failure | None
    parsed: int


@dataclass(frozen=True)
class CompileRow:
    """A staged compile() (docs/staging.md section 4): its key as the dry run made it, and its outcome: the code (a body to
    run, and the code object's names and counts, copied from the one CPython made), or the exception CPython raised and its
    arguments (encoded, `encoded_value`). `why` is the refusal when either cannot be given. Rows whose code objects CPython
    finds equal share a `group`."""
    site: str
    source: bytes
    is_bytes: bool
    filename: str
    mode: str
    flags: int
    optimize: int
    module: str | None
    feature_version: int
    namespace: str | None
    why: str
    text: str
    future: frozenset[str]
    code: tuple[Any, ...] | None         # (co_name, co_qualname, co_firstlineno, co_argcount, co_posonlyargcount,
                                         #  co_kwonlyargcount, co_varnames, co_cellvars, co_freevars, co_flags)
    warnings: Table
    failure: Failure | None
    group: int


def encoded_value(v: object) -> bytes:
    """An exception's argument as the runtime decodes it (runtime/src/staged.cpp, decoded): N None, T/F a bool, i<digits>;
    an int, s<length>:<UTF-8> a str, t<count>; a tuple of what follows. Anything else cannot be given."""
    if v is None:
        return b"N"
    if isinstance(v, bool):
        return b"T" if v else b"F"
    if isinstance(v, int):
        return b"i" + str(v).encode() + b";"
    if isinstance(v, str):
        data = v.encode("utf-8", "surrogatepass")
        return b"s" + str(len(data)).encode() + b":" + data
    if isinstance(v, tuple):
        return b"t" + str(len(v)).encode() + b";" + b"".join(encoded_value(x) for x in v)
    raise TypeError(type(v).__name__)


@cache
def _stdlib_artefact() -> dict[str, Any]:
    from pipeline.staging import run as staging  # noqa: PLC0415  # the dry run's machinery, for the builds that need it
    path = staging.stdlib_artefact(staging.phase1_blocked()).with_suffix(".bin")
    with path.open("rb") as f:
        artefact: dict[str, Any] = marshal.load(f)
    return artefact


def _program_artefact(program: Path) -> dict[str, Any] | None:
    from pipeline.staging import run as staging  # noqa: PLC0415
    try:
        path = staging.program_artefact(program, None, staging.phase1_blocked()).with_suffix(".bin")
    except staging.DryRunFailed as exc:
        if exc.tool:      # the tool's own failure: going on without it would stop the program at a text it has a right to (review F17 #15)
            raise
        return None
    with path.open("rb") as f:
        artefact: dict[str, Any] = marshal.load(f)
    return artefact


def _reachable(key: tuple[Any, ...]) -> bool:
    """Whether the runtime's compile() can reach this key: a call whose arguments CPython rejects before it compiles (a mode
    it does not know, a module that is not a str, a number beyond a C int) raises there, before any lookup, and the dry
    run's key of it is never matched."""
    _site, _, _source, _filename, mode, flags, optimize, module, feature_version = key
    numbers = (flags, optimize, feature_version)
    return (mode in ("exec", "eval", "single") and (module is None or isinstance(module, str))
            and all(isinstance(n, int) and -(2 ** 31) <= n < 2 ** 31 for n in numbers) and -1 <= optimize <= 2)


def _compile_row(key: tuple[Any, ...], outcome: tuple[Any, ...], groups: dict[Any, int], warned: Table) -> CompileRow:
    """A staged compile's row: what the runtime matches (the key), and what it answers or why it cannot."""
    site, _, source, filename, mode, flags, optimize, module, feature_version = key
    given = source.encode("utf-8", "surrogatepass") if isinstance(source, str) else source
    future = features(flags)
    why, namespace, code, text, group = "", None, None, "", -1
    failure: Failure | None = None
    if outcome[0] == "raises":
        cls = getattr(builtins, outcome[1], None)
        if not (isinstance(cls, type) and issubclass(cls, BaseException)):
            why = f"E-01: compile at {site} raised {outcome[1]}, which is not a built-in exception"
        else:
            try:
                encoded_value(tuple(outcome[2]))
                failure = outcome[1], tuple(outcome[2]), outcome[3] if warned else None
            except TypeError as exc:
                why = f"compile() at {site} raised {outcome[1]} with an argument the build cannot give (a {exc})"
    elif flags & ~_FUTURE_MASK:
        why = f"compile() at {site} with flags {flags:#x}, beyond the __future__ features"
    elif optimize not in (-1, 0):
        why = f"compile() at {site} with optimize={optimize} (asserts and docstrings removed)"
    else:
        c = outcome[1]
        namespace = "bella::staged_compile_" + _key(mode.encode(), given, str(filename).encode(), " ".join(sorted(future)).encode())
        text = source_text("exec", source)      # compile() strips nothing
        try:
            lowered_unit(text, filename, namespace, mode, future)
        except (L.Unsupported, L.DialectError, SyntaxError, wf2.WellFormednessError) as exc:
            namespace, why = None, f"compile() at {site}: the staged text does not lower yet: {type(exc).__name__}: {exc}"
        code = (c.co_name, c.co_qualname, c.co_firstlineno, c.co_argcount, c.co_posonlyargcount, c.co_kwonlyargcount,
                c.co_varnames, c.co_cellvars, c.co_freevars, c.co_flags)
        group = groups.setdefault(c, len(groups))   # code_richcompare: code objects equal by value share a group
    return CompileRow(site, given, isinstance(source, bytes), str(filename), str(mode), flags, optimize, module, feature_version,
                      namespace, why, text, future, code, warned, failure, group)


def staged_tables(program: Path, modules: list[ProgramModule],
                  notes: list[str] | None = None) -> tuple[list[StagedRow], dict[str, str], dict[str, str], list[CompileRow]]:
    """The texts of the sites this program has, their compiles, and the sites' own refusals; `notes` takes what the build has
    to say about them (where the program's dry run was ended early)."""
    names = {m.name for m in modules}
    own = [read_source(program), *(read_source(m.path) for m in modules if m.path is not None and not m.frozen and m.origin is None
                                   and not m.path.is_relative_to(STDLIB))]
    # the standard library's artefact holds every module's sites, of which this program has its closure's; its own artefact
    # holds what this program ran, the texts of a text included, whose site is named after the `__name__` of the globals it was
    # given (no module at all)
    artefacts: list[tuple[dict[str, Any], bool]] = [(_stdlib_artefact(), False)] if names else []
    if any(_MAY_STAGE.search(text) for text in own):
        made = _program_artefact(program)
        if made is not None:
            artefacts.append((made, True))
            said = notes if notes is not None else []
            for file, line, what in made["confined"]:     # review F17 #7: the build goes on, and says where the dry run ended
                said.append(f"bella: note: {file}:{line}: the dry run of this module body ended here, at {what}: a module body's "
                             f"effects on the world are not performed at build time. Definition-time code the body reaches after "
                             f"this line is not staged and stops the program by name (docs/staging.md)")
    names |= {"__main__"}
    rows: dict[tuple[str, str, str | bytes], StagedRow] = {}
    compiles: dict[tuple[Any, ...], CompileRow] = {}
    groups: dict[Any, int] = {}
    refused: dict[str, str] = {}
    unstaged: dict[str, str] = {}
    for artefact, whole in artefacts:
        for key, outcome in artefact["compiled"].items():
            if (whole or key[0].partition(":")[0] in names) and key not in compiles and _reachable(key):
                compiles[key] = _compile_row(key, outcome, groups, artefact["warnings"].get(key, ()))
        for (site, kind, source), (_code, flags) in artefact["texts"].items():
            if not (whole or site.partition(":")[0] in names) or (site, kind, source) in rows:
                continue
            given = source.encode("utf-8", "surrogatepass") if isinstance(source, str) else source
            future = features(flags)
            text_key = (site, kind, source)
            warned = artefact["warnings"].get(text_key, ())
            failure = artefact["failures"].get(text_key)
            text, why = "", ""
            name: str | None = None
            if failure is None:
                text = source_text(kind, source)
                name = "bella::staged_" + _key(kind.encode(), given, " ".join(sorted(future)).encode())
                try:
                    lowered_unit(text, "<string>", name, kind, future)
                except (L.Unsupported, L.DialectError, SyntaxError, wf2.WellFormednessError) as exc:
                    name, why = None, f"the staged text does not lower yet: {type(exc).__name__}: {exc}"
            rows[text_key] = StagedRow(site, kind, given, isinstance(source, bytes), name, why, text, future, warned, failure,
                                       artefact["parsed"].get(text_key, 0))
        refused.update({s: m for s, m in artefact["refused"].items() if whole or s.partition(":")[0] in names})
        unstaged.update({s: m for s, m in artefact["unstaged"].items() if whole or s.partition(":")[0] in names})
    return list(rows.values()), refused, unstaged, list(compiles.values())


def _failure_cpp(failure: Failure | None) -> str:
    if failure is None:
        return "{}"
    cls, args, columns = failure
    data = encoded_value(args) + (encoded_value(columns) if columns is not None else b"")
    return f"{{{c_string(cls)}, {{{c_bytes(data)}, {len(data)}}}}}"


def _warnings_cpp(records: list[str], name: str, table: Table, parsed: int = 0) -> str:
    """One span for this compile and, where needed, a span for the tokenizer after a parser error."""
    if not table:
        return "{}"
    items = []
    for i, (category, message, line, failure, tail) in enumerate(table):
        if parsed and i == parsed:
            items.append("    {}")               # run_mod reads the module name again after the parser
        after = _warnings_cpp(records, f"{name}_{i}", tail)
        items.append(f"    {{{{{c_string(category)}, {c_string(message)}, {line}}}, {_failure_cpp(failure)}, {after}}}")
    records.append(f"static const ::bella::StagedWarning {name}[] = {{\n" + ",\n".join(items) + "\n};")
    return name


def _compiles_cpp(compiles: list[CompileRow]) -> tuple[str, str]:
    """The staged compiles' code records and table, and the span main() registers."""
    if not compiles:
        return "", "{}"
    def strings(ns: tuple[str, ...]) -> str:
        return "{" + ", ".join(c_string(n) for n in ns) + "}"
    records, items = [], []
    for i, r in enumerate(compiles):
        record = "nullptr"
        if r.code is not None:
            name, qualname, first, argc, posonly, kwonly, varnames, cellvars, freevars, flags = r.code
            records.append(f"static const ::bella::Code STAGED_CODE_{i}{{{c_string(name)}, {c_string(qualname)}, {c_string(r.filename)}, "
                           f"{first}, {argc}, {posonly}, {kwonly}, false, false, {strings(varnames)}, nullptr, true, "
                           f"{strings(cellvars)}, {strings(freevars)}, {flags}}};")
            record = f"&STAGED_CODE_{i}"
        length = f", {len(r.module.encode('utf-8', 'surrogatepass'))}" if r.module and "\0" in r.module else ""
        items.append(f"    {{{c_string(r.site)}, {c_bytes(r.source)}, {len(r.source)}, {'true' if r.is_bytes else 'false'}, "
                     f"{c_string(r.filename)}, {c_string(r.mode)}, {r.flags}, {r.optimize}, "
                     f"{c_string(r.module) if r.module is not None else 'nullptr'}, {r.feature_version}, {record}, "
                     f"{'::' + r.namespace + '::module_body' if r.namespace else 'nullptr'}, {c_string(r.why)}, "
                     f"{_warnings_cpp(records, f'COMPILE_WARNINGS_{i}', r.warnings)}, {_failure_cpp(r.failure)}, {r.group}{length}}}")
    table = "static const ::bella::StagedCompile STAGED_COMPILES[] = {\n" + ",\n".join(items) + "\n};\n"
    return "\n".join(records) + "\n" + table, f"std::span<const ::bella::StagedCompile>(STAGED_COMPILES, {len(compiles)})"


def _staged_cpp(rows: list[StagedRow], refused: dict[str, str], unstaged: dict[str, str], compiles: list[CompileRow]) -> tuple[str, str]:
    """Its declarations and tables, and the line of main() that registers them."""
    if not rows and not refused and not unstaged and not compiles:
        return "", ""
    bodies: list[str | None] = [r.namespace for r in rows] + [c.namespace for c in compiles]
    decls = sorted({f"namespace {n} {{ ::bella::Ref module_body(::bella::Module* m); }}" for n in bodies if n})
    body = [f"    {{{c_string(r.site)}, {c_string(r.kind)}, {c_bytes(r.source)}, {len(r.source)}, {'true' if r.is_bytes else 'false'}, "
            f"{'::' + r.namespace + '::module_body' if r.namespace else 'nullptr'}, {c_string(r.why)}, "
            f"{_warnings_cpp(decls, f'TEXT_WARNINGS_{i}', r.warnings, r.parsed)}, {_failure_cpp(r.failure)}}}" for i, r in enumerate(rows)]
    compile_tables, compiles_span = _compiles_cpp(compiles)
    def sites(name: str, table: dict[str, str]) -> tuple[str, str]:
        if not table:
            return "", "{}"
        items = ",\n".join(f"    {{{c_string(s)}, {c_string(m)}}}" for s, m in sorted(table.items()))
        return f"static const ::bella::StagedSite {name}[] = {{\n{items}\n}};\n", f"std::span<const ::bella::StagedSite>({name}, {len(table)})"
    refused_table, refused_span = sites("STAGED_REFUSED", refused)
    unstaged_table, unstaged_span = sites("STAGED_UNSTAGED", unstaged)
    texts = "static const ::bella::StagedText STAGED[] = {\n" + ",\n".join(body) + "\n};\n" if rows else ""
    texts_span = f"std::span<const ::bella::StagedText>(STAGED, {len(rows)})" if rows else "{}"
    return ("\n".join(decls) + "\n" + texts + refused_table + unstaged_table + compile_tables,
            f"    ::bella::register_staged({texts_span}, {refused_span}, {unstaged_span}, {compiles_span});\n")


def long_literals(source: bytes) -> list[tuple[int, int, str]]:
    """The decimal integer literals of a main program that a limit of digits could refuse: (digits, line, the line's text)
    for each of more than 640 digits (sys.int_info.str_digits_check_threshold, below which no limit applies), in the order
    of the text. CPython compiles a main program at each start, under the limit the environment gave, and its parser makes
    a SyntaxError of the first literal longer than it (_PyPegen_number_token); a compiled program converted its literals at
    the build, so its start checks these against the limit instead (runtime/src/call.cpp, refuse_long_literal; RL-555, the
    author's decision of 2026-11-20; case C-8-18). The digits are counted without the underscores; a literal of zeros, a
    literal of another base, a float and an imaginary number have no limit."""
    threshold = sys.int_info.str_digits_check_threshold
    # the file tokenizer reads with universal newlines: a carriage return alone ends a line too (RL-570)
    source = source.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    lines = source.splitlines(keepends=True)
    encoding = "utf-8"
    found: list[tuple[int, int, str]] = []
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type == tokenize.ENCODING:
            encoding = "utf-8" if token.string == "utf-8-sig" else token.string
        if token.type != tokenize.NUMBER or not re.fullmatch(r"[0-9](?:_?[0-9])*", token.string):
            continue
        digits = sum(c != "_" for c in token.string)
        if digits > threshold and token.string.strip("0_"):
            found.append((digits, token.start[0], _program_text(lines, token.start[0], encoding)))
    return found


def _program_text(lines: list[bytes], lineno: int, encoding: str) -> str:
    """The text of a line as the SyntaxError has it (err_programtext, Python/errors.c): the line is read into a buffer of
    1000, so the first 999 bytes of it and no more (RL-571), without the mark of the byte order on the first line, decoded
    with what does not decode replaced (a character the cut divides)."""
    chunk = lines[lineno - 1][:999]
    if lineno == 1 and chunk.startswith(b"\xef\xbb\xbf"):
        chunk = chunk[3:]
    return chunk.decode(encoding, "replace")


def run_filename(given: str) -> str:
    """The name CPython has for a program started as `python GIVEN` (config_run_filename_abspath, _Py_abspath): the path as
    given when it is absolute, else the current directory, a separator and the path as given. Nothing is normalised, so
    `link/../prog.py` stays what the file system takes it for and `./prog.py` keeps its dot: the main module's __file__,
    the name in its code objects and the file a warning names and reads (RL-606)."""
    return given if os.path.isabs(given) else os.getcwd() + os.sep + given


CompilerWarning = tuple[str, str, int]           # the category's name, the message, the line


def _compiled_once(source: bytes, filename: str) -> tuple[list[CompilerWarning], int | None]:
    """What CPython's compiler warns of when it compiles a text as a main program, in the order it warns, and the line of
    the SyntaxError it stopped at (None: it compiled the text). The host is the pinned interpreter, so the list is CPython's
    own and no rule of the compiler's is written down here a second time."""
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            compile(source, filename, "exec", dont_inherit=True, optimize=0)
            stopped = None
        except SyntaxError as exc:
            stopped = exc.lineno or 0
    return [(w.category.__name__, str(w.message), w.lineno) for w in seen], stopped


def compiler_warnings(source: bytes, filename: str) -> list[CompilerWarning]:
    """The warnings of CPython's compiler for a main program's text: an escape sequence that is none, a number that runs into
    a keyword, `is` with a literal, an assertion of a tuple, a literal called or subscripted. CPython compiles a main program
    at each start and gives them each time, before the program's first statement: the tokenizer's and the parser's in the
    order of the text, then the code generator's (pyrun_file; warn_explicit with the module `__main__` and no registry, so
    each is shown under the filters a program starts with). A compiled program gives the ones noted here at its start
    (runtime/src/call.cpp, as_compiled_at_each_start; RL-572, the author's decision of 2026-11-21; case C-8-19). `return`,
    `break` and `continue` out of a finally block are refused by the build (D-10) and never get here."""
    found, stopped = _compiled_once(source, filename)
    if stopped is not None:
        raise SyntaxError(f"{filename}: CPython's compiler stops at line {stopped} of a text the build took")
    return found


def warned_when_refused(source: bytes, filename: str, literals: list[tuple[int, int, str]]) -> list[list[CompilerWarning]]:
    """For each long literal of long_literals(): what CPython's compiler warns of when its parser refuses that literal under
    a limit of digits, in its order. That is not the start of the whole compile's list: the parser's warnings end where
    the literal is, and CPython then reads the rest of the text with its tokenizer alone, to look for a tokenizer's error
    (_PyPegen_tokenize_full_source_to_check_for_errors), which gives the tokenizer's warnings of the rest and none of the
    parser's or the code generator's (RL-611). So the list is asked of the host, by compiling the text under a limit that
    this literal is the first to pass. A literal no longer than one before it is never the first past a limit: no list."""
    lists: list[list[CompilerWarning]] = []
    limit = sys.int_info.str_digits_check_threshold
    was = sys.get_int_max_str_digits()
    try:
        for digits, line, _text in literals:
            if digits <= limit:
                lists.append([])
                continue
            sys.set_int_max_str_digits(limit)
            found, stopped = _compiled_once(source, filename)
            if stopped != line:
                raise RuntimeError(f"{filename}: under a limit of {limit} digits CPython's compiler was to stop at line {line} "
                                   f"and {'compiled the text' if stopped is None else f'stopped at line {stopped}'}")
            lists.append(found)
            limit = digits
    finally:
        sys.set_int_max_str_digits(was)
    return lists


def main_unit(main_file: Path, modules: list[ProgramModule], staged: tuple[str, str] = ("", ""), annotate: tuple[str, str] = ("", ""),
              syntax_warnings: bool = True, named: str | None = None) -> str:
    """main(): the runtime's start with the prelude, the main module's body, its __file__ (`named`, the name CPython has for
    the program: run_filename; without one the absolute path, a link not followed), sys.path[0] (the directory of the
    file a link leads to), the registry of the modules compiled with it, and the tables of the staged texts and of the annotate
    functions' entry points. `syntax_warnings`: whether the program gives the compiler's warnings of its text at each start
    (the build's switch; without them the table is left out, and that is all the switch does)."""
    named = named if named is not None else os.path.abspath(main_file)
    preludes = "\n".join(f"namespace bella::prelude_{p.stem} {{ ::bella::Ref module_body(::bella::Module* m); }}" for p, _ in PRELUDE)
    bodies = ", ".join(f"{{{c_string(name)}, ::bella::prelude_{p.stem}::module_body}}" for p, name in PRELUDE)
    decls = "\n".join(["namespace bella::m_main { ::bella::Ref module_body(::bella::Module* m); }",
                       *(f"namespace {namespace_of(m.name)} {{ ::bella::Ref module_body(::bella::Module* m); }}"
                         for m in modules if m.path is not None)])
    def entry(m: ProgramModule) -> str:
        kind = "Namespace" if m.path is None else "Frozen" if m.frozen else "Source"
        file = m.origin or m.path
        body = "nullptr" if m.path is None else f"::{namespace_of(m.name)}::module_body"
        return (f"    {{{c_string(m.name)}, {body}, {c_string(str(file) if file is not None else '')}, "
                f"{'true' if m.package else 'false'}, ::bella::ModuleKind::{kind}}}")
    known = {m.name for m in modules}
    rows = [entry(m) for m in modules]
    rows += [f"    {{{c_string(n)}, nullptr, \"\", false, ::bella::ModuleKind::Omitted}}" for n in sorted(omitted_modules() - known)]
    # CPython finds these whatever the program's files say; one the build does not compile is refused
    rows += [f"    {{{c_string(n)}, nullptr, \"\", false, ::bella::ModuleKind::Refused}}" for n in sorted(FROZEN - known - omitted_modules())]
    # what CPython has of a library package the build compiles, and the build does not: stops by name when imported (RL-1143)
    rows += [f"    {{{c_string(n)}, nullptr, \"\", false, ::bella::ModuleKind::Unbuilt}}" for n in unbuilt_submodules(modules) if n not in FROZEN]
    entries = ",\n".join(rows)
    table = f"static const ::bella::ModuleEntry MODULES[] = {{\n{entries}\n}};\n"
    count = len(rows)
    main_text = main_file.read_bytes()
    literals = long_literals(main_text)
    warned = compiler_warnings(main_text, named) if syntax_warnings else []
    refused = warned_when_refused(main_text, named, literals) if warned and literals else [[] for _ in literals]

    def warning_rows(given: list[CompilerWarning]) -> str:
        return ",\n".join(f"    {{{c_string(category)}, {c_string(message)}, {line}}}" for category, message, line in given)
    literal_table = literal_call = ""
    if warned:
        literal_table += f"static const ::bella::CompilerWarning COMPILER_WARNINGS[] = {{\n{warning_rows(warned)}\n}};\n"
        literal_call += f"    ::bella::set_compiler_warnings(std::span<const ::bella::CompilerWarning>(COMPILER_WARNINGS, {len(warned)}));\n"
    if literals:
        every = [one for given in refused for one in given]
        if every:                                # one table for all of them, each literal's own a stretch of it
            literal_table += f"static const ::bella::CompilerWarning REFUSED_WARNINGS[] = {{\n{warning_rows(every)}\n}};\n"
        literal_rows, at = [], 0
        for (digits, line, text), given in zip(literals, refused, strict=True):
            where = f"REFUSED_WARNINGS + {at}" if given else "nullptr"
            literal_rows.append(f"    {{{digits}, {line}, {c_string(text)}, {where}, {len(given)}}}")
            at += len(given)
        literal_table += "static const ::bella::LongLiteral LONG_LITERALS[] = {\n" + ",\n".join(literal_rows) + "\n};\n"
        literal_call += f"    ::bella::set_long_literals(std::span<const ::bella::LongLiteral>(LONG_LITERALS, {len(literals)}));\n"
    return ('// The main unit, compiled by Bella: the start, and the modules compiled with the program.\n'
            '#include "bella/runtime.hpp"\n\n' + decls + "\n" + preludes + "\n\n" + table + literal_table + staged[0] + annotate[0] +
            "\nint main(int argc, char** argv) {\n" + staged[1] + annotate[1] + literal_call +
            f"    ::bella::set_stdlib_dir({c_string(getattr(sys, '_stdlib_dir', None) or str(STDLIB))});\n" +
            f"    ::bella::set_main_stack_mib({program_main_stack(main_file.resolve().parent)});\n" +   # the policy's (Question 28)
            "    ::bella::set_lean(BELLA_IS_LEAN);\n" +      # the header's, 1 under -DBELLA_LEAN and 0 without: one text for both builds
            f"    return ::bella::run_main(argc, argv, ::bella::m_main::module_body, {c_string(named)},\n"
            f"                             {c_string(str(main_file.resolve().parent))}, {{{bodies}}},\n"
            f"                             std::span<const ::bella::ModuleEntry>(MODULES, {count}));\n}}\n")


def _unit_flags(flags: list[str], fidelity: str) -> list[str]:
    """The flags of a unit build() compiles: a lean build's carry the define, an exact build's are the flags as they
    were. They are part of the unit's key (_object_key), so the two builds never share an object."""
    return [*flags, LEAN_DEFINE] if fidelity == "lean" else flags


def _object_key(cpp: str, cxx: str, std: str, flags: list[str]) -> str:
    return _key(cpp.encode(), *(h.read_bytes() for h in sorted(INCLUDE.rglob("*.hpp"))), " ".join([cxx, std, *flags]).encode(),
                _compiler_identity(cxx))


def _object(cpp: str, name: str, cxx: str, std: str, flags: list[str] = PROGRAM_FLAGS) -> Path:
    """A unit compiled once per content: its object file under build/compiled/units, kept across
    changes to the runtime's sources, since it depends only on its text, the headers and the flags."""
    key = _object_key(cpp, cxx, std, flags)
    obj = BUILD / "units" / f"{name}-{key}.o"
    if obj.exists():
        return obj
    obj.parent.mkdir(parents=True, exist_ok=True)
    with _UnitLock(obj):
        if not obj.exists():
            # each build from a file of its own, though the lock makes one compile it: one reads no other's half; in a
            # directory of the build's own, the file named as the unit alone, since the object keeps its source's name
            # (a symbol of the file's, in every binary linked from it) and is then the same bytes whichever build made it
            own = obj.parent / f"{obj.stem}.{os.getpid()}"
            own.mkdir(exist_ok=True)
            src = own / f"{name}.cpp"
            try:
                src.write_text(cpp, encoding="utf-8")
                tmp = obj.with_name(obj.name + f".{os.getpid()}.tmp")
                _compile(src, tmp, flags, cxx, std)
                os.replace(tmp, obj)
            finally:
                shutil.rmtree(own, ignore_errors=True)
    return obj


def build(program: Path, filename: str, cxx: str = CXX, std: str = STD, keep: Path | None = None, notes: bool = True, *,
          fidelity: str = "exact", syntax_warnings: bool = True, main_file: str | None = None) -> Path:
    """The program's binary; `keep`: also write the main module's C++ there (the committed examples). `fidelity`: "exact"
    or "lean" (FIDELITIES); `syntax_warnings`: whether the program gives the compiler's warnings of its text at each start
    (D-29 when not); `main_file`: the main module's __file__ (run_filename() of what the program was started as; without
    one the program's absolute path). The environment is not asked here, so a caller gets the build it names."""
    if fidelity not in FIDELITIES:
        raise ValueError(f"fidelity {fidelity!r}: a build is {' or '.join(FIDELITIES)}")
    # The host's compiler warns each time the build parses or compiles a text of the program's, several times a text. What
    # the program is to say of its own text is noted once (compiler_warnings), and what the build says of it is said once
    # below; the rest is not the build's to print, least of all under --run, whose streams are the program's own
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return _build(program, filename, cxx, std, keep, notes, fidelity, syntax_warnings,
                      main_file if main_file is not None else os.path.abspath(program))


def _say_compiler_warnings(shown: str, path: Path, found: list[CompilerWarning]) -> None:
    """The build's own note, on its standard error: what CPython's compiler warns of in one text of the program's, each
    warning once, in CPython's two lines. The line under it is read by the host, as the text was."""
    try:
        lines = read_source(path).split("\n")
    except SyntaxError:                          # a text whose encoding is refused: its warnings, if it had any, without their lines
        lines = []
    for category, message, line in found:
        print(f"{shown}:{line}: {category}: {message}", file=sys.stderr)
        if 0 < line <= len(lines) and lines[line - 1].strip():
            print(f"  {lines[line - 1].strip()}", file=sys.stderr)


def _async_notes(node: ast.AST, asynchronous: bool = False) -> typing.Iterator[tuple[int, str]]:
    """P-1 build notes. A nested function's defaults still run in the enclosing frame."""
    match node:
        case ast.AsyncFor():
            yield node.lineno, "async for"
        case ast.AsyncWith():
            yield node.lineno, "async with"
        case ast.Yield() if asynchronous:
            yield node.lineno, "yield"
        case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
            if async_comprehension(node):
                yield node.lineno, "async generator expression" if isinstance(node, ast.GeneratorExp) else "async comprehension"
                for child in ast.walk(node):
                    if isinstance(child, ast.Await):
                        yield child.lineno, "await"
    for field, value in ast.iter_fields(node):
        nested = asynchronous
        if field == "body" and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            nested = isinstance(node, ast.AsyncFunctionDef)
        for child in value if isinstance(value, list) else (value,):
            if isinstance(child, ast.AST):
                yield from _async_notes(child, nested)


def _say_exclusions(program: Path, main_file: str, modules: list[ProgramModule]) -> None:
    """The build's note of the excluded constructs it sees in the program's texts, the main program's and its other modules'
    (not the standard library's), each with its id at its file and line and the line under it, as the compiler's warnings
    are said (pipeline/exclusions.py; spec section 4, Question 79). The program builds, and stops by name where it runs one."""
    held = {m.name: m for m in modules}

    def library(name: str) -> bool:
        m = held.get(name)
        return m is not None and m.path is not None and (m.frozen or m.origin is not None or m.path.is_relative_to(STDLIB))

    texts = [(main_file, program)] + [(str(m.path), m.path) for m in modules
                                      if m.path is not None and not (m.frozen or m.origin is not None or m.path.is_relative_to(STDLIB))]
    for shown, path in texts:
        try:
            source = read_source(path)
            uses = excluded_uses(source, shown, library, lambda name: name not in held)
            if "async" in source:
                for line, what in _async_notes(ast.parse(source, shown)):
                    print(f"{shown}:{line}: [P2+] {what} stops if reached (P-1)", file=sys.stderr)
        except SyntaxError:                      # the compiler refuses the text further on, and says why
            continue
        lines = source.split("\n")
        for use in uses:
            print(f"{shown}:{use.line}: {use.id}: {use.message()}", file=sys.stderr)
            if 0 < use.line <= len(lines) and lines[use.line - 1].strip():
                print(f"  {lines[use.line - 1].strip()}", file=sys.stderr)


def _build(program: Path, filename: str, cxx: str, std: str, keep: Path | None, notes: bool, fidelity: str, syntax_warnings: bool,
           main_file: str) -> Path:
    lib = runtime_library(cxx, std)              # the same library for both
    # A main program whose text CPython's compiler warns of has `warnings` imported for it at each start, before its first
    # statement (call_show_warning): the program holds the module then, as if its text had asked (a text CPython's compiler
    # stops at is refused further down, by the passes or by main_unit). A build that only builds says them here, before
    # anything can refuse the text: the warnings CPython's compiler gave until its own error are said too (RL-601)
    found = _compiled_once(program.read_bytes(), main_file)[0]
    if notes:
        _say_compiler_warnings(main_file, program, found)
    warns = syntax_warnings and bool(found)
    modules = find_program_modules(program, ("warnings",) if warns else ())
    if notes:                                    # the excluded constructs it uses, said before anything can refuse a text too
        _say_exclusions(program, main_file, modules)
    # the input contract (design section 2; C1, the author's 5A): the checker over the program's own modules, which refuses the
    # build when it rejects them, and their types for the passes
    from pipeline import oracle
    typed = refused_in(filename, oracle.program_types, program, modules)
    main_source = read_source(program)
    facts: dict[str, list[str]] = {"__main__": []}    # the types each module of the program's own carried, written with the binary
    main_cpp = refused_in(filename, to_cpp, main_source, filename, "bella::m_main", typed=typed.get(program.resolve()),
                          facts=facts["__main__"])
    if keep is not None:
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_text(main_cpp, encoding="utf-8")
    units = [(main_cpp, program.stem, PROGRAM_FLAGS)]
    entry_rows: list[EntryRow] = []

    def entry_points(source: str, shown: str, namespace: str, name: str, flags: list[str]) -> None:
        rows, cpp = annotate_entries(source, shown, "bella::annotate_" + namespace.removeprefix("bella::"))
        entry_rows.extend(rows)
        if cpp is not None:
            units.append((cpp, f"{name}-annotate", flags))
    entry_points(main_source, filename, "bella::m_main", program.stem, PROGRAM_FLAGS)
    for m in modules:
        if m.path is not None:
            # a frozen module's code says `<frozen os>`, as CPython's does
            shown = f"<frozen {m.name}>" if m.frozen else str(m.origin or m.path)
            library = m.frozen or m.origin is not None or m.path.is_relative_to(STDLIB)
            source = read_source(m.path)
            if m.path in typed:
                facts[m.name] = []
            cpp = refused_in(shown, lowered_unit, source, shown, namespace_of(m.name), looks=m.name not in STAND_FOR_C,
                             unseen=m.name in STAND_FOR_C, refuse=unsupported_functions(m.name) if library else (),
                             typed=typed.get(m.path),
                             facts=facts.get(m.name))
            units.append((cpp, m.name, LIBRARY_FLAGS if library else PROGRAM_FLAGS))
            entry_points(source, shown, namespace_of(m.name), m.name, LIBRARY_FLAGS if library else PROGRAM_FLAGS)
    said: list[str] = []
    rows, refused, unstaged, compiles = staged_tables(program, modules, said)
    for line in said if notes else ():           # not under --run, whose streams are the program's own
        print(line, file=sys.stderr)
    for m in modules if notes else ():           # and those of the program's other modules (not the standard library's), as found
        if m.path is not None and not (m.frozen or m.origin is not None or m.path.is_relative_to(STDLIB)):
            _say_compiler_warnings(str(m.path), m.path, _compiled_once(m.path.read_bytes(), str(m.path))[0])
    for name in sorted({r.namespace for r in rows if r.namespace}):
        row = next(r for r in rows if r.namespace == name)
        units.append((lowered_unit(row.text, "<string>", name, row.kind, row.future), name.rpartition("::")[2], LIBRARY_FLAGS))
    for name in sorted({r.namespace for r in compiles if r.namespace}):
        made = next(r for r in compiles if r.namespace == name)
        units.append((lowered_unit(made.text, made.filename, name, made.mode, made.future), name.rpartition("::")[2], LIBRARY_FLAGS))
    units.append((main_unit(program, modules, _staged_cpp(rows, refused, unstaged, compiles), _entries_cpp(entry_rows), syntax_warnings,
                            main_file), f"{program.stem}-main", PROGRAM_FLAGS))
    with ThreadPoolExecutor(max(1, int(os.environ.get("BELLA_JOBS") or os.cpu_count() or 1))) as pool:
        objs = list(pool.map(lambda u: _object(u[0], u[1], cxx, std, _unit_flags(u[2], fidelity)), units))
    # the runtime's debug information is most of a binary, and every program would carry a copy
    strip = [] if os.environ.get("BELLA_KEEP_DEBUG") else ["-Wl,--strip-debug"]
    out = BUILD / f"{program.stem}-{_link_key(objs, lib, strip, fidelity)}"
    exe = out / program.stem
    _write_facts(out / f"{program.stem}.facts", facts)
    if exe.exists():
        _forget_previous(program, out, fidelity, syntax_warnings)   # this build's binary too, though another made it (RL-609)
        _note_scratch(program, out, fidelity, syntax_warnings)
        return exe
    out.mkdir(parents=True, exist_ok=True)
    tmp = str(exe) + f".{os.getpid()}.tmp"
    proc = subprocess.run([cxx, f"-std={std}", *PROGRAM_FLAGS, *strip, *RUNTIME_FIRST[:1], str(lib), *RUNTIME_FIRST[1:],
                           *map(str, objs), "-o", tmp],
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"{cxx} failed linking {program}:\n{proc.stderr[-4000:]}")
    os.replace(tmp, exe)
    _forget_previous(program, out, fidelity, syntax_warnings)
    _note_scratch(program, out, fidelity, syntax_warnings)
    return exe


def _write_facts(path: Path, facts: dict[str, list[str]]) -> None:
    """The type facts a build used (phase 2's C1): each module of the program's own, then its L2's typed places
    (pipeline/l2/pretty.py type_facts), beside the binary."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text("".join(f"module {name}\n" + "".join(f"  {line}\n" for line in lines) for name, lines in sorted(facts.items())),
                   encoding="utf-8")
    os.replace(tmp, path)


def _note_scratch(program: Path, out: Path, fidelity: str, syntax_warnings: bool) -> None:
    """A program outside the repository built under BELLA_BUILD_NOTES (a test's, in a temporary directory): its binary's
    directory and its note under build/compiled/last are written to that file, one per line, and the test removes them when
    it ends (conftest.py). A binary is tens of megabytes and the tests build over a thousand programs that are never built
    again; the night of 2026-12-05 ran out of the runner's disk. The repository's programs keep theirs (_forget_previous)."""
    notes = os.environ.get("BELLA_BUILD_NOTES")
    if notes and not program.resolve().is_relative_to(ROOT):
        pointer = _pointer(program, fidelity, syntax_warnings, typed_paths(), _switches())
        with open(notes, "a", encoding="utf-8") as f:
            f.write(f"{out.name}\n{pointer.parent.name}/{pointer.name}\n")


# The runtime's members are linked first, all of them (D5 of docs/phase2-work-list.md, 2026-12-04). C++ keeps one copy of
# each inline function, the first the linker meets; with the archive last, that was the first unit's, often a standard-library
# unit built at -O0, so the runtime's out-of-line calls (std::string's move and size(), Str::index()) ran unoptimised code.
# The three members a program may not reference (zlib's compress and uncompr, libmpdec's mpsignal) are plain C with no
# static initialisers: about 21 KB more. The runtime's static initialisers now run before the units', not after.
RUNTIME_FIRST = ["-Wl,--whole-archive", "-Wl,--no-whole-archive"]


def _link_key(objs: list[Path], lib: Path, strip: list[str], fidelity: str) -> str:
    """A binary's key: its objects and its library by their names, which hold their keys, and how it is linked. A lean
    build's objects differ from an exact one's already, by their flags; the fidelity is named as well, so that the two
    binaries of one program are two by what this says and not by that reasoning."""
    return _key(*(o.name.encode() for o in objs), lib.parent.name.encode(), " ".join(strip).encode(), fidelity.encode(),
                " ".join(RUNTIME_FIRST).encode(), b"typed" if typed_paths() else b"boxed", *_ways())


# Internal switches default on except layout checking, which defaults off. Record deviations in the key of
# every text the passes lower (a module's, a library unit's, a prelude's) and of what is linked from them.
SWITCHES: tuple[tuple[typing.Callable[[], bool], bytes], ...] = ((views_on, b"no views"), (counted_on, b"no counted loops"),
                                                                 (entries_on, b"no plain entries"), (truths_on, b"no machine truths"),
                                                                 (is_in_on, b"no is and in here"), (bound_on, b"no bound marks"),
                                                                 (seq_end_on, b"no sequence end"),
                                                                 (check_layout_on, b"checked L4 layout"),
                                                                 (double_locals_on, b"no double locals"),
                                                                 (local_raise_on, b"no local raise"))
SWITCH_NAMES: tuple[tuple[str, typing.Callable[[], bool]], ...] = (("BELLA_VIEWS", views_on), ("BELLA_COUNTED", counted_on),
                                                                   ("BELLA_ENTRIES", entries_on), ("BELLA_TRUTHS", truths_on),
                                                                   ("BELLA_IS_IN", is_in_on), ("BELLA_BOUND", bound_on),
                                                                   ("BELLA_SEQ_END", seq_end_on),
                                                                   ("BELLA_CHECK_LAYOUT", check_layout_on),
                                                                   ("BELLA_DOUBLE_LOCALS", double_locals_on),
                                                                   ("BELLA_LOCAL_RAISE", local_raise_on))
_SWITCH_DEFAULTS = tuple(on is not check_layout_on for on, _ in SWITCHES)


def _switches() -> tuple[bool, ...]:
    """The build's own settings of the internal switches (BELLA_VIEWS, BELLA_COUNTED, BELLA_ENTRIES, BELLA_TRUTHS, BELLA_IS_IN,
    BELLA_BOUND, BELLA_SEQ_END, BELLA_CHECK_LAYOUT, BELLA_DOUBLE_LOCALS, BELLA_LOCAL_RAISE), in SWITCHES' order."""
    return tuple(on() for on, _ in SWITCHES)


def _ways(settings: tuple[bool, ...] | None = None) -> list[bytes]:
    """Each non-default setting contributes a distinct marker to the key."""
    settings = _switches() if settings is None else settings
    return [words for (_, words), on, default in zip(SWITCHES, settings, _SWITCH_DEFAULTS, strict=True) if on != default]


def _pointer(program: Path, fidelity: str, syntax_warnings: bool = True, typed: bool = True,
             settings: tuple[bool, ...] = _SWITCH_DEFAULTS) -> Path:
    """Where a program's current binary is noted, one note per fidelity, per --syntax-warnings, per typed or boxed
    build (BELLA_TYPED) and per setting of the internal switches (`_ways`): built each way, a program keeps each binary.
    The note of an exact, typed build that warns, with default switches, is where it was before there was a choice, so the
    binary a program had is still replaced."""
    return BUILD / "last" / _key(str(program.resolve()).encode(), *([] if fidelity == "exact" else [fidelity.encode()]),
                                 *([] if syntax_warnings else [b"syntax-warnings=off"]), *([] if typed else [b"boxed"]),
                                 *_ways(settings))


def _forget_previous(program: Path, current: Path, fidelity: str = "exact", syntax_warnings: bool = True) -> None:
    """A program rebuilt replaces its previous binary of the same kind: each change to the runtime would otherwise
    leave one more copy of every program under build/compiled. The previous one stays while another kind's note still
    names it: a program with nothing to warn of is one binary with and without --syntax-warnings (RL-609)."""
    pointer = _pointer(program, fidelity, syntax_warnings, typed_paths(), _switches())
    pointer.parent.mkdir(parents=True, exist_ok=True)
    previous = pointer.read_text(encoding="utf-8") if pointer.exists() else ""
    pointer.write_text(current.name, encoding="utf-8")
    if previous and previous != current.name:
        others = (_pointer(program, f, w, t, ways) for f in FIDELITIES for w in (True, False) for t in (True, False)
                  for ways in itertools.product((True, False), repeat=len(SWITCHES)))
        if not any(other != pointer and other.exists() and other.read_text(encoding="utf-8") == previous for other in others):
            shutil.rmtree(BUILD / previous, ignore_errors=True)


OPTIONS = ("--fidelity", "--syntax-warnings")


def _options(argv: list[str], leading: bool) -> tuple[dict[str, str], list[str]]:
    """`--fidelity=WHICH` or `--fidelity WHICH`, and `--syntax-warnings` likewise, taken out of the arguments, and the
    arguments without them; the last one given of each counts. `leading`: only ahead of the first other argument (under
    --run, what follows the program is the program's own); otherwise anywhere, as -o is."""
    chosen: dict[str, str] = {}
    kept: list[str] = []
    i = 0
    while i < len(argv):
        name, equals, value = argv[i].partition("=")
        if name in OPTIONS and equals:
            chosen[name], i = value, i + 1
        elif argv[i] in OPTIONS:
            chosen[argv[i]], i = (argv[i + 1] if i + 1 < len(argv) else ""), i + 2
        elif leading:
            break
        else:
            kept.append(argv[i])
            i += 1
    return chosen, kept + argv[i:]


def main(argv: list[str]) -> int:
    options, argv = _options(argv, leading=True)                 # ahead of --run
    run = argv[:1] == ["--run"]
    if run:
        argv = argv[1:]
    late, argv = _options(argv, leading=run)                     # after --run; anywhere when the command only builds
    options |= late
    chosen = options.get("--fidelity")
    out_path = None
    if not run and "-o" in argv:
        i = argv.index("-o")
        out_path = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    # the option, else the environment (an empty value is no value, as BELLA_JOBS reads its own), else exact. A value that
    # is neither stops here: falling back to exact would run the wrong build under the right name
    fidelity = chosen if chosen is not None else os.environ.get("BELLA_FIDELITY") or "exact"
    if fidelity not in FIDELITIES:
        print(f"bella: {'--fidelity' if chosen is not None else 'BELLA_FIDELITY'} is {fidelity!r}: a build is {' or '.join(FIDELITIES)}",
              file=sys.stderr)
        return 2
    # the same for the compiler's warnings at each start: on unless the option or the environment says off
    said = options.get("--syntax-warnings")
    warns = said if said is not None else os.environ.get("BELLA_SYNTAX_WARNINGS") or "on"
    if warns not in SYNTAX_WARNINGS:
        print(f"bella: {'--syntax-warnings' if said is not None else 'BELLA_SYNTAX_WARNINGS'} is {warns!r}: it is "
              f"{' or '.join(SYNTAX_WARNINGS)}", file=sys.stderr)
        return 2
    try:                                         # BELLA_TYPED=off: the boxed build (internal; review A59, RL-1211)
        typed_paths()
        _switches()                              # BELLA_VIEWS=off: every load counted (internal; review A76); BELLA_COUNTED=off:
                                                 # no range loop on a counter (review A78); BELLA_ENTRIES=off: no plain entries
    except ValueError as exc:
        print(f"bella: {exc}", file=sys.stderr)
        return 2
    program = Path(argv[0])
    named = run_filename(argv[0])                # __file__ and co_filename: the path made absolute as CPython 3.15 makes it
    try:
        exe = build(program, named, notes=not run, fidelity=fidelity, syntax_warnings=warns == "on", main_file=named)
    except (Unsupported, L.DialectError, SyntaxError, wf2.WellFormednessError) as exc:   # as the evaluators refuse (RL-612)
        print(f"bella: refused: {exc}", file=sys.stderr)
        return REFUSED
    if out_path is not None:
        out_path.write_bytes(exe.read_bytes())
        out_path.chmod(0o755)
        exe = out_path
    if not run:
        print(exe)
        return 0
    sys.stdout.flush()
    os.execv(exe, [argv[0], *argv[1:]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
