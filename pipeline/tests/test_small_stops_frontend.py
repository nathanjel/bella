"""Generic function scopes, deleted first arguments of super() and E-06 import bindings."""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
from itertools import product
from pathlib import Path
from textwrap import indent

import pytest

from pipeline.build import build
from pipeline.closed_world import _imports
from pipeline.l1.frontend import _identifiers, check_builtins_binding, lower
from pipeline.l1.grammar import DialectError, Unsupported

ROWS = Path(__file__).with_name("small_stops_frontend.txt")
PIPELINE = ROWS.resolve().parents[1]


def _output(cwd: Path, *cmd: str) -> str:
    proc = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, PYTHONHASHSEED="0"), capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and not proc.stderr, (cmd, proc.returncode, proc.stderr)
    return proc.stdout


def _generic_rows() -> str:
    """All default placements in each enclosing scope for sync and async defs."""
    forms = ("a=T, /", "a=T", "*, a=T", "a=T, /, b=T, *, required, c=T")
    scopes = ("", "def enclosing_rows():", "class Ordinary:", "class Generic[U]:")
    lines = []
    for i, scope in enumerate(scopes):
        prefix = "    " if scope else ""
        if scope:
            lines.extend([scope, f"    T = {80 + i}"])
        for j, (kind, form) in enumerate(product(("def", "async def"), forms)):
            lines.append(f"{prefix}@stamp(T)")
            lines.append(f"{prefix}{kind} row{j}[T]({form}): pass")
        if scope.startswith("def"):
            lines.append("enclosing_rows()")
    return "\n".join(lines)


def _import_rows() -> str:
    """Absolute roots, with and without a tail or an alias, in local namespaces."""
    lines = []
    for i, (tail, alias, from_, class_) in enumerate(product(("", ".x"), ("", " as other"), (True, False), (True, False))):
        module = "__builtins__" + tail
        stmt = (f"from {module} import y" if from_ else f"import {module}") + alias
        lines.append(f"class Imports{i}:" if class_ else f"def imports{i}():")
        lines.append(indent(f"try:\n    {stmt}\nexcept ModuleNotFoundError as e:\n    print({i}, e.name)", "    "))
        if not class_:
            lines.append(f"imports{i}()")
    return "\n".join(lines)


def _super_rows() -> str:
    """Vary the receiver and the form of the load across both branches."""
    lines = ["class Sweep(Base):"]
    calls = []
    for i, (name, read, early) in enumerate(product(("self", "other", "__obj"), ("super()", "super().value"), (True, False))):
        lines.append(f"    def row{i}({name}, /, delete):")
        load = f"        saved = {read}"
        if early:
            lines.append(load)
        lines.append(f"        if delete: del {name}")
        if not early:
            lines.append(load)
        lines.append("        return saved.value()" if read == "super()" else "        return saved()")
        for delete in (False, True):
            if delete and not early and read == "super()":
                continue  # RL-319, checked separately
            calls.append(f"try:\n    print({i}, {delete}, Sweep().row{i}({delete}))\nexcept UnboundLocalError:\n    print({i}, 'unbound')")
    return "\n".join(lines + calls)


def _program(tmp_path: Path) -> Path:
    source = tmp_path / "prog.py"
    source.write_text("\n".join((ROWS.read_text(encoding="utf-8"), _generic_rows(), _import_rows(), _super_rows(), "")), encoding="utf-8")
    return source


def _compare(source: Path, *command: str) -> None:
    cwd = source.parent
    reference = _output(cwd, sys.executable, "-P", "-s", str(source))
    assert len(reference.splitlines()) == 118
    assert _output(cwd, *command) == reference

    # Same program and binary, this time reaching the one unsupported bare call.
    after = _output(cwd, sys.executable, "-P", "-s", str(source), "delete")
    before, found, _ = after.partition("RuntimeError\n")
    assert found and reference.startswith(before)
    stop = subprocess.run([*command, "delete"], cwd=cwd, env=dict(os.environ, PYTHONHASHSEED="0"),
                          capture_output=True, text=True, check=False)
    assert stop.returncode == 70 and "first argument" in stop.stderr, (stop.returncode, stop.stderr)
    assert stop.stdout == before


@pytest.mark.parametrize("level", ["l1", "l2"])
def test_evaluator(tmp_path: Path, level: str) -> None:
    source = _program(tmp_path)
    _compare(source, sys.executable, str(PIPELINE / level / "run.py"), str(source))


def test_compiled(tmp_path: Path) -> None:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    source = _program(tmp_path)
    _compare(source, str(build(source, source.name, notes=False)))


@pytest.mark.parametrize("call", ["super()", "super().__class__", "getattr(super(), 'name')"])
def test_bare_super_after_deletion_still_refused(call: str) -> None:
    with pytest.raises(Unsupported, match="first argument"):
        lower(f"class C:\n    def f(receiver):\n        del receiver\n        return {call}\n")


@pytest.mark.parametrize("body", [
    "def erase():\n    nonlocal self\n    del self\nif delete: erase()\np = super()\ndel self",
    "def erase():\n    nonlocal self\n    del self\nerase()\np = super()",
    "def outer():\n    def erase():\n        nonlocal self\n        del self\n    erase()\nouter()\np = super()",
    "super = __class__.factory\ndef get(): return super\ndel self\np = super()",
])
def test_deleted_first_argument_with_cells_refused(body: str) -> None:
    with pytest.raises(Unsupported, match=r"super\(\) after deletion of the first argument"):
        lower("class C:\n    factory = super\n    def f(self, /, delete):\n" + indent(body, "        ") + "\n        return p\n")


@pytest.mark.parametrize("pattern", ["_deleted0", "[*_deleted0]", "{**_deleted0}", "int() as _deleted0"])
def test_pattern_cannot_overwrite_super_guard(pattern: str) -> None:
    module = lower(f"""class C:
    def f(self, delete):
        if delete: del self
        match False:
            case {pattern}: pass
        return super()
""")
    assert "_deleted0" not in module.synthetic


def test_binding_identifiers() -> None:
    tree = ast.parse("""
(walrus := 1)
import pkg.sub, pkg as alias
from pkg import item as renamed
try: pass
except Exception as error: pass
with ctx as resource: pass
class OwnClass: pass
type Alias[T, *Ts, **P] = int
def own_function(arg):
    global declared
    def inner():
        nonlocal outer
    outer = 1
    del removed
    augmented += 1
    return [0 for target in ()]
async def coroutine(): pass
match value:
    case [head, *tail]: pass
    case {"k": field, **rest}: pass
    case int() as captured: pass
""")
    assert {"walrus", "pkg", "alias", "renamed", "error", "resource", "OwnClass", "Alias", "T", "Ts", "P",
            "own_function", "arg", "declared", "inner", "removed", "augmented", "target", "coroutine",
            "head", "tail", "field", "rest", "captured"} <= _identifiers(tree)
    # Check the declaration alone, without the required outer binding.
    assert _identifiers(ast.parse("nonlocal outer")) == {"outer"}


@pytest.mark.parametrize("source", [
    "import __builtins__.x",
    "from __builtins__ import x as __builtins__",
    "def f():\n    global __builtins__\n    import __builtins__",
    "class C:\n    global __builtins__\n    import __builtins__",
    "def f():\n    from pkg.__builtins__ import x",
    "def f():\n    from .__builtins__ import x",
])
def test_module_binding_still_refused(source: str) -> None:
    with pytest.raises(DialectError, match="E-06"):
        check_builtins_binding(ast.parse(source))


@pytest.mark.parametrize("body", [
    "if delete: del self, delete",
    "def read(): return self\nif delete: del self",
    "if delete: del self\nelse: self = other",
    "try:\n    del self\nfinally:\n    pass",
])
def test_ambiguous_first_slot_still_refused(body: str) -> None:
    with pytest.raises(Unsupported, match="first argument"):
        lower("class C:\n    def f(self, delete, other):\n" + indent(body, "        ") + "\n        return super()\n")


def test_only_generic_classes_need_the_implicit_typing_import() -> None:
    assert _imports(ast.parse("def f[T](a=42): pass\nclass C: pass"), None) == []
    assert _imports(ast.parse("class C[U]:\n    def f[T](self, a=42): pass"), None) == [("typing", ())]
