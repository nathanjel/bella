"""Record the import requests originating in one file in a fresh pinned interpreter."""

import builtins
import importlib.util
import json
import sys
from collections.abc import Mapping, Sequence
from types import FrameType, ModuleType

source, name, root, driver = sys.argv[1:]
if name == "ntpath":
    sys.modules["nt"] = sys.modules["_winapi"] = None  # type: ignore[assignment]
sys.path.insert(0, root)
original = builtins.__import__
events: list[tuple[int, str]] = []


def record(
    name: str,
    globals: Mapping[str, object] | None = None,
    locals: Mapping[str, object] | None = None,
    fromlist: Sequence[str] | None = (),
    level: int = 0,
) -> ModuleType:
    frame = sys._getframe(1)
    if frame.f_code.co_filename == source:
        if level:
            assert globals is not None
            absolute = importlib.util.resolve_name("." * level + name, str(globals["__package__"]))
        else:
            absolute = name
        parts = absolute.split(".")
        for i in range(1, len(parts) + 1):
            events.append((frame.f_lineno, ".".join(parts[:i])))
    return original(name, globals, locals, fromlist, level)


def replacement(frame: FrameType, event: str, arg: object) -> None:
    # The replacement probes use a Python *args function. Observe its calls
    # without wrapping the supplied importer or losing cache hits.
    if (
        event == "call"
        and builtins.__import__ is not record
        and frame.f_code is getattr(builtins.__import__, "__code__", None)
        and frame.f_back
        and frame.f_back.f_code.co_filename == source
    ):
        args = frame.f_locals[frame.f_code.co_varnames[0]]
        assert len(args) == 5 and not args[4] and "." not in args[0]
        events.append((frame.f_back.f_lineno, args[0]))


builtins.__import__ = record
status = "ok"
try:
    if driver:
        __import__("driver")
    else:
        spec = importlib.util.spec_from_file_location(name, source)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        if name == "ntpath":
            with open(source, encoding="utf-8") as file:
                if "lambda *a: 1" in file.read():
                    sys.setprofile(replacement)
        spec.loader.exec_module(module)
except Exception as error:
    # Even a failed request is an executed site.
    status = type(error).__name__
finally:
    sys.setprofile(None)
print(json.dumps([events, status]))
