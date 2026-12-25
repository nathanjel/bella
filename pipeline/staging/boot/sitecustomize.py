"""The replay model: a program run as the compiled program would run it (docs/staging.md).

pipeline/staging/run.py puts this directory on PYTHONPATH, so CPython runs this file at
start-up, before the program, and then runs the program exactly as `python script.py` would
(same `__main__`, arguments, tracebacks). From here on:

* the phase-1 configuration holds: the D-20 omissions behave as modules not installed;
* `exec`, `eval` and `compile` of a text answer only with what the dry run staged, looked up by
  the calling function, the operation, the source as given and the compilation parameters, and
  compiled at build time (the stand-in for the C++ the compiler emits); a code object that a
  staged `compile` returned may be run. Any other text or code object stops the program with
  the E-01 refusal, which no `except` clause sees (design section 10.4: a refusal is not a
  Python exception);
* a function in the manifest's `[entry_stops]` or `[refused]` table or a closure lock's
  unsupported functions stops the program after argument binding;
* `annotationlib` is the phase-1 shim (runtime/shims/annotationlib.py): where CPython re-runs an
  annotate function's `__code__` against substitute globals, it calls the second entry point
  the compiler generated for that `__annotate__` (decision S-1, pipeline/staging/annotations.py).

Model scaffolding, not part of the contract: the import system keeps the real `exec` and
`compile` (a compiled program has no loader; its modules are compiled in), and so does the
`traceback` module's parse for carets (the traceback adaptation formats from source maps). An
entry point is found by the annotate function's code object, where the compiler attaches it to
the function it generates. Nothing is imported here that start-up has not imported.
"""
import builtins
import marshal
import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:                  # nothing beyond start-up's modules is imported at runtime
    from types import FrameType
    from typing import Any, NoReturn
    from pipeline.staging.boot._staged_warnings import before_text, fail, replay
else:
    from _staged_warnings import before_text, fail, replay

_REAL_EXEC = builtins.exec
_REAL_EVAL = builtins.eval
_REAL_COMPILE = builtins.compile
_CodeType = type(_REAL_COMPILE("0", "<bella>", "eval"))


def _refuse(message: str) -> NoReturn:
    """Stop the program, as a runtime refusal does: flushed output, no except clause, no
    finally block, no atexit handler, exit status 70."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:  # noqa: BLE001, S110  # a closed stream must not hide the refusal
            pass
    os.write(2, f"bella: refused: {message}\n".encode())
    os._exit(70)


def _site(frame: FrameType) -> str:
    """The function a call is made from (no line: see pipeline/staging/dryrun.py)."""
    return f"{frame.f_globals.get('__name__')}:{frame.f_code.co_qualname}"


def _where(frame: FrameType) -> str:
    return f"{_site(frame)}:{frame.f_lineno}"


_texts: dict[tuple[str, str, str | bytes], Any] = {}   # (site, operation, source as given) -> (code, future flags)
_compiled: dict[tuple[Any, ...], Any] = {}          # compile(): what it depends on -> outcome
_diagnostics: dict[tuple[Any, ...], Any] = {}
_parsed: dict[tuple[Any, ...], int] = {}
_failures: dict[tuple[Any, ...], Any] = {}
_staged_code: dict[int, Any] = {}                   # the code objects staged compile() handed out, by id (kept alive)
_FUTURE_MASK = 0x3FE0000                            # every CO_FUTURE_* flag
_AST_RESULT = 0x400 | 0x8000                        # PyCF_ONLY_AST, PyCF_OPTIMIZED_AST
_entry_points: dict[str, tuple[tuple[str, ...], Any]] = {}   # annotate key -> (free variables, code)
_declined: dict[str, str] = {}                      # annotate key -> why the build declined its entry point
_FunctionType: Any = type(_refuse)        # types.FunctionType, without importing types
_rt = type(sys)("annotate_rt")          # the entry points' helpers; not in sys.modules
_intrinsics: dict[tuple[str, ...], Any] = {}
_refused: dict[str, str] = {}                       # "module:qualname" -> refusal (manifest [refused])
_unstaged: dict[str, str] = {}                      # "module:qualname" -> refusal for a miss (manifest [unstaged])
_unsupported: dict[str, list[str]] = {}             # module -> functions phase 1 refuses ([lazy_unsupported])
_mechanism = os.environ.get("BELLA_STAGING_MECHANISM", "staged")
_NAMEDTUPLE_SITE = "collections:namedtuple"


def _miss(kind: str, frame: FrameType) -> NoReturn:
    site = _site(frame)
    confined = _unstaged.get("*")                # where the program's dry run was ended early, if it was (review F17 #7)
    _refuse(_unstaged.get(site) or f"E-01: {kind} at {_where(frame)} of a text the dry run did not stage (spec section 8)"
            + (f"; {confined}" if confined else ""))


def _code_for(kind: str, source: Any, frame: FrameType, g: Any) -> Any:
    site = _site(frame)
    if site in _refused:         # a phase policy, enforced whether or not the dry run staged the text
        _refuse(_refused[site])
    if isinstance(source, _CodeType):
        if _staged_code.get(id(source)) is source:   # code a staged compile() returned: compiled at build time
            return source
        _refuse(f"E-01: {kind} of a code object at {_where(frame)}")
    if not isinstance(source, (str, bytes)):
        _refuse(f"E-01: {kind} of a {type(source).__name__} at {_where(frame)}")
    if _mechanism == "intrinsics":
        fields = frame.f_locals.get("field_names") if site == _NAMEDTUPLE_SITE else None
        code = _intrinsics.get(tuple(fields)) if fields is not None else None
        if code is None:
            _refuse(f"E-01: {kind} at {_where(frame)}: no compiler intrinsic generates this code (fields {fields!r})")
        return code
    staged = _texts.get((site, kind, source))       # the source as given: str or bytes, unprocessed
    if staged is None:
        _miss(kind, frame)
    code, flags = staged
    if frame.f_code.co_flags & _FUTURE_MASK != flags:     # compiled in another context
        _refuse(f"E-01: {kind} at {_where(frame)}: the caller's __future__ flags differ from the staged code's")
    key = (site, kind, source)
    before_text(_diagnostics.get(key, ()), _parsed.get(key, 0), _failures.get(key), frame.f_globals if g is None else g)
    return code


def _namespaces(frame: FrameType, g: Any, loc: Any) -> tuple[Any, Any]:
    if g is None:
        g = frame.f_globals
        if loc is None:      # PEP 667: a function's locals() is a snapshot
            loc = dict(frame.f_locals) if frame.f_code.co_flags & 0x1 else frame.f_locals
    return g, loc


def exec(source: Any, globals: Any = None, locals: Any = None, /, *, closure: Any = None) -> None:  # noqa: A001
    frame = sys._getframe(1)
    if closure is not None and not isinstance(source, _CodeType):
        raise TypeError("closure can only be used when source is a code object")   # as CPython's exec
    code = _code_for("exec", source, frame, globals)
    g, loc = _namespaces(frame, globals, locals)
    if closure is None:
        _REAL_EXEC(code, g, loc)  # noqa: S102  # staged code, compiled at build time
    else:
        _REAL_EXEC(code, g, loc, closure=closure)  # noqa: S102


def eval(source: Any, globals: Any = None, locals: Any = None, /) -> Any:  # noqa: A001
    frame = sys._getframe(1)
    code = _code_for("eval", source, frame, globals)
    g, loc = _namespaces(frame, globals, locals)
    return _REAL_EVAL(code, g, loc)  # noqa: S307


def compile(source: Any, filename: Any, mode: str, flags: int = 0, dont_inherit: bool = False,  # noqa: A001
            optimize: int = -1, *, module: Any = None, _feature_version: int = -1) -> Any:
    """A staged compile() returns the code compiled at build time, or raises what it raised."""
    frame = sys._getframe(1)
    caller: FrameType | None = frame
    while caller is not None:
        if caller.f_globals.get("__name__") == "traceback":
            return _REAL_COMPILE(source, filename, mode, flags, dont_inherit, optimize, module=module,
                                 _feature_version=_feature_version)
        caller = caller.f_back
    site = _site(frame)
    if site in _refused:
        _refuse(_refused[site])
    if not isinstance(source, (str, bytes)) or flags & _AST_RESULT:
        _refuse(f"E-01: compile at {_where(frame)}")
    inherited = 0 if dont_inherit else frame.f_code.co_flags & _FUTURE_MASK
    key = (site, "compile", source, str(filename), str(mode), flags | inherited, optimize, module, _feature_version)
    outcome = _compiled.get(key)
    if outcome is None:
        _miss("compile", frame)
    if key in _diagnostics:
        replay(_diagnostics[key], filename, *(() if module is None else (module,)))
    if outcome[0] == "raises":
        if key in _diagnostics:
            fail(filename, *outcome[1:])
        cls = getattr(builtins, outcome[1], None)
        if not (isinstance(cls, type) and issubclass(cls, BaseException)):
            _refuse(f"E-01: compile at {_where(frame)} raised {outcome[1]}, which is not a built-in exception")
        raise cls(*outcome[2])
    code = outcome[1].replace()     # a code object of its own per call, equal to the staged one, as compile() makes each time
    _staged_code[id(code)] = code
    return code


def _stop() -> NoReturn:
    _refuse(globals()["_entry_message"])


def _patch(module: object, patches: dict[str, str]) -> None:
    """Let CPython bind the original parameters before running the stop. The template
    uses only globals, so its body is independent of the number of local slots."""
    for qualname, message in patches.items():
        owner: Any = module
        *path, attr = qualname.split(".")
        for part in path:
            owner = getattr(owner, part)
        descriptor = vars(owner)[attr]
        fn = descriptor.__func__ if isinstance(descriptor, (classmethod, staticmethod)) else descriptor
        c = fn.__code__
        code = _stop.__code__.replace(co_name=c.co_name, co_qualname=c.co_qualname, co_flags=c.co_flags,
                                      co_argcount=c.co_argcount, co_posonlyargcount=c.co_posonlyargcount,
                                      co_kwonlyargcount=c.co_kwonlyargcount, co_nlocals=c.co_nlocals, co_varnames=c.co_varnames)
        replacement = _FunctionType(code, {"_refuse": _refuse, "_entry_message": message, "__name__": fn.__module__},
                                    fn.__name__, fn.__defaults__)
        replacement.__kwdefaults__ = fn.__kwdefaults__
        setattr(owner, attr, type(descriptor)(replacement) if descriptor is not fn else replacement)


def _key_of(annotate: object) -> str | None:
    """The entry point's identity for a live annotate function (model only: in Bella the compiler
    attaches the entry point to the function). A function the build declined is refused here,
    with the build's reason, rather than taken for one the compiler did not generate."""
    code = getattr(annotate, "__code__", None)
    if not isinstance(code, _CodeType):
        return None
    key: str = _rt.entry_key(code)
    if key in _declined:
        _refuse(f"[P2+] annotationlib: the build declined the entry point of {code.co_qualname}: {_declined[key]}")
    return key


def _entry_point(annotate: object) -> tuple[tuple[str, ...], Any]:
    key = _key_of(annotate)
    entry = _entry_points.get(key) if key is not None else None
    if entry is None:
        _refuse("[P2+] annotationlib: FORWARDREF and STRING of an annotate function the compiler did not "
                "generate re-run its __code__ (spec section 3; docs/staging.md, decision S-1)")
    return entry


def _hand_written(annotate: object) -> bool:
    """A function the compiler did not generate: no entry point, and none the build declined."""
    key = _key_of(annotate)
    return isinstance(annotate, _FunctionType) and (key is None or key not in _entry_points)


def _value_only(annotate: Any) -> Any:
    """FORWARDREF's stand-in for the re-run of a function the compiler did not generate (the compiled
    runtime's i_value_only_call): the function with its own globals, its NotImplementedError raised as
    it is, anything else refused. Model only in one respect: this stand-in is a frame of its own, which
    the compiled one is not, so a traceback through it has one frame more."""
    def rerun(format: int) -> Any:
        try:
            annotate(format)
        except NotImplementedError:
            raise
        except Exception:
            pass
        _refuse("[P2+] annotationlib: FORWARDREF of an annotate function the compiler did not generate, which supports "
                "VALUE_WITH_FAKE_GLOBALS, re-runs its __code__ (decision S-1)")
    return rerun


class _Hooks:
    """What the shim asks the runtime (in Bella, what the compiler provides)."""

    @staticmethod
    def annotate_freevars(annotate: Any) -> tuple[str, ...]:
        if _hand_written(annotate):
            freevars: tuple[str, ...] = annotate.__code__.co_freevars
            return freevars
        return _entry_point(annotate)[0]

    @staticmethod
    def annotate_with(annotate: object, globals: dict[str, Any], closure: tuple[Any, ...] | None = None,
                      argdefs: object = None, kwdefaults: object = None, value_only: bool = False) -> Any:
        """The function CPython builds from annotate.__code__ with these globals and cells: the
        entry point, with them as the defaults of its last two parameters, so that calling it adds
        its own frame alone, as the rebuilt function's call does; with value_only, for a function
        the compiler did not generate, the stand-in."""
        if value_only and _hand_written(annotate):
            return _value_only(annotate)
        freevars, code = _entry_point(annotate)
        cells = dict(zip(freevars, closure or (), strict=True))
        return _FunctionType(code, {"_rt": _rt, "__builtins__": builtins}, None, (globals, cells))

    @staticmethod
    def set_class(obj: object, cls: type) -> None:
        """transmogrify's `obj.__class__ = ForwardRef`, which the shim asks of the runtime."""
        obj.__class__ = cls

    @staticmethod
    def refuse(message: str) -> NoReturn:
        _refuse(message)


class _ShimLoader:
    @staticmethod
    def create_module(spec: object) -> None:
        return None

    @staticmethod
    def exec_module(module: object) -> None:
        origin = module.__spec__.origin  # type: ignore[attr-defined]
        with open(origin, "rb") as f:
            code = _REAL_COMPILE(f.read(), origin, "exec", dont_inherit=True)
        vars(module)["_bella"] = _Hooks
        _REAL_EXEC(code, vars(module))  # noqa: S102


class _PatchingLoader:
    """A module whose code reaches what a compiled program cannot provide, with that one entry
    point replaced by its refusal (model only: in Bella the refusal is where `__code__` is read)."""

    patches: dict[str, dict[str, str]] = {}   # module -> qualname -> stop message

    def __init__(self, loader: Any, name: str) -> None:
        self._loader, self._name = loader, name

    def __getattr__(self, attr: str) -> Any:
        return getattr(self._loader, attr)

    def create_module(self, spec: object) -> object:
        return self._loader.create_module(spec)

    def exec_module(self, module: object) -> None:
        self._loader.exec_module(module)
        _patch(module, self.patches[self._name])


class _ShimFinder:
    shims: dict[str, str] = {}

    @classmethod
    def find_spec(cls, name: str, path: object = None, target: object = None) -> object:
        if name in _PatchingLoader.patches:
            finders: list[Any] = list(sys.meta_path)
            for finder in finders:
                spec = None if finder is cls else finder.find_spec(name, path, target)
                if spec is not None:
                    spec.loader = _PatchingLoader(spec.loader, name)
                    return spec
        origin = cls.shims.get(name)
        if origin is None:
            return None
        spec = sys.modules["_frozen_importlib"].ModuleSpec(name, _ShimLoader, origin=origin)
        spec.has_location = True
        return spec


def _install() -> None:
    for name in filter(None, os.environ.get("BELLA_SIMULATE_BLOCK", "").split(",")):
        sys.modules[name] = None  # type: ignore[assignment]  # D-20, as conformance/simulate does
    for path in filter(None, os.environ.get("BELLA_STAGING_ARTEFACTS", "").split(os.pathsep)):
        with open(path, "rb") as f:
            data = marshal.load(f)
        if data["optimize"] != sys.flags.optimize:
            _refuse(f"E-01: {path} was staged at optimisation level {data['optimize']}, not {sys.flags.optimize}")
        _texts.update(data["texts"])
        _compiled.update(data["compiled"])
        _diagnostics.update(data["warnings"])
        _failures.update(data["failures"])
        _parsed.update(data["parsed"])
        _entry_points.update(data["annotations"])
        _declined.update(data["declined"])
        _refused.update(data["refused"])
        for site, message in (data["refused"] | data["entry_stops"]).items():    # refused on entry, not only at its exec (A6, S-4)
            module, _, function = site.partition(":")
            _PatchingLoader.patches.setdefault(module, {})[function] = message
        _unstaged.update(data["unstaged"])
        for module, functions in data["unsupported"].items():
            for function in functions:
                _PatchingLoader.patches.setdefault(module, {})[function] = (
                    f"[P2+] {module}.{function} is unsupported in phase 1: it imports a module phase 1 does not have "
                    "(manifest [lazy_unsupported])")
        _intrinsics.update(data["intrinsics"])
    with open(os.environ["BELLA_STAGING_RT"], "rb") as f:
        _REAL_EXEC(_REAL_COMPILE(f.read(), f.name, "exec", dont_inherit=True), vars(_rt))  # noqa: S102
    shims = os.environ.get("BELLA_STAGING_SHIMS", "")
    for entry in sorted(os.listdir(shims)) if shims else ():
        if entry.endswith(".py"):
            _ShimFinder.shims[entry[:-3]] = os.path.join(shims, entry)
    sys.meta_path.insert(0, _ShimFinder)  # type: ignore[arg-type]
    for name in [n for n in _PatchingLoader.patches if sys.modules.get(n) is not None]:   # loaded at start-up
        _patch(sys.modules[name], _PatchingLoader.patches[name])
    for loader in ("_frozen_importlib", "_frozen_importlib_external"):
        vars(sys.modules[loader]).update(exec=_REAL_EXEC, compile=_REAL_COMPILE)
    builtins.exec = exec        # type: ignore[assignment]
    builtins.eval = eval        # type: ignore[assignment]
    builtins.compile = compile


if os.environ.get("BELLA_STAGING") == "replay":
    _install()
