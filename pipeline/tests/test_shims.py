"""1c's gate: the shims of the modules whose import succeeds and whose rest is [P2+] (manifest.toml [phase1.shim]:
subprocess, asyncio; tools/shim_names.py writes them from the pin). Under CPython and compiled, one program a row: what the
shim answers as CPython's module does agrees (the import, the docstring, a name neither has, a probe with a default), and a
name CPython's module has stops the program by name with the row of the spec that makes it [P2+], before the program goes on;
so does dir(), and what the closure's importers reach of them (os.popen, unittest's IsolatedAsyncioTestCase run).

Run under pytest or directly: python3 -m pipeline.tests.test_shims
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.build import build

PROGRAM = '''\
import asyncio
import os
import subprocess
import sys
import unittest


def nothing(module: object) -> str:
    try:
        getattr(module, "nothing")
    except AttributeError as e:
        return f"{type(e).__name__}: {e} (name {e.name!r}, obj {e.obj is module})"
    return "found"


class Async(unittest.IsolatedAsyncioTestCase):
    async def test_it(self) -> None:
        pass


ROWS = {
    "agree": lambda: [(m.__name__, (m.__doc__ or "").split("\\n")[0], nothing(m), getattr(m, "nope", None), hasattr(m, "__wrapped__"))
                      for m in (subprocess, asyncio)] + [unittest.IsolatedAsyncioTestCase.__name__, hasattr(subprocess, "__path__")],
    "constant": lambda: subprocess.DEVNULL,
    "module": lambda: subprocess.os,
    "subprocess": lambda: subprocess.PIPE,
    "asyncio": lambda: asyncio.run,
    "asyncio.policy": lambda: asyncio.DefaultEventLoopPolicy,
    "asyncio.path": lambda: asyncio.__path__,
    "dir": lambda: dir(subprocess),
    "popen": lambda: os.popen("true"),
    "async test": lambda: unittest.TextTestRunner(stream=open(os.devnull, "w")).run(unittest.defaultTestLoader.loadTestsFromTestCase(Async)).wasSuccessful(),
}
print("start")
print(ROWS[sys.argv[1]]())
'''
# a row that stops compiled, and the words it stops with (CPython goes on)
STOPS = {
    "constant": "subprocess.DEVNULL (processes: [P2+], spec section 7's Process and signals, later row)",
    "module": "subprocess.os (processes: [P2+], spec section 7's Process and signals, later row)",
    "subprocess": "subprocess.PIPE (processes: [P2+], spec section 7's Process and signals, later row)",
    "asyncio": "asyncio.run (the async milestone: [P2+], spec section 7's Concurrency row)",
    "asyncio.policy": "asyncio.DefaultEventLoopPolicy (the async milestone: [P2+], spec section 7's Concurrency row)",
    "asyncio.path": "asyncio.__path__ (the async milestone: [P2+], spec section 7's Concurrency row)",
    "dir": "dir(subprocess) (processes: [P2+], spec section 7's Process and signals, later row)",
    "popen": "subprocess.Popen (processes: [P2+], spec section 7's Process and signals, later row)",
    "async test": "asyncio.Runner (the async milestone: [P2+], spec section 7's Concurrency row)",
}


def test_the_shims_import_and_stop_by_name() -> None:
    if shutil.which("g++") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp, "main.py")
        main.write_text(PROGRAM, encoding="utf-8")
        binary = str(build(main, "main.py", notes=False))
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        wrong = []
        for row in ["agree", *STOPS]:
            ref, got = (subprocess.run([*command, row], capture_output=True, text=True, cwd=tmp, env=env, stdin=subprocess.DEVNULL, timeout=120)
                        for command in ([sys.executable, str(main)], [binary]))
            if ref.returncode != 0 or not ref.stdout.startswith("start\n"):
                wrong.append(f"{row}: CPython {ref.returncode} {ref.stdout!r} {ref.stderr[-300:]!r}")
            elif row not in STOPS:
                if (got.returncode, got.stdout) != (0, ref.stdout):
                    wrong.append(f"{row}: compiled {got.returncode} {got.stdout!r} {got.stderr[-300:]!r}, CPython {ref.stdout!r}")
            else:
                said = got.stderr.strip().splitlines()[-1] if got.stderr.strip() else ""
                if (got.returncode, got.stdout, said) != (70, "start\n", "bella: not implemented: " + STOPS[row]):
                    wrong.append(f"{row}: compiled {got.returncode} {got.stdout!r} {said!r}, where it is to stop with {STOPS[row]!r}")
        assert not wrong, "\n".join(wrong)


if __name__ == "__main__":
    test_the_shims_import_and_stop_by_name()
    print("ok")
