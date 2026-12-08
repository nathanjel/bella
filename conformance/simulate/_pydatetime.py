"""CPython's _pydatetime as phase 1 compiles it (deviation D-20's simulation, conformance/simulate/sitecustomize.py, and the
staging replay, pipeline/staging/run.py): with `_datetime` blocked, `datetime` imports this, which runs CPython's own
Lib/_pydatetime.py in this module under its own file name and lines, and then gives the classes the functions
runtime/replaced/_pydatetime.py replaces (manifest.toml [replaced]; review R51, RL-1129), each with the module's globals and
CPython's docstring, as the frontend puts their bodies in the compiled text. So the simulation shows what the compiled
program must show. Both files are run by the import system's own loader, which the replay leaves its exec and compile; nothing
is imported that start-up has not imported."""
import os as _os
import sys as _sys


def _install(module):  # type: ignore[no-untyped-def]
    loader_type = _sys.modules["_frozen_importlib_external"].SourceFileLoader
    library = _os.path.join(_os.path.dirname(_os.__file__), "_pydatetime.py")
    replaced = _os.path.join(_os.path.dirname(_os.path.abspath(module.__file__)), "..", "..", "runtime", "replaced", "_pydatetime.py")
    module.__file__ = library
    loader_type(module.__name__, library).exec_module(module)
    stand_ins = type(_sys)("_bella_replaced_pydatetime")
    loader_type(stand_ins.__name__, replaced).exec_module(stand_ins)
    function_type = type(lambda: 0)
    module_globals = vars(module)
    six = {module_globals[n]: n for n in ("timedelta", "date", "time", "datetime", "tzinfo", "timezone")}

    def type_name(obj):  # type: ignore[no-untyped-def]
        """The intrinsic `__bella_type_name__`: a type's tp_name, the six classes' the C module's (RL-1168)."""
        kind = type(obj)
        if kind in six:
            return "datetime." + six[kind]
        if kind.__flags__ & (1 << 9) or kind.__module__ == "builtins":
            return kind.__name__
        return kind.__module__ + "." + kind.__qualname__

    module_globals["__bella_type_name__"] = type_name

    def made_from(given, real, qualname):  # type: ignore[no-untyped-def]
        # the body is the stand-in's, the defaults CPython's (the frontend replaces a body alone)
        made = function_type(given.__code__, module_globals, given.__name__, real.__defaults__, given.__closure__)
        made.__kwdefaults__ = real.__kwdefaults__
        made.__qualname__ = qualname
        made.__doc__ = real.__doc__
        made.__module__ = real.__module__
        return made
    for name, given in list(vars(stand_ins).items()):   # the module's own functions (_check_tzinfo_arg)
        if isinstance(given, function_type) and isinstance(module_globals.get(name), function_type):
            module_globals[name] = made_from(given, module_globals[name], name)
    for class_name in ("timedelta", "date", "time", "datetime", "tzinfo", "timezone"):
        stand_in = getattr(stand_ins, class_name, None)
        if stand_in is None:
            continue
        real = module_globals[class_name]
        for attr, given in list(vars(stand_in).items()):
            if isinstance(given, function_type):
                held = vars(real)[attr]
                if isinstance(held, (classmethod, staticmethod)):
                    setattr(real, attr, type(held)(made_from(given, held.__func__, class_name + "." + given.__name__)))
                else:
                    setattr(real, attr, made_from(given, held, class_name + "." + given.__name__))


_install(_sys.modules[__name__])
del _install
