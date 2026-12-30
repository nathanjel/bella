#!/usr/bin/env python3
"""The names CPython has and the runtime lacks: a list kept under version control, so that what stops by name is known and a
name that goes missing is noticed.

    python tools/missing_names.py            check names-baseline.txt, names-surplus.txt and names-documented.txt in conformance/
    python tools/missing_names.py --update   write both lists and prune decisions for names now present

The names table (runtime/src/cpython_names.inc, tools/cpython_names.py) lists every name of CPython's built-in modules and of
each built-in type. A compiled program that reads one of them the runtime does not have stops by name. This tool compiles one
program that imports every native module of the manifest (mapped and core) and prints each module's own names and the own names
of every type it can reach from them, from builtins, sys and types, and from a sample of objects (those of the types only a
function makes among them: zlib's compression object has no name that leads to it; review A33, RL-731); what the table has
beyond that is the list. For reporting, the reference for builtins is a fresh script process including the six site
additions. Those names remain outside the native table and its read-time stops. A line is `scope:name`, the scope a module's name or a type's tp_name as the table has it; `?:module.Name` is
a type the table has no scope for.

A second program imports the lock's compiled modules and shims, including private helpers, one per invocation.
Compare vars() with the same program under CPython. Check whole-module stops separately. For example, the manifest
omits _ssl, so ssl fails to import and asyncio.sslproto lacks SSLAgainErrors. Only the latter is a missing name.

Review additions before --update. For each new missing name add scope:name, a tab and either the release text's
file.rst:line (owed, space-separated for multiple locations) or "tracked" (undocumented) to names-documented.txt. This measures documentation independently
of the dialect's exclusions and departures. A documented name can still have an explicit exclusion.

The other direction is the second list: a name a module or a type of the runtime's has in its own dict and CPython's has not.
Such a name is found where CPython finds an inherited one (a BufferedReader with a `writable` of its own answered for its raw
stream where CPython's inherits IOBase's and says False: review A32, RL-722), so a new one is noticed here.
"""
from __future__ import annotations

import ast
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BASELINE = ROOT / "conformance" / "names-baseline.txt"
SURPLUS = ROOT / "conformance" / "names-surplus.txt"
DOCUMENTED = ROOT / "conformance" / "names-documented.txt"
# Skipped by the native survey. The second program checks those in the lock, including the alias _math_integer.
NOT_IMPORTED = {"_math_integer", "marshal", "zipimport", "_frozen_importlib", "_frozen_importlib_external", "importlib._bootstrap",
                "importlib._bootstrap_external"}

PROGRAM = '''
import builtins, sys, types
{imports}
MODULES = [builtins, sys, {modules}]
seen = set()
def show(t):
    if t in seen:
        return
    seen.add(t)
    print("type", t.__module__, t.__qualname__, t.__name__, sorted(vars(t)))
def reach(value):
    for t in (value if isinstance(value, type) else type(value)).__mro__:
        show(t)
# Survey _ast before the Python package pulled in by _asyncio imports ast
# and adds Tuple.dims. The pin's inventory uses the same order.
for m in MODULES:
    print("module", m.__name__, sorted(vars(m)))
for m in [*MODULES, types]:
    for value in list(vars(m).values()):
        reach(value)
import _asyncio
print("module", _asyncio.__name__, sorted(vars(_asyncio)))
for value in list(vars(_asyncio).values()):
    reach(value)
def function():
    yield
class Old:
    def __getitem__(self, index):
        raise IndexError
for sample in ([], (), {{}}, set(), frozenset(), "", b"", bytearray(), 1, 1.0, 1j, True, None, NotImplemented, ..., range(1), slice(1), iter([]), iter(()),
               iter(""), iter("\u017c"), iter({{}}), {{}}.keys(), {{}}.values(), {{}}.items(), iter({{}}.values()), iter({{}}.items()), iter(set()), iter(range(1)),
               iter(range(2 ** 70, 2 ** 70 + 1)), iter(b""), iter(bytearray()), iter(Old()), iter(list, 0), reversed([]), reversed({{}}), reversed({{}}.values()),
               reversed({{}}.items()), reversed(Old.__mro__), enumerate([]), zip(), map(len, []), filter(None, []), function(), function, len, [].append,
               list.append, list.__add__, [].__add__, dict.fromkeys, type.__dict__["__dict__"], sys.stdout, sys.version_info, sys.flags, sys.float_info,
               sys.int_info, sys.hash_info, sys.get_asyncgen_hooks(), sys.implementation, function.__code__, type.__dict__, property(), staticmethod(len), classmethod(len),
               super(type, type), BaseException(), (lambda: sample).__closure__):  # noqa: F821
    reach(sample)
# the types only a function makes: no name of a module leads to them (zlib's compression object had a __del__ of its own
# that the list could not see: review A33, RL-731)
for sample in (zlib.compressobj(), zlib.decompressobj(), _struct.iter_unpack("b", b"a"), unicodedata.iter_graphemes("a"),
               next(unicodedata.iter_graphemes("a")), _contextvars.copy_context().keys(), _contextvars.copy_context().values(),
               _contextvars.copy_context().items(), _contextvars.Token.MISSING, _string.formatter_parser(""),
               _string.formatter_field_name_split("a")[1], posix.scandir("."), iter(_collections.OrderedDict()),
               _collections.OrderedDict().keys(), _collections.OrderedDict().values(), _collections.OrderedDict().items(),
               itertools.tee([1])[0], next(itertools.groupby([1]))[1], _functools.cmp_to_key(len)(1), _csv.reader([]),
               _csv.writer(sys.stdout), select.poll()):
    reach(sample)
'''


# Library Reference module directives outside the manifest roots. This affects order only.
DOCUMENTED_MODULES = set("""
    __future__ _thread annotationlib ast codeop dis encodings encodings.utf_8_sig html.entities importlib
    importlib.machinery importlib.util inspect ipaddress linecache queue threading token tokenize urllib
""".split())


def source_modules(lock: dict[str, Any]) -> list[str]:
    """Survey documented modules first, then helpers. Include the native survey's blind spots."""
    first = set(lock["roots"]) | DOCUMENTED_MODULES
    return sorted((name for name, info in lock["modules"].items()
                   if info["status"] in ("compiled", "shim") or name in NOT_IMPORTED),
                  key=lambda n: (n not in first, n))


def source_program(modules: list[str]) -> str:
    # Each import has a fresh interpreter, so e.g. surveying a child cannot add a name
    # to its parent. unittest.main on the package is a class, hence sys.modules.
    branches = "".join(f"if row == {name!r}:\n    import {name}\n" for name in modules)
    return "import sys\nrow = sys.argv[1]\n" + branches + "print(sorted(vars(sys.modules[row])))\n"


# The two pool shims stop on import. The bootstrap modules and their aliases stop at vars().
# ssl.py propagates its unguarded import of the omitted _ssl (D-20).
STOPS = {
    "ssl": (1, "ModuleNotFoundError: No module named '_ssl'"),
    **{name: (70, f"bella: not implemented: importing '{name}' (the standard library: step 3b)")
       for name in ("concurrent.futures.interpreter", "concurrent.futures.process")},
    **{name: (70, f"bella: not implemented: the namespace of _frozen_importlib{suffix} as a whole (dir, vars, __dict__ or "
                  "a function's __globals__: the runtime keeps names of its own in it, which CPython's module does not have)")
       for suffix in ("", "_external") for name in ("_frozen_importlib" + suffix, "importlib._bootstrap" + suffix)},
}


def source_differences(modules: list[str]) -> tuple[set[str], set[str]]:
    from pipeline.build import build

    env = dict(os.environ, PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(source_program(modules), encoding="utf-8")
        binary = build(prog, prog.name, notes=False)

        def both(name: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
            def run(*command: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run([*command, name], capture_output=True, text=True, env=env, cwd=tmp,
                                      stdin=subprocess.DEVNULL, timeout=300)
            return run(sys.executable, "-P", "-s", str(prog)), run(str(binary))

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(both, modules))

    missing: set[str] = set()
    beyond: set[str] = set()
    errors = []
    for name, (ref, got) in zip(modules, results, strict=True):
        if ref.returncode:
            errors.append(f"{name}: CPython {ref.returncode}: {ref.stderr[-600:]}")
            continue
        if got.returncode or name in STOPS:
            last = got.stderr.strip().splitlines()[-1:] or [""]
            stop = got.returncode, last[0]
            if stop != STOPS.get(name) or got.stdout:
                errors.append(f"{name}: compiled {stop}, expected {STOPS.get(name, 'a namespace')}")
            continue
        want = set(ast.literal_eval(ref.stdout))
        have = set(ast.literal_eval(got.stdout))
        missing.update(f"{name}:{key}" for key in want - have)
        beyond.update(f"{name}:{key}" for key in have - want)
    if errors:
        raise SystemExit("missing_names: " + "\n".join(errors))
    return missing, beyond


def table() -> dict[str, set[str]]:
    """The names table's rows by scope."""
    text = (ROOT / "runtime" / "src" / "cpython_names.inc").read_text(encoding="utf-8")
    text = text[text.index("CPYTHON_NAMES[] = {"):]
    text = text[:text.index("\n};")]
    scopes: dict[str, set[str]] = {}
    for key in re.findall(r'\{"([^"]+)", "[^"]*"\}', text):
        scope, _, name = key.partition(":")
        scopes.setdefault(scope, set()).add(name)
    return scopes


def reference_builtins() -> set[str]:
    """Report the script namespace including site, independently of the runtime lookup policy."""
    result = subprocess.check_output(
        [sys.executable, "-P", "-s", "-c", "import builtins; print(sorted(vars(builtins)))"],
        text=True, env=dict(os.environ, PYTHONHASHSEED="0"))
    return set(ast.literal_eval(result))


def measure() -> list[str]:
    """What CPython has and the two surveys do not find, sorted."""
    return compare()[0]


def surplus() -> list[str]:
    """What the two surveys find in an own dict beyond CPython's names, sorted."""
    return compare()[1]


@functools.cache
def compare() -> tuple[list[str], list[str]]:
    # the probe is no dialect program (it reads every name through getattr and has no annotations), so it is built as the
    # tests build their ad-hoc programs: without the type oracle. Run as a command the tool was refused by the checker
    # since the oracle became the build's first stage; under pytest conftest.py had set the switch (RL-1438)
    os.environ.setdefault("BELLA_ORACLE", "off")
    from pipeline.build import build
    manifest = tomllib.loads((ROOT / "manifest.toml").read_text(encoding="utf-8"))["phase1"]
    # and the built-in modules a shim writes (_thread), which the table has as cpython_names.py takes them (review F48, RL-1064)
    lock = json.loads((ROOT / "closure.lock.json").read_text(encoding="utf-8"))
    shims = sorted(n for n, m in lock["modules"].items() if m["status"] == "shim" and m["kind"] == "builtin")
    modules = [m for m in manifest["mapped"] + manifest["core"] + shims if m not in NOT_IMPORTED and m not in ("builtins", "sys", "_asyncio")]
    scopes = table()
    scopes["builtins"] = reference_builtins()
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(PROGRAM.format(imports="\n".join("import " + m for m in modules), modules=", ".join(modules)), encoding="utf-8")
        got = subprocess.run([str(build(prog, "prog.py"))], capture_output=True, text=True, check=False, env=dict(os.environ, PYTHONHASHSEED="0"), cwd=tmp)
    if got.returncode != 0:
        raise SystemExit(f"missing_names: the program ended with {got.returncode}: {got.stderr.strip()[-600:]}")
    missing, beyond = source_differences(source_modules(lock))
    # a type's members the names file lists in a table of their own: `member:type.name`
    members = set(re.findall(r'\{"member:([^"]+)", "[^"]*"\}', (ROOT / "runtime" / "src" / "cpython_names.inc").read_text(encoding="utf-8")))
    for line in got.stdout.splitlines():
        kind, rest = line.split(" ", 1)
        if kind == "module":
            name, names = rest.split(" ", 1)
            missing |= {f"{name}:{n}" for n in scopes.get(name, set()) - set(ast.literal_eval(names))}
            if name in scopes:
                beyond |= {f"{name}:{n}" for n in set(ast.literal_eval(names)) - scopes[name]}
            continue
        module, qualname, short, names = rest.split(" ", 3)
        dotted = f"{module}.{qualname}"
        scope = next((k for k in ((short, dotted) if module == "builtins" else (dotted, qualname, short)) if k in scopes), None)
        if scope is None:
            missing.add(f"?:{dotted}")
        else:
            missing |= {f"{scope}:{n}" for n in scopes[scope] - set(ast.literal_eval(names))}
            beyond |= {f"{scope}:{n}" for n in set(ast.literal_eval(names)) - scopes[scope] if f"{scope}.{n}" not in members}
    return sorted(missing), sorted(beyond)


def classifications(lines: list[str]) -> dict[str, str]:
    """A documented name has a source location. Undocumented names require an explicit decision too."""
    marks: dict[str, str] = {}
    locator = r"(?:library|builtins|reference|peps)/[\w.-]+\.rst:[1-9]\d*"
    for line in lines:
        key, _, mark = line.partition("\t")
        if not re.fullmatch(r"[^:\s]+:[^:\s]+", key) or not re.fullmatch(rf"tracked|{locator}(?: {locator})*", mark):
            raise ValueError(f"expected owner:name<TAB>file.rst:line or owner:name<TAB>tracked, got {line!r}")
        if key in marks:
            raise ValueError(f"duplicate decision for {key}")
        marks[key] = mark
    return marks


def main() -> int:
    try:
        marks = classifications(DOCUMENTED.read_text(encoding="utf-8").splitlines())
    except ValueError as error:
        print(f"{DOCUMENTED.name}: {error}", file=sys.stderr)
        return 1
    found, beyond = compare()
    unmarked = sorted(set(found) - marks.keys())
    for name in unmarked:
        print(f"UNMARKED     {name}  (add a citation or tracked to {DOCUMENTED.name})")
    if "--update" in sys.argv[1:]:
        if unmarked:
            return 1
        BASELINE.write_text("".join(f"{key}\n" for key in found), encoding="utf-8")
        SURPLUS.write_text("".join(f"{key}\n" for key in beyond), encoding="utf-8")
        DOCUMENTED.write_text("".join(f"{key}\t{marks[key]}\n" for key in found), encoding="utf-8")
        print(f"missing-names: {len(found)} names written to {BASELINE.relative_to(ROOT)}, {len(beyond)} to {SURPLUS.relative_to(ROOT)}")
        return 0
    listed = BASELINE.read_text(encoding="utf-8").split()
    gone = sorted(set(found) - set(listed))
    back = sorted(set(listed) - set(found))
    for name in gone:
        print(f"MISSING NOW  {name}")
    for name in back:
        print(f"THERE NOW    {name}  (python tools/missing_names.py --update)")
    known = SURPLUS.read_text(encoding="utf-8").split()
    new = sorted(set(beyond) - set(known))
    left = sorted(set(known) - set(beyond))
    for name in new:
        print(f"BEYOND NOW   {name}  (CPython's has no such name of its own)")
    for name in left:
        print(f"GONE NOW     {name}  (python tools/missing_names.py --update)")
    stale = sorted(marks.keys() - set(found))
    for name in stale:
        print(f"STALE MARK   {name}  (python tools/missing_names.py --update)")
    tracked = sum(marks.get(name) == "tracked" for name in found)
    owed = len(found) - tracked - len(unmarked)
    print(f"missing-names: {len(found)} names the runtime lacks ({owed} owed, {tracked} tracked); baseline {len(listed)}. "
          f"{len(beyond)} names beyond CPython's; listed {len(known)}")
    return 1 if found != listed or beyond != known or stale or unmarked else 0


if __name__ == "__main__":
    sys.exit(main())
