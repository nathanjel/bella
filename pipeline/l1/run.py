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
import sys

STARTUP = list(sys.modules)     # what CPython imported before this script's first line

import os  # noqa: E402

# -P omits the script directory but still honours PYTHONPATH. Import the
# launcher with just Bella and the pinned interpreter's library on its path.
_stdlib = os.path.dirname(os.__file__)
_host_path = [_stdlib, os.path.join(_stdlib, "lib-dynload")]
_saved_path = sys.path
sys.path = _host_path.copy()
try:
    import builtins
    import encodings
    import importlib.machinery
    import io
    import marshal
    import re
    import subprocess
    import tokenize
    import traceback
    import types
    from pathlib import Path
    from typing import Any, Never, cast

    ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(ROOT))
    from pipeline.host import Path as HostPath, __builtins__ as __builtins__
    from pipeline.l1 import coroutines
    from pipeline.l1.eval1 import Interpreter
    from pipeline.l1.frontend import lower
    from pipeline.l1.grammar import DialectError, Refused, Unsupported
    from pipeline.l1.modules import ModuleSystem
    from pipeline.l1.wf import WellFormednessError, check
    from pipeline.l1.staged import Staged
    from pipeline.omissions import phase1_omissions
    from pipeline.staging import run as staging
finally:
    sys.path = _saved_path
    del _saved_path

REFUSED = 70



def _refuse(message: str, prefix: str = "bella-eval1: unsupported") -> int:
    sys.stdout.flush()
    print(f"{prefix}: {message}", file=sys.stderr)
    return REFUSED


def _file_error(path: Path) -> Never:
    """Use the pin's file tokenizer for its lookahead and token start.
    compile(bytes) uses the string tokenizer. The helper has no program
    search paths or modules, and cannot execute the script even on success.
    """
    helper = ROOT / "pipeline" / "l1" / "diagnose.py"
    proc = subprocess.run([sys.executable, "-I", "-S", str(helper), str(path)],
                          stdout=subprocess.PIPE, check=True)
    name, args = marshal.loads(proc.stdout)
    if name == "SystemError":
        raise Unsupported(f"{path}: file parser accepted undecodable script source")
    raise {"SyntaxError": SyntaxError, "IndentationError": IndentationError, "TabError": TabError,
           "UnicodeDecodeError": UnicodeDecodeError}[name](*args)


def _script_source(path: Path) -> str:
    """Decode a main script. Ask the host's file tokenizer about malformed input
    before lowering, since even the order of syntax and decoding errors depends
    on how far the parser demanded tokens. Imports use the bytes tokenizer.
    """
    data = path.read_bytes()
    bom = data.startswith(b"\xef\xbb\xbf")
    raw = data.removeprefix(b"\xef\xbb\xbf")
    cookie = cast(re.Pattern[bytes], tokenize.cookie_re)  # bytes on 3.15

    # tok_underflow_file keeps the first blank/comment line pending while it
    # seeks a declaration. EOF with no second physical line skips validation
    # altogether. A NUL, however, is checked by the lexer on each line read.
    encoding = "utf-8"
    end = 0
    for i, line in enumerate(re.finditer(rb"[^\r\n]*(?:\r\n?|\n|$)", raw)):
        if i == 2 or not tokenize.blank_re.match(line[0]):
            break
        if b"\x00" in line[0]:
            _file_error(path)
        match = cookie.match(line[0])
        if match:
            encoding = tokenize._get_normal_name(match[1].decode())  # type: ignore[attr-defined]
            end = line.end()
            if bom and encoding != "utf-8":
                _file_error(path)
            break
        if i == 0 and line.end() == len(raw):
            return ""  # no tokens

    def lines(text: bytes) -> bytes:
        return text.replace(b"\r\n", b"\n").replace(b"\r", b"\n")

    try:
        if encoding == "utf-8":
            source = lines(raw).decode()
        else:
            # fp_setreadl backs up a byte and consumes the declaration's
            # ending. The stream decoder only supplies the subsequent lines.
            with io.TextIOWrapper(io.BytesIO(raw[end - 1:]), encoding=encoding) as stream:
                stream.readline()
                # tok_underflow_file validates the pending raw buffer, then
                # discards the decoded result. Keep its ASCII comment syntax
                # byte for byte: even a decoded newline cannot end a comment.
                header = lines(raw[:end])
                if not header.endswith(b"\n"):
                    header += b"\n"
                header.decode(encoding)
                source = header.decode("latin-1") + stream.read()
    except (UnicodeError, LookupError):
        _file_error(path)
    if "\x00" in source:
        _file_error(path)
    return source


def main(argv: list[str], level: int = 1, startup: list[str] | None = None) -> int:
    """`level` 2 runs the program through L2 and eval2 (pipeline/l2/run.py) instead of eval1."""
    startup = STARTUP if startup is None else startup
    if level == 2:
        saved_path = sys.path
        sys.path = [str(ROOT), *_host_path]
        try:
            if os.environ.get("BELLA_CHECK_TYPES") in ("1", "report"):
                from pipeline.oracle_apart import program_types_apart
            from pipeline.l2 import wf as wf2
            from pipeline.l2.bound import bound
            from pipeline.l2.eval2 import Interpreter as Interpreter2
            from pipeline.l2.eval2 import CHECK_TYPES, TYPE_PLACES, TYPE_VIOLATIONS, TYPES_REPORT as census
            from pipeline.l2.lifetimes import lifetimes
            from pipeline.l2.lower import to_l2
            from pipeline.l2.views import views
        finally:
            sys.path = saved_path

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
    # Use the installed package directory, as in the harness's isolated
    # interpreter. sitecustomize may already have prepended a search path.
    # Loading the harness here would resolve concurrent.futures' lazy imports (C-7-127).
    omissions = phase1_omissions(ROOT / "manifest.toml", os.listdir(Path(encodings.__file__).parent))
    path = Path(argv[0])
    unsupported = "bella-eval1: unsupported" if level == 1 else "bella-eval2: unsupported"
    try:
        script = _script_source(path.absolute())
    except Unsupported as exc:
        return _refuse(str(exc), unsupported)
    except (SyntaxError, UnicodeDecodeError) as exc:
        sys.stderr.writelines(traceback.format_exception_only(exc))
        return 1
    typed: dict[Path, Any] = {}
    try:
        if level == 2 and os.environ.get("BELLA_CHECK_TYPES") in ("1", "report"):
            # eval2's checking mode (phase 2's C1): the oracle's types of the program's own modules, as the build has them, made
            # in a process of their own (the program runs in this one)
            typed = program_types_apart(path)
        # Drop only the launcher's imports before the main parse. A parser
        # warning can itself import warnings, which then belongs to the program.
        # subprocess pulled in threading. Otherwise the host runs an
        # extra threading._shutdown using the program's reversed at exit.
        for name in ("warnings", "_py_warnings", "threading"):
            if name not in startup:
                sys.modules.pop(name, None)
        program = lower(script, str(path.resolve()), typed=typed.get(path.resolve()))
        check(program, frozenset({"__file__"}))
    except (Unsupported, DialectError, SyntaxError, WellFormednessError) as exc:
        return _refuse(str(exc), unsupported)
    interp: Any = Interpreter()
    if level == 2:
        try:
            lowered = bound(views(lifetimes(to_l2(program))))
            wf2.check(lowered, lifetimes=True)
        except (Unsupported, wf2.WellFormednessError, SyntaxError) as exc:
            return _refuse(str(exc), unsupported)
        interp = Interpreter2()
    system = ModuleSystem(interp, modules, lock)
    system.typed = {HostPath(p): value for p, value in typed.items()}
    blocked: list[str] = []
    if modules != "closure":
        # the program's own staged texts (spec section 8: a text its modules' bodies hand to exec, eval or compile), made at its
        # first such call: the dry run the build makes, in the build's configuration, so the legs run the texts the compiled
        # program runs (C-8-24), and a program that makes no such call makes no dry run. A dry run the program's body ended
        # gives no texts (each call stops as not staged, as the compiled program's does); one the tool failed stops the run.

        def stage_program() -> Any:
            try:
                artefact = staging.program_artefact(path, None, omissions, bool(sys.flags.safe_path), sys.flags.optimize)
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
        blocked = omissions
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
        import gc  # a built-in module: no path entry can stand for it
        gc.collect()
    main_module = types.ModuleType("__main__")
    main_module.__dict__["__builtins__"] = builtins
    main_module.__file__ = str(path.resolve())
    main_module.__loader__ = importlib.machinery.SourceFileLoader("__main__", str(path.resolve()))  # type: ignore[assignment]
    sys.modules["__main__"] = main_module
    for name in blocked:
        sys.modules[name] = None  # type: ignore[assignment]  # D-20: absent in phase 1, as the replay blocks it
    coroutines.install_depth_hooks()
    system.activate(startup)   # start-up's imports already see D-20's omissions (G6 2.7.4)
    if needs_sites:
        coroutines.enabled = True
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    status = _run_program(interp, program if level == 1 else lowered, main_module, system, unsupported)
    if level == 2:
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
