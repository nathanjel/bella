"""The phase-1 shims of the modules whose import succeeds and whose rest is [P2+] (manifest.toml [phase1.shim]: socket,
subprocess, asyncio; 1c's gate, Question 32). Each is written from the pinned CPython: the module's docstring, and the names
CPython's module has, which stop the program by name when one is read, as dir() does; any other name is an AttributeError, as
CPython's module answers it, so code that probes every module (pickle.whichmodule) goes on where CPython's would.

    python3 tools/shim_names.py            writes runtime/shims/<name>.py for each
    python3 tools/shim_names.py --check    fails when a shim differs from what this CPython gives
"""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHIMS = ROOT / "runtime" / "shims"
# the module: what its names are (for the stop's words), the spec's row that makes them [P2+], and who in the closure imports it
MODULES = {
    "socket": ("sockets", "Network", "uuid's _arp_getnode, inside the function"),
    "subprocess": ("processes", "Process and signals, later", "os.popen and uuid's _get_command_stdout, inside the functions"),
    "asyncio": ("the async milestone", "Concurrency", "unittest.async_case, which unittest imports when IsolatedAsyncioTestCase is read"),
}
# what CPython's module has beyond its dict: asyncio's own __getattr__ serves two names on Linux, and it is a package
BEYOND_DICT = {"asyncio": ("AbstractEventLoopPolicy", "DefaultEventLoopPolicy", "__path__")}
# the dunders a module's dict holds whoever made it (ModuleType, the import system, a compiled body): no stop for them
OWN = {"__builtins__", "__doc__", "__file__", "__loader__", "__name__", "__package__", "__spec__", "__getattr__", "__dir__"}


def names_of(name: str) -> list[str]:
    module = importlib.import_module(name)
    return sorted({n for n in vars(module) if n not in OWN} | set(BEYOND_DICT.get(name, ())))


def text_of(name: str) -> str:
    what, row, importers = MODULES[name]
    module = importlib.import_module(name)
    lines, line = [], "    "
    for n in names_of(name):
        cell = repr(n) + ","
        if len(line) + 1 + len(cell) > 120:
            lines.append(line.rstrip())
            line = "    "
        line += cell + " "
    lines.append(line.rstrip())
    body = "\n".join(lines)
    return f'''{module.__doc__!r}
# Bella phase-1 shim (manifest.toml [phase1.shim]; spec section 7, the {row} row: [P2+]), written by tools/shim_names.py from
# CPython {sys.version.split()[0]}: do not edit. The import succeeds, for what in the closure imports it ({importers}).
# A name CPython's module has stops the program when it is read, with the milestone, which no except clause catches, and so
# does dir(); any other name is an AttributeError, as CPython's module answers it. `_bella` is provided by the runtime:
# refuse(message) stops the program.

_bella_names = frozenset({{
{body}
}})


def __getattr__(name):
    if name in _bella_names:
        _bella.refuse(f"{{__name__}}.{{name}} ({what}: [P2+], spec section 7's {row} row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
    raise AttributeError(f"module {{__name__!r}} has no attribute {{name!r}}")


def __dir__():
    _bella.refuse(f"dir({{__name__}}) ({what}: [P2+], spec section 7's {row} row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
'''


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    ap.add_argument("--check", action="store_true", help="fail if a shim differs from what this CPython gives")
    args = ap.parse_args(argv)
    wrong = []
    for name in MODULES:
        path = SHIMS / f"{name}.py"
        text = text_of(name)
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                wrong.append(name)
        else:
            path.write_text(text, encoding="utf-8")
    if wrong:
        print(f"shim_names: {', '.join(wrong)} differ from CPython {sys.version.split()[0]}; run python3 tools/shim_names.py", file=sys.stderr)
        return 1
    print(f"shim_names: {', '.join(MODULES)} {'agree with' if args.check else 'written from'} CPython {sys.version.split()[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
