"""CPython's subprocess up to creation of a child. Both evaluators use the host library."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build

HERE = Path(__file__).with_name("subprocess_import")
STOPS = {
    "spawn": "[P2+] subprocess.Popen._posix_spawn (child processes)",
    "fork": "_posixsubprocess.fork_exec (child processes)",
}


def child_env() -> dict[str, str]:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    env.pop("PYTHONPYCACHEPREFIX", None)
    return env


def run(*command: str, timeout: int = 60) -> tuple[int, str, str]:
    env = child_env()
    env.pop("_PYTHON_SUBPROCESS_USE_POSIX_SPAWN", None)
    result = subprocess.run(command, env=env, text=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout)
    return result.returncode, result.stdout, result.stderr


def program(tmp_path: Path, name: str) -> Path:
    path = tmp_path / "prog.py"
    path.write_text("# mypy: ignore-errors\n" + (HERE / f"{name}.txt").read_text(encoding="utf-8"), encoding="utf-8")
    return path


def compile_program(path: Path) -> str:
    if not shutil.which("g++"):
        pytest.skip("needs g++")
    return str(build(path, path.name, notes=False))


def reference(path: Path, *args: str) -> str:
    want = run(sys.executable, "-P", "-s", str(path), *args)
    assert want[0] == 0 and want[1] and not want[2], want
    for leg in ("l1", "l2"):
        runner = HERE.parents[1] / leg / "run.py"
        assert run(sys.executable, str(runner), str(path), *args) == want, (leg, args)
    return want[1]


@pytest.mark.parametrize("name", ["alone", "after", "options", "handles", "fork", "validation", "shutdown"])
def test_subprocess(tmp_path: Path, name: str) -> None:
    path = program(tmp_path, name)
    expected = reference(path)
    assert run(compile_program(path)) == (0, expected, "")


def test_child_stops(tmp_path: Path) -> None:
    path = program(tmp_path, "stops")
    binary = compile_program(path)
    for branch, reason in STOPS.items():
        names = ["Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput", "shell", "popen", "uuid"]
        if branch == "fork":
            names.extend(["preexec", "session"])
        for name in names:
            output = reference(path, name, branch)
            before, marker, rest = output.partition("after\n")
            assert before and marker and not rest
            assert run(binary, name, branch) == (70, before, f"bella: not implemented: {reason}\n"), (name, branch)


def test_deferred_imports(tmp_path: Path) -> None:
    # The evaluator itself imports subprocess on startup.
    path = program(tmp_path, "cache")
    want = run(sys.executable, "-P", "-s", str(path))
    assert want == (0, "False False\n", "")
    assert run(compile_program(path)) == want


# A139 D. The compiled refusal for S-4 is at exec. The parser can fail before it.
GETTEXT = "[P2+] gettext: a catalogue's Plural-Forms header is compiled with exec at runtime (decision S-4, docs/staging.md)"
SPAWN = "subprocess:Popen._posix_spawn"
LOCK = json.loads((HERE.parents[2] / "closure.lock.json").read_text(encoding="utf-8"))
UNSUPPORTED = {f"{m}:{q}" for m, functions in LOCK["unsupported_functions"].items() for q in functions}


def test_gettext_errors_before_refused_exec(tmp_path: Path) -> None:
    path = program(tmp_path, "gettext")
    want = run(sys.executable, "-P", "-s", str(path), "errors")
    assert want[0] == 0 and not want[2] and len(want[1].splitlines()) == 17
    assert "returned" not in want[1]
    binary = compile_program(path)
    assert run(binary, "errors") == want
    assert run(sys.executable, "-P", "-s", str(path), "valid") == (0, "1\n", "")
    assert run(binary, "valid") == (70, "", f"bella: not implemented: {GETTEXT}\n")


def test_entry_stops_after_binding(tmp_path: Path) -> None:
    path = program(tmp_path, "binding")
    want = run(sys.executable, "-P", "-s", str(path), "wrong")
    rows = [f"{site} {kind} TypeError" for site in UNSUPPORTED | {SPAWN}
            for kind in ("missing", "keyword", "excess") if (site, kind) != ("base64:main", "missing")]
    assert want[0] == 0 and not want[2] and sorted(want[1].splitlines()) == sorted(rows)
    binary = compile_program(path)
    assert run(binary, "wrong") == want
    for site in sorted(UNSUPPORTED | {SPAWN}):
        reason = STOPS["spawn"] if site == SPAWN else f"[P2+] {site} is not supported in phase 1 (closure.lock.json unsupported_functions)"
        assert run(binary, site) == (70, "", f"bella: not implemented: {reason}\n"), site


@pytest.mark.parametrize("leg", ["l1", "l2", "staging"])
def test_library_entry_stops(tmp_path: Path, leg: str) -> None:
    # Default evaluator runs use host imports. Lower just the library modules under test.
    runner = HERE.parents[1] / leg / "run.py"
    options = []
    if leg != "staging":
        names = {*LOCK["unsupported_functions"], "gettext", "subprocess"}
        lock = tmp_path / "lock.json"
        lock.write_text(json.dumps({"roots": ["prog"], "modules": {n: LOCK["modules"][n] for n in names}}), encoding="utf-8")
        options = ["--modules", "closure", "--lock", str(lock)]
    path = program(tmp_path, "binding")
    want = run(sys.executable, "-P", "-s", str(path), "wrong")
    assert want[0] == 0 and want[1] and not want[2]
    assert run(sys.executable, str(runner), *options, str(path), "through_spawn", timeout=600) == (
        70, want[1], f"bella: refused: {STOPS['spawn']}\n")
    path = program(tmp_path, "gettext")
    assert run(sys.executable, str(runner), *options, str(path), "errors", timeout=600) == (
        70, "", f"bella: refused: {GETTEXT}\n")


def test_spawn_stops_where_cpython_raises(tmp_path: Path) -> None:
    # A139 A. If the boundary moves to the OS call, require the entire reference output,
    # including the __fspath__ and __bool__ calls the entry stop currently skips.
    path = program(tmp_path, "spawn_errors")
    binary = compile_program(path)
    errors = ["ValueError", "TypeError", "hook\nArithmeticError", "UnicodeEncodeError", "ValueError",
              "ValueError", "ValueError", "TypeError", "ValueError", "AttributeError", "hook\nArithmeticError", "OverflowError"]
    for i, error in enumerate(errors):
        before = f"before {i}\n"
        assert run(sys.executable, "-P", "-s", str(path), str(i)) == (0, before + error + "\n", "")
        assert run(binary, str(i)) == (70, before, f"bella: not implemented: {STOPS['spawn']}\n"), i


def test_pipe_finaliser_before_stop(tmp_path: Path) -> None:
    # A139 B. Merge the streams to check the order of the warning hook and the stop.
    path = program(tmp_path, "warn")
    binary = compile_program(path)
    for branch, reason in STOPS.items():
        assert run(sys.executable, "-P", "-s", str(path), branch) == (0, "after\n", "")
        env = child_env()
        env.pop("_PYTHON_SUBPROCESS_USE_POSIX_SPAWN", None)
        done = subprocess.run([binary, branch], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, timeout=60)
        assert (done.returncode, done.stdout) == (70, f"ResourceWarning\nbella: not implemented: {reason}\n")


def test_d20_subprocess_without_fcntl(tmp_path: Path) -> None:
    # A139 C. Use the warning row, independent of the host's pipe size limit.
    path = program(tmp_path, "pipesize")
    assert run(sys.executable, "-P", "-s", str(path), "pin") == (0, "False\nIndexError ['DeprecationWarning']\n", "")
    omitted = run(sys.executable, "-P", "-s", str(path), "omit")
    assert omitted == (0, "True\nIndexError []\n", "")
    assert run(compile_program(path), "pin") == omitted
