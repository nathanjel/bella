"""C-3-141. A single program probes each type reachable from the closure and from
values that carry their own private C types. CPython chooses the routes to each type.
Replaying the routes avoids depending on namespace order or incidental aliases."""
from __future__ import annotations

import abc
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

ROOT = Path(__file__).resolve().parents[2]

# The remaining stops occur at lookup, subclassing or allocation. Check every
# metadata read up to each stop, then the named refusal, using the same binary.
LOCKS = {"_List", "_WeakValueDictionary", "_BlockingOnManager", "_DeadlockError",
         "_ModuleLock", "_DummyModuleLock", "_ModuleLockManager", "_ImportLockContext"}
STOPS = {
    **{f"_frozen_importlib.{n}": f"_frozen_importlib.{n} (a module lock: the import system takes none until the threads milestone, D-33)"
       for n in LOCKS},
    "_interpreters.CrossInterpreterBufferView": "subclassing the built-in type '_interpreters.CrossInterpreterBufferView'",
    "_types.ModuleType": "a subclass of the module type (step 3b)",
    "importlib.util._LazyModule": "a subclass of the module type (step 3b)",
    "builtins.super": "subclassing the built-in type 'super'",
    "_threading_local.local": "[P2+] a class that overrides __getattribute__ (spec section 3)",
}

# The type of an ABC's private `_abc_impl` keeps the layout of a class that a class statement makes, so its
# flags and size are not CPython's. It is a private type of CPython's own (not owed: the author's rule of 2026-12-29 on names outside the documents), and giving it the
# C layout took a registration's effect on patterns and names from dir() (review A241).
_IMPL = type(vars(abc.ABC)["_abc_impl"])
PRIVATE = (repr((_IMPL.__flags__, _IMPL.__basicsize__, _IMPL.__itemsize__, _IMPL.__dictoffset__, _IMPL.__weakrefoffset__)),
           "(22016, 16, 0, 0, 0)")


def program() -> str:
    lock = json.loads((ROOT / "closure.lock.json").read_text(encoding="utf-8"))
    modules = lock["modules"]
    # The two refused native imports and modules omitted at import time (D-20 and process pools).
    omitted = {"marshal", "zipimport", "ssl", "concurrent.futures.interpreter", "concurrent.futures.process"}
    names = sorted(modules.keys() - omitted, key=lambda n: (modules[n]["kind"] != "builtin", n))
    imports = "\n    ".join(f"import {name}" for name in names)
    data = Path(__file__).with_name("type_metadata.txt").read_text(encoding="utf-8")
    return f"MODULES = {names!r}\n" + data.replace("# IMPORTS", imports)


def test_type_metadata() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory(prefix="bella-metadata-") as tmp:
        path = Path(tmp, "prog.py")
        path.write_text(program(), encoding="utf-8")
        env = dict(os.environ, PYTHONHASHSEED="0", PYTHONWARNINGS="ignore")
        ref = subprocess.run([sys.executable, "-P", "-s", str(path)], cwd=tmp, env=env,
                             capture_output=True, text=True, timeout=60, check=True)
        want = ref.stdout.splitlines()
        assert len(want) >= 1585
        assert sum(line.endswith(" copy") for line in want) >= 1000
        assert {line.split()[1] for line in want if line.endswith(" child")} == {
            "Reader", "Writer", "CrossInterpreterBufferView"}
        binary = build(path, "prog.py", notes=False)

        def replay(lines: list[str]) -> subprocess.CompletedProcess[str]:
            # Only the path to the type and the last operation CPython allowed.
            routes = []
            for line in lines:
                fields = line.split()
                routes.append(" ".join([*fields[:4], fields[-1]]))
            return subprocess.run([str(binary), "replay"], cwd=tmp, env=env, input="\n".join(routes) + "\n",
                                  capture_output=True, text=True, timeout=60)

        complete = []
        private = []
        stops = {}
        for line in want:
            key = ".".join(line.split()[:2])
            if key in STOPS:
                stops[key] = line
            elif line.startswith("samples ") and line.split(" ", 4)[4].startswith(PRIVATE[0]):
                private.append(line)
            else:
                complete.append(line)
        assert stops.keys() == STOPS.keys()
        assert len(private) == 1, private
        got = replay(complete)
        assert got.returncode == 0, (got.stdout[-300:], got.stderr[-500:])
        assert got.stdout.splitlines() == complete
        got = replay(private)
        assert got.returncode == 0 and got.stdout.splitlines() == [private[0].replace(*PRIVATE)], got
        for key, line in stops.items():
            got = replay([line])
            if key.startswith("_frozen_importlib."):
                prefix = line.partition("(")[0]  # stops at the attribute read
            elif key in ("builtins.super", "_interpreters.CrossInterpreterBufferView"):
                prefix = line.partition(")")[0] + ") "  # stops at the class statement
            else:
                prefix = line.partition("[")[0]  # both types read before allocation
            assert got.returncode == 70 and got.stdout == prefix, (key, got)
            assert got.stderr.endswith(f"bella: not implemented: {STOPS[key]}\n"), (key, got)


if __name__ == "__main__":
    test_type_metadata()
