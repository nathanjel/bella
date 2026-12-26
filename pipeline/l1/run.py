"""Run a program through the frontend, wf1 and eval1, as `python program.py args` would.

    python pipeline/l1/run.py [--modules program|closure] [--lock LOCK] program.py [args...]

The conformance harness uses it as a runner (``harness.py check --runner "... run.py {case}"``).
The program runs as `__main__` in a module of its own, with sys.argv and sys.path[0] as CPython
sets them (no script directory under -P). Imported modules come from pipeline/l1/modules.py:
with `--modules program` (the default) eval1 runs the program's own modules and the standard
library is the host's, and the texts the program's own module bodies stage are the build's dry run's, made at the
program's first exec, eval or compile; with `--modules closure` eval1 also runs every compiled standard-library
module of the lock and the Python shims, all lowered before the program starts (decision P-1).

A program the frontend cannot lower, or that wf1 rejects (a name bound nowhere is a compile-time
NameError in the program's own modules, spec section 8), is not run: stderr
``bella-eval1: unsupported: ...`` and exit 70, the staging refusal's status. A refusal reached while it runs (decision P-1: a module that is
not lowered, a coroutine run) stops it with ``bella: refused: ...`` and exit 70; no except clause
catches it and no finally block runs. An exception the program does not catch ends it as
CPython ends it, with exit 1 and the exception's last line on stderr; the frames above it are
eval1's own, so only the D-06-masked shape is comparable.
"""
from __future__ import annotations

import sys

STARTUP = list(sys.modules)     # what CPython imported before this script's first line

import os  # noqa: E402
import traceback  # noqa: E402
from typing import Any  # noqa: E402
import types  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REFUSED = 70


def _refuse(message: str, prefix: str = "bella-eval1: unsupported") -> int:
    sys.stdout.flush()
    print(f"{prefix}: {message}", file=sys.stderr)
    return REFUSED


def _compiler_warnings(startup: list[str]) -> dict[str, types.ModuleType]:
    """Give the compiler its own warnings module and filter version.

    Every catch_warnings and simplefilter used to compile host code would
    otherwise advance the C accelerator's counter. It is interpreter-wide:
    reimporting warnings cannot undo a single increment. Keep the compiler's
    counter in its Python module, including when lowering a later import.
    """
    from functools import partial

    saved: dict[str, types.ModuleType] = {name: sys.modules.pop(name) for name in ("warnings", "_py_warnings") if name in startup}
    options = sys.warnoptions
    try:
        # Startup has already applied these to the native filters.
        sys.warnoptions = []
        import warnings
        implementation = sys.modules["_py_warnings"]
    finally:
        sys.warnoptions = options
    host: Any = warnings
    host._filters_mutated_lock_held = implementation._filters_mutated_lock_held
    host.catch_warnings = partial(host.catch_warnings, module=host)
    return saved


def main(argv: list[str], level: int = 1, startup: list[str] | None = None) -> int:
    """`level` 2 runs the program through L2 and eval2 (pipeline/l2/run.py) instead of eval1."""
    startup = STARTUP if startup is None else startup
    saved_warnings = _compiler_warnings(startup)
    sys.path.insert(0, str(ROOT))
    import importlib.machinery

    from pipeline.l1 import coroutines
    from pipeline.l1.eval1 import Interpreter
    from pipeline.l1.frontend import lower
    from pipeline.l1.grammar import DialectError, Refused, Unsupported
    from pipeline.l1.modules import ModuleSystem
    from pipeline.l1.wf import WellFormednessError, check
    sys.path.remove(str(ROOT))

    modules, lock = "program", None
    while argv and argv[0].startswith("--"):
        flag, argv = argv[0], argv[1:]
        if flag == "--modules" and argv:
            modules, argv = argv[0], argv[1:]
        elif flag == "--lock" and argv:
            lock, argv = Path(argv[0]), argv[1:]
        else:
            print(f"run.py: unknown option {flag}", file=sys.stderr)
            return 2
    if not argv:
        print("usage: run.py [--modules program|closure] [--lock LOCK] program.py [args...]", file=sys.stderr)
        return 2
    path = Path(argv[0])
    unsupported = "bella-eval1: unsupported" if level == 1 else "bella-eval2: unsupported"
    typed: dict[Path, Any] = {}
    try:
        if level == 2 and os.environ.get("BELLA_CHECK_TYPES") in ("1", "report"):
            # eval2's checking mode (phase 2's C1): the oracle's types of the program's own modules, as the build has them, made
            # in a process of their own (the program runs in this one)
            from pipeline.oracle_apart import program_types_apart
            typed = program_types_apart(path)
        program = lower(path.read_text(encoding="utf-8"), str(path.resolve()), typed=typed.get(path.resolve()))
        check(program, frozenset({"__file__"}))
    except (Unsupported, DialectError, SyntaxError, WellFormednessError) as exc:
        return _refuse(str(exc), unsupported)
    interp: Any = Interpreter()
    if level == 2:
        from pipeline.l2 import wf as wf2
        from pipeline.l2.bound import bound
        from pipeline.l2.eval2 import Interpreter as Interpreter2
        from pipeline.l2.lifetimes import lifetimes
        from pipeline.l2.lower import to_l2
        from pipeline.l2.views import views
        try:
            lowered = bound(views(lifetimes(to_l2(program))))
            wf2.check(lowered, lifetimes=True)
        except (Unsupported, wf2.WellFormednessError, SyntaxError) as exc:
            return _refuse(str(exc), unsupported)
        interp = Interpreter2()
    system = ModuleSystem(interp, modules, lock)
    system.typed = typed
    blocked: list[str] = []
    if modules != "closure":
        # the program's own staged texts (spec section 8: a text its modules' bodies hand to exec, eval or compile), made at its
        # first such call: the dry run the build makes, in the build's configuration, so the legs run the texts the compiled
        # program runs (C-8-24), and a program that makes no such call makes no dry run. A dry run the program's body ended
        # gives no texts (each call stops as not staged, as the compiled program's does); one the tool failed stops the run.
        # Imported now: the import system is the program's once it starts.
        from pipeline.l1.staged import Staged
        from pipeline.staging import run as staging

        def stage_program() -> Any:
            try:
                artefact = staging.program_artefact(path, None, staging.phase1_blocked(), bool(sys.flags.safe_path), sys.flags.optimize)
            except staging.DryRunFailed as exc:
                if exc.tool:
                    raise Refused(f"the program's dry run failed: {exc}") from None
                return Staged([])
            return Staged([artefact.with_suffix(".bin")])
        interp.stage = stage_program
    if modules == "closure":
        # the staged texts (docs/staging.md): the dry runs' artefacts for the standard library and
        # for this program, made (or taken from build/staging) as the replay model takes them,
        # in the phase-1 configuration, whose omissions (D-20) this run blocks too
        from pipeline.l1.staged import Staged
        from pipeline.staging import run as staging
        blocked = staging.phase1_blocked()
        optimize = sys.flags.optimize
        artefacts = [staging.stdlib_artefact(blocked, optimize),
                     staging.program_artefact(path, lock, blocked, bool(sys.flags.safe_path), optimize)]
        interp.staged = Staged([a.with_suffix(".bin") for a in artefacts])
        failed = system.prelower()
        if level == 2:
            # L2 and the host code eval2 runs, made now, while sys.modules holds the host's modules
            for name, source in system.closure.items():
                if source in system.cache:
                    interp.prepare(system.cache[source], name)
        if failed:
            # decision P-1 compiles these to statement refusals; until step B the module refuses
            print(f"bella-eval1: {len(failed)} closure modules do not lower yet: "
                  f"{', '.join(sorted(failed))}", file=sys.stderr)

    # the process looks as `python program.py` leaves it: argv, sys.path[0], a fresh __main__
    sys.argv = list(argv)
    if sys.path and not sys.flags.safe_path:
        sys.path[0] = str(path.resolve().parent)       # run.py's directory was there
    needs_sites = coroutines.needs_sites(program)
    if needs_sites:
        # Collect the frontend's cycles before allocating __main__. Keeping
        # the module and its contents in the same generation matters to the
        # order of the host's exit collection (including unawaited warnings).
        import gc
        gc.collect()
    main_module = types.ModuleType("__main__")
    main_module.__dict__["__builtins__"] = __import__("builtins")
    main_module.__file__ = str(path.resolve())
    main_module.__loader__ = importlib.machinery.SourceFileLoader("__main__", str(path.resolve()))  # type: ignore[assignment]
    sys.modules["__main__"] = main_module
    for name in blocked:
        sys.modules[name] = None  # type: ignore[assignment]  # D-20: absent in phase 1, as the replay blocks it
    sys.modules.pop("warnings", None)
    sys.modules.pop("_py_warnings", None)
    sys.modules.update(saved_warnings)
    coroutines.install_depth_hooks()
    system.activate(startup)   # start-up's imports already see D-20's omissions (G6 2.7.4)
    if needs_sites:
        coroutines.enabled = True
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    status = _run_program(interp, program if level == 1 else lowered, main_module, system, unsupported)
    if level == 2:
        from pipeline.l2.eval2 import CHECK_TYPES, TYPE_PLACES, TYPE_VIOLATIONS, TYPES_REPORT as census
        if TYPE_PLACES and CHECK_TYPES == "report" and census:
            # the census (tools/eval1_corpus.py --level 2): each place once, named by the program's file, appended in one write
            with open(census, "a", encoding="utf-8") as out:
                out.write("".join(f"{path.name}: {place}\n" for place in dict.fromkeys(TYPE_PLACES)))
        elif TYPE_VIOLATIONS and CHECK_TYPES == "report":
            for where in dict.fromkeys(TYPE_VIOLATIONS):
                print(f"bella-eval2: the oracle's type does not hold: {where}", file=sys.stderr)
        elif TYPE_VIOLATIONS:                           # even where the program caught the refusal: the verdict wins over its end
            print(f"bella-eval2: the oracle's type does not hold: {TYPE_VIOLATIONS[0]}", file=sys.stderr)
            return 70
    return status


def _run_program(interp: Any, module: Any, main_module: types.ModuleType, system: Any, unsupported: str) -> int:
    """The program's body under the evaluator, and the status it ends with, as `python program.py` ends."""
    from pipeline.l1 import coroutines
    from pipeline.l1.grammar import Refused, Unsupported   # main imported it, with the repository on the path
    try:
        interp.run_in(module, main_module.__dict__)
    except SystemExit as exc:
        # Let the host release the exit traceback after the launcher's
        # frames have unwound, before running atexit.
        if coroutines.enabled:
            raise
        code = exc.code
        if code is None or isinstance(code, int):
            return code or 0
        print(code, file=sys.stderr)
        return 1
    except Refused as exc:
        return _refuse(str(exc), "bella: refused")     # decision P-1: what the program reached is not lowered
    except Unsupported as exc:
        return _refuse(str(exc), unsupported)
    except BaseException as exc:  # noqa: BLE001  # the program's uncaught exception ends it, as in CPython
        sys.stdout.flush()
        if coroutines.enabled:
            # _PyErr_PrintEx holds the traceback through the exit callbacks.
            sys.last_exc = sys.last_value = exc
            sys.last_type = type(exc)
            sys.last_traceback = exc.__traceback__
        system.deactivate()                             # the host's traceback, warnings, linecache
        if os.environ.get("BELLA_EVAL1_TRACEBACK"):     # development: eval1's own frames too
            traceback.print_exc()
            return 1
        print("Traceback (most recent call last):", file=sys.stderr)
        print("".join(traceback.format_exception_only(exc)), end="", file=sys.stderr)
        return 1
    finally:
        sys.stdout.flush()
    return 0

if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    raise SystemExit(main(sys.argv[1:]))
