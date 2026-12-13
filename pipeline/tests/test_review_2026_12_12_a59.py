"""Review A59 (codex gpt-6.3-astra and a verified Claude panel: phase 2 as a whole; docs/reviews/2026-12-12-codex-astra-59-
review.md, 2026-12-12-claude-panel-59-review.md). Its findings that were defects, each held here:

* RL-1209: the build's keys hold `validation/` (the typed lowering's certificate checker) and z3's version;
* RL-1210: the keys hold the compiler's identity (its version and target), not the string `g++`;
* RL-1211: `BELLA_TYPED=off` builds a program boxed, with no typed body, beside its typed build and keeping it;
* RL-1212: `tools/bench.py` builds each system with its own settings, compares stderr and every run of a process;
* RL-1213: wf4's use-after-move check follows an `if`'s arms, a loop's turns and a release;
* RL-1214: a dict display presized as CPython's BUILD_MAP presizes it (C-6-33 holds the observable; a row here too)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from types import ModuleType

import pytest

from pipeline import build as B
from pipeline.l4 import grammar as C
from pipeline.l4.wf import WellFormednessError, check
from pipeline.tests.test_typed_slice import _HAVE_CXX

ROOT = Path(__file__).resolve().parents[2]


def test_rl_1209_the_keys_hold_the_certificate_checker_and_z3() -> None:
    held = B._pipeline_bytes()
    for f in sorted((ROOT / "validation").glob("*.py")):
        assert f.read_bytes() in held, f
    assert B._z3_identity() in held
    assert B._z3_identity().startswith((b"z3-solver ", b"no z3", b"z3, no distribution"))


def test_rl_1210_the_keys_hold_the_compilers_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    if not _HAVE_CXX:
        return
    version = subprocess.run(["g++", "-dumpfullversion"], capture_output=True, text=True, check=True).stdout.strip()
    assert version.encode() in B._compiler_identity("g++")
    obj, member = B._object_key("int x;", "g++", "c++26", []), B._member_key(b"int x;", (), [], "g++", "c++26")
    monkeypatch.setattr(B, "_compiler_identity", lambda cxx: b"g++ 99.0.0 another-target")
    assert B._object_key("int x;", "g++", "c++26", []) != obj
    assert B._member_key(b"int x;", (), [], "g++", "c++26") != member      # each member of the runtime library (its key, below)


LOOP = '''
def loops() -> int:
    total = 0
    for i in range(3000):
        total += i % 7
    return total


print(loops())
'''


def test_rl_1211_a_boxed_build_beside_the_typed_one() -> None:
    """The same program built typed and boxed: the boxed C++ has no typed body, both binaries give CPython's output, and
    the second build keeps the first's binary (each has its note)."""
    if not _HAVE_CXX:
        return
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text(LOOP, encoding="utf-8")
        ref = subprocess.run([sys.executable, str(prog)], capture_output=True, text=True, check=True).stdout
        saved = os.environ.get("BELLA_TYPED")
        try:
            os.environ["BELLA_TYPED"] = "on"
            typed_exe = B.build(prog, "prog.py", keep=Path(tmp, "typed.cpp"))
            os.environ["BELLA_TYPED"] = "off"
            boxed_exe = B.build(prog, "prog.py", keep=Path(tmp, "boxed.cpp"))
        finally:
            if saved is None:
                os.environ.pop("BELLA_TYPED", None)
            else:
                os.environ["BELLA_TYPED"] = saved
        assert "// typed body of loops" in Path(tmp, "typed.cpp").read_text(encoding="utf-8")
        assert "typed body of" not in Path(tmp, "boxed.cpp").read_text(encoding="utf-8")
        assert typed_exe != boxed_exe and typed_exe.exists() and boxed_exe.exists()
        for exe in (typed_exe, boxed_exe):
            assert subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout == ref


def test_rl_1211_the_setting_is_read_each_time_and_the_macros_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """The switch is read where it is asked, so a test may set it; the headers' macros are asked of the compiler once a
    process. The switch once took header_macros' cache (a decorator above the wrong function): every name the emitter
    wrote then ran the compiler, and a prelude took minutes to lower."""
    from pipeline.backend import cpp
    monkeypatch.setenv("BELLA_TYPED", "off")
    assert cpp.typed_paths() is False
    monkeypatch.setenv("BELLA_TYPED", "on")
    assert cpp.typed_paths() is True
    assert hasattr(cpp.header_macros, "cache_info")
    assert not hasattr(cpp.typed_paths, "cache_info")


def test_rl_1211_a_setting_that_is_neither_stops() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp, "prog.py")
        prog.write_text("print(1)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "pipeline" / "build.py"), str(prog)], capture_output=True, text=True,
                              check=False, env=dict(os.environ, BELLA_TYPED="maybe"))
    assert done.returncode == 2 and "BELLA_TYPED is 'maybe': it is on or off" in done.stderr


def _bench() -> ModuleType:
    sys.path.insert(0, str(ROOT / "tools"))
    import bench  # noqa: PLC0415
    return bench


def test_rl_1212_each_system_is_built_with_its_own_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    bench = _bench()
    for name, value in (("BELLA_FIDELITY", "lean"), ("BELLA_ORACLE", "off"), ("BELLA_TYPED", "off"), ("BELLA_SYNTAX_WARNINGS", "off")):
        monkeypatch.setenv(name, value)
    compiled, boxed = bench.environment(built_with=bench.BUILT_WITH["compiled"]), bench.environment(built_with=bench.BUILT_WITH["boxed"])
    assert (compiled["BELLA_FIDELITY"], compiled["BELLA_TYPED"]) == ("exact", "on")
    assert (boxed["BELLA_FIDELITY"], boxed["BELLA_TYPED"]) == ("exact", "off")
    for env in (compiled, boxed, bench.environment()):
        assert "BELLA_ORACLE" not in env and "BELLA_SYNTAX_WARNINGS" not in env


def test_rl_1212_stderr_and_every_run_are_compared() -> None:
    bench = _bench()
    with tempfile.TemporaryDirectory() as tmp:
        noisy = Path(tmp, "noisy.py")
        noisy.write_text("import sys\nprint('out')\nprint('a warning', file=sys.stderr)\n", encoding="utf-8")
        changing = Path(tmp, "changing.py")
        changing.write_text("import time\nprint(time.perf_counter_ns())\n", encoding="utf-8")
        program = bench.Program(name="p", kind="process", source=str(noisy), cwd=tmp, argv=[], packages=[])
        assert "a warning" in bench.run(program, [sys.executable, str(noisy)], 2)["output"]
        program = bench.Program(name="p", kind="process", source=str(changing), cwd=tmp, argv=[], packages=[])
        with pytest.raises(SystemExit, match="other output at another run"):
            bench.run(program, [sys.executable, str(changing)], 3)


def _wf(body: list[C.CStmt]) -> None:
    check(tuple(body), {"x", "c", "y"}, {"boxed_1"})


READ_X = C.CExprStmt(C.CCall("Ref::share", (C.CName("x"),)))
MOVE_X = C.CExprStmt(C.CCall("std::move", (C.CName("x"),)))
GIVE_X = C.CAssign("x", C.CCall("rt::None", ()))


def _loop(*body: C.CStmt) -> C.CFor:
    return C.CFor(C.CDecl("std::int64_t", "k", C.CInt(0)), (C.CStep("k", 1),), tuple(body))


@pytest.mark.parametrize("label, body", [
    ("a move in an if's arm, read after the if", [C.CIf(C.CName("c"), (MOVE_X,), ()), READ_X]),
    ("a move in both arms, read after the if", [C.CIf(C.CName("c"), (MOVE_X,), (MOVE_X,)), READ_X]),
    ("a move at a turn's end, read at the next turn's start", [_loop(C.CIf(C.CName("c"), (C.CBreak(),), ()), READ_X, MOVE_X)]),
    ("a move in a loop's body, read after the loop", [_loop(MOVE_X, C.CBreak()), READ_X]),
    ("a release, then a read", [C.CRelease("x"), READ_X]),
])
def test_rl_1213_wf4_refuses_a_read_after_a_move(label: str, body: list[C.CStmt]) -> None:
    with pytest.raises(WellFormednessError, match="x is read after it was moved"):
        _wf(body)


@pytest.mark.parametrize("label, body", [
    ("an arm that moves leaves by goto", [C.CIf(C.CName("c"), (MOVE_X, C.CGoto("boxed_1")), ()), READ_X]),
    ("both arms consume, nothing reads after", [C.CIf(C.CName("c"), (MOVE_X,), (C.CExprStmt(C.CMethod(C.CName("x"), "release")),)), GIVE_X, READ_X]),
    ("a turn declares, moves and ends", [_loop(C.CDecl("rt::Owned", "t", C.CCall("rt::None", ())), C.CIf(C.CName("c"), (C.CBreak(),), ()),
                                            C.CExprStmt(C.CCall("std::move", (C.CName("t"),))))]),
    ("a move given a new value before the next turn reads it", [_loop(C.CIf(C.CName("c"), (C.CBreak(),), ()), READ_X, MOVE_X, GIVE_X)]),
    ("a release and an assignment", [C.CRelease("x"), GIVE_X, READ_X]),
])
def test_rl_1213_wf4_accepts_what_gives_a_value_again(label: str, body: list[C.CStmt]) -> None:
    _wf(body)


def test_rl_1214_a_dict_display_of_one_key_six_times() -> None:
    if not _HAVE_CXX:
        return
    from pipeline.tests.test_typed_slice import same_typed  # noqa: PLC0415
    same_typed(textwrap.dedent('''
        calls: list[str] = []


        class K:
            def __init__(self, name: str, h: int) -> None:
                self.name = name
                self.h = h

            def __hash__(self) -> int:
                return self.h

            def __eq__(self, other: object) -> bool:
                assert isinstance(other, K)
                calls.append(self.name + "==" + other.name)
                return self is other


        X, A, B, C = K("X", 8), K("A", 0), K("B", 0), K("C", 0)
        d = {X: 0, X: 1, X: 2, X: 3, X: 4, X: 5}  # noqa: F601
        d[A] = 1
        del d[X]
        d[B] = 2
        print(C in d, calls)
    '''), set())
