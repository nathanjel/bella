"""Unit tests for the static import scanner in tools/closure.py (no network, no pinning)."""
from __future__ import annotations

import ast
import importlib
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import tools.closure as closure  # noqa: E402
from tools.closure import (  # noqa: E402
    DEAD,
    DYNAMIC,
    EAGER,
    FIRST_USE,
    GUARDED,
    LAZY,
    OPTIONAL,
    REPLACED,
    Platform,
    _Scanner,
    scan_module,
)

LINUX = Platform({"sys.platform": "linux", "os.name": "posix"}, frozenset({"posix"}), frozenset({"nt"}))

SAMPLE = '''
import os, json.decoder
from collections import abc as cabc
from . import sibling
from .sub import leaf

def f():
    import heapq
    if x:
        import bisect

try:
    import _decimal
except ImportError:
    from _pydecimal import *

import contextlib
with contextlib.suppress(ImportError):
    import lzma

def g(name):
    importlib.import_module("statistics")
    __import__(name)
'''


def _edges(src: str, module: str = "pkg.mod", is_package: bool = False,
           platform: Platform = LINUX) -> tuple[dict[tuple[str, str], int], list[int]]:
    s = _Scanner(module, is_package, platform)
    s.scan(ast.parse(src))
    out: dict[tuple[str, str], int] = {}
    for target, cls, line, _func in s.edges:
        out[(target, cls)] = line
    return out, [line for line, _, _ in s.dynamic_unknown]


def test_eager_lazy_optional_classes() -> None:
    edges, unknown = _edges(SAMPLE)
    assert ("os", EAGER) in edges
    assert ("json", EAGER) in edges and ("json.decoder", EAGER) in edges
    assert ("collections", EAGER) in edges
    assert ("heapq", LAZY) in edges
    assert ("bisect", LAZY) in edges                 # inside a function, under an `if`: lazy (D-3)
    assert ("_decimal", OPTIONAL) in edges           # try/except ImportError
    assert ("_pydecimal", GUARDED) in edges          # a handler runs only on failure: required, not optional
    assert ("lzma", OPTIONAL) in edges               # with suppress(ImportError)
    assert ("statistics", LAZY) in edges             # import_module("statistics") in a function: runs when called
    assert unknown == [SAMPLE.splitlines().index("    __import__(name)") + 1]  # computed name: reported by line


def test_relative_imports_resolve_against_package() -> None:
    edges, _ = _edges(SAMPLE, module="pkg.mod", is_package=False)
    assert ("pkg", EAGER) in edges                   # from . import sibling
    assert ("pkg.sub", EAGER) in edges               # from .sub import leaf
    edges_pkg, _ = _edges("from . import x\n", module="pkg", is_package=True)
    assert ("pkg", EAGER) in edges_pkg


def test_definition_time_expressions_are_eager() -> None:
    src = "def f(x=__import__('json')):\n    pass\n"
    edges, _ = _edges(src)
    assert ("json", DYNAMIC) in edges                # a default is evaluated at definition time


PLATFORM_GUARDS = '''
import sys
import os as _os
_names = sys.builtin_module_names
_WINDOWS = _os.name == "nt"
_false = 0

if 'posix' in _names:
    import posix_branch
elif 'nt' in _names:
    import nt_branch
del _names

if sys.platform == "win32":
    import win_only
else:
    import not_win
if _WINDOWS:
    import win_alias
if _false:
    import never
if sys.platform.startswith("linux") and not _WINDOWS:
    import linux_only
if __name__ == "__main__":
    import doctest
if sys.platform == "win32" or unknown_flag:
    import maybe
while _false:
    import loop_body

def f():
    if sys.platform == "win32":
        import win_in_function
    if 'nt' in _names:                  # _names was deleted at module level: not evaluable here
        import after_del
    if unknown_flag:
        import plain_lazy

def g(sys):
    if sys.platform == "win32":         # a parameter shadows the module: not the platform
        import shadowed
'''


def test_guards_the_closed_world_can_evaluate_d3() -> None:
    edges, _ = _edges(PLATFORM_GUARDS)
    assert ("posix_branch", EAGER) in edges          # 'posix' in sys.builtin_module_names, through an alias
    assert ("nt_branch", DEAD) in edges
    assert ("win_only", DEAD) in edges and ("not_win", EAGER) in edges
    assert ("win_alias", DEAD) in edges              # _WINDOWS = os.name == "nt"
    assert ("never", DEAD) in edges                  # a module-level constant
    assert ("linux_only", EAGER) in edges            # str.startswith, `and`, `not`
    assert ("doctest", DEAD) in edges                # a library module is never __main__
    assert ("maybe", GUARDED) in edges               # one operand unknown, the other false: unknown
    assert ("loop_body", DEAD) in edges
    assert ("win_in_function", DEAD) in edges        # dead inside a function too
    assert ("after_del", LAZY) in edges              # module-level `del` ends what functions may assume
    assert ("plain_lazy", LAZY) in edges
    assert ("shadowed", LAZY) in edges


def test_without_platform_facts_nothing_is_dead() -> None:
    edges, _ = _edges(PLATFORM_GUARDS, platform=Platform())
    assert ("win_only", GUARDED) in edges and ("not_win", GUARDED) in edges
    assert ("nt_branch", GUARDED) in edges
    assert ("never", DEAD) in edges and ("doctest", DEAD) in edges   # constants and __name__ need no facts


def test_names_a_module_may_rebind_are_not_assumed() -> None:
    src = (
        "import sys\n"
        "plat = sys.platform\n"
        "_priv = sys.platform\n"
        "from somewhere import *\n"             # may rebind any public name
        "if plat == 'win32':\n    import public_after_star\n"
        "if _priv == 'win32':\n    import private_after_star\n"
        "twice = 'win32'\n"
        "twice = 'linux'\n"
        "glob = 'win32'\n"
        "def set_it():\n    global glob\n    glob = 'linux'\n"
        "def h():\n"
        "    if twice == 'win32':\n        import bound_twice\n"
        "    if glob == 'win32':\n        import declared_global\n"
    )
    edges, _ = _edges(src)
    assert ("public_after_star", GUARDED) in edges
    assert ("private_after_star", DEAD) in edges     # a star import never binds an underscore name
    assert ("bound_twice", LAZY) in edges            # functions cannot know which binding they see
    assert ("declared_global", LAZY) in edges


def test_optional_wins_over_lazy_and_dead_wins_over_all() -> None:
    src = (
        "import sys\n"
        "def f():\n"
        "    try:\n        import opt_in_function\n    except ImportError:\n        pass\n"
        "if sys.platform == 'win32':\n"
        "    try:\n        import dead_optional\n    except ImportError:\n        pass\n"
    )
    edges, _ = _edges(src)
    assert ("opt_in_function", OPTIONAL) in edges
    assert ("dead_optional", DEAD) in edges


def test_platform_facts_are_checked_against_the_running_interpreter() -> None:
    assert Platform({"sys.platform": sys.platform, "os.name": os.name}).mismatches() == []
    wrong = Platform({"sys.platform": "not-" + sys.platform}, frozenset({"no_such_builtin"}), frozenset({"sys"}))
    problems = wrong.mismatches()
    assert len(problems) == 3, problems


def test_asyncio_platform_after_relative_stars() -> None:
    path = closure.STDLIB_DIR / "asyncio" / "__init__.py"
    scan = scan_module("asyncio", str(path), LINUX)
    assert ("asyncio.windows_events", DEAD) in [(e.target, e.cls) for e in scan.edges]
    assert ("asyncio.unix_events", EAGER) in [(e.target, e.cls) for e in scan.edges]


def test_an_unknown_relative_star_can_export_sys() -> None:
    edges, _ = _edges("import sys\nfrom .other import *\nif sys.platform == 'win32': import maybe")
    assert ("maybe", GUARDED) in edges


def test_os_name_else_is_live() -> None:
    edges, _ = _edges("import os as o\nif o.name == 'nt': import win\nelse: import unix")
    assert ("win", DEAD) in edges
    assert ("unix", EAGER) in edges


def test_implementation_must_agree_on_reference_and_bella_d16() -> None:
    platform = Platform({"sys.implementation.name": "cpython"})
    edges, _ = _edges("""
import sys as s
if s.implementation.name == 'pypy': import alternate
if s.implementation.name != 'cpython': import for_bella
if s.implementation.name != 'bella': import for_reference
""", platform=platform)
    assert ("alternate", DEAD) in edges
    assert ("for_bella", GUARDED) in edges
    assert ("for_reference", GUARDED) in edges
    assert Platform({"sys.implementation.name": "bogus"}).mismatches()


def test_platform_arguments_are_unknown() -> None:
    edges, _ = _edges("""
import os, sys
def f(sys, *, os):
    if sys.platform == 'win32': import custom
    if os.name == 'nt': import local
""")
    assert ("custom", LAZY) in edges and ("local", LAZY) in edges


def test_platform_write_invalidates_the_fact_including_through_aliases() -> None:
    for write in ("s.platform = 'win32'", "setattr(s, 'platform', 'win32')",
                  "key = 'platform'\nsetattr(s, key, 'win32')", "vars(s)['platform'] = 'win32'",
                  "s.__dict__['platform'] = 'win32'",
                  "def change():\n    s.platform = 'win32'\nchange()"):
        edges, _ = _edges(f"import sys as s\n{write}\nimport sys\nif sys.platform == 'win32': import changed")
        assert ("changed", GUARDED) in edges, write


def test_os_name_write_invalidates_the_fact() -> None:
    edges, _ = _edges("import os\nos.name = 'nt'\nif os.name == 'nt': import changed")
    assert ("changed", GUARDED) in edges


def test_dynamic_setattr_on_an_unrelated_object_preserves_platform() -> None:
    # _colorize sets attributes on its own NoColors and guards the nt import.
    scan = scan_module("_colorize", str(closure.STDLIB_DIR / "_colorize.py"), LINUX)
    assert {e.cls for e in scan.edges if e.target == "nt"} == {DEAD}


def test_implementation_write_invalidates_the_fact() -> None:
    edges, _ = _edges("import sys\nsys.implementation.name = 'other'\nif sys.implementation.name == 'other': import changed",
                      platform=Platform({"sys.implementation.name": "cpython"}))
    assert ("changed", GUARDED) in edges


def test_omitted_probe_keeps_failure_and_finally() -> None:
    source = """
try:
    import absent
except ImportError:
    import fallback
else:
    import success
finally:
    import cleanup
"""
    scan = _Scanner("mod", False, LINUX, omitted={"absent"})
    scan.scan(ast.parse(source))
    edges = {(t, c) for t, c, _, _ in scan.edges}
    assert {("absent", OPTIONAL), ("fallback", GUARDED), ("success", DEAD), ("cleanup", EAGER)} <= edges


def test_presence_probe_for_subprocess() -> None:
    path = str(closure.STDLIB_DIR / "subprocess.py")
    scan = scan_module("subprocess", path, LINUX, omitted={"msvcrt"})
    assert {e.cls for e in scan.edges if e.target == "_winapi"} == {DEAD}
    assert {e.cls for e in scan.edges if e.target == "select"} == {EAGER}
    assert {e.cls for e in scan_module("subprocess", path, LINUX).edges if e.target == "_winapi"} == {GUARDED}


def test_omitted_module_sentinel_guards_a_lazy_binding() -> None:
    path = str(closure.STDLIB_DIR / "concurrent" / "futures" / "__init__.py")
    for omitted, cls in ((set(), FIRST_USE), ({"_interpreters"}, DEAD)):
        scan = scan_module("concurrent.futures", path, LINUX, omitted=omitted)
        assert {e.cls for e in scan.edges if e.target == "concurrent.futures.interpreter"} == {cls}


def test_optional_without_omission_cannot_kill_else() -> None:
    edges, _ = _edges("try: import x\nexcept ImportError: pass\nelse: import available")
    assert ("available", EAGER) in edges


def test_a_probe_that_may_skip_the_import_can_take_else() -> None:
    scan = _Scanner("mod", False, LINUX, omitted={"absent"})
    scan.scan(ast.parse("""
try:
    if flag: import absent
except ImportError:
    pass
else:
    import success
"""))
    assert ("success", EAGER) in [(t, c) for t, c, _, _ in scan.edges]


def test_pep810_lazy_imports_are_first_use_edges() -> None:
    src = (
        "import sys\n"
        "lazy import json\n"
        "lazy from collections import OrderedDict\n"
        "__lazy_modules__ = ['csv']\n"
        "import csv\n"
        "import re\n"
        "if sys.platform == 'win32':\n    lazy import winreg\n"
        "def f():\n    import heapq\n"
    )
    edges, _ = _edges(src)
    assert ("json", FIRST_USE) in edges and ("collections", FIRST_USE) in edges
    assert ("collections.OrderedDict", FIRST_USE) not in edges   # a name, not a module
    assert ("csv", FIRST_USE) in edges                # __lazy_modules__ makes a plain import lazy
    assert ("re", EAGER) in edges
    assert ("winreg", DEAD) in edges                  # a false guard still wins
    assert ("heapq", LAZY) in edges


def test_edges_record_their_function() -> None:
    src = (
        "import os\n"
        "class C:\n"
        "    def m(self):\n"
        "        import json\n"
        "        def inner():\n"
        "            import csv\n"
        "def outer():\n"
        "    class K:\n"
        "        def k(self):\n"
        "            import re\n"
        "    return __import__(os.environ['X'])\n"
    )
    s = _Scanner("m", False, LINUX)
    s.scan(ast.parse(src))
    funcs = {t: f for t, _c, _l, f in s.edges}
    assert funcs == {"os": "", "json": "C.m", "csv": "C.m.<locals>.inner", "re": "outer.<locals>.K.k"}
    assert s.dynamic_unknown == [(11, "outer", "os.environ['X']")]
    assert {"C.m", "C.m.<locals>.inner", "outer", "outer.<locals>.K.k"} <= s.functions


def test_imports_inside_replaced_functions_do_not_count() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "m.py")
        path.write_text("def keep():\n    import json\n\ndef swap():\n    import zipfile\n    __import__(x)\n")
        scan = scan_module("m", str(path), LINUX, {"swap"})
    assert {(e.target, e.cls, e.func) for e in scan.edges} == {("json", LAZY, "keep"), ("zipfile", REPLACED, "swap")}
    assert scan.dynamic_unknown == []


BT_FILES = {
    "bt_app": "import bt_lib\nlazy import bt_later\n",
    "bt_lib": ("def load(name):\n    return __import__(name)\n\n"
               "def fancy():\n    import bt_outside\n\n"
               "def swapped():\n    import bt_heavy\n"),
    "bt_later": "", "bt_target": "", "bt_outside": "", "bt_heavy": "",
}
BT_MANIFEST = """
[reference]
python = "3.15.2"
[phase1]
roots = ["bt_app"]
compiled = ["bt_app", "bt_lib", "bt_later", "bt_target"]
[adaptations]
bt_lib = "swapped() is replaced"
[replaced]
bt_lib = ["swapped"]
[lazy_unsupported]
bt_lib = ["bt_outside"]
[dynamic.bt_lib]
"load: name" = ["bt_target"]
"""


def _closure(manifest_text: str, files: dict[str, str] = BT_FILES, observed: dict[str, list[str]] | None = None,
             ) -> tuple[dict[str, closure.ModuleInfo], list[str], dict[str, list[str]]]:
    """compute_closure on a small module tree, with the runtime observation stubbed."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, src in files.items():
            Path(tmp, f"{name}.py").write_text(src)
        Path(tmp, "manifest.toml").write_text(manifest_text)
        sys.path.insert(0, tmp)
        importlib.invalidate_caches()
        saved = closure.observe_runtime_imports
        def stub(roots: list[str], blocked: object = (), search: object = ()) -> dict[str, list[str]]:
            return dict(observed or {})
        closure.observe_runtime_imports = stub
        try:
            manifest = closure.Manifest.load(Path(tmp, "manifest.toml"))
            infos, problems = closure.compute_closure(manifest)
            return infos, problems, closure.unsupported_functions(infos, manifest)
        finally:
            closure.observe_runtime_imports = saved
            sys.path.remove(tmp)
            for name in files:
                sys.modules.pop(name, None)


def test_replaced_dynamic_and_unsupported_tables() -> None:
    infos, problems, unsupported = _closure(BT_MANIFEST)
    assert problems == [], problems
    assert {"bt_later", "bt_target"} <= set(infos) and "bt_heavy" not in infos
    assert infos["bt_later"].reached_by == "bt_app:first-use:2"
    assert unsupported == {"bt_lib": ["fancy"]}       # the function refused, on every path through it


def test_manifest_tables_are_checked() -> None:
    _, problems, _ = _closure(BT_MANIFEST.replace('[dynamic.bt_lib]\n"load: name" = ["bt_target"]\n', ""))
    assert any('bt_lib:2: import with a computed name; review it and add "load: name"' in p for p in problems), problems
    _, problems, _ = _closure(BT_MANIFEST.replace('bt_lib = ["swapped"]', 'bt_lib = ["gone"]'))
    assert any("[replaced] names bt_lib.gone" in p for p in problems), problems
    _, problems, _ = _closure(BT_MANIFEST + '[omissions]\nbt_app = ["bt_lib"]\n')
    assert any("[omissions] lists bt_lib for bt_app, but the manifest provides bt_lib" in p for p in problems)
    _, problems, _ = _closure(BT_MANIFEST.replace('bt_lib = "swapped() is replaced"', ""))
    assert any("has no entry in [adaptations]" in p for p in problems), problems
    _, problems, _ = _closure(BT_MANIFEST.replace('compiled = ["bt_app"', 'mapped = ["bt_later"]\ncompiled = ["bt_app"'))
    assert any("bt_later is listed under compiled and mapped" in p for p in problems), problems


# ---- review 2026-11-01, astra-low-03 (A3) and gemini-4-argon-high-02 (G2): see the review log ----

def test_runtime_discovered_modules_are_traversed_a3_1() -> None:
    files = {"rv_root": 'loader = __import__\nloader("rv_child")\n',
             "rv_child": "def f():\n    import rv_grandchild\n", "rv_grandchild": ""}
    manifest = '[reference]\npython = "3.15.2"\n[phase1]\nroots = ["rv_root"]\ncompiled = ["rv_root", "rv_child"]\n'
    infos, problems, _ = _closure(manifest, files, {"rv_root": ["rv_child"]})
    assert infos["rv_child"].reached_by == "rv_root:runtime:0"
    assert any("rv_child:2: lazy import of rv_grandchild outside the manifest" in p for p in problems), problems


def test_a_module_missing_here_still_needs_a_decision_a3_2() -> None:
    files = {"rv_root": "def f():\n    import rv_missing_928\ntry:\n    import rv_missing_929\nexcept ImportError:\n    pass\n"}
    manifest = '[reference]\npython = "3.15.2"\n[phase1]\nroots = ["rv_root"]\ncompiled = ["rv_root"]\n'
    _, problems, _ = _closure(manifest, files)
    assert any("lazy import of rv_missing_928" in p for p in problems), problems
    assert any("optional import of rv_missing_929" in p for p in problems), problems


def test_only_the_reviewed_probe_uses_its_omission() -> None:
    probe = """
try:
    import rv_absent
except ImportError:
    available = False
else:
    available = True
if available:
    import rv_success
else:
    import rv_fallback
"""
    manifest = """[reference]
python = "3.15.2"
[phase1]
roots = ["rv_reviewed", "rv_other"]
compiled = ["rv_reviewed", "rv_other", "rv_fallback"]
[omissions]
rv_reviewed = ["rv_absent"]
"""
    infos, errors, _ = _closure(manifest, {"rv_reviewed": probe, "rv_other": probe, "rv_fallback": ""})
    assert "rv_fallback" in infos
    assert any("rv_other: optional import of rv_absent" in error for error in errors)
    assert infos["rv_success"].reached_by == "rv_other:guarded:9"


def test_a_module_can_supply_an_omitted_import_through_sys_modules() -> None:
    scan = _Scanner("mod", False, LINUX, omitted={"absent"})
    scan.scan(ast.parse("""
import sys
sys.modules["absent"] = sys
try:
    import absent
except ImportError:
    pass
else:
    import success
"""))
    assert ("success", EAGER) in [(t, c) for t, c, _, _ in scan.edges]


def test_a_handler_around_a_definition_does_not_cover_its_body_a3_3() -> None:
    src = ("try:\n    def f():\n        import rv_required\n        try:\n            import rv_opt\n"
           "        except ImportError:\n            pass\nexcept ImportError:\n    pass\n")
    edges, _ = _edges(src)
    assert ("rv_required", LAZY) in edges and ("rv_opt", OPTIONAL) in edges


def test_lazy_modules_is_read_per_import_and_in_order_a3_4() -> None:
    # each claim measured on CPython 3.15.2 (review log RL-55)
    edges, _ = _edges("__lazy_modules__ = ['fractions']\nimport fractions, json\n")
    assert ("fractions", FIRST_USE) in edges and ("json", EAGER) in edges
    edges, _ = _edges("import fractions\n__lazy_modules__ = ['fractions']\n")
    assert ("fractions", EAGER) in edges
    edges, _ = _edges("__lazy_modules__ = ['fractions']\n__lazy_modules__ = []\nimport fractions\n")
    assert ("fractions", EAGER) in edges
    edges, _ = _edges("__lazy_modules__ = ['xml']\nimport xml.dom\n__lazy_modules__ = ['csv']\nfrom csv import reader\n")
    assert ("xml", EAGER) in edges and ("csv", FIRST_USE) in edges   # the full dotted name is what matches
    edges, _ = _edges("__lazy_modules__ = ['fractions']\ntry:\n    import fractions\nexcept ImportError:\n    pass\n"
                      "class C:\n    import json\nif True:\n    import fractions as f2\n")
    assert ("fractions", OPTIONAL) in edges and ("json", EAGER) in edges and ("fractions", FIRST_USE) in edges
    s = _Scanner("m", False, LINUX)
    s.scan(ast.parse("__lazy_modules__ = ['a']\n__lazy_modules__.append('json')\nimport json\n"))
    assert s.lazy_policy_unknown == [3]          # mutation: the closure says it cannot tell


def test_each_computed_import_site_is_reviewed_a3_5() -> None:
    files = dict(BT_FILES, bt_lib=BT_FILES["bt_lib"] + "\ndef again(other):\n    return __import__(other)\n")
    _, problems, _ = _closure(BT_MANIFEST, files)
    assert any('"again: other"' in p for p in problems), problems
    _, problems, _ = _closure(BT_MANIFEST.replace('"load: name"', '"load: gone"'))
    assert any('reviews "load: gone", which is not a site in bt_lib' in p for p in problems), problems


def test_every_edge_is_accounted_for_whatever_reached_its_target_first_g2_3_1() -> None:
    files = {"rv_a": "import rv_outside\nimport rv_b\n", "rv_b": "def f():\n    import rv_outside\n", "rv_outside": ""}
    manifest = ('[reference]\npython = "3.15.2"\n[phase1]\nroots = ["rv_a"]\ncompiled = ["rv_a", "rv_b"]\n'
                '[lazy_unsupported]\nrv_b = ["rv_outside"]\n')
    _, problems, unsupported = _closure(manifest, files)
    assert not any("does not import inside a function" in p for p in problems), problems
    assert unsupported == {"rv_b": ["f"]}


def test_a_star_import_from_a_builtin_binds_only_its_exports_g2_3_2() -> None:
    src = ("import sys\n_names = sys.builtin_module_names\nif 'posix' in _names:\n    name = 'posix'\n"
           "    from posix import *\nif name == 'nt':\n    def add_dll_directory(path):\n        import nt\n")
    edges, _ = _edges(src)
    assert ("nt", DEAD) in edges                  # os.py: posix does not export `name`


def test_dotted_dynamic_targets_import_their_parents_g2_3_4() -> None:
    edges, _ = _edges("import importlib\nimportlib.import_module('xml.dom.minidom')\n")
    assert {("xml", DYNAMIC), ("xml.dom", DYNAMIC), ("xml.dom.minidom", DYNAMIC)} <= set(edges)


def test_a_nested_helper_refuses_the_function_a_program_names_g2_3_4() -> None:
    files = {"rv_n": "def f():\n    def _inner():\n        import rv_far\n    return _inner\n", "rv_far": ""}
    manifest = ('[reference]\npython = "3.15.2"\n[phase1]\nroots = ["rv_n"]\ncompiled = ["rv_n"]\n'
                '[lazy_unsupported]\nrv_n = ["rv_far"]\n')
    _, problems, unsupported = _closure(manifest, files)
    assert problems == [] and unsupported == {"rv_n": ["f"]}, (problems, unsupported)



def test_type_checking_blocks_are_dead() -> None:
    src = ("import typing as t\nif t.TYPE_CHECKING:\n    import rv_only_for_checkers\n"
           "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import rv_also_for_checkers\n"
           "if not TYPE_CHECKING:\n    import rv_at_runtime\n")
    edges, _ = _edges(src)
    assert ("rv_only_for_checkers", DEAD) in edges and ("rv_also_for_checkers", DEAD) in edges
    assert ("rv_at_runtime", EAGER) in edges


def test_a_bare_import_module_call_is_a_computed_import() -> None:
    src = "from importlib import import_module\ndef load(name):\n    return import_module(name)\nimport_module('csv')\n"
    s = _Scanner("m", False, LINUX)
    s.scan(ast.parse(src))
    assert s.dynamic_unknown == [(3, "load", "name")]
    assert ("csv", DYNAMIC, 4, "") in s.edges


def test_a_target_programs_closure() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        drivers, vendor = Path(tmp, "drivers"), Path(tmp, "vendor", "rv_lib")
        drivers.mkdir()
        vendor.mkdir(parents=True)
        Path(drivers, "rv_prog.py").write_text("import rv_lib\nimport json\n")
        Path(vendor, "__init__.py").write_text("def f():\n    import rv_lib.sub\n\ndef g():\n    import csv\n")
        Path(vendor, "sub.py").write_text("")
        Path(tmp, "m.toml").write_text('[reference]\npython = "3.15.2"\n[phase1]\nroots = []\ncompiled = ["json"]\n'
                                       'core = ["_json"]\n')
        manifest = closure.Manifest.load(Path(tmp, "m.toml"))
        dirs = (drivers, Path(tmp, "vendor"))
        saved = closure.observe_program_run
        def no_run(program: closure.Program, blocked: list[str] | tuple[str, ...] = ()) -> list[str]:
            return []
        closure.observe_program_run = no_run
        try:
            program = closure.Program("rv", "easy", "rv_prog", dirs)
            infos, problems = closure.compute_closure(manifest, program)
            assert infos["rv_prog"].status == infos["rv_lib"].status == infos["rv_lib.sub"].status == closure.PROGRAM
            assert [p for p in problems if "rv_lib.sub" in p] == []        # the program's own module is supported
            assert any("lazy import of csv outside the manifest" in p for p in problems), problems
            declared = closure.Program("rv", "easy", "rv_prog", dirs, {"lazy_unsupported": {"rv_lib": ["csv"]}})
            infos, problems = closure.compute_closure(manifest, declared)
            assert not any("csv" in p for p in problems), problems
            assert closure.unsupported_functions(infos, declared.manifest_for(manifest)) == {"rv_lib": ["g"]}
        finally:
            closure.observe_program_run = saved


def _program_closure(files: dict[str, str], vendor: dict[str, str], manifest_text: str, **program: object,
                     ) -> tuple[dict[str, closure.ModuleInfo], list[str]]:
    """compute_closure for a small target program, the run observation stubbed."""
    with tempfile.TemporaryDirectory() as tmp:
        drivers, vendor_dir = Path(tmp, "drivers"), Path(tmp, "vendor")
        drivers.mkdir()
        vendor_dir.mkdir()
        for name, src in files.items():
            Path(drivers, f"{name}.py").write_text(src)
        for rel, src in vendor.items():
            Path(vendor_dir, rel).parent.mkdir(parents=True, exist_ok=True)
            Path(vendor_dir, rel).write_text(src)
        Path(tmp, "m.toml").write_text('[reference]\npython = "3.15.2"\n' + manifest_text)
        manifest = closure.Manifest.load(Path(tmp, "m.toml"))
        owned = tuple(Path(tmp, str(o)) for o in program.pop("owned", ()))  # type: ignore[attr-defined]
        tables = program.pop("tables", {})
        saved = closure.observe_program_run
        def no_run(program: closure.Program, blocked: list[str] | tuple[str, ...] = ()) -> list[str]:
            return []
        closure.observe_program_run = no_run
        try:
            prog = closure.Program("rv", "easy", "rv_main", (drivers, vendor_dir), tables, owned)  # type: ignore[arg-type]
            return closure.compute_closure(manifest, prog)
        finally:
            closure.observe_program_run = saved
            for mod in [m for m in sys.modules if m.startswith("rv_")]:
                del sys.modules[mod]


def test_the_entry_script_runs_as_main_a4_1() -> None:
    infos, problems = _program_closure(
        {"rv_main": 'import rv_mod\nif __name__ == "__main__":\n    import rv_needed\n'},
        {"rv_mod.py": 'if __name__ == "__main__":\n    import rv_never\n', "rv_needed.py": "", "rv_never.py": ""},
        '[phase1]\nroots = []\n')
    assert problems == [], problems
    assert infos["rv_needed"].status == closure.PROGRAM            # required: the script is __main__
    assert ("rv_never", DEAD) in {(e.target, e.cls) for e in infos["rv_mod"].edges}   # an imported module is not


def test_per_target_declarations_merge_and_must_name_reached_modules_g3_3_1() -> None:
    base = closure.Manifest.load(Path(__file__).resolve().parents[2] / "manifest.toml")
    prog = closure.Program("rv", "easy", "rv_main", (), {"lazy_unsupported": {"shutil": ["rv_extra"]}})
    merged = prog.manifest_for(base)
    assert merged.lazy_unsupported["shutil"] == base.lazy_unsupported["shutil"] | {"rv_extra"}
    _, problems = _program_closure({"rv_main": "import json\n"}, {}, '[phase1]\nroots = []\ncompiled = ["json"]\n',
                                   tables={"dynamic": {"rv_typo": {"f: x": []}}})
    assert any("[rv.closure.dynamic] has an entry for rv_typo, which the closure does not reach" in p for p in problems)


def test_only_declared_packages_belong_to_the_program_g3_3_2() -> None:
    infos, problems = _program_closure(
        {"rv_main": "import rv_declared\nimport rv_undeclared\n"},
        {"rv_declared/__init__.py": "", "rv_undeclared.py": ""}, '[phase1]\nroots = []\n',
        owned=["drivers/rv_main.py", "vendor/rv_declared"])
    assert infos["rv_declared"].status == closure.PROGRAM
    assert any(p.startswith("rv_undeclared [source]: required but not in manifest") for p in problems), problems


def test_a_shim_written_in_python_is_scanned_g4_3_2() -> None:
    """Review 2026-11-01 gemini-4-argon-high-04, 3.2: a shim's imports run, so the closure follows
    the shim's source (runtime/shims/annotationlib.py), not CPython's module of that name."""
    import json
    lock = json.loads((Path(__file__).resolve().parents[2] / "closure.lock.json").read_text(encoding="utf-8"))
    shim = lock["modules"]["annotationlib"]
    assert shim["status"] == "shim" and shim["kind"] == "source" and shim["edges"], shim
    assert {e["target"] for e in shim["edges"]} >= {"ast", "enum", "keyword", "types"}
    assert lock["modules"]["_ast_unparse"]["status"] == "compiled"   # ast.unparse: the shim needs it (S-1)
    assert "ast" not in lock["unsupported_functions"]


def test_a_walrus_in_a_lambda_binds_in_the_lambda_g5_3_5() -> None:
    """Review 2026-11-02 gemini-4-argon-high-05, 3.5: a walrus in a comprehension binds in the
    scope around it; one inside a lambda there binds in the lambda."""
    tree = ast.parse("xs = [(v := 1) for _ in (1,)]\nys = [lambda: (w := 2) for _ in (1,)]\n")
    names = set().union(*(closure._names_in(s) for s in tree.body))
    assert {"xs", "ys", "v"} <= names and "w" not in names, names


def test_phase1_is_staged_by_target_d10() -> None:
    """Each phase-1 stage counts only what the stages before it do not reach; a target after
    phase 1 (D-7) adds nothing to 1a and is reported apart (review log D-10)."""
    manifest = closure.Manifest.load(Path(__file__).resolve().parents[2] / "manifest.toml")
    def prog(name: str, stage: str) -> closure.Program:
        return closure.Program(name, "easy" if stage != "later" else "tricky", name, (Path("."),), stage=stage)
    def infos(*names: str) -> dict[str, closure.ModuleInfo]:
        return {n: closure.ModuleInfo(n, "source", None, "compiled") for n in names} | {
            "drv": closure.ModuleInfo("drv", "source", None, closure.PROGRAM)}
    results = {"second": (prog("second", "1a.2"), infos("re", "json", "base64")),
               "first": (prog("first", "1a.1"), infos("re", "enum")),
               "after": (prog("after", "later"), infos("re", "html"))}
    incs = closure.increments(results, manifest)
    assert list(incs) == ["1a.1", "1a.2", "1a", "1c", "later"]
    assert list(incs["1a.1"]["list"]) == ["enum", "re"]            # type: ignore[call-overload]
    assert list(incs["1a.2"]["list"]) == ["base64", "json"]        # type: ignore[call-overload]
    assert incs["1a"]["modules"] == 4 and incs["later"]["targets"] == ["after"]
    assert list(incs["later"]["list"]) == ["html"]                  # type: ignore[call-overload]
    assert "html" in incs["1c"]["list"] and "re" not in incs["1c"]["list"]   # type: ignore[operator]


def test_guard_writes_in_expressions_and_definition_headers() -> None:
    for s in (
        "if (x := True): pass", "while (x := True): break", "y = (x := True)",
        "y: bool = (x := True)", "def f(a=(x := True)): pass",
        "f = lambda a=(x := True): None", "l = [(x := True) for _ in [0]]",
        "g = ((x := True) for _ in [0])\nnext(g)", "class C((x := object)): pass",
        "def f():\n    global x\n    x = True\nf()", "class C:\n    global x\n    x = True",
        "if (x := True) and x: import math",
    ):
        edges, _ = _edges(f"x = False\n{s}\nif x: import math")
        assert ("math", GUARDED) in edges and ("math", DEAD) not in edges, s
    edges, _ = _edges("x = False\nf = lambda: (x := True)\nif x: import math")
    assert ("math", DEAD) in edges


def test_boolean_values_and_constant_identity() -> None:
    for expr in ("(0 or 2) == 2", "(1 and 2) == 2", "('s' or '') == 's'", "(0 and 4) == 0",
                 "None is None", "True is not 1", "... is ..."):
        assert ("math", EAGER) in _edges(f"if {expr}: import math")[0], expr
    for expr in ("(unknown or 2) == 2", "(unknown and 0) == 0", "x is 10000", "x is not 3"):
        assert ("math", GUARDED) in _edges(f"x = 10000\nif {expr}: import math")[0], expr


def test_loop_and_nested_scope_guards() -> None:
    for loop in ("while True", "for i in [1, 2]", "while not x"):
        src = f"x=False\n{loop}:\n    if x: import math\n    x=True"
        assert ("math", GUARDED) in _edges(src)[0], loop
    for expr in ("[E for x in [True]]", "{E for x in [True]}", "(E for x in [True])",
                 "{x:E for x in [True]}", "(lambda x: E)(True)"):
        edges, _ = _edges("x=False\n" + expr.replace("E", "(__import__('math') if x else None)"))
        assert any(t == "math" and c != DEAD for t, c in edges), expr
    edges, _ = _edges("x=False\ndef f():\n    def g(a=(x := True)): pass\n    if x: import math")
    assert ("math", LAZY) in edges


def test_deferred_guards_use_only_unique_unconditional_nonbuiltin_bindings() -> None:
    for name, binding, expected in (
        ("len", "len=False", LAZY), ("len", "try: import nt\nexcept ImportError: len=False", LAZY),
        ("flag", "flag=False", DEAD), ("flag", "if unknown: flag=False", LAZY),
        ("flag", "flag=True\nflag=False", LAZY), ("__name__", "__name__=False", LAZY),
    ):
        scanner = _Scanner("mod", False, LINUX, omitted={"nt"})
        scanner.scan(ast.parse(f"def f():\n    if {name}: import math\nf()\n{binding}"))
        assert ("math", expected, 2, "f") in scanner.edges, binding


def test_writes_invalidate_builtin_membership() -> None:
    for write in ("sys.builtin_module_names = ()", "vars(sys)['builtin_module_names'] = ()",
                  "k = 'builtin_module_names'\nsetattr(sys, k, ())", "del sys.builtin_module_names"):
        edges, _ = _edges(f"import sys\n{write}\nif 'posix' not in sys.builtin_module_names: import math")
        assert ("math", GUARDED) in edges, write


def test_star_fallback_and_hidden_export_bindings() -> None:
    assert ("math", GUARDED) in _edges("_x=False\nfrom .peer import *\nif _x: import math")[0]
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp, "asyncio")
        package.mkdir()
        path = package / "__init__.py"
        path.write_text("x=False\nfrom .peer import *\nif x: import math")
        saved = closure.STDLIB_DIR
        try:
            closure.STDLIB_DIR = Path(tmp)
            (package / "peer.py").write_text("__all__ = (computed,)")
            scan = scan_module("asyncio", str(path), LINUX)
            assert ("math", GUARDED) in [(e.target, e.cls) for e in scan.edges]
            for change in (
                "match {}:\n    case {**__all__}: pass", "other.__all__ = ()", "d['__all__'] = ()",
                "from .leaf import names as __all__", "match (1,):\n    case [*__all__]: pass",
                "try: pass\nexcept Exception as __all__: pass", "class __all__: pass",
                "def __all__(): pass", "def f(): global __all__", "globals()", "vars()",
                "locals()", "setattr(m, k, v)", "__all__ = ()", "__all__ += ()",
            ):
                (package / "peer.py").write_text("__all__ = ()\n" + change)
                scan = scan_module("asyncio", str(path), LINUX)
                assert ("math", GUARDED) in [(e.target, e.cls) for e in scan.edges], change
        finally:
            closure.STDLIB_DIR = saved


def test_expression_import_positions() -> None:
    for src in (
        "match 1:\n    case _ if EXPR: pass", "def f(a: EXPR): pass", "def f() -> EXPR: pass",
        "class C[T: EXPR]: pass", "def f[T = EXPR](): pass", "type A[T: EXPR] = T",
        "try: pass\nexcept EXPR.Error: pass", "with cm as a[EXPR]: pass",
    ):
        assert ("math", DYNAMIC) in _edges(src.replace("EXPR", "__import__('math')"))[0], src
    assert ("typing", EAGER) in _edges("class C[T]: pass")[0]


def test_computed_cache_and_importer_writes_disable_omission() -> None:
    for write in (
        "getattr(sys, k)['nt'] = sys", "vars(sys)['modules']['nt'] = sys",
        "attrgetter('modules')(sys)['nt'] = sys", "d = getattr(sys, k)\nd.update(nt=sys)",
        "setattr(builtins, '__import__', f)", "builtins.__setattr__(k, f)",
        "vars(builtins).update(__import__=f)", "setter = setattr\nsetter(builtins, k, f)",
    ):
        scanner = _Scanner("mod", False, LINUX, omitted={"nt"})
        scanner.scan(ast.parse(f"import sys, builtins\n{write}\ntry: import nt\nexcept ImportError: pass\nelse: import math"))
        assert ("math", EAGER) in [(t, c) for t, c, _, _ in scanner.edges], write


def test_a_deferred_reader_can_see_a_star_export_before_a_later_assignment() -> None:
    src = "from .peer import *\ndef f():\n    if flag: import math\nf()\nflag=False"
    assert ("math", LAZY) in _edges(src)[0]


def test_walrus_in_a_generator_can_run_after_a_later_assignment() -> None:
    src = "g=((x:=True) for _ in [0])\nx=False\nnext(g)\nif x: import math"
    assert ("math", GUARDED) in _edges(src)[0]


def test_absolute_private_star_outside_the_scanners_search_path() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "consumer.py")
        path.write_text("_x=False\nfrom private_peer import *\nif _x: import math")
        (path.parent / "private_peer.py").write_text("__all__=['_x']\n_x=True")
        scan = scan_module("consumer", str(path), LINUX)
        assert ("math", GUARDED) in [(e.target, e.cls) for e in scan.edges]


def test_annotations_never_evaluated_as_code() -> None:
    for src in (
        "from __future__ import annotations\ndef f(x: __import__('math')): pass",
        "(x): __import__('math') = 1",
        "from __future__ import annotations\nx: __import__('math')",
        "from __future__ import annotations\ndef f() -> __import__('math'): pass",
        "def f():\n    x: __import__('math') = None",
    ):
        assert not any(t == "math" for t, _ in _edges(src)[0]), src


def test_a_star_in_a_loop_can_rebind_before_the_next_iteration() -> None:
    for loop in ("while True", "for i in [1, 2]"):
        src = f"_x=False\n{loop}:\n    if _x: import math\n    from .peer import *"
        assert ("math", GUARDED) in _edges(src)[0], loop


def test_a_builtin_star_in_a_try_preserves_the_modules_name() -> None:
    src = "try: from _heapq import *\nexcept ImportError: pass\nif __name__ == '__main__': import doctest"
    assert ("doctest", DEAD) in _edges(src)[0]


def test_reflection_precludes_the_three_narrowings() -> None:
    access = ("setattr", "delattr", "__setattr__", "__delattr__", "vars", "globals", "locals",
              "__dict__", "__builtins__", "__import__", "modules", "attrgetter", "__getattribute__",
              "__globals__", "f_globals")
    platform = Platform({"sys.implementation.name": "cpython"})
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp, "asyncio")
        package.mkdir()
        path = package / "__init__.py"
        sibling = package / "peer.py"
        star = "x=False\nfrom .peer import *\nif x: import exported"
        probe = ("import sys\ntry: import nt\nexcept ImportError: flag=False\nelse: import success\n"
                 "if flag: import after\nif sys.implementation.name == 'pypy': import alternate")
        saved = closure.STDLIB_DIR
        try:
            closure.STDLIB_DIR = Path(tmp)
            for expr in [*access, *map(repr, access), "d |= other", "d.update", "obj.modules",
                         "import sys as modules", "def f(modules): pass", "getattr(sys, 'mod'+'ules')",
                         "'mod'+'ules'", "from builtins import getattr as get", "global modules",
                         "match obj:\n case C(modules=_): pass", "import package.modules",
                         "startupinfo.dwFlags |= _winapi.STARTF_USESTDHANDLES"]:
                scanner = _Scanner("mod", False, platform, omitted={"nt"})
                scanner.scan(ast.parse(expr + "\n" + probe))
                edges = {(t, c) for t, c, _, _ in scanner.edges}
                assert {("success", EAGER), ("after", GUARDED), ("alternate", GUARDED)} <= edges, expr
                for init, peer in [(expr, ""), ("", expr)]:
                    path.write_text(init + "\n" + star)
                    sibling.write_text("__all__=()\n" + peer)
                    scan = scan_module("asyncio", str(path), LINUX)
                    assert ("exported", GUARDED) in [(e.target, e.cls) for e in scan.edges], expr
            for expr in ("pass", "{}.update(x=1)"):
                scanner = _Scanner("mod", False, platform, omitted={"nt"})
                scanner.scan(ast.parse(expr + "\n" + probe))
                assert {t for t, c, _, _ in scanner.edges if c == DEAD} == {"success", "after", "alternate"}
                path.write_text(star)
                sibling.write_text("__all__=()\n" + expr)
                assert ("exported", DEAD) in [(e.target, e.cls) for e in scan_module("asyncio", str(path), LINUX).edges]
        finally:
            closure.STDLIB_DIR = saved


def test_pinned_platform_guards_survive_unrelated_reflection() -> None:
    manifest = closure.Manifest.load(closure.REPO / "manifest.toml")
    for module, target in (("os", "nt"), ("shutil", "_winapi"), ("uuid", "platform")):
        path = str(closure.STDLIB_DIR / (module + ".py"))
        scan = scan_module(module, path, manifest.platform, omitted=manifest.omissions.get(module, set()))
        assert {e.cls for e in scan.edges if e.target == target} == {DEAD}, module


def test_star_only_overwrites_module_name_with_explicit_export() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        consumer = Path(tmp, "__init__.py")
        peer = Path(tmp, "peer.py")
        for source in ("peer", ".peer"):
            consumer.write_text(f"from {source} import *\nif __name__ == '__main__': import math")
            for exports, verdict in [("x=0", DEAD), ("__all__=['__name__']", GUARDED)]:
                peer.write_text(exports)
                scan = scan_module("pkg", str(consumer), LINUX)
                assert {e.cls for e in scan.edges if e.target == "math"} == {verdict}, source
    assert ("math", LAZY) in _edges("from sys import *\ndef f():\n if version: import math\nversion=False")[0]


def test_nested_class_names_and_custom_namespace() -> None:
    for source in (
        "__private=False\nclass C:\n if __private: import math",
        "__module__=False\nclass C:\n if __module__: import math",
        "_C__x=False\nclass C:\n __x=True\n if _C__x: import math",
        "x=False\nclass C(metaclass=M):\n if x: import math",
    ):
        assert ("math", GUARDED) in _edges(source)[0], source
    for name in ("__file__", "__loader__", "__class__", "__package__", "__qualname__"):
        assert ("math", LAZY) in _edges(f"def f():\n if {name}: import math\n{name}=False")[0]
    assert ("math", DEAD) in _edges("def f():\n if __name__ == '__main__': import math")[0]
    assert ("math", GUARDED) in _edges("class C:\n global __name__\n __name__='yes'\nif __name__=='yes': import math")[0]


def test_literal_import_arguments_and_comprehension_scope() -> None:
    for expr in ("__import__(name='math')", "builtins.__import__('math')", "import_module(name='math')"):
        assert ("math", DYNAMIC) in _edges(expr)[0]
    src = "x=False\n[y for x in ([__import__('math')] if x else []) for y in [1]]"
    assert ("math", DEAD) in _edges(src)[0]
    assert ("math", LAZY) in _edges("x=False\ndef f():\n (lambda y=(x:=True):0)()\n if x: import math")[0]


def test_only_implicit_self_requests_are_filtered_from_dependencies() -> None:
    manifest = '[reference]\npython = "3.15.2"\n[phase1]\nroots = ["rv_self"]\ncompiled = ["rv_self"]\n'
    infos, _, _ = _closure(manifest, {"rv_self": "import rv_self\nclass C[T]: pass"})
    assert [(e.line, e.target) for e in infos["rv_self"].edges] == [(1, "rv_self"), (2, "typing")]
    infos, _, _ = _closure(manifest, {"rv_self": "from __future__ import annotations\nimport __future__"})
    assert [(e.line, e.target) for e in infos["rv_self"].edges] == [(2, "__future__")]
    manifest = manifest.replace("rv_self", "typing")
    infos, _, _ = _closure(manifest, {})
    assert not any(e.target == "typing" and e.line in (2988, 2999) for e in infos["typing"].edges)


def test_requests_at_directives_and_explicit_typing_uses() -> None:
    src = ("from __future__ import annotations\nfrom typing import TypeVar, Generic\n"
           "A=TypeVar('A')\nB=TypeVar('B', bound=None)\nC=TypeVar('C', bound=int)\n"
           "class H(Generic[A]): pass\n")
    scanner = _Scanner("mod", False, LINUX)
    scanner.scan(ast.parse(src))
    assert [(t, line) for t, _, line, _ in scanner.edges] == [
        ("__future__", 1), ("typing", 2), ("typing", 5), ("typing", 6)]
    assert ("math", DYNAMIC) in _edges("__import__('ma'+'th')")[0]
    assert ("typing", EAGER) not in _edges("class C(Generic[T]): pass\nTypeVar('T', bound=int)")[0]


def test_reflection_limits_new_value_propagation_only() -> None:
    for expr in ("(x or 2)==1", "x is ..."):
        assert ("math", GUARDED) in _edges(f"x=False\ng=globals()\ng |= {{'x': True}}\nif {expr}: import math")[0]
    for expr in ("(0 or 2)==2", "... is ..."):
        assert ("math", EAGER) in _edges(f"globals()\nif {expr}: import math")[0]
    assert ("math", DEAD) in _edges("x=False\nif (x or 2)==1: import math")[0]
    assert ("math", GUARDED) in _edges("import typing as t\nt.TYPE_CHECKING=True\nif (0 or t).TYPE_CHECKING: import math")[0]


def test_only_enclosing_walruses_and_stars_can_change_a_guard() -> None:
    for definition in ("def f():", "class C:"):
        src = f"x=False\n{definition}\n y=(x:=True)\nif x: import math"
        assert ("math", DEAD) in _edges(src)[0]
    src = "x=False\ntry:\n if x: import math\n from .peer import *\nexcept ImportError: pass"
    assert ("math", DEAD) in _edges(src)[0]
    src = "import sys\n_getframe=False\nsys.__all__=('_getframe',)\nfrom sys import *\nif _getframe: import math"
    assert ("math", GUARDED) in _edges(src)[0]
    src = "import sys\nsys.__all__=['__name__']\nfrom sys import *\nif __name__=='sys': import math"
    assert ("math", GUARDED) in _edges(src)[0]


def test_an_unknown_absolute_star_can_supply_a_later_name() -> None:
    src = "from somewhere import *\ndef f():\n if x: import math\nf()\nx=False"
    assert ("math", LAZY) in _edges(src)[0]


def test_reflection_can_change_a_saved_boolean_result() -> None:
    for target in ("x", "x: int"):
        for value in ("0 or 2", "1 and 2", "(0 or 2) != 2"):
            src = f"{target} = {value}\nglobals()['x'] = 1\nif x == 1: import math"
            assert ("math", GUARDED) in _edges(src)[0], src
        assert ("math", DEAD) in _edges(f"{target}=0 or 2\nif x == 1: import math")[0]


def test_explicit_name_exports_across_packages() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        child = base / "child"
        child.mkdir()
        consumer = child / "__init__.py"
        package = base / "rv_exports"
        package.mkdir()
        exports = package / "__init__.py"
        sys.path.insert(0, tmp)
        try:
            for source in ("rv_exports", "..rv_exports"):
                consumer.write_text(f"from {source} import *\nif __name__ == 'rv_exports': import math")
                for text, expected in (("x='__name__'", DEAD), ("__all__=['__na'+'me__']", GUARDED)):
                    exports.write_text(text)
                    scan = scan_module("pkg.child", str(consumer), LINUX)
                    assert {e.cls for e in scan.edges if e.target == "math"} == {expected}
        finally:
            sys.path.remove(tmp)


def test_relative_future_and_shadowed_typing_imports() -> None:
    src = "from .__future__ import annotations\ndef f(x:__import__('math')): pass"
    assert ("math", DYNAMIC) in _edges(src)[0]
    for code in ("def f(Generic, TypeVar):\n Generic[int]\n TypeVar('T', bound=int)",
                 "Generic = TypeVar = obj\nGeneric[int]\nTypeVar('T', bound=int)"):
        scanner = _Scanner("mod", False, LINUX)
        scanner.scan(ast.parse("from typing import TypeVar, Generic\n" + code))
        assert scanner.edges == [("typing", EAGER, 1, "")]


def test_typing_uses_reuse_the_import_dependency() -> None:
    manifest = '[reference]\npython = "3.15.2"\n[phase1]\nroots = ["rv_t"]\ncompiled = ["rv_t"]\n'
    src = "from typing import TypeVar, Generic\nT = TypeVar('T', bound=int)\nclass C(Generic[T]): pass"
    infos, _, _ = _closure(manifest, {"rv_t": src})
    assert [(e.line, e.target) for e in infos["rv_t"].edges] == [(1, "typing")]




def test_ssl_propagates_its_missing_extension() -> None:
    manifest = closure.Manifest.load(closure.REPO / "manifest.toml")
    infos, problems = closure.compute_closure(manifest)
    assert not problems, problems
    assert "_ssl" not in infos and infos["ssl"].status == "compiled"
    assert any(e.cls == EAGER and e.target == "_ssl" for e in infos["ssl"].edges)
    # Dynamic observation accepts only the expected failure of the ssl root.
    observed = closure.observe_runtime_imports(["ssl", "_ssl"], ["_ssl"])
    assert not any(m.startswith("<import failed") for m in observed["ssl"])
    assert observed["_ssl"][0].startswith("<import failed: ModuleNotFoundError:")
    # A different eager edge still needs a provider even with an omission.
    _, errors, _ = _closure(BT_MANIFEST + '[omissions]\nbt_app = ["_ssl"]\n',
                            BT_FILES | {"bt_app": "import _ssl\n"})
    assert any("_ssl" in e and "required but not in manifest" in e for e in errors), errors


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
