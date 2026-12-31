"""Review F48, RL-1080: a name of CPython's that the runtime lacks stops by name, and where the spec names it among its
exclusions (section 11) the stop says which, as E-04's and the register's entries did already (`absent_name`,
`ABSENT_BY_ENTRY`, runtime/src/call.cpp); any other says "not yet". The names of `sys.settrace`, `sys.getrefcount` and a
code object's `co_consts` said "not yet", though the spec excludes them.

Generated from conformance/names-baseline.txt: every name it lists of the scopes the exclusions name names of (sys,
builtins, the code, frame and traceback types, and since Question 113 bytearray and the four C types with a
`__vectorcalloffset__`), read under CPython (each is CPython's) and compiled (each stops, with
the words its exclusion gives or with "not yet"). A name the baseline gains in those scopes is a row at once.

Run under pytest or directly: python3 -m pipeline.tests.test_excluded_names
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.build import build
from tools.missing_names import table

ROOT = Path(__file__).resolve().parents[2]
GETTERS = ("functools.partial", "operator.attrgetter", "operator.itemgetter", "operator.methodcaller")
SCOPES = ("sys", "builtins", "code", "frame", "traceback", "bytearray", *GETTERS)
PROGRAM = '''\
import builtins
import functools
import operator
import sys
import types


def traceback_of() -> object:
    try:
        1 / 0
    except ZeroDivisionError as e:
        return e.__traceback__


scope, name = sys.argv[1].split(":", 1)
objects = {"sys": sys, "builtins": builtins, "code": (lambda: 0).__code__, "frame": types.FrameType, "traceback": traceback_of(),
           "bytearray": bytearray(b"ab"), "functools.partial": functools.partial(print), "operator.attrgetter": operator.attrgetter("a"),
           "operator.itemgetter": operator.itemgetter(0), "operator.methodcaller": operator.methodcaller("m")}
print("start")
value = getattr(objects[scope], name)
print("read", type(value).__name__)
'''
# what each exclusion names (docs/dialect-spec.md, section 11), and the register's entries beside them
BYTECODE = ("__new__", "__replace__", "_co_code_adaptive", "_varname_from_oparg", "co_branches", "co_code", "co_consts",
            "co_exceptiontable", "co_lines", "co_linetable", "co_names", "co_positions", "co_stacksize")
FRAME = ("clear", "f_back", "f_builtins", "f_code", "f_generator", "f_globals", "f_lasti", "f_lineno", "f_locals", "f_trace",
         "f_trace_lines", "f_trace_opcodes")
TRACING = ("settrace", "setprofile", "monitoring", "_settraceallthreads", "_setprofileallthreads", "gettrace", "getprofile",
           "call_tracing")
EXCLUDED = {
    **{f"code:{name}": "E-02" for name in BYTECODE},   # a code object's bytecode side, types.CodeType(...)
    **{f"frame:{name}": "E-02" for name in FRAME},     # frame objects and their attributes
    "sys:_current_frames": "E-02", "traceback:tb_frame": "E-02", "traceback:tb_lasti": "E-02",
    **{f"sys:{name}": "E-03" for name in TRACING},     # tracing and profiling hooks
    "sys:getrefcount": "E-05",
    "sys:setswitchinterval": "E-05",
    "sys:path_hooks": "E-04", "sys:set_lazy_imports": "E-04", "sys:set_lazy_imports_filter": "E-04",
    "sys:lazy_modules": "D-30",
    # Question 76 (spec v0.69): the interactive interpreter's, instrumentation that is not tracing, CPython's internals
    "sys:__interactivehook__": "E-01", "sys:_baserepl": "E-01",
    **{f"sys:{name}": "E-03" for name in ("addaudithook", "activate_stack_trampoline", "deactivate_stack_trampoline",
                                          "is_stack_trampoline_active", "is_remote_debug_enabled", "remote_exec")},
    **{f"sys:{name}": "E-05" for name in ("getallocatedblocks", "getunicodeinternedsize", "_is_immortal", "_is_interned",
                                          "_clear_type_cache", "_clear_internal_caches", "_debugmallocstats", "_dump_tracelets")},
    # Question 113 (spec v1.08): two numbers of CPython's own storage
    "bytearray:__alloc__": "E-05", **{f"{scope}:__vectorcalloffset__": "E-05" for scope in GETTERS},
}
# Readable names, including those that have left the baseline. For code.replace only the call
# can decide whether this is an allowed copy (test_types_coroutine).
READS = {
    "frame:__doc__": "read NoneType\n",
    **{name: "read builtin_function_or_method\n" for name in ("code:replace", "builtins:aiter", "builtins:anext",
                                                                "sys:get_asyncgen_hooks", "sys:set_asyncgen_hooks")},
}
NOT_YET = "(CPython has it; the runtime does not yet)"


def rows() -> list[str]:
    lines = (ROOT / "conformance" / "names-baseline.txt").read_text(encoding="utf-8").splitlines()
    # The six site additions are reporting-only absences, outside the native lookup table.
    builtins = table()["builtins"]
    return [line for line in lines if line.split(":", 1)[0] in SCOPES
            and (not line.startswith("builtins:") or line.partition(":")[2] in builtins)]


def test_each_name_stops_with_its_exclusions_words() -> None:
    if shutil.which("g++") is None:
        return
    folder = Path(tempfile.mkdtemp(prefix="bella-excluded-"))
    try:
        program = folder / "prog.py"
        program.write_text(PROGRAM, encoding="utf-8")
        binary = str(build(program, "prog.py", notes=False))
        names = rows()
        assert len(names) >= len(EXCLUDED) > 0, len(names)   # the baseline was read: every exclusion's name is a row (below)
        assert set(EXCLUDED) <= set(names), sorted(set(EXCLUDED) - set(names))   # an exclusion's name the runtime now has
        names.extend(sorted(READS.keys() - set(names)))
        env = {**os.environ, "PYTHONHASHSEED": "0"}

        def both(row: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
            reference, compiled = (subprocess.run([*command, row], capture_output=True, text=True, env=env, cwd=folder, timeout=120,
                                                  stdin=subprocess.DEVNULL) for command in ([sys.executable, str(program)], [binary]))
            return reference, compiled

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(both, names))
        wrong: list[str] = []
        for row, (reference, compiled) in zip(names, results, strict=True):
            scope, name = row.split(":", 1)
            if reference.returncode != 0 or not reference.stdout.startswith("start\nread "):
                wrong.append(f"{row}: CPython {reference.returncode} {reference.stdout!r} {reference.stderr[-200:]!r}")
            elif row in READS:
                if (compiled.returncode, compiled.stdout) != (0, "start\n" + READS[row]) or reference.stdout != compiled.stdout:
                    wrong.append(f"{row}: compiled {compiled.returncode} {compiled.stdout!r}, CPython {reference.stdout!r}")
            else:
                why = f" {EXCLUDED[row]})" if row in EXCLUDED else NOT_YET
                stop = f"bella: not implemented: {scope}.{name} ("
                said = compiled.stderr.strip().splitlines()[-1] if compiled.stderr.strip() else ""
                if (compiled.returncode, compiled.stdout) != (70, "start\n") or not said.startswith(stop) or not said.endswith(why):
                    wrong.append(f"{row}: compiled {compiled.returncode} {compiled.stdout!r} {said!r}, where it is to stop with {why!r}")
        assert not wrong, "\n".join(wrong)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    test_each_name_stops_with_its_exclusions_words()
    print("ok")
