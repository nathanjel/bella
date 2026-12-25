"""One-thread suspension, CPython 3.15.2 against the lowered bodies and C++."""
from __future__ import annotations

import itertools
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from pipeline import build
from pipeline.tests.test_async_define import PY, evaluators, run

ROWS = Path(__file__).with_name("await_token")
CASE = ROWS.parents[2] / "conformance/cases/C-3-128_await_a_token.py"


def program(tmp_path: Path, name: str) -> Path:
    src = tmp_path / "prog.py"
    src.write_text((ROWS / f"{name}.txt").read_text())
    return src


def test_segments(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Compare stack marks privately after resume-retry. No address in the trace.
    The host evaluators expose implementation frames in tracebacks and have no
    segmented stack. This row exercises the compiled resume ABI.
    """
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, "segments")
    want = run([*PY, str(src)])
    assert want[0] == 0
    retry = "return rt::on_new_segment(f_parked_resume, gen1);"
    probe = """
    static const char* initial;
    if (gen1->pc == 0) initial = rt::detail::stack_watch.segment_below;
    else if (initial == rt::detail::stack_watch.segment_below) __builtin_abort();"""
    original = build.to_cpp
    with patch.object(build, "to_cpp", wraps=build.to_cpp) as emit:
        # Inject before hashing the unit so its object can never serve an ordinary build.
        emit.side_effect = lambda *a, **kw: original(*a, **kw).replace(retry, retry + probe)
        kept = tmp_path / "probe.cpp"
        exe = build.build(src, src.name, keep=kept, notes=False)
    assert kept.read_text().count(probe) == 1
    # main_stack_mib observes the hard limit. Deep calls spill onto a 64 MiB segment.
    limit = ("import os, resource, sys; resource.setrlimit(resource.RLIMIT_STACK, (2**20, 2**20)); "
             "os.execv(sys.argv[1], sys.argv[1:])")
    assert run([sys.executable, "-c", limit, str(exe)]) == want


@pytest.mark.parametrize(("name", "fidelity"), [("signals", "exact"), ("signals", "lean"), ("protocol", "exact"), ("immediate", "exact")])
def test_protocol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, fidelity: str) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, name)
    want = run([*PY, str(src)])
    assert want[0] == 0
    if fidelity == "exact":
        for cmd in evaluators(src):
            assert run(cmd) == want, cmd
    assert run([str(build.build(src, src.name, notes=False, fidelity=fidelity))]) == want


def test_switches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BELLA_ORACLE", raising=False)
    src = tmp_path / CASE.name
    src.write_text(CASE.read_text())
    want = run([*PY, str(src)])
    assert want[0] == 0
    assert tuple(f for _, f in build.SWITCH_NAMES) == tuple(f for f, _ in build.SWITCHES)
    for way in ("off", "on"):
        for name, _ in build.SWITCH_NAMES:
            monkeypatch.setenv(name, way)
        assert all(f() == (way == "on") for f, _ in build.SWITCHES)
        assert run([str(build.build(src, src.name, notes=False))]) == want, way


def test_generator_based(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, "generator_based")
    assert run([*PY, str(src)]) == (0, "1\n", "")
    for cmd in [*evaluators(src), [str(build.build(src, src.name, notes=False))]]:
        status, out, err = run(cmd)
        assert status == 70 and not out, (cmd, err)
        assert "types.coroutine" in err or "code.replace" in err, (cmd, err)
        if len(cmd) > 1:
            assert "line 8" in err, (cmd, err)


def test_owners(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, "owners")
    template = src.read_text()
    src.write_text("\n".join(template.replace("# locals", "\n        ".join(
        f"x{i} = Owner({i})" for i in range(count))) for count in range(5)))
    want = run([*PY, str(src)])
    assert want[0] == 0
    for cmd in [*evaluators(src), [str(build.build(src, src.name, notes=False))]]:
        assert run(cmd) == want, cmd


@pytest.mark.parametrize("name", [
    "mini", "edges", "before", "controls", "statements", "calls", "expressions", "lifetimes", "targets", "order", "sweep",
])
def test_review_a138(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Compare complete traces, including ordinary generator controls and the protocol sweep."""
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, name)
    if name == "sweep":
        # All 781 words through length four for each of the 27 protocol setups.
        words = tuple("".join(word) for size in range(5) for word in itertools.product("nvtic", repeat=size))
        src.write_text(src.read_text().replace("OPSLIST", repr(words)))
    want = run([*PY, str(src)])
    assert want[0] == 0 and not want[2], want[2]
    if name == "sweep":
        assert want[1].count("# ") == 27 * 781
    for cmd in evaluators(src):
        assert run(cmd) == want, cmd
    assert run([str(build.build(src, src.name, notes=False))]) == want


@pytest.mark.parametrize("name", ["s_ge", "s_ag"])
def test_async_generator_expression(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str,
                                    capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, name)
    build._say_exclusions(src, src.name, [])
    assert "prog.py:10: [P2+] async generator expression" in capsys.readouterr().err
    for cmd in [*evaluators(src), [str(build.build(src, src.name, notes=False))]]:
        assert run(cmd) == (0, "end\n", "")
        status, out, err = run([*cmd, "run"])
        assert (status, out) == (70, "entered\n")
        assert "async generator expression" in err and "line 10" in err, (cmd, err)


def test_wrapper_diagnostic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BELLA_ORACLE", "off")
    src = program(tmp_path, "s_proxy")
    want = run([*PY, str(src), "run"])
    assert want == (0, "11\nend\n", "")
    for cmd in evaluators(src):
        status, out, err = run([*cmd, "run"])
        assert (status, out) == (70, "")
        assert "types.coroutine" in err and "line 7" in err, (cmd, err)
    assert run([str(build.build(src, src.name, notes=False)), "run"]) == want
