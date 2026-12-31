"""RL-1975, A258. A C type keeps its table records and its live class dictionary."""
from __future__ import annotations

import _ast
import _thread
import ast
import decimal
import inspect
import os
import pickle
import shutil
import subprocess
import sys
from pathlib import Path

from pipeline.build import build

# test_type_metadata's module routes with writable __name__, including multiple
# types with the same tp_name (binascii.Error and locale.Error, for example).
ROUTES = """
typing.Generic _csv.Error decimal.DecimalTuple _hmac.UnknownHashError
_interpreters.NotShareableError io.UnsupportedOperation _json.make_scanner _json.make_encoder
locale.Error _queue.Empty signal.ItimerError signal.struct_siginfo socket.herror socket.gaierror
struct.error _thread._ExceptHookArgs binascii.Error binascii.Incomplete builtins.ExceptionGroup
grp.struct_group posix.waitid_result os.stat_result os.statvfs_result posix.sched_param
os.terminal_size posix.times_result posix.uname_result pwd.struct_passwd time.struct_time
zlib.error types.DynamicClassAttribute types._GeneratorWrapper sys.modules["_frozen_importlib"].BuiltinImporter
private
"""


def program(*, reference: bool) -> str:
    routes = ROUTES.split()
    for module, base in ((_ast, ast.AST), (decimal, decimal.DecimalException)):
        routes.extend(sorted(f"{module.__name__}.{n}" for n, t in vars(module).items()
                             if isinstance(t, type) and issubclass(t, base)))
    # pickle is P2+. Compile the pin's actual global-name resolution functions
    # and compare with dumps on the same types under CPython.
    helper = """
import pickle

def by_name(t):
    try:
        pickle.dumps(t)
    except pickle.PicklingError:
        return "PicklingError"
    return "global"
"""
    if not reference:
        helper = ("class PicklingError(Exception): pass\n\n"
                  + inspect.getsource(vars(pickle)["_getattribute"]) + "\n"
                  + inspect.getsource(vars(pickle)["whichmodule"]) + """
def by_name(t):
    try:
        whichmodule(t, t.__qualname__)
    except PicklingError:
        return "PicklingError"
    return "global"
""")
    data = Path(__file__).with_name("renamed_c_types.txt").read_text(encoding="utf-8")
    return data.replace("# ROUTES", ",\n        ".join(routes)).replace("# PICKLE", helper)


def test_renamed_c_types(tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        return
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONWARNINGS="ignore")
    src = tmp_path / "prog.py"
    src.write_text(program(reference=True), encoding="utf-8")
    want = subprocess.run([sys.executable, "-P", "-s", src], cwd=tmp_path, env=env, capture_output=True, check=True)
    assert want.stdout.count(b"PicklingError") == 174 * 3 * 2
    thread = subprocess.run([sys.executable, "-P", "-s", src, "thread"], cwd=tmp_path, env=env, capture_output=True, check=True)
    assert thread.stdout == b"('sequence', False)\n"
    modes = ["attrs", "delete", "extra"]
    modes.extend(f"{action}{phase}" for action in ("replace", "direct") for phase in range(3))
    modes.append("reentrant")
    modes.extend(f"merge:{field}:remove" for field in vars(vars(_thread)["_ExceptHookArgs"]) if field != "thread")
    modes.extend(f"merge:{hit}:{change}" for hit in ("exc_type", "n_fields") for change in ("replace", "reinsert", "keep"))
    changes = ("original", "delete", "wrapper")
    modes.extend(f"{action}:{change}" for action in ("explicit", "call", "python") for change in changes)
    constructors = [f"valid:{change}" for change in changes]
    for mode in constructors:
        valid = subprocess.run([sys.executable, "-P", "-s", src, mode], cwd=tmp_path, env=env, capture_output=True, check=True)
        assert valid.stdout == b"(1, 2, 3, 4)\n"
    live = {mode: subprocess.run([sys.executable, "-P", "-s", src, mode], cwd=tmp_path, env=env,
                                 capture_output=True, check=True) for mode in modes}
    assert live["reentrant"].stdout == b"42 42\nFalse False False\nKeyError thread\n"
    untouched = subprocess.run([sys.executable, "-P", "-s", src, "untouched"], cwd=tmp_path, env=env, capture_output=True, check=True)
    assert untouched.stdout == b"True\n"
    src.write_text(program(reference=False), encoding="utf-8")
    binary = build(src, src.name, notes=False)
    got = subprocess.run([binary], cwd=tmp_path, env=env, capture_output=True, timeout=60)
    assert got.returncode == 0, (got.stdout[-600:], got.stderr[-500:])
    assert (got.stdout, got.stderr) == (want.stdout, want.stderr)
    for mode, reference in live.items():
        result = subprocess.run([binary, mode], cwd=tmp_path, env=env, capture_output=True, timeout=60)
        assert result.returncode == 0, (mode, result.stdout[-600:], result.stderr[-500:])
        assert (result.stdout, result.stderr) == (reference.stdout, reference.stderr), mode
    for mode in ["thread", *constructors]:
        stopped = subprocess.run([binary, mode], cwd=tmp_path, env=env, capture_output=True, timeout=60)
        assert stopped.returncode == 70 and not stopped.stdout, mode
        assert stopped.stderr.endswith(b"bella: not implemented: _thread._ExceptHookArgs, a struct sequence (the threads milestone, [P2+])\n")
    stopped = subprocess.run([binary, "untouched"], cwd=tmp_path, env=env, capture_output=True, timeout=60)
    assert stopped.returncode == 70 and not stopped.stdout
    assert stopped.stderr.startswith(b"bella: not implemented: _thread._ExceptHookArgs.exc_type ")
