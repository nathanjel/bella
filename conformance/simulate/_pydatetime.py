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
    for class_name in ("timedelta", "date", "time", "datetime"):
        stand_in = getattr(stand_ins, class_name, None)
        if stand_in is None:
            continue
        real = module_globals[class_name]
        for attr, given in list(vars(stand_in).items()):
            if isinstance(given, function_type):
                made = function_type(given.__code__, module_globals, given.__name__, given.__defaults__, given.__closure__)
                made.__qualname__ = class_name + "." + given.__name__
                made.__doc__ = getattr(real, attr).__doc__
                made.__module__ = getattr(real, attr).__module__
                setattr(real, attr, made)


_install(_sys.modules[__name__])
del _install
